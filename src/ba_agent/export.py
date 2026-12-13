"""Deliverable assembly — the deterministic replacement for v1's ``terminate_agent`` MCP pipeline.

Everything here is pure Python and needs no model call: the Markdown spec, the interview JSONL, Mermaid source
plus an SVG when a renderer is available, a **self-contained HTML** deliverable with a linked Contents block,
and a real typeset PDF. Typst is used when a `typst` binary is discoverable (`BA_TYPST_BIN`, PATH or
`vendor/typst/`), otherwise ReportLab + svglib. A PDF failure never fails the run — Markdown and HTML still
ship, and `pdf_qa.json` records what the QA gate checked.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from html import escape
from pathlib import Path
from typing import Any

from .artifacts import render_spec_pdf
from .context import render_summary_markdown
from .i18n import RENDERER_STRINGS, WORKFLOW_STRINGS
from .prompts import template_identity
from .schemas import ArtifactRef, RunStatus, SessionState
from .services import Services
from .spec import (
    assemble_spec,
    cover_fields,
    document_status,
    document_version,
    lint_spec,
    own_table_ids,
    unwrap_markup_in_prose,
)


@dataclass
class WrittenArtifact:
    name: str
    path: str
    bytes: int
    sha256: str

    def to_ref(self) -> ArtifactRef:
        return ArtifactRef(name=self.name, kind="file", path=self.path, bytes=self.bytes, sha256=self.sha256)


def _write(directory: Path, name: str, content: str | bytes) -> WrittenArtifact:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    if isinstance(content, str):
        data = content.encode("utf-8")
    else:
        data = content
    target.write_bytes(data)
    return WrittenArtifact(name=name, path=str(target), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def _record(directory: Path, target: Path) -> WrittenArtifact:
    """Register a file that already exists in the deliverable folder (the diagram PNG is written at render
    time, so re-writing it here would just duplicate the bytes).

    The hash is over the raw bytes: decoding a PNG as UTF-8 with `errors="replace"` is lossy, so two
    different images could produce the same digest.
    """
    data = target.read_bytes()
    return WrittenArtifact(name=target.name, path=str(target), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def write_deliverables(services: Services, state: SessionState) -> list[WrittenArtifact]:
    directory = services.config.out_dir(state.session_id)
    written: list[WrittenArtifact] = []

    spec_markdown = state.spec_markdown or assemble_spec(state)
    # Register-table ids belong to the ledger, and design D5A says the writer's contribution is prose: a stored
    # writer snapshot therefore gets re-owned on the way out rather than shipped as authored. Measured: leg A's
    # `spec_markdown` held 15 rows whose ID cell was a dash, leg B's 28 - none of them visible to the assembler's
    # subsection rules, because the snapshot is the path that runs when the writer batch completed.
    spec_markdown, minted, filled, dropped = own_table_ids(state, spec_markdown)
    # Same reasoning for the other thing a snapshot can carry: a session drafted before the generator stopped
    # echoing a diagram label's `<br/>` into prose would otherwise ship it as authored. Fence-aware, so the
    # diagram source the document shows on purpose keeps its line breaks.
    spec_markdown = unwrap_markup_in_prose(spec_markdown)
    written.append(_write(directory, "functional_specification.md", spec_markdown))

    if state.summary:
        written.append(
            _write(
                directory,
                "requirements_summary.md",
                render_summary_markdown(state.summary, language=state.language),
            )
        )

    qa_rows = services.store.list_qa(state.session_id)
    jsonl = "\n".join(json.dumps(row, ensure_ascii=False, default=str) for row in qa_rows)
    written.append(_write(directory, "interview.jsonl", jsonl + ("\n" if jsonl else "")))

    # The raw transcript, if the run started from one — it is the evidence behind the ledger entries.
    if (state.transcript or "").strip():
        written.append(_write(directory, "transcript.txt", state.transcript.strip() + "\n"))

    diagrams = state.diagrams or []
    for position, diagram in enumerate(diagrams, start=1):
        code = diagram.get("code") or ""
        if code:
            # WORKFLOW_STRINGS values are `str | tuple[str, str]` (option pairs share the table); the
            # Mermaid header comment is a plain template string.
            comment = WORKFLOW_STRINGS[state.language]["mermaid_comment"]
            header = comment if isinstance(comment, str) else comment[0]
            mmd = header.format(title=state.title) + f"\n{code}\n"
            written.append(_write(directory, f"process_diagram_{position}.mmd", mmd))
        if isinstance(diagram.get("ir"), dict):
            written.append(
                _write(
                    directory,
                    f"process_diagram_{position}.json",
                    json.dumps(diagram["ir"], ensure_ascii=False, indent=2) + "\n",
                )
            )
        if diagram.get("svg"):
            written.append(_write(directory, f"process_diagram_{position}.svg", diagram["svg"]))
        png_path = diagram.get("png_path") or ""
        # The PNG is written at render time into the deliverable folder. A session restored on another machine,
        # or a run whose output folder was cleaned, leaves a path with no file behind it, and read_bytes() would
        # fail the whole bundle (a nit).
        if png_path and Path(png_path).is_file():
            written.append(_record(directory, Path(png_path)))

    written.append(_write(directory, "deliverable.html", build_html(state, spec_markdown, diagrams)))

    pdf, engine, qa_report = write_pdf(
        directory, state, spec_markdown, diagrams, html_path=directory / "deliverable.html"
    )
    if pdf:
        written.append(pdf)

    # `write_deliverables` runs inside `_step_deliver`, which only sets `phase = DONE` after the bundle is
    # written, so the manifest must be told it is delivering or a finished session records
    # `"phase": "deliver", "status": "running"` (CR-11).
    metadata = build_metadata(state, gateway=services.gateway, delivering=True)
    # Which renderer produced the PDF, and why it fell back — the README tells users to look here.
    metadata["pdf_engine"] = engine or "none"
    metadata["pdf_available"] = pdf is not None
    # The QA verdict travels with the manifest, so a reviewer can tell whether the
    # deliverable is trustworthy without opening pdf_qa.json separately.
    metadata["qa"] = {
        "ok": bool(qa_report.get("ok")),
        "warnings": qa_report.get("warnings", []),
        "checks": qa_report.get("checks", {}),
    }
    metadata["diagram_provenance"] = list(qa_report.get("checks", {}).get("diagram_provenance") or [])
    metadata["diagram_fidelity_ledger"] = [
        {"title": d.get("title", ""), "entries": list(d.get("fidelity_ledger") or [])}
        for d in diagrams
        if isinstance(d, dict) and d.get("fidelity_ledger")
    ]
    metadata["diagram_review_status"] = [
        {
            "title": d.get("title", ""),
            "status": d.get("review_status", ""),
            "open_findings": list(d.get("open_findings") or []),
        }
        for d in diagrams
        if isinstance(d, dict) and d.get("review_status")
    ]
    #: `state.lint_report` was written by the review loop, against the document as it stood before the
    #: register-id repair above - and that repair changes exactly the rows two of the loop's blockers
    #: count. Measured on the delivered Phase-4 legs: leg D's manifest carries `qa.ok: true` next to a
    #: `lint_report` that still claims 5 table rows cite no register id (leg C: 3), while the Markdown
    #: shipped in the same bundle carries none. So the manifest reports the findings for the document it
    #: actually ships with, keeps the review loop's older view under its own key, and prints the repair
    #: counters next to them so a reader can see what changed rather than wondering why the numbers moved.
    metadata["lint_report_at_review"] = list(state.lint_report)
    metadata["register_id_repair"] = {
        "rows_minted": len(minted),
        "minted_ids": minted,
        "rows_given_an_existing_id": filled,
        "duplicate_rows_dropped": dropped,
    }
    metadata["lint_report"] = [finding.line() for finding in lint_spec(state, document=spec_markdown)]
    # The final gate record (R4/R5): what the sponsor decided at the post-assembly gate, and what held
    # delivery until resolved or acknowledged. An empty block is a valid shape — `final_gate` off, or a
    # run with nothing to decide — and the absence is itself the information.
    metadata["final_gate"] = {
        "rounds": state.final_gate_rounds,
        "stories": state.final_stories,
        "story_decisions": state.story_decisions,
        "proposed_fixes": state.final_fixes,
        "applied_fixes": state.applied_fixes,
        "gate_items": state.gate_items,
        "acknowledged": state.gate_acknowledgements,
        # The machine-only remediation that ran after this gate closed (change
        # `machine-review-loop-and-swimlane-attribution`, D4): rounds spent, the fills applied with their
        # evidence, and the honest stop cause. Absent/empty on runs predating the loop.
        "machine_remediation": state.machine_remediation,
    }
    written.append(_write(directory, "metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2)))

    return written


def build_metadata(state: SessionState, gateway: Any | None = None, *, delivering: bool = False) -> dict:
    from .spec import spec_stats

    metadata = {
        "session_id": state.session_id,
        "title": state.title,
        # Which language lane this bundle was written in (design add-spanish-support D2).
        "language": state.language,
        "project_name": state.plan.project_name if state.plan else state.title,
        "objective": state.plan.objective if state.plan else "",
        "brief": state.seed,
        # `delivering` mirrors export.write_deliverables: the bundle is written before the state machine
        # flips to DONE, and a shipped manifest reading "deliver/running" looks like an interrupted run.
        "phase": "done" if delivering else state.phase.value,
        "status": RunStatus.DONE.value if delivering else state.status.value,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "subjects": [s.model_dump() for s in state.subjects],
        "questions_asked": len(state.questions),
        "requirements": [i.model_dump() for i in state.requirements()],
        "ledger_entries": len(state.ledger),
        "review_rounds": state.review_rounds,
        "gap_rounds": state.gap_round,
        # Retired with the unified review loop (design D3A). Sessions saved before the deletion still load
        # — pydantic ignores the extra key in `state_json` — they just stop carrying it into their next write.
        # A benchmark comparing a pre-deletion run reads that block out of the stored state, not from here.
        "open_issues": [i.model_dump() for i in state.open_issues],
        "lint_report": state.lint_report,
        "model_overrides": state.model_overrides,
        # Which stakeholder persona was in force for the simulated lane, as a hash of the template that ran. The
        # harness swaps personas by copying a file, so this is the only place a reader can tell two legs apart.
        "simulator_persona": template_identity("human"),
        "metrics": state.metrics,
        # Which phase ate the run. A 30-minute session is only diagnosable if you can see that the
        # interview was 19 of those minutes and the writer was 2.
        "phase_metrics": state.metrics.get("by_phase", {}),
        "spec_stats": spec_stats(state),
        #: Human-readable digest of effort spent, so a shipped bundle explains its own runtime.
        "run_summary": metrics_summary(state),
    }
    if gateway is not None:
        #: Which backend actually ran the session. A bundle produced on Strata and one produced on
        #: LM Studio are not comparable unless the record says which one it was.
        config = getattr(gateway, "config", None)
        if config is not None:
            profile = config.active_profile
            metadata["backend"] = {
                "provider": config.provider,
                "base_url": profile.base_url,
                # A config may leave the lane to the backend (`default_model: null`), but a shipped bundle still has
                # to name the model that produced it, so fall back to the id the gateway discovered from that server.
                "default_model": profile.default_model or getattr(gateway, "served_default_model", None),
                "embedding_model": profile.embedding_model,
            }
        # Which rung of the structured-output ladder actually satisfied each call. A run that quietly
        # fell back to prompt-mode JSON for every step looks identical to a healthy run otherwise.
        metadata["structured_output"] = {
            "rung_counts": getattr(gateway, "rung_counts", {}),
            "learned_rung": getattr(gateway, "_learned_rung", {}),
        }
        # Effort actually spent. `metrics` tracks phase timing; this is the call volume behind it, which
        # is what tells you whether a run is slow because of retries or because it asked the model a lot.
        usage = getattr(gateway, "usage", {}) or {}
        metadata["llm_usage"] = {
            "calls": usage.get("calls", 0),
            "failures": usage.get("failures", 0),
            "prompt_chars": usage.get("prompt_chars", 0),
            "completion_chars": usage.get("completion_chars", 0),
        }
    return metadata


# --------------------------------------------------------------------------- HTML


def build_html(state: SessionState, spec_markdown: str, diagrams: list[dict]) -> str:
    """Self-contained HTML deliverable: rendered Markdown, linked Contents nav, inline SVG diagrams."""
    from .artifacts.html import build_html as _build

    meta = RENDERER_STRINGS[state.language]["meta_banner"].format(
        date=date.today().isoformat(),
        session_id=escape(state.session_id),
        questions=len(state.questions),
        requirements=len(state.requirements()),
    )
    title = state.plan.project_name if state.plan and state.plan.project_name else state.title
    return _build(
        title,
        spec_markdown,
        diagrams,
        meta=meta,
        cover=cover_fields(state, delivering=True),
        language=state.language,
    )


# document_status and document_version live in spec.py so the Markdown title page, the HTML cover block and the
# PDF cover cannot drift apart; they are re-exported here because that is where callers reach them.


def write_pdf(
    directory: Path,
    state: SessionState,
    spec_markdown: str,
    diagrams: list[dict],
    html_path: Path | None = None,
) -> tuple[WrittenArtifact | None, str | None, dict[str, Any]]:
    """Typeset the spec to PDF (Typst, else ReportLab).

    Returns ``(artifact, engine)`` — `(None, None)` if neither engine is available. A render failure never
    fails the run: the Markdown/HTML deliverables already exist. The QA report is written next to the PDF so
    a reviewer can see what the renderer actually verified — and it is written even when there is no PDF,
    because the HTML deliverable still has a QA gate (resolving TOC anchors) that must not be skipped just
    because typesetting failed.
    """
    pdf_path = directory / "functional_specification.pdf"
    result = render_spec_pdf(
        spec_markdown,
        pdf_path,
        title=state.plan.project_name if state.plan and state.plan.project_name else state.title,
        version=document_version(state),
        date=date.today().isoformat(),
        status=document_status(state, delivering=True),
        diagrams=diagrams,
        working_dir=directory,
        cover=cover_fields(state, delivering=True),
        language=state.language,
    )

    from .artifacts.qa import audit_html, audit_pdf

    if result["ok"]:
        # `engine` lets QA check the font request only the renderer that makes one can satisfy: Typst
        # substitutes a fallback face silently when the bundled Inter fonts are absent, and the ReportLab
        # fallback never asks for them.
        report = audit_pdf(pdf_path, spec_markdown, diagrams, engine=result["engine"], language=state.language)
    else:
        # A deliverable folder with no PDF is a failed gate, not a passing one with a warning: `ok: True`
        # here told the reviewer the bundle was audited when nothing had been audited (CR-12).
        report = {
            "ok": False,
            "checks": {},
            "warnings": ["no PDF engine produced a file (Typst or ReportLab required)"],
        }

    if html_path and html_path.exists():
        html_report = audit_html(html_path)
        report["html"] = html_report
        report["ok"] = report["ok"] and html_report["ok"]
        report["warnings"] = report["warnings"] + html_report["warnings"]
    _write(directory, "pdf_qa.json", json.dumps(report, ensure_ascii=False, indent=2))

    if not result["ok"]:
        return None, None, report
    data = pdf_path.read_bytes()
    artifact = WrittenArtifact(
        name=pdf_path.name, path=str(pdf_path), bytes=len(data), sha256=hashlib.sha256(data).hexdigest()
    )
    return artifact, result["engine"], report


def metrics_summary(state: SessionState) -> dict:
    """Human-readable run summary shown at the end of the timeline and stored in metadata."""

    def fmt(seconds: float) -> str:
        seconds = int(seconds or 0)
        return f"{seconds // 60}m {seconds % 60:02d}s" if seconds >= 60 else f"{seconds}s"

    strings = RENDERER_STRINGS[state.language]
    lines = [
        strings["model_calls"].format(count=int(state.metrics.get("calls", 0))),
        strings["model_time"].format(duration=fmt(state.metrics.get("model_seconds", 0))),
    ]
    if state.metrics.get("questions"):
        lines.append(strings["questions_asked"].format(count=int(state.metrics["questions"])))

    # A run that took 25 minutes is only diagnosable if you can see which phase ate it. Without this
    # the reader cannot tell "the model is slow" from "the interview loop ran twice".
    phases = state.metrics.get("by_phase", {})
    slow = sorted(
        ((phase, entry) for phase, entry in phases.items() if entry.get("wall_seconds")),
        key=lambda item: -item[1]["wall_seconds"],
    )[:3]
    if slow:
        lines.append(
            strings["slowest_phases"].format(
                phases=", ".join(
                    strings["phase_calls"].format(
                        phase=phase, duration=fmt(entry["wall_seconds"]), calls=int(entry["calls"])
                    )
                    for phase, entry in slow
                )
            )
        )
    return {"text": " · ".join(lines)}

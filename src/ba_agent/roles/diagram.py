"""Diagram roles: generate Mermaid, validate in code, review with the model, revise once."""

from __future__ import annotations

import hashlib
import json
import re

from ..c4_ir import (
    C4Diagram,
    c4_sha256,
    canonical_c4_json,
    enforce_c4_element_budget,
    lint_c4_diagram,
    normalise_c4_boundaries,
    to_mermaid_c4,
)
from ..context import requirements_rendered, spec_excerpt
from ..diagram_renderers import Attempt, Outcome, build_renderer_chain, render_with_chain
from ..eval_harness import get_eval
from ..events import Emitter, EventType, null_emitter
from ..graphviz_swimlane import build_dot, enforce_process_width_budget
from ..i18n import RENDERER_STRINGS
from ..mermaid_utils import (
    clean_mermaid,
    close_open_blocks,
    quote_risky_labels,
    validate_mermaid,
)
from ..process_ir import (
    FidelityLedgerEntry,
    ProcessDiagram,
    canonical_json,
    coverage_errors,
    ir_sha256,
    lint_process_diagram,
    narration,
    to_mermaid,
)
from ..process_review import Review, apply_patches, grounded
from ..prompts import render, template_identity
from ..schemas import DiagramSet, MermaidReviewResult, SessionState
from ..services import Services, session_model


def _save_png(services: Services, state: SessionState, position: int, png: bytes) -> str:
    """Write a rendered PNG into the deliverable folder and return its path (empty on failure)."""
    try:
        target = services.config.out_dir(state.session_id) / f"process_diagram_{position}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(png)
    except OSError:
        return ""
    return str(target)


async def render_diagram(
    services: Services,
    state: SessionState,
    item: dict,
    *,
    position: int,
) -> dict:
    """Render one diagram's final code to SVG (and optionally PNG), stamping the source hash.

    Kept separate from :func:`generate_diagrams` because a diagram the reviewer revises must be re-rendered
    afterwards: the live run shipped `process_diagram_1.svg` and `process_diagram_2.svg` with pre-revision
    labels while the `.mmd` files carried the corrected code (CR-03). `code_sha256` rides along so QA can prove
    the SVG on the page came from the code in the bundle instead of trusting the render order.
    """
    cfg = services.config.diagram
    with get_eval().stage(
        "diagram.render",
        session_id=state.session_id,
        position=position,
        diagram_type=str(item.get("diagram_type") or "mermaid"),
    ) as obs:
        code = clean_mermaid(item.get("code") or "")
        item["code"] = code
        chain = build_renderer_chain(
            cfg, working_dir=services.config.out_dir(state.session_id) / "_render", language=state.language
        )
        diagram_id = f"ba-diagram-{position}"
        diagram_type = str(item.get("diagram_type") or "mermaid")
        ir_payload = item.get("ir") if isinstance(item.get("ir"), dict) else None
        is_c4_ir = isinstance(ir_payload, dict) and str(ir_payload.get("kind") or "").startswith("c4_")

        if diagram_type == "process" and ir_payload is not None and not is_c4_ir:
            try:
                proc_ir = ProcessDiagram.model_validate(ir_payload)
                proc_json = canonical_json(proc_ir)
                item["dot"] = build_dot(proc_ir, slug=diagram_id, language=state.language)[0]
                outcome = await render_with_chain(
                    "process", proc_json, diagram_id=diagram_id, chain=chain, language=state.language
                )
                if outcome.result is None and code:
                    fallback = await render_with_chain(
                        "mermaid", code, diagram_id=diagram_id, chain=chain, language=state.language
                    )
                    combined_attempts: tuple[Attempt, ...] = tuple(outcome.attempts) + tuple(fallback.attempts)
                    outcome = Outcome(
                        result=fallback.result,
                        attempts=combined_attempts,
                        error=fallback.error if fallback.result is None else None,
                    )
            except Exception:  # noqa: BLE001 - fall back to Mermaid chain if IR payload cannot validate
                outcome = await render_with_chain(
                    "mermaid", code, diagram_id=diagram_id, chain=chain, language=state.language
                )
        else:
            outcome = await render_with_chain(
                "mermaid", code, diagram_id=diagram_id, chain=chain, language=state.language
            )
        png_path = ""
        if outcome.result and outcome.result.png:
            # A PNG is a deliverable, so it goes straight into the output folder and only its path is kept in
            # the session state: raw image bytes in `state_json` are not JSON-serialisable and would break every
            # later save.
            png_path = _save_png(services, state, position, outcome.result.png)
        item["svg"] = outcome.result.svg if outcome.result else ""
        item["png_path"] = png_path
        item["render_error"] = outcome.error or ""
        item["provenance"] = outcome.provenance()
        if ir_payload is not None:
            try:
                if is_c4_ir:
                    item["code_sha256"] = c4_sha256(C4Diagram.model_validate(ir_payload))
                else:
                    item["code_sha256"] = ir_sha256(ProcessDiagram.model_validate(ir_payload))
            except Exception:  # noqa: BLE001 - fall back to derived code hash if IR dict malformed
                item["code_sha256"] = hashlib.sha256(code.encode("utf-8")).hexdigest()
        else:
            item["code_sha256"] = hashlib.sha256(code.encode("utf-8")).hexdigest()
        render_ok = outcome.result is not None
        obs.update(
            renderer=outcome.result.renderer if outcome.result else "",
            ok=render_ok,
            error=outcome.error or None,
        )
        get_eval().score("acceptance_ok", render_ok, scope="stage")
        return item


async def generate_diagrams(services: Services, state: SessionState, *, emit: Emitter = null_emitter) -> list[dict]:
    with get_eval().stage(
        "diagram.author",
        session_id=state.session_id,
        prompt_version=template_identity("diagram")["sha256"],
    ):
        return await _generate_diagrams_run(services, state, emit=emit)


async def _generate_diagrams_run(
    services: Services, state: SessionState, *, emit: Emitter = null_emitter
) -> list[dict]:
    cfg = services.config.diagram
    if cfg.authoring == "ir":
        return await _generate_process_ir_diagrams(services, state, emit=emit)
    system, user = render(
        "diagram",
        project_name=(state.plan.project_name if state.plan else state.title),
        spec_excerpt=spec_excerpt(state, max_chars=5200),
        requirements=requirements_rendered(state),
        max_diagrams=cfg.max_diagrams,
        language=state.language,
    )
    result = await services.gateway.structured(
        DiagramSet,
        system_prompt=system,
        user_prompt=user,
        role="diagrammer",
        emit=emit,
        step="diagram:generate",
        model_override=session_model(state, "diagrammer"),
    )
    parsed = result.parsed if isinstance(result.parsed, DiagramSet) else None
    if parsed is None or not parsed.diagrams:
        await emit(
            EventType.WARNING,
            {
                "step": "diagram:generate",
                "role": "diagrammer",
                "message": "no diagram produced",
                "detail": (result.error or "")[:300],
            },
        )
        return []

    diagrams: list[dict] = []
    for draft in parsed.diagrams[: cfg.max_diagrams]:
        code = clean_mermaid(draft.code)
        report = validate_mermaid(code)
        lint_ok_first_try = report.ok
        fix_rounds = 0
        if not report.ok:
            # Cheap deterministic repair first — most failures are unquoted labels or a dropped `end`.
            auto_fixed = close_open_blocks(quote_risky_labels(report.code))
            retry = validate_mermaid(auto_fixed)
            if retry.ok:
                await emit(
                    EventType.WARNING,
                    {
                        "step": "diagram:validate",
                        "role": "diagrammer",
                        "message": "auto-fixed Mermaid syntax (quoted labels)",
                    },
                )
                code, report = auto_fixed, retry
            else:
                # The model repairs the auto-fixed code, and the result is judged against that baseline. Comparing
                # with the original draft rejected repairs that were already better than what the model received.
                # When no repair wins, the auto-fixed code is kept — it is still better than the raw draft.
                fix_rounds = 1
                code, report = auto_fixed, retry
                repaired = await _repair(services, state, auto_fixed, retry.errors, emit=emit)
                if repaired:
                    candidate_report = validate_mermaid(repaired)
                    if candidate_report.ok or len(candidate_report.errors) < len(retry.errors):
                        code, report = candidate_report.code, candidate_report

        get_eval().score("lint_ok_first_try", lint_ok_first_try, scope="stage")
        get_eval().score("fix_rounds", fix_rounds, scope="stage")

        item = {
            "title": (draft.title or "Process diagram").strip(),
            "diagram_type": draft.diagram_type or "flowchart",
            "code": code,
            "notes": draft.notes or "",
            "links": [link.model_dump() for link in (draft.links or [])],
            "valid": report.ok,
            "errors": report.errors,
            "warnings": report.warnings,
        }
        # Rendering is a separate step so the revision loop in `_step_diagram` can re-render the corrected code
        # before the bundle ships (CR-03: SVGs of a superseded diagram reached both PDF and HTML).
        diagrams.append(await render_diagram(services, state, item, position=len(diagrams) + 1))

        await emit(
            EventType.DIAGRAM,
            {
                "step": "diagram:generate",
                "role": "diagrammer",
                "title": diagrams[-1]["title"],
                "valid": report.ok,
                "errors": report.errors[:6],
                "code": code,
            },
        )
    return [d for d in diagrams if d["code"]]


def _ledger_spec_rows(state: SessionState) -> list[dict[str, str]]:
    """In-scope FR-/INT- ledger rows shaped for IR authoring and coverage checking."""
    rows: list[dict[str, str]] = []
    for item in state.ledger:
        if not item.id or not item.id.startswith(("FR-", "INT-")):
            continue
        text = f"{item.title} — {item.body}".strip(" —") if item.title else item.body
        rows.append({"id": item.id, "actor": item.owner or "", "kind": item.kind, "text": text})
    return rows


async def _generate_process_ir_diagrams(
    services: Services, state: SessionState, *, emit: Emitter = null_emitter
) -> list[dict]:
    """Author a ProcessDiagram IR JSON, enforce budget + lint + coverage, and emit compatibility Mermaid."""
    spec_rows = _ledger_spec_rows(state)
    spec_rows_json = json.dumps(spec_rows, ensure_ascii=False, indent=2)
    project_name = state.plan.project_name if state.plan else state.title
    system, user = render(
        "process_author",
        project_name=project_name,
        spec_excerpt=spec_excerpt(state, max_chars=5200),
        spec_rows_json=spec_rows_json,
        language=state.language,
    )
    result = await services.gateway.structured(
        ProcessDiagram,
        system_prompt=system,
        user_prompt=user,
        role="diagrammer",
        emit=emit,
        step="diagram:generate",
        model_override=session_model(state, "diagrammer"),
    )
    ir = result.parsed if isinstance(result.parsed, ProcessDiagram) else None
    if ir is None:
        await emit(
            EventType.WARNING,
            {
                "step": "diagram:generate",
                "role": "diagrammer",
                "message": "no process IR produced",
                "detail": (result.error or "")[:300],
            },
        )
        return []

    ledger: list[FidelityLedgerEntry] = []
    ir, budget_entries = enforce_process_width_budget(ir, max_nodes=24, language=state.language)
    ledger.extend(budget_entries)
    lint_errs, lint_warns = lint_process_diagram(ir)
    cov_errs = coverage_errors(ir, spec_rows)
    first_ok = not lint_errs
    fix_rounds = 0

    while (lint_errs or cov_errs) and fix_rounds < 2:
        fix_rounds += 1
        fix_sys, fix_user = render(
            "process_fix",
            spec_rows_json=spec_rows_json,
            current_ir_json=ir.model_dump_json(indent=2),
            errors=lint_errs + cov_errs,
            language=state.language,
        )
        fix_res = await services.gateway.structured(
            ProcessDiagram,
            system_prompt=fix_sys,
            user_prompt=fix_user,
            role="diagrammer",
            emit=emit,
            step=f"diagram:fix:{fix_rounds}",
            model_override=session_model(state, "diagrammer"),
        )
        cand = fix_res.parsed if isinstance(fix_res.parsed, ProcessDiagram) else None
        if cand is None:
            break
        ir, more_entries = enforce_process_width_budget(cand, max_nodes=24, language=state.language)
        ledger.extend(more_entries)
        lint_errs, lint_warns = lint_process_diagram(ir)
        cov_errs = coverage_errors(ir, spec_rows)

    get_eval().score("lint_ok_first_try", first_ok, scope="stage")
    get_eval().score("fix_rounds", fix_rounds, scope="stage")
    get_eval().score("coverage_gaps", len(cov_errs), scope="stage")

    code = to_mermaid(ir, language=state.language)
    item = {
        "title": (ir.title or "Process diagram (BPMN-style)").strip(),
        "diagram_type": "process",
        "kind_label": RENDERER_STRINGS[state.language]["kind_label_process"],
        "authoring": "ir",
        "ir": ir.model_dump(mode="json"),
        "ir_json": canonical_json(ir),
        "code": code,
        "notes": "",
        "links": [{"step_ref": n.id, "row_id": n.step_ref} for n in ir.nodes if n.step_ref],
        "fidelity_ledger": [entry.model_dump(mode="json") for entry in ledger],
        "valid": not lint_errs,
        "errors": lint_errs + cov_errs,
        "warnings": lint_warns,
        "review_status": "pending" if services.config.diagram.semantic_review else "skipped",
        "open_findings": [],
    }
    diagrams: list[dict] = [await render_diagram(services, state, item, position=1)]

    if _should_author_c4(services, state, spec_rows):
        c4_item = await _author_c4_diagram(
            services,
            state,
            spec_rows_json=spec_rows_json,
            position=len(diagrams) + 1,
            emit=emit,
        )
        if c4_item is not None:
            diagrams.append(c4_item)

    for rendered in diagrams:
        await emit(
            EventType.DIAGRAM,
            {
                "step": "diagram:generate",
                "role": "diagrammer",
                "title": rendered["title"],
                "valid": rendered["valid"],
                "errors": rendered["errors"][:6],
                "code": rendered["code"],
            },
        )
    return diagrams


def _should_author_c4(services: Services, state: SessionState, spec_rows: list[dict]) -> bool:
    """Whether the brief/ledger warrants an additional C4 context/container diagram within max_diagrams."""
    if services.config.diagram.max_diagrams < 2:
        return False
    has_integration = any(
        str(r.get("kind") or "") == "integration" or str(r.get("id") or "").startswith("INT-") for r in spec_rows
    )
    related = state.plan.related_area if state.plan else ""
    multi_system = bool(related and ("," in related or "/" in related))
    return has_integration or multi_system


async def _author_c4_diagram(
    services: Services,
    state: SessionState,
    *,
    spec_rows_json: str,
    position: int,
    emit: Emitter,
) -> dict | None:
    """Author an optional C4Diagram IR within element budget and render via mmdc."""
    project_name = state.plan.project_name if state.plan else state.title
    target_kind = "c4_container" if (state.plan and state.plan.related_area) else "c4_context"
    sys_p, user_p = render(
        "c4_author",
        project_name=project_name,
        target_kind=target_kind,
        spec_excerpt=spec_excerpt(state, max_chars=5200),
        spec_rows_json=spec_rows_json,
        language=state.language,
    )
    res = await services.gateway.structured(
        C4Diagram,
        system_prompt=sys_p,
        user_prompt=user_p,
        role="diagrammer",
        emit=emit,
        step="diagram:c4:generate",
        model_override=session_model(state, "diagrammer"),
    )
    c4_ir = res.parsed if isinstance(res.parsed, C4Diagram) else None
    if c4_ir is None:
        return None
    c4_ir = normalise_c4_boundaries(c4_ir)
    c4_ir, c4_ledger = enforce_c4_element_budget(c4_ir)
    lint_errs, lint_warns = lint_c4_diagram(c4_ir)
    item = {
        "title": (c4_ir.title or f"{project_name} Architecture").strip(),
        "diagram_type": c4_ir.kind,
        "kind_label": c4_ir.kind.replace("_", " "),
        "authoring": "ir",
        "ir": c4_ir.model_dump(mode="json"),
        "ir_json": canonical_c4_json(c4_ir),
        "code": to_mermaid_c4(c4_ir),
        "notes": "",
        "links": [{"step_ref": el.id, "row_id": el.element_ref} for el in c4_ir.elements if el.element_ref],
        "fidelity_ledger": [entry.model_dump(mode="json") for entry in c4_ledger],
        "valid": not lint_errs,
        "errors": lint_errs,
        "warnings": lint_warns,
        "review_status": "skipped",
        "open_findings": [],
    }
    return await render_diagram(services, state, item, position=position)


async def review_process_ir(
    services: Services,
    state: SessionState,
    diagram: dict,
    *,
    emit: Emitter = null_emitter,
    step: str = "diagram:review",
) -> dict:
    """Opt-in semantic review on a ``ProcessDiagram`` IR with grounded() + atomic apply_patches()."""
    with get_eval().stage(
        "diagram.review",
        session_id=state.session_id,
        step=step,
        prompt_version=template_identity("process_review")["sha256"],
    ):
        ir = ProcessDiagram.model_validate(diagram["ir"])
        spec_rows = _ledger_spec_rows(state)
        known_ids = {item.id for item in state.ledger if item.id}
        system, user = render(
            "process_review",
            spec_rows_json=json.dumps(spec_rows, ensure_ascii=False, indent=2),
            narration=narration(ir),
            current_ir_json=ir.model_dump_json(indent=2),
            language=state.language,
        )
        result = await services.gateway.structured(
            Review,
            system_prompt=system,
            user_prompt=user,
            role="mermaid_reviewer",
            emit=emit,
            step=step,
            model_override=session_model(state, "mermaid_reviewer"),
        )
        parsed = result.parsed if isinstance(result.parsed, Review) else None
        if parsed is None:
            await emit(
                EventType.WARNING,
                {
                    "step": step,
                    "role": "mermaid_reviewer",
                    "message": "process IR reviewer unavailable — keeping prior diagram",
                    "detail": (result.error or "")[:300],
                },
            )
            return {
                "approved": False,
                "status": "unresolved",
                "findings": list(diagram.get("open_findings") or []),
                "revised_ir": None,
                "revised_code": None,
                "patches_applied": 0,
                "patches_rejected": 0,
            }

        kept = [f for f in parsed.findings if grounded(f, known_ids)]
        get_eval().score("findings_total", len(parsed.findings), scope="stage")
        get_eval().score("findings_grounded", len(kept), scope="stage")
        get_eval().score("findings_dropped", len(parsed.findings) - len(kept), scope="stage")

        if parsed.verdict == "approve" or not kept:
            return {
                "approved": True,
                "status": "approved",
                "findings": [],
                "revised_ir": None,
                "revised_code": None,
                "patches_applied": 0,
                "patches_rejected": 0,
            }

        patched_ir, applied_cnt, rejected_cnt = apply_patches(ir, kept)
        get_eval().score("patches_applied", applied_cnt, scope="stage")
        get_eval().score("patches_rejected", rejected_cnt, scope="stage")
        if rejected_cnt:
            await emit(
                EventType.WARNING,
                {
                    "step": step,
                    "role": "mermaid_reviewer",
                    "message": "process reviewer patch batch failed lint — keeping previous IR",
                },
            )
        revised_ir = patched_ir.model_dump(mode="json") if applied_cnt else None
        revised_code = to_mermaid(patched_ir, language=state.language) if applied_cnt else None
        return {
            "approved": False,
            "status": "unresolved",
            "findings": [f.model_dump(mode="json") for f in kept],
            "revised_ir": revised_ir,
            "revised_code": revised_code,
            "patches_applied": applied_cnt,
            "patches_rejected": rejected_cnt,
        }


async def _repair(
    services: Services, state: SessionState, code: str, errors: list[str], *, emit: Emitter = null_emitter
) -> str:
    review = await review_diagram(
        services,
        state,
        {"title": RENDERER_STRINGS[state.language]["repair_pass"], "code": code},
        errors,
        emit=emit,
        step="diagram:repair",
    )
    return clean_mermaid(review.get("revised_code", "")) if review else ""


async def review_diagram(
    services: Services,
    state: SessionState,
    diagram: dict,
    validation_errors: list[str],
    *,
    emit: Emitter = null_emitter,
    step: str = "diagram:review",
) -> dict:
    with get_eval().stage(
        "diagram.review",
        session_id=state.session_id,
        step=step,
        prompt_version=template_identity("mermaid_review")["sha256"],
    ):
        return await _review_diagram_run(services, state, diagram, validation_errors, emit=emit, step=step)


async def _review_diagram_run(
    services: Services,
    state: SessionState,
    diagram: dict,
    validation_errors: list[str],
    *,
    emit: Emitter = null_emitter,
    step: str = "diagram:review",
) -> dict:
    system, user = render(
        "mermaid_review",
        title=diagram.get("title", RENDERER_STRINGS[state.language]["diagram_default_title"]),
        validation_errors=validation_errors or [],
        code=diagram.get("code", ""),
        spec_excerpt=spec_excerpt(state, max_chars=3500),
        language=state.language,
    )
    result = await services.gateway.structured(
        MermaidReviewResult,
        system_prompt=system,
        user_prompt=user,
        role="mermaid_reviewer",
        emit=emit,
        step=step,
        model_override=session_model(state, "mermaid_reviewer"),
    )
    parsed = result.parsed if isinstance(result.parsed, MermaidReviewResult) else None
    if parsed is None:
        await emit(
            EventType.WARNING,
            {
                "step": step,
                "role": "mermaid_reviewer",
                "message": "diagram reviewer unavailable — keeping the validator's verdict only",
                "detail": (result.error or "")[:300],
            },
        )
        return {
            "approved": not validation_errors,
            "summary": "reviewer unavailable",
            "issues": list(validation_errors),
            "revised_code": "",
        }

    revised = clean_mermaid(parsed.revised_code) if parsed.revised_code else ""
    if revised:
        check = validate_mermaid(revised)
        if not check.ok and len(check.errors) >= max(1, len(validation_errors)):
            # The "fix" is no better than the original — keep what we had.
            await emit(
                EventType.WARNING,
                {
                    "step": step,
                    "role": "mermaid_reviewer",
                    "message": "reviewer's revision did not validate — keeping previous code",
                },
            )
            revised = ""
    return {
        "approved": bool(parsed.approved) and (not validation_errors or bool(revised)),
        "summary": parsed.summary,
        "issues": parsed.issues + list(validation_errors),
        "revised_code": revised,
    }


def primary_diagram(diagrams: list[dict]) -> dict | None:
    """The diagram that ships as ``process_diagram.mmd`` — prefer a valid flowchart."""
    if not diagrams:
        return None
    for diagram in diagrams:
        if diagram.get("valid") and re.search(r"flowchart|graph", str(diagram.get("code", "")), re.I):
            return diagram
    for diagram in diagrams:
        if diagram.get("valid"):
            return diagram
    return diagrams[0]

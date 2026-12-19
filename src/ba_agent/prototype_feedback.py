"""Stakeholder prototype feedback validation, IR/spec join, and read-only report generation."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .idea_brief import IdeaBrief
from .prototype_authoring import PrototypeAuthoringError, load_idea_brief_for_session
from .prototype_ir import Prototype, prototype_ir_sha256
from .schemas import SessionState

FeedbackKind = Literal["change", "question", "bug", "approve"]
_SPEC_FEEDBACK_FILES: tuple[str, str, str] = (
    "prototype_feedback_report.json",
    "prototype_feedback_report.md",
    "prototype_open_questions.md",
)
_CONCEPT_FEEDBACK_FILES: tuple[str, str, str] = (
    "concept_prototype_feedback_report.json",
    "concept_prototype_feedback_report.md",
    "concept_prototype_open_questions.md",
)


class PrototypeFeedbackItem(BaseModel):
    """One anchored feedback comment emitted by the prototype overlay or edited offline."""

    model_config = ConfigDict(extra="forbid")

    id: str = ""
    screen: str = Field(min_length=1)
    element: str = Field(min_length=1)
    state: str = "default"
    req_refs: list[str] = Field(default_factory=list)
    kind: FeedbackKind
    text: str = Field(min_length=1)

    @field_validator("screen", "element", "text")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty")
        return stripped


class PrototypeFeedbackBundle(BaseModel):
    """Exported ``*-feedback.json`` payload from ``prototype.html``."""

    model_config = ConfigDict(extra="forbid")

    prototype_id: str = ""
    ir_sha256: str = Field(min_length=1)
    reviewer: str = "stakeholder"
    created: str = ""
    items: list[PrototypeFeedbackItem] = Field(default_factory=list)


class JoinedFeedbackEntry(BaseModel):
    item_id: str
    screen: str
    screen_title: str = ""
    screen_matched: bool
    element: str
    dom_id: str
    element_type: str = ""
    element_matched: bool
    state: str
    kind: FeedbackKind
    text: str
    req_refs: list[str] = Field(default_factory=list)
    unmatched_req_refs: list[str] = Field(default_factory=list)


class RequirementFeedbackGroup(BaseModel):
    req_id: str
    spec_kind: str = ""
    spec_title: str = ""
    spec_text: str = ""
    known_in_spec: bool = False
    claim_field: str | None = None
    claim_status: str | None = None
    claim_clipped: bool | None = None
    claim_proposed_by: str | None = None
    feedback_items: list[JoinedFeedbackEntry] = Field(default_factory=list)


class ScreenFeedbackGroup(BaseModel):
    screen_id: str
    screen_title: str = ""
    actor: str = ""
    archetype: str = ""
    known_in_ir: bool = False
    feedback_items: list[JoinedFeedbackEntry] = Field(default_factory=list)


class OpenQuestionEntry(BaseModel):
    item_id: str
    screen: str
    element: str
    dom_id: str
    state: str
    req_refs: list[str] = Field(default_factory=list)
    question: str


class WrittenFeedbackArtifact(BaseModel):
    name: str
    path: str
    bytes: int
    sha256: str


class PrototypeFeedbackReport(BaseModel):
    session_id: str
    prototype_id: str
    reviewer: str
    created: str
    supplied_ir_sha256: str
    expected_ir_sha256: str
    ir_sha256_match: bool
    warnings: list[str] = Field(default_factory=list)
    total_items: int
    counts_by_kind: dict[str, int] = Field(default_factory=dict)
    items: list[JoinedFeedbackEntry] = Field(default_factory=list)
    by_requirement: list[RequirementFeedbackGroup] = Field(default_factory=list)
    by_screen: list[ScreenFeedbackGroup] = Field(default_factory=list)
    unlinked_items: list[JoinedFeedbackEntry] = Field(default_factory=list)
    open_questions: list[OpenQuestionEntry] = Field(default_factory=list)
    patches_deferred_note: str = (
        "Typed IR patch application is deferred to a later change; SessionState was not mutated."
    )


class FeedbackIngestionResult(BaseModel):
    report: PrototypeFeedbackReport
    report_markdown: str
    open_questions_markdown: str
    written: list[WrittenFeedbackArtifact] = Field(default_factory=list)


def normalise_element_id(screen_id: str, raw_element: str) -> str:
    """Normalise an element reference or scoped DOM id (``el-{screen}--{el}``) to the IR element ID."""
    cleaned = raw_element.strip()
    for prefix in (f"el-{screen_id}--", f"dlg-{screen_id}--"):
        if cleaned.startswith(prefix):
            return cleaned[len(prefix) :]
    if "--" in cleaned and cleaned.startswith(("el-", "dlg-")):
        return cleaned.split("--", 1)[1]
    return cleaned


def _extract_spec_row_lookup(state: SessionState) -> dict[str, dict[str, str]]:
    """Read specification rows from *state* strictly read-only."""
    rows: dict[str, dict[str, str]] = {}
    for item in state.ledger:
        rid = (item.id or "").strip()
        if not rid:
            continue
        kind = rid.split("-", 1)[0]
        rows[rid] = {
            "id": rid,
            "kind": kind,
            "title": (item.title or "").strip(),
            "text": (item.body or item.title or "").strip(),
        }
    for st in state.generated_stories:
        rid = (st.id or "").strip()
        if not rid or rid in rows or state.story_decisions.get(rid) == "discarded":
            continue
        rows[rid] = {
            "id": rid,
            "kind": "US",
            "title": f"Story ({st.role})" if st.role else "Story",
            "text": (st.story or "").strip(),
        }
    return rows


def _extract_brief_claim_lookup(brief: IdeaBrief) -> dict[str, dict[str, Any]]:
    """Index all ``brief.claims`` read-only so feedback citing any claim (incl. scope_out/unknown) resolves."""
    rows: dict[str, dict[str, Any]] = {}
    for claim in brief.claims:
        cid = (claim.id or "").strip()
        if not cid:
            continue
        rows[cid] = {
            "id": cid,
            "kind": claim.field,
            "title": f"{claim.field} ({claim.status})",
            "text": claim.text,
            "claim_field": claim.field,
            "claim_status": claim.status,
            "claim_clipped": bool(claim.text_clipped),
            "claim_proposed_by": claim.proposed_by,
        }
    return rows


def _coerce_feedback_bundle(
    feedback: PrototypeFeedbackBundle | Path | str | dict[str, Any],
) -> PrototypeFeedbackBundle:
    if isinstance(feedback, PrototypeFeedbackBundle):
        return feedback
    if isinstance(feedback, Path):
        raw_text = feedback.read_text(encoding="utf-8")
        return PrototypeFeedbackBundle.model_validate_json(raw_text)
    if isinstance(feedback, str):
        return PrototypeFeedbackBundle.model_validate_json(feedback)
    if isinstance(feedback, dict):
        return PrototypeFeedbackBundle.model_validate(feedback)
    raise TypeError(f"unsupported feedback input type: {type(feedback).__name__}")


def _render_report_markdown(report: PrototypeFeedbackReport, *, is_brief: bool = False) -> str:
    heading_prefix = "Concept Prototype Feedback Report" if is_brief else "Prototype Feedback Report"
    ref_heading = "Feedback by Brief Claim" if is_brief else "Feedback by Specification Requirement"
    empty_refs = "_No claim-linked feedback items._" if is_brief else "_No requirement-linked feedback items._"
    unknown_label = "UNKNOWN BRIEF CLAIM" if is_brief else "UNKNOWN ROW IN SESSION"
    unlinked_heading = "## Comments Without Brief Claim Refs" if is_brief else "## Comments Without Requirement Refs"
    lines: list[str] = [
        f"# {heading_prefix} — {report.prototype_id or report.session_id}",
        "",
        f"- **Session ID**: `{report.session_id}`",
        f"- **Reviewer**: `{report.reviewer}`",
        f"- **Created**: `{report.created or 'unspecified'}`",
        f"- **Supplied `ir_sha256`**: `{report.supplied_ir_sha256}`",
        f"- **Expected `ir_sha256`**: `{report.expected_ir_sha256}` (`{'MATCH' if report.ir_sha256_match else 'MISMATCH'}`)",
        f"- **Total comments**: `{report.total_items}` ({', '.join(f'{k}={v}' for k, v in sorted(report.counts_by_kind.items())) or 'none'})",
        f"- **Note**: {report.patches_deferred_note}",
        "",
    ]
    if report.warnings:
        lines.append("## Warnings")
        lines.append("")
        for w in report.warnings:
            lines.append(f"- **WARNING**: {w}")
        lines.append("")

    lines.append(f"## {ref_heading}")
    lines.append("")
    if not report.by_requirement:
        lines.append(empty_refs)
        lines.append("")
    else:
        for grp in report.by_requirement:
            status = f"{grp.spec_kind}: {grp.spec_title or grp.spec_text[:80]}" if grp.known_in_spec else unknown_label
            lines.append(f"### `{grp.req_id}` — {status}")
            if grp.known_in_spec and grp.spec_text:
                lines.append(f"> {grp.spec_text}")
            lines.append("")
            for entry in grp.feedback_items:
                lines.append(
                    f"- [{entry.kind}] (`{entry.screen}` / `{entry.dom_id}`, state=`{entry.state}`): {entry.text}"
                )
            lines.append("")

    lines.append("## Feedback by Screen")
    lines.append("")
    if not report.by_screen:
        lines.append("_No screen feedback items._")
        lines.append("")
    else:
        for sgrp in report.by_screen:
            label = (
                f"{sgrp.screen_title} (`{sgrp.actor}`, `{sgrp.archetype}`)"
                if sgrp.known_in_ir
                else "UNKNOWN SCREEN IN IR"
            )
            lines.append(f"### `{sgrp.screen_id}` — {label}")
            lines.append("")
            for entry in sgrp.feedback_items:
                refs = ", ".join(entry.req_refs) or "none"
                el_note = entry.element_type or "unmatched"
                lines.append(
                    f"- [{entry.kind}] `{entry.dom_id}` ({el_note}, state=`{entry.state}`, reqs=`{refs}`): {entry.text}"
                )
            lines.append("")

    if report.unlinked_items:
        lines.append(unlinked_heading)
        lines.append("")
        for entry in report.unlinked_items:
            lines.append(f"- [{entry.kind}] `{entry.screen}` / `{entry.dom_id}`: {entry.text}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render_open_questions_markdown(report: PrototypeFeedbackReport, *, is_brief: bool = False) -> str:
    heading_prefix = "Concept Prototype Open Questions" if is_brief else "Prototype Open Questions"
    lines: list[str] = [
        f"# {heading_prefix} — {report.prototype_id or report.session_id}",
        "",
        f"- **Session ID**: `{report.session_id}`",
        f"- **Reviewer**: `{report.reviewer}`",
        f"- **Questions count**: `{len(report.open_questions)}`",
        "",
    ]
    if not report.ir_sha256_match:
        lines.append(
            f"> **WARNING**: Feedback `ir_sha256` (`{report.supplied_ir_sha256[:12]}`) differs from current IR "
            f"(`{report.expected_ir_sha256[:12]}`); review anchors carefully."
        )
        lines.append("")

    lines.append("## Open Stakeholder Questions")
    lines.append("")
    if not report.open_questions:
        lines.append("_No open questions (`kind == 'question'`) in this feedback bundle._")
        lines.append("")
    else:
        for idx, q in enumerate(report.open_questions, start=1):
            refs = ", ".join(q.req_refs) or "unlinked"
            lines.append(f"{idx}. **[{q.screen} / `{q.dom_id}`]** (state=`{q.state}`, reqs=`{refs}`): {q.question}")
        lines.append("")

    action_items = [e for e in report.items if e.kind in ("change", "bug")]
    lines.append("## Follow-Up Change & Bug Items (No Auto-Patch Applied)")
    lines.append("")
    if not action_items:
        lines.append("_No `change` or `bug` items in this feedback bundle._")
        lines.append("")
    else:
        for entry in action_items:
            refs = ", ".join(entry.req_refs) or "unlinked"
            lines.append(f"- **[{entry.kind}]** `{entry.screen}` / `{entry.dom_id}` (reqs=`{refs}`): {entry.text}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _write_atomic(directory: Path, name: str, content: str) -> WrittenFeedbackArtifact:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    tmp_target = target.with_name(f".{name}.tmp")
    data = content.encode("utf-8")
    tmp_target.write_bytes(data)
    tmp_target.replace(target)
    return WrittenFeedbackArtifact(
        name=name,
        path=str(target),
        bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def ingest_prototype_feedback(
    feedback: PrototypeFeedbackBundle | Path | str | dict[str, Any],
    proto: Prototype,
    state: SessionState,
    *,
    output_dir: Path | None = None,
    brief: IdeaBrief | None = None,
) -> FeedbackIngestionResult:
    """Validate feedback JSON, warn on ``ir_sha256`` mismatch, join to IR/spec or brief rows, and write reports read-only."""
    is_brief = proto.source_kind == "idea_brief"
    ir_label = "concept_prototype_ir.json" if is_brief else "prototype_ir.json"
    row_label = "brief claim" if is_brief else "spec row"
    report_files = _CONCEPT_FEEDBACK_FILES if is_brief else _SPEC_FEEDBACK_FILES

    bundle = _coerce_feedback_bundle(feedback)
    expected_sha = prototype_ir_sha256(proto)
    ir_match = bundle.ir_sha256.strip() == expected_sha
    warnings: list[str] = []
    if not ir_match:
        warnings.append(
            f"ir_sha256 mismatch: feedback has '{bundle.ir_sha256}' but {ir_label} hashes to '{expected_sha}'"
        )

    screens_by_id = {s.id: s for s in proto.screens}
    lookup_rows: dict[str, dict[str, Any]]
    if is_brief:
        resolved_brief = brief
        if resolved_brief is None:
            try:
                resolved_brief = load_idea_brief_for_session(state, None)
            except PrototypeAuthoringError as exc:
                warnings.append(f"could not load idea_brief for session '{state.session_id}': {exc}")
                resolved_brief = None
        if resolved_brief is None:
            warnings.append(
                f"no idea_brief available for session '{state.session_id}'; brief claim references remain unmatched"
            )
            lookup_rows = {}
        else:
            lookup_rows = _extract_brief_claim_lookup(resolved_brief)
    else:
        lookup_rows = _extract_spec_row_lookup(state)

    joined_items: list[JoinedFeedbackEntry] = []
    req_buckets: dict[str, list[JoinedFeedbackEntry]] = defaultdict(list)
    screen_buckets: dict[str, list[JoinedFeedbackEntry]] = defaultdict(list)
    unlinked: list[JoinedFeedbackEntry] = []
    open_questions: list[OpenQuestionEntry] = []
    kind_counts: dict[str, int] = defaultdict(int)

    for idx, item in enumerate(bundle.items, start=1):
        item_id = item.id or f"fb{idx}"
        kind_counts[item.kind] += 1
        scr = screens_by_id.get(item.screen)
        ir_el_id = normalise_element_id(item.screen, item.element)
        el = scr.elements.get(ir_el_id) if scr is not None else None
        dom_id = f"el-{item.screen}--{ir_el_id}"

        if scr is None:
            warnings.append(f"item '{item_id}' references unknown screen '{item.screen}'")
        elif el is None:
            warnings.append(f"item '{item_id}' references unknown element '{ir_el_id}' on screen '{item.screen}'")

        merged_refs: list[str] = list(item.req_refs)
        if el is not None:
            for r in el.req_refs:
                if r not in merged_refs:
                    merged_refs.append(r)
        elif scr is not None and not merged_refs:
            merged_refs = list(scr.req_refs)

        cleaned_refs: list[str] = []
        unmatched_refs: list[str] = []
        for raw_ref in merged_refs:
            ref = raw_ref.strip()
            if not ref:
                continue
            if ref not in cleaned_refs:
                cleaned_refs.append(ref)
            if ref not in lookup_rows:
                unmatched_refs.append(ref)
                warnings.append(f"item '{item_id}' references unknown {row_label} '{ref}'")

        entry = JoinedFeedbackEntry(
            item_id=item_id,
            screen=item.screen,
            screen_title=scr.title if scr is not None else "",
            screen_matched=scr is not None,
            element=ir_el_id,
            dom_id=dom_id,
            element_type=el.type if el is not None else "",
            element_matched=el is not None,
            state=item.state,
            kind=item.kind,
            text=item.text,
            req_refs=cleaned_refs,
            unmatched_req_refs=unmatched_refs,
        )
        joined_items.append(entry)
        screen_buckets[item.screen].append(entry)
        if cleaned_refs:
            for ref in cleaned_refs:
                req_buckets[ref].append(entry)
        else:
            unlinked.append(entry)

        if item.kind == "question":
            open_questions.append(
                OpenQuestionEntry(
                    item_id=item_id,
                    screen=item.screen,
                    element=ir_el_id,
                    dom_id=dom_id,
                    state=item.state,
                    req_refs=cleaned_refs,
                    question=item.text,
                )
            )

    by_requirement: list[RequirementFeedbackGroup] = []
    for rid in sorted(req_buckets):
        meta = lookup_rows.get(rid)
        by_requirement.append(
            RequirementFeedbackGroup(
                req_id=rid,
                spec_kind=str(meta["kind"]) if meta else "",
                spec_title=str(meta["title"]) if meta else "",
                spec_text=str(meta["text"]) if meta else "",
                known_in_spec=meta is not None,
                claim_field=str(meta["claim_field"])
                if (is_brief and meta and meta.get("claim_field") is not None)
                else None,
                claim_status=str(meta["claim_status"])
                if (is_brief and meta and meta.get("claim_status") is not None)
                else None,
                claim_clipped=bool(meta["claim_clipped"])
                if (is_brief and meta and meta.get("claim_clipped") is not None)
                else None,
                claim_proposed_by=str(meta["claim_proposed_by"])
                if (is_brief and meta and meta.get("claim_proposed_by") is not None)
                else None,
                feedback_items=req_buckets[rid],
            )
        )

    by_screen: list[ScreenFeedbackGroup] = []
    for sid in sorted(screen_buckets):
        scr = screens_by_id.get(sid)
        by_screen.append(
            ScreenFeedbackGroup(
                screen_id=sid,
                screen_title=scr.title if scr is not None else "",
                actor=scr.actor if scr is not None else "",
                archetype=scr.archetype if scr is not None else "",
                known_in_ir=scr is not None,
                feedback_items=screen_buckets[sid],
            )
        )

    report = PrototypeFeedbackReport(
        session_id=state.session_id,
        prototype_id=bundle.prototype_id or proto.prototype_id,
        reviewer=bundle.reviewer,
        created=bundle.created,
        supplied_ir_sha256=bundle.ir_sha256,
        expected_ir_sha256=expected_sha,
        ir_sha256_match=ir_match,
        warnings=warnings,
        total_items=len(joined_items),
        counts_by_kind=dict(sorted(kind_counts.items())),
        items=joined_items,
        by_requirement=by_requirement,
        by_screen=by_screen,
        unlinked_items=unlinked,
        open_questions=open_questions,
    )

    report_md = _render_report_markdown(report, is_brief=is_brief)
    questions_md = _render_open_questions_markdown(report, is_brief=is_brief)

    written: list[WrittenFeedbackArtifact] = []
    if output_dir is not None:
        json_name, md_name, oq_name = report_files
        written = [
            _write_atomic(output_dir, json_name, report.model_dump_json(indent=2) + "\n"),
            _write_atomic(output_dir, md_name, report_md),
            _write_atomic(output_dir, oq_name, questions_md),
        ]

    return FeedbackIngestionResult(
        report=report,
        report_markdown=report_md,
        open_questions_markdown=questions_md,
        written=written,
    )

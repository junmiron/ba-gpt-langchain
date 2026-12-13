"""The read-only final pass — R5, the implementable form of H3.

One structured call over the *assembled markdown* after the diagram phase: it reads the document with its
lint findings, the interview answers, the story register and the ledger, and returns a fix register for the
post-assembly gate. It never mutates anything — applying a fix is the sponsor's decision at the gate
(docs/designs/2026-11-30-post-leg-defect-fixes.md, M1: no vision, no PDF mutation, no second critic).
The one M1 limit the owner lifted afterwards: the machine lanes — this pass and the remediation rounds that
re-run it — read the reference corpus too (owner ruling, 2026-12-02: the post-interview loops "should have
ALL the information collected available including the RAG"), counted as `knowledge_review_*`.
"""

from __future__ import annotations

from ..context import answered_pairs
from ..events import Emitter, EventType, null_emitter
from ..prompts import render
from ..schemas import FinalPassReport, SessionState
from ..services import Services, session_model
from ..spec import spec_stats
from .review import CRITIC_SPEC_HEAD_BUDGET_CHARS, CRITIC_SPEC_TAIL_BUDGET_CHARS, critic_budget_chars

#: Ledger fields a fix may write. Everything else (titles, bodies, acceptance) is a requirement the sponsor
#: signed — the pass observes those, it never rewrites them.
WRITABLE_FIELDS = {"baseline", "owner", "cadence"}

#: Front-matter fields (R3, openspec fix-deliverable-table-integrity): the leg booked three
#: observations that Sponsor prints TBD while the record names "Dana Whitfield", and no fix could
#: touch the header because it was not in any writable surface. A fix names these with
#: `item_id="PLAN"`; the writer refuses to overwrite a non-empty plan value in the machine loop.
PLAN_FIELDS = {"sponsor", "project_name", "related_area"}
PLAN_ITEM_ID = "PLAN"


def _window(document: str, budget: int) -> str:
    """Head/tail over section-ish boundaries — the same shape the critic window has, without its mask."""
    if len(document) <= budget:
        return document
    head = document[:CRITIC_SPEC_HEAD_BUDGET_CHARS]
    tail = document[-CRITIC_SPEC_TAIL_BUDGET_CHARS:]
    head = head[: head.rfind("\n## ") if "\n## " in head else len(head)]
    return (
        f"{head}\n\n[… middle of the document outside the {budget}-character window; "
        "report on what you can see …]\n\n" + tail
    )


async def run_final_pass(
    services: Services,
    state: SessionState,
    findings: list,
    *,
    document: str,
    emit: Emitter = null_emitter,
) -> tuple[FinalPassReport | None, list[str], bool]:
    """One call, one register. Returns (report or None, observations, whether a call succeeded)."""
    budget = critic_budget_chars(None)
    stats = spec_stats(state)
    swimlane = stats.get("swimlane_actor_sources") or {}
    # Lanes the diagram could not name anyone for. This used to read an `"inferred"` key that never existed —
    # a dead read of the CR-33 class — while the derivation has always tallied `unnamed` (attribution change,
    # machine-review-loop-and-swimlane-attribution 1.1).
    unattributed = int(swimlane.get("unnamed") or 0)
    ledger_lines = [
        f"{item.id} [{item.category.value if item.category else '?'}] {item.title or ''} — "
        f"baseline={item.baseline or '—'} owner={item.owner or '—'} cadence={item.cadence or '—'}"
        for item in state.requirements()
        if (item.title or item.body)
    ]
    interviews = [
        f"Q{pair.get('id', '?')}: {pair.get('question', '')} A: {pair.get('answer', '')}"
        for pair in answered_pairs(state, limit=40)
    ]
    story_lines = [f"{s.id} — {s.role}: {s.story} (source: {s.source_fr})" for s in state.generated_stories]
    lint_lines = [finding.line() for finding in findings]
    # Design D5: the review kind of retrieval is scoped to these machine passes (the critique block keeps
    # `kind="critic"` so its measured census stays comparable), and there is exactly one corpus block per
    # call — never two stacked blocks in the same prompt.
    review_query = " ".join(lint_lines[:6] + ledger_lines[:8])[:400]
    knowledge_block = await services.knowledge.answer_context(
        state,
        review_query,
        kind="review",
        max_chars=services.config.knowledge.knowledge_block_chars_review,
    )
    system, user = render(
        "final_pass",
        document=_window(document, budget),
        lint_findings=lint_lines or ["(none)"],
        interviews=interviews or ["(none)"],
        ledger=ledger_lines or ["(none)"],
        stories=story_lines or ["(none)"],
        swimlane_summary=f"{unattributed} step(s) fall back to inference" if unattributed else "all steps attributed",
        knowledge_context=knowledge_block,
        stats=(
            f"sections={stats.get('sections', '?')} requirements={stats.get('requirements', '?')} "
            f"swimlane_links={stats.get('swimlane_link_sources') or {}} actor_sources={stats.get('swimlane_actor_sources') or {}}"
        ),
        language=state.language,
    )
    result = await services.gateway.structured(
        FinalPassReport,
        system_prompt=system,
        user_prompt=user,
        role="final_pass",
        emit=emit,
        step="final:pass",
        model_override=session_model(state, "final_pass"),
    )
    report = result.parsed if isinstance(result.parsed, FinalPassReport) else None
    if report is None:
        await emit(
            EventType.WARNING,
            {
                "step": "final:pass",
                "role": "final_pass",
                "message": "final pass unavailable — the gate proceeds with lint findings and story decisions",
                "detail": (result.error or "")[:300],
            },
        )
        return None, [], False
    # Only writable fields survive: a fix that rewrites a signed requirement is the exact change class the
    # design forbids, so it is dropped from the register rather than presented. Front-matter fixes (R3)
    # must carry item_id="PLAN" so the writer can tell them from a ledger-row write.
    report.fixes = [
        fix
        for fix in report.fixes
        if fix.value
        and fix.item_id
        and (fix.field in WRITABLE_FIELDS or (fix.field in PLAN_FIELDS and fix.item_id == PLAN_ITEM_ID))
    ]
    return report, list(report.observations), True


def fixes_as_dicts(report: FinalPassReport) -> list[dict[str, str]]:
    """The register in its persisted shape (one dict per proposed ledger-field write)."""
    return [
        {
            "id": f"FIX-{index:03d}",
            "item_id": fix.item_id,
            "field": fix.field,
            "value": fix.value,
            "evidence": fix.evidence,
            "reason": fix.reason,
        }
        for index, fix in enumerate(report.fixes, start=1)
    ]

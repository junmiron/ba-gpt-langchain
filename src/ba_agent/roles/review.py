"""Review roles: the LLM critic that runs *after* the deterministic linter."""

from __future__ import annotations

from ..events import Emitter, EventType, null_emitter
from ..prompts import render
from ..schemas import CriticVerdict, Issue, SessionState
from ..services import Services, session_model
from ..spec import SPEC_TEMPLATE, LintFinding


def issues_from_lint(findings: list[LintFinding]) -> list[Issue]:
    """Turn code-detected problems into the same shape as critic issues."""
    return [
        Issue(
            section_id=f.section_id,
            kind=f.kind,
            severity=f.severity,
            description=f.message,
            fix_hint="",
            question_for_user=f.question_for_user,
            source="lint",
        )
        for f in findings
    ]


def verdict_from_lint(findings: list[LintFinding]) -> CriticVerdict:
    issues = issues_from_lint(findings)
    blockers = [i for i in issues if i.severity == "blocker"]
    status = "complete"
    if any(i.kind == "user" for i in blockers):
        status = "needs_user"
    elif blockers:
        status = "auto_fixable"
    return CriticVerdict(
        status=status, summary="Deterministic checker verdict (LLM critic unavailable).", issues=issues
    )


#: The critic reviews the whole document where it fits. Beyond the cap the head keeps the early sections and
#: the tail keeps the glossary, traceability and open questions, which sit at the end of the spec.
CRITIC_SPEC_HEAD_CHARS = 12_000
CRITIC_SPEC_TAIL_CHARS = 6_000


def _spec_for_critic(document: str) -> str:
    limit = CRITIC_SPEC_HEAD_CHARS + CRITIC_SPEC_TAIL_CHARS
    if len(document) <= limit:
        return document
    omitted = len(document) - limit
    return (
        f"{document[:CRITIC_SPEC_HEAD_CHARS]}\n\n[… {omitted} characters omitted from the middle of the document …]"
        f"\n\n{document[-CRITIC_SPEC_TAIL_CHARS:]}"
    )


#: Upper bound on issues shown to the writer per review round.
MAX_REVIEW_ISSUES = 12


def _cap_issues(issues: list[Issue]) -> list[Issue]:
    """Keep every lint blocker (authoritative) first, then fill the remaining slots with the rest in order.

    A plain ``[:12]`` slice let critic issues that came first push lint blockers out of the list, so a round
    could pass with real blockers dropped.
    """
    blockers = [i for i in issues if i.severity == "blocker" and i.source == "lint"]
    if len(blockers) >= MAX_REVIEW_ISSUES:
        return blockers
    rest = [i for i in issues if not (i.severity == "blocker" and i.source == "lint")]
    return blockers + rest[: MAX_REVIEW_ISSUES - len(blockers)]


async def critique(
    services: Services, state: SessionState, findings: list[LintFinding], *, emit: Emitter = null_emitter
) -> CriticVerdict:
    lint_lines = [finding.line() for finding in findings]
    document = _spec_for_critic(state.spec_markdown or "")
    # WP4 (phase 3): the critic's reference point is the requirement classes the reference corpus treats as
    # normal for a platform like this, not only whether this document agrees with itself - a draft with 3
    # requirements closed with zero findings (docs/baseline/08 §3) was self-consistent too.
    critic_query = " ".join(
        [(state.plan.objective if state.plan else state.title), state.brief[:200], *lint_lines[:6]]
    )[:400]
    knowledge_block = await services.knowledge.answer_context(
        state,
        critic_query,
        kind="critic",
        max_chars=services.config.knowledge.knowledge_block_chars_critic,
    )

    system, user = render(
        "critic",
        project_name=(state.plan.project_name if state.plan else state.title),
        lint_report=lint_lines,
        section_ids=", ".join(s.id for s in SPEC_TEMPLATE if (state.sections.get(s.id) or "").strip()) or "(none)",
        spec_markdown=document,
        knowledge_context=knowledge_block,
    )
    result = await services.gateway.structured(
        CriticVerdict,
        system_prompt=system,
        user_prompt=user,
        role="critic",
        emit=emit,
        step="review:critic",
        model_override=session_model(state, "critic"),
    )
    verdict = result.parsed if isinstance(result.parsed, CriticVerdict) else None

    if verdict is None:
        await emit(
            EventType.WARNING,
            {
                "step": "review:critic",
                "role": "critic",
                "message": "LLM critic unavailable — using the deterministic checker verdict only",
                "detail": (result.error or "")[:300],
            },
        )
        return verdict_from_lint(findings)

    # The linter is authoritative for structure: merge its findings in, deduplicated by description.
    merged = list(verdict.issues)
    seen = {i.description.strip().lower() for i in merged}
    for finding in findings:
        if finding.message.strip().lower() not in seen:
            merged.extend(issues_from_lint([finding]))
    verdict.issues = _cap_issues(merged)

    # Re-derive status so a critic that says "complete" while blockers exist cannot pass the gate.
    blockers = [i for i in verdict.issues if i.severity == "blocker"]
    derived = "needs_user" if any(i.kind == "user" for i in blockers) else ("auto_fixable" if blockers else "complete")
    if verdict.status != derived:
        verdict.status = derived
    return verdict

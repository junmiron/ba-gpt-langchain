"""Review roles: the LLM critic that runs *after* the deterministic linter."""

from __future__ import annotations

from typing import Any

from ..events import Emitter, EventType, null_emitter
from ..i18n import SECTION_ES
from ..prompts import render
from ..schemas import CriticVerdict, Issue, SessionState
from ..services import Services, session_model
from ..spec import SECTION_BY_ID, SPEC_TEMPLATE, LintFinding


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


def verdict_from_lint(findings: list[LintFinding], *, degraded: bool = False) -> CriticVerdict:
    issues = issues_from_lint(findings)
    blockers = [i for i in issues if i.severity == "blocker"]
    status = "complete"
    if any(i.kind == "user" for i in blockers):
        status = "needs_user"
    elif blockers:
        status = "auto_fixable"
    return CriticVerdict(
        status=status,
        summary=(
            "Deterministic checker verdict only — every critic rung failed."
            if degraded
            else "Deterministic checker verdict (LLM critic unavailable)."
        ),
        issues=issues,
        degraded=degraded,
    )


#: The critic sees whole sections, never a slice cut across one. The total is the same 18 000 characters the
#: 12k head + 6k tail used to spend, and the critic is still one call per round; what changes is that the cut
#: now falls on a section edge, and the sections that did not fit are named inside the block and counted in
#: `metrics["critic_sections_omitted"]`. The old marker reported only "N characters omitted from the middle of
#: the document", which is how a 76 % blind spot stayed unmeasured (design WP5).
CRITIC_SPEC_BUDGET_CHARS = 18_000
CRITIC_SPEC_HEAD_BUDGET_CHARS = 12_000
CRITIC_SPEC_TAIL_BUDGET_CHARS = 6_000


def critic_budget_chars(context_tokens: int | None) -> int:
    """The critic's document budget, scaled to the model that has to read it.

    18 000 characters assumes a model with a ~32k window. The local lanes this repo actually runs sit at 4k-8k
    context, where that slice overflows the window and the reply comes back empty or truncated, which then
    reads as "the critic found nothing" rather than "the critic could not read the document". Half the window
    is left for the prompt, the corpus block and the verdict.

    A provider that reports no context length keeps the historical ceiling: an unknown window is not evidence
    of a small one.
    """
    if not context_tokens or context_tokens <= 0:
        return CRITIC_SPEC_BUDGET_CHARS
    # ~4 characters per token for English prose, discounted to 50 % of the window for the rest of the prompt.
    return max(4_000, min(CRITIC_SPEC_BUDGET_CHARS, int(context_tokens * 4 * 0.5)))


async def _context_tokens(services: Services, state: SessionState) -> int | None:
    """What the session's critic model can hold, from the provider's own catalogue (`None` when unreported)."""
    try:
        catalogue = await services.gateway.list_models()
    except Exception:  # noqa: BLE001 - a catalogue failure must not stop a review round
        return None
    wanted = session_model(state, "critic") or session_model(state, "default") or ""
    for info in catalogue:
        if wanted and info.id != wanted:
            continue
        return info.context_length
    return None


def reset_covered_sections(state: SessionState, document: str, section_ids: list[str]) -> None:
    """Forget the sections a re-draft just rewrote, so the next critic round re-reads them.

    The mask is what lets a second round spend its budget on sections it has not seen yet. A section that was
    regenerated has not been reviewed since it changed, so its bit is stale evidence that it was reviewed.
    """
    mask = int(state.metrics.get("critic_covered_mask", 0.0))
    if not mask:
        return
    wanted = {SECTION_BY_ID[sid].title for sid in section_ids if sid in SECTION_BY_ID}
    # An `es` document carries the Spanish display headings, so the stale-evidence mask must forget both
    # spellings of every rewritten section (design add-spanish-support §5).
    wanted.update(es_title for es_title in (SECTION_ES.get(sid, ("", ""))[0] for sid in section_ids) if es_title)
    for index, (title, _block) in enumerate(_split_sections(document)):
        if title in wanted:
            mask &= ~(1 << index)
    state.metrics["critic_covered_mask"] = float(mask)


def _split_sections(document: str) -> list[tuple[str, str]]:
    """The spec as level-2 blocks, matching how `spec.py:1543` writes them: `(title, block)`."""
    blocks: list[tuple[str, str]] = []
    title, buffer = "", ""
    for line in document.splitlines(keepends=True):
        if line.startswith("## ") and buffer:
            blocks.append((title, buffer.rstrip()))
            title, buffer = line[3:].strip(), line
        elif line.startswith("## "):
            title = line[3:].strip()
            buffer = line
        else:
            buffer += line
    if buffer:
        blocks.append((title, buffer.rstrip()))
    return blocks


def _spec_for_critic(
    document: str, *, covered: int = 0, budget: int = CRITIC_SPEC_BUDGET_CHARS
) -> tuple[str, list[str], list[str], int]:
    """What the critic is shown, the section titles in and out of that view, and the new covered mask.

    `covered` is a bitmask of section indices already reviewed in earlier rounds. Uncovered sections get first
    claim on the head budget, so with `review.max_review_rounds` at 2 the critic's second call spends its
    budget on sections it has not seen instead of re-reading the same opening. Per-round budget and call count
    are unchanged; the run's coverage grows. Above 53 sections a float-valued metric cannot hold the mask
    exactly, so the rotation is dropped and packing falls back to document order.
    """
    head_budget = budget * CRITIC_SPEC_HEAD_BUDGET_CHARS // CRITIC_SPEC_BUDGET_CHARS
    tail_budget = budget - head_budget
    if len(document) <= budget:
        return document, [title for title, _ in _split_sections(document)], [], covered

    blocks = _split_sections(document)
    n = len(blocks)
    if n == 0:
        return document, [], [], covered
    rotate = n <= 53

    chosen: set[int] = set()
    used = 0
    # End matter claims its share first: the glossary, traceability and open questions sit at the end of the
    # spec and the reviewer has to see them every round (the original R6 fix), so they are not rotation
    # candidates.
    for index in range(n - 1, -1, -1):
        if used + len(blocks[index][1]) > tail_budget:
            break
        chosen.add(index)
        used += len(blocks[index][1])

    order = list(range(n))
    if rotate:
        order = [i for i in order if not (covered >> i) & 1] + [i for i in order if (covered >> i) & 1]

    used = 0
    for index in order:
        if index in chosen:
            continue
        if used + len(blocks[index][1]) > head_budget:
            continue
        chosen.add(index)
        used += len(blocks[index][1])

    if not chosen:
        # Every section is longer than the budget: show the start of one and say it is truncated.
        title, block = blocks[0]
        shown = [
            (
                title,
                f"{block[:head_budget]}\n\n[… this section is longer than the critic budget; it is truncated …]",
            )
        ]
        skipped = list(blocks[1:])
        chosen = {0}

    if rotate:
        for index in chosen:
            covered |= 1 << index

    shown = [blocks[i] for i in sorted(chosen)]
    skipped = [blocks[i] for i in range(n) if i not in chosen]
    parts = [block for _, block in shown]
    if skipped:
        names = ", ".join(f'"{title or "(preamble)"}"' for title, _ in skipped)
        parts.append(
            f"[… {len(skipped)} section(s) fall outside the critic's {budget}-character budget "
            f"and were NOT shown to you: {names}. Do not report on their contents; report that they were out of "
            f"view only if their absence from the review is itself a problem.]"
        )
    return (
        "\n\n".join(parts),
        [title for title, _ in shown],
        [title or "(preamble)" for title, _ in skipped],
        covered,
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
    services: Services,
    state: SessionState,
    findings: list[LintFinding],
    *,
    emit: Emitter = null_emitter,
    document: str = "",
) -> CriticVerdict:
    """Judge the document the current ledger would produce.

    `document` is what the caller assembled — pass :func:`~ba_agent.spec.assemble_spec` output rather than
    relying on `state.spec_markdown`, which holds whatever the last phase wrote and lags every ledger row this
    round added (a round that fixed three rows still reported the document from before them).
    """
    lint_lines = [finding.line() for finding in findings]
    # WP5: the blind spot became a number. `critic_sections_omitted` is what the old marker refused to say —
    # a round that reviewed 4 of 15 sections now records that, in the same bundle that claims it reviewed one.
    # `critic_covered_mask` is the bitmask of section indices already shown, which is what lets the next round
    # spend its budget on the sections this one could not reach.
    budget = critic_budget_chars(await _context_tokens(services, state))
    state.metrics["critic_budget_chars"] = float(budget)
    shown, seen_sections, omitted_sections, covered = _spec_for_critic(
        document or state.spec_markdown or "", covered=int(state.metrics.get("critic_covered_mask", 0.0)), budget=budget
    )
    state.metrics["critic_covered_mask"] = float(covered)
    state.metrics["critic_sections_total"] = float(len(seen_sections) + len(omitted_sections))
    for key, value in (
        ("critic_sections_seen", len(seen_sections)),
        ("critic_sections_omitted", len(omitted_sections)),
    ):
        state.metrics[key] = float(state.metrics.get(key, 0.0)) + float(value)
    # WP4 (phase 3): the critic's reference point is the requirement classes the reference corpus treats as
    # normal for a platform like this, not only whether this document agrees with itself — a draft with 3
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
        spec_markdown=shown,
        knowledge_context=knowledge_block,
        language=state.language,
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
    if verdict is not None:
        # Instrument-owned fields: `degraded` means "no rung produced a parsed verdict" and is set
        # only at the fallback below - and `source` is stamped HERE, because workflow's ask/no-ask
        # routing treats source=="lint" as authoritative structure. CriticVerdict/Issue are the
        # model's own schema, so a model labelling its findings "lint" (or degraded) would steer
        # that routing with prose (LEG-F3 + #31 F31-5; guarding pattern per diagram.py:236).
        updates: dict[str, Any] = {"degraded": False}
        if verdict.issues:
            updates["issues"] = [i.model_copy(update={"source": "critic"}) for i in verdict.issues]
        verdict = verdict.model_copy(update=updates)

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
        # M12: a fully-failed review is a fact the sponsor must see, not a silent fallback. The workflow
        # turns `degraded` into a gate item that holds delivery until acknowledged.
        return verdict_from_lint(findings, degraded=True)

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

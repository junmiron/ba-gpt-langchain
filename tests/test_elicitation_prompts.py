"""Phase 3 (WP2/WP4): the corpus reaches the roles that generate prose, and is counted where it lands.

The gate is injection telemetry, not vocabulary. The citation metric that phase 3 first reached for —
corpus-exclusive terms in a run's own text — was falsified three times and is demoted to a diagnostic
(``scripts/elicitation_measure.py --exclusive`` and the design's Decision 7); what these tests guarantee is the
thing that can be observed: a retrieval-backed block actually reaches the witness, gap-analyst and critic prompts,
is labelled as reference material, and is recorded in the session's metrics. Ledger extraction is asserted to get
nothing at all ("Ledger extraction stays free of retrieved text", this change's knowledge-retrieval delta).
"""

from __future__ import annotations

from ba_agent import prompt_context
from ba_agent.config import AppConfig
from ba_agent.prompts import render
from ba_agent.schemas import SessionState
from ba_agent.services import Services

CORPUS_QUERY = "written approval to post a charge to a tenant ledger"


async def _corpus_ready(services: Services) -> None:
    report = await services.knowledge.ensure_pinned_corpus()
    assert report["ok"] is True and report["indexed"] > 0, report


async def test_answer_side_prompts_get_a_retrieved_block(services: Services) -> None:
    """WP2/WP4: witness, gap analyst and critic each retrieve a block for what they are looking at."""
    await _corpus_ready(services)
    state = SessionState(session_id="s-elicit", title="Ledger pilot", brief="Rent portal.")

    for kind in ("witness", "gaps", "critic"):
        block = await services.knowledge.answer_context(state, CORPUS_QUERY, kind=kind, max_chars=600)
        assert block, f"{kind} got no block from a corpus the fixture installed"
        assert len(block) <= 600, f"{kind} block overshot the budget it was asked for"
        assert "approval" in block.lower() or "charge" in block.lower(), block[:200]

    # Counted where it was rendered, per prompt kind, so a shipped bundle states what each role actually saw.
    assert state.metrics["knowledge_gaps_queries"] == 1
    assert state.metrics["knowledge_critic_queries"] == 1
    assert state.metrics["knowledge_witness_queries"] == 1
    for kind in ("witness", "gaps", "critic"):
        assert state.metrics[f"knowledge_{kind}_chars"] > 0


async def test_no_index_means_no_block(services: Services, config: AppConfig) -> None:
    """The label disappears with the block: a prompt never claims a reference library it did not get."""
    config.knowledge.corpus_manifest = "corpus/not-installed.json"
    state = SessionState(session_id="s-noindex", title="Ledger pilot", brief="Rent portal.")
    block = await services.knowledge.answer_context(state, CORPUS_QUERY, kind="gaps", max_chars=600)
    assert block == ""
    assert state.metrics["knowledge_gaps_empty"] == 1
    _, user = render(
        "gaps",
        project_name="Ledger pilot",
        objective="Rent portal.",
        knowledge_context=block,
        brief=state.brief,
        coverage_table="",
        deterministic_gaps=[],
        requirements=[],
        facts=[],
        max_questions=3,
    )
    assert "reference library" not in user.lower()


async def test_a_block_is_counted_at_render_time_not_at_search_time(services: Services) -> None:
    """An empty render is reported as empty, even when the index would have answered."""
    await _corpus_ready(services)
    state = SessionState(session_id="s-elicit", title="Ledger pilot", brief="Rent portal.")
    assert await services.knowledge.answer_context(state, CORPUS_QUERY, kind="gaps", max_chars=0) == ""
    assert state.metrics["knowledge_gaps_empty"] == 1
    assert state.metrics["knowledge_gaps_chars"] == 0


async def test_the_block_is_labelled_reference_material_in_every_answer_side_prompt(
    services: Services, config: AppConfig
) -> None:
    """A stakeholder role must never read corpus text as a fact its own project stated."""
    await _corpus_ready(services)
    state = SessionState(session_id="s-elicit", title="Ledger pilot", brief="Rent portal.")
    block = await services.knowledge.answer_context(state, CORPUS_QUERY, kind="gaps", max_chars=600)

    gap_system, gap_user = render(
        "gaps",
        project_name="Ledger pilot",
        objective="Rent portal.",
        knowledge_context=block,
        brief=state.brief,
        coverage_table="- Reporting: partial",
        deterministic_gaps=["no reporting requirement captured"],
        requirements=[],
        facts=[],
        max_questions=3,
    )
    critic_system, critic_user = render(
        "critic",
        project_name="Ledger pilot",
        lint_report=[],
        section_ids="",
        spec_markdown="### 4.1.1 FR-001 — The system shall list tenants",
        knowledge_context=block,
    )
    for name, prompt in (
        ("gap analyst", gap_system + gap_user),
        ("critic", critic_system + critic_user),
    ):
        assert block in prompt, f"the block never reached the {name} prompt"
        assert "reference library" in prompt.lower(), f"the {name} block is not labelled as reference material"

    # The stakeholder persona is not in this list because it is not given a block at all (design D4, option B):
    # the contract has no variable to put one in, so corpus wording cannot become a stakeholder fact.
    assert "knowledge_context" not in prompt_context.PROMPT_CONTRACTS["human"].model_fields

    # Without a block the prompts are unchanged apart from the absent section.
    bare_system, bare_user = render(
        "gaps",
        project_name="Ledger pilot",
        objective="Rent portal.",
        brief=state.brief,
        coverage_table="",
        deterministic_gaps=[],
        requirements=[],
        facts=[],
        max_questions=3,
    )
    assert "reference library" not in (bare_system + bare_user).lower()


def test_a_not_decided_answer_still_becomes_a_ledger_row() -> None:
    """The third answer shape is a fact about the project, so triage must keep it.

    Phase 3 tells the witness it may answer "not decided, and here is the trade-off that is deciding it" instead of
    inventing a commitment (WP2). That only helps if the undecided statement survives triage as a row: a row that
    records the open trade-off is what phase 4's claim review can later turn into a question. Written against
    `merge_triage`, the function the triage step feeds, with the shape the new prompt asks for.
    """

    from ba_agent.roles.analysis import merge_triage
    from ba_agent.schemas import RequirementDraft, TriageResult

    state = SessionState(session_id="s-open-decision", title="Ledger pilot", brief="Rent portal.")
    added = merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Written approval before a correction posts to a tenant ledger",
                    description=(
                        "Not decided: the studio has not chosen between posting a corrected charge straight away "
                        "and requiring a supervisor's written approval first. The trade-off deciding it is the "
                        "speed of the fix against the audit trail."
                    ),
                )
            ]
        ),
        subject_name="Payments",
        q_index=3,
    )
    row = next(item for item in added if item.kind == "requirement")
    assert "not decided" in row.body.lower(), row
    assert "trade-off" in row.body.lower(), row
    assert row.provenance == "said", "an undecided statement is still something the stakeholder said"


def test_the_stakeholder_persona_answers_concretely_and_consistently() -> None:
    """Design D4 (option B) in the prompt the model actually gets: reference-parity persona + last-8 pairs.

    The old card was refusal-biased ("never invent numbers", "say it must be confirmed"), and phase 2 measured
    what that costs: 139-299 characters per answer on identical seeds (docs/baseline/08 §3), which is a thin
    register no writer can turn into a specification. The reference simulator's persona instead asks for 3-6
    concrete sentences, realistic figures, and consistency with what was already said.
    """

    system, user = render(
        "human",
        brief="A rent portal for a small landlord.",
        known_facts="- Rent is charged monthly in arrears.",
        subject="Payments",
        question="Should a corrected charge need written approval?",
        previous_pairs=[
            {"question": "How many rent contracts are active?", "answer": "About twelve, in four buildings."}
        ],
    )
    card = system + "\n" + user
    for phrase in ("3-6 sentences", "realistic numbers", "consistent"):
        assert phrase in card.lower(), f"{phrase} is the persona the design asks for and must be in the card"
    assert "Do not mention that you are an AI" in system, "the persona must not announce the role-play"
    assert "About twelve, in four buildings." in user, "the last answer is not in front of the persona"
    assert "Never invent identifiers, numbers, dates or deadlines." not in system, (
        "the refusal-biased rule that produced the thin answers is what this change replaces"
    )


def test_ledger_extraction_still_gets_no_corpus_block() -> None:
    """A corpus term must not be able to become a stakeholder fact (the delta's ledger-extraction scenario)."""
    for name in ("triage", "turn"):
        fields = prompt_context.PROMPT_CONTRACTS[name].model_fields
        assert "knowledge_context" not in fields, f"{name} would let corpus text into the ledger"
    for template in ("gaps", "critic"):
        assert "knowledge_context" in prompt_context.PROMPT_CONTRACTS[template].model_fields
    assert "knowledge_context" not in prompt_context.PROMPT_CONTRACTS["human"].model_fields


def test_the_answer_side_budgets_are_per_prompt_kind() -> None:
    """The block may not dwarf the prose it feeds — and a lane with no block has no knob.

    Only two retrieval budgets are configured now, because only two callers ask for a block: the gap
    analyst and the critic. The stakeholder lane gets none (design D4, option B in
    docs/designs/2026-11-28-deliverables-latency-and-agents-redesign.md: the thin-answer problem is fixed
    by the persona plus the last eight question/answer pairs), and `test_config_audit.py::test_no_config_field_is_dead`
    refuses a knob nothing reads, so the old `knowledge_block_chars_witness` setting was deleted rather
    than left "for a future caller". A future RAG-backed witness has to add the field back on purpose,
    together with the code that reads it — which is what this assertion makes loud.
    """
    from ba_agent.config import KnowledgeConfig

    knobs = KnowledgeConfig()
    assert knobs.knowledge_block_chars_gaps == 1600
    assert knobs.knowledge_block_chars_critic == 1200
    assert "knowledge_block_chars_witness" not in KnowledgeConfig.model_fields, KnowledgeConfig.model_fields.keys()

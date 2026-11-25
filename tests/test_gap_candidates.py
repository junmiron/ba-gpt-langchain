"""Task 4.5: a gap round asks the checklist's untouched categories and the corpus's own questions, not a re-wording.

Why this exists (``docs/baseline/09`` §4, measured): a gap round spends ``max_gap_questions_per_round`` asks on
whatever the analyst likes. In the corpus-on run the interview asked about scope five times while the register sat
at 5 functional / 2 non-functional / 2 metrics rows, and availability, backup and maintainability were never asked
about at all. The checklist names the categories; the pinned corpus owns the question wording; ``previous_questions``
is the list of what the stakeholder has already been asked.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from ba_agent.roles import analysis, interview
from ba_agent.schemas import LedgerItem, QuestionState, RequirementCategory, question_is_duplicate

REPO = Path(__file__).resolve().parents[1]
CHECKLIST_PATH = REPO / "corpus" / "nfr_categories.yaml"

#: A stand-in universe, shorter than the generated one, so the ordering rules are readable.
CHECKLIST = [
    "Availability",
    "Backup",
    "Disaster Recovery",
    "Supportability",
    "Reliability",
    "Maintainability",
    "Integration",
    "Interoperability",
    "Performance",
    "Security",
]


def _asked(state, *texts: str) -> None:
    for index, text in enumerate(texts, 1):
        state.questions.append(
            QuestionState(
                id=index,
                subject="Non-functional requirements",
                text=text,
                kind="closed",
                purpose="gap",
                round=1,
                emitted=True,
                answer="Recorded in the ledger.",
            )
        )


def _touched(state, category: RequirementCategory, body: str, *, topic: str) -> None:
    state.ledger.append(
        LedgerItem(
            id=state.new_requirement_id(category),
            kind="requirement",
            title=f"{topic} requirement",
            body=body,
            category=category,
            acceptance=["A named report or threshold shows the value."],
            subject="Non-Functional Requirements",
            source_q=1,
        )
    )


def test_the_candidates_name_two_categories_the_register_never_touched(services):
    state = services.store.create_session(brief="Portal for brokers to submit claims")
    _asked(state, "What is in scope for the first release?")

    candidates = interview.gap_candidate_questions(state, checklist=CHECKLIST)

    assert candidates, "an empty candidate list leaves the round to the model's taste"
    named = [text for text in candidates if "Availability" in text or "Backup" in text]
    assert len(named) >= 2, named
    assert "who decides when it is good enough" in candidates[0], (
        "the ask must demand the requirement and its evidence, not just the topic"
    )


def test_a_category_the_ledger_already_covers_is_not_asked_about_again(services):
    state = services.store.create_session(brief="Portal for brokers to submit claims")
    _touched(
        state,
        RequirementCategory.NON_FUNCTIONAL,
        "Availability: the portal shall be up 99.9 % of business hours, measured and reported monthly.",
        topic="availability target",
    )

    candidates = interview.gap_candidate_questions(state, checklist=CHECKLIST)

    assert not any("Availability" in text for text in candidates), candidates
    assert any("Backup" in text for text in candidates), candidates


def test_a_question_the_stakeholder_already_answered_is_not_offered_again(services):
    state = services.store.create_session(brief="Portal for brokers to submit claims")
    already = interview.category_question("Availability")
    _asked(state, already)

    candidates = interview.gap_candidate_questions(state, checklist=CHECKLIST)

    assert already not in candidates, "the round spent its budget re-asking an answered question"
    assert any("Backup" in text for text in candidates), candidates


def test_the_corpus_keeps_its_own_question_wording():
    block = (
        "## 11 Effective Questions that every good BA should ask\n"
        "1. What happens to the schedule when this requirement changes after sign-off?\n"
        "- Who signs the acceptance criteria for this report?\n"
        "The stakeholders were interviewed over three weeks and the notes were merged.\n"
    )

    assert interview.corpus_question_lines(block) == [
        "What happens to the schedule when this requirement changes after sign-off?",
        "Who signs the acceptance criteria for this report?",
    ]


def test_a_corpus_line_the_stakeholder_already_answered_is_dropped(services):
    state = services.store.create_session(brief="Portal for brokers to submit claims")
    # A checklist whose only category the ledger already covers: what is left to offer is the corpus's wording.
    _touched(
        state,
        RequirementCategory.NON_FUNCTIONAL,
        "Availability: the portal shall be up 99.9 % of business hours, measured and reported monthly.",
        topic="availability target",
    )
    line = "Who signs the acceptance criteria for this report?"
    _asked(state, line)

    candidates = interview.gap_candidate_questions(
        state, checklist=["Availability"], corpus_lines=[line, "What breaks first?"]
    )

    assert candidates == ["What breaks first?"], candidates


def test_the_generated_checklist_is_the_universe_the_candidates_come_from(services):
    data = yaml.safe_load(CHECKLIST_PATH.read_text(encoding="utf-8"))
    categories = [entry["title"] for entry in data["categories"]]
    assert len(categories) == 19, categories

    state = services.store.create_session(brief="Portal for brokers to submit claims")
    candidates = interview.gap_candidate_questions(state, checklist=categories, limit=6)

    assert len(candidates) == 6, candidates
    for text in candidates:
        assert any(title in text for title in categories), text


def test_a_question_about_a_different_category_is_not_a_repeat(services):
    """The bug this pins, measured before the fix: ten untouched categories produced **one** candidate.

    "What has to hold for Availability in this system…" and "What has to hold for Backup in this system…" share
    ~93 % of their characters, so the anti-repetition guard built for a model that re-words a free-form question
    treated them as the same ask and the gap round offered one category and nothing else.
    """
    state = services.store.create_session(brief="Portal for brokers to submit claims")
    _asked(state, interview.category_question("Availability"))

    candidates = interview.gap_candidate_questions(state, checklist=CHECKLIST, limit=6)

    assert len(candidates) == 6, candidates
    assert not any("Availability" in text for text in candidates), "the answered category stays answered"


def test_the_duplicate_guard_still_catches_a_real_rewording():
    """The exemption must not weaken the guard that a live run needed (schemas docstring records the Q1/Q2 pair)."""
    first = "Will the portal replace email for claim submission and tracking only, or also replace manual review and payment steps?"
    second = "For scope, does the portal replace email for submission/tracking only, or also replace manual review and payment execution?"
    assert question_is_duplicate(first, second, [first])
    assert question_is_duplicate(
        interview.category_question("Availability"), interview.category_question("Availability"), [first]
    )
    assert not question_is_duplicate(
        interview.category_question("Availability"),
        interview.category_question("Backup"),
        distinct_subjects=CHECKLIST,
    )


async def test_the_gap_prompt_receives_the_candidates(services, fake_gateway_cls):
    gateway = fake_gateway_cls()
    services.gateway = gateway
    state = services.store.create_session(brief="Portal for brokers to submit claims")

    await analysis.gap_analysis(
        services,
        state,
        ["Coverage: 0 of 12 non-functional requirements captured — 12 still missing."],
        nfr_categories=CHECKLIST,
    )

    prompts = [p for p in gateway.prompts if p[1] == "gap_analysis"]
    assert prompts, [p[1] for p in gateway.prompts]
    user_prompt = prompts[-1][3]
    assert "What has to hold for Availability" in user_prompt, user_prompt[-1200:]
    assert "Coverage: 0 of 12" in user_prompt, "the measured gap is still the first thing the analyst sees"

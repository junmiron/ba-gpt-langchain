"""R6 (openspec: fix-deliverable-table-integrity): the register never loses content at render.

The re-arm leg (ba-20261204-181552-1ee5a4, docs/baseline/13-rearm-leg-20261204.md section 6,
R6) booked 20 open questions and shipped 16: render_open_questions fuzzy-collapsed near-identical
final-pass observations even though each cited a DIFFERENT register id (OPEN-009 vs OPEN-012 vs
OPEN-020). Suppression now happens at booking, and booked lines always render.
"""

from __future__ import annotations

from ba_agent.schemas import LedgerItem, SessionState, SummaryDoc
from ba_agent.spec import render_open_questions
from ba_agent.workflow import WorkflowEngine, _booking_near_duplicate

# The leg's real pair: one observation about KPI-071, one about DAT-018, otherwise the same words.
OBS_A = "Final-gate finding KPI-071: the metric exists, but its cohort-input owner is unnamed."
OBS_B = "Final-gate finding DAT-018: the record exists, but its cohort-input owner is unnamed."


def _state_with(bodies: list[str]) -> SessionState:
    state = SessionState(session_id="s-r6", title="Broker claim intake", brief="claims intake")
    for body in bodies:
        state.ledger.append(
            LedgerItem(
                id=state.mint_id("open_question"),
                kind="open_question",
                status="open",
                body=body,
            )
        )
    return state


def test_two_id_distinct_observations_both_render():
    state = _state_with([OBS_A, OBS_B])
    rendered = render_open_questions(state)
    assert "KPI-071" in rendered and "DAT-018" in rendered, rendered
    # Before R6 the second line was collapsed away by the render-time fuzzy dedupe.


def test_a_verbatim_repeat_of_a_booked_line_still_renders_once():
    state = _state_with([OBS_A, OBS_A])
    rendered = render_open_questions(state)
    assert rendered.count("KPI-071") == 1, rendered


def test_a_free_list_question_that_repeats_a_booked_line_folds_into_it():
    state = _state_with([OBS_A])
    state.summary = SummaryDoc(
        open_questions=["Final-gate finding KPI-071: the metric exists, but its cohort-input owner is unnamed?"]
    )
    rendered = render_open_questions(state)
    assert rendered.count("KPI-071") == 1, rendered


def test_booking_suppresses_a_near_duplicate_with_the_same_citations():
    assert _booking_near_duplicate(OBS_A.replace("metric exists", "metric does exist"), [OBS_A])
    assert not _booking_near_duplicate(OBS_B, [OBS_A])  # different cited ids: distinct


def test_the_engine_refuses_to_book_a_near_duplicate_same_id(services):
    engine = WorkflowEngine(services)
    state = _state_with([])
    assert engine._append_open_question(state, OBS_A, subject="Register", target="Section 10")
    assert not engine._append_open_question(
        state, OBS_A.replace("exists", "does exist"), subject="Register", target="Section 10"
    )
    assert engine._append_open_question(state, OBS_B, subject="Register", target="Ledger")
    rows = [i for i in state.ledger if i.kind == "open_question"]
    assert len(rows) == 2, rows
    assert state.metrics.get("open_question_duplicates_refused") == 1, (
        "a refused booking must not be silent (goldfish #34 F34-5)"
    )

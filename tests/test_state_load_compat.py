"""States written by an older release still load.

The post-draft confirmation pass was retired (design D3, option A), which deleted
`SessionState.confirmation`, `ConfirmationState` and `QuestionState.budget_class` outright. Sessions that
were mid-loop when that happened are still in `state.db`, and a session that cannot load is a session the
user cannot resume — so the tolerance is tested from both directions:

* a payload that carries the retired keys (a real `confirmation` block, a `budget_class` on every question)
  loads, and simply stops carrying them forward;
* a payload from before the fields existed loads too, with defaults filling in;
* what replaced them (`dirty_sections`, and the register's `status`/`target`) survives the real
  `Store.save_state`/`load_state` path.
"""

from __future__ import annotations

from ba_agent.schemas import LedgerItem, QuestionState, SessionState
from ba_agent.store import Store


def test_a_state_saved_during_the_confirmation_pass_still_loads() -> None:
    payload = SessionState(session_id="s-loop", title="mid-loop").model_dump(mode="json")
    payload["confirmation"] = {
        "done": False,
        "close_cause": "",
        "question_cap": 8,
        "cycle_cap": 2,
        "deadline_minutes": 60.0,
        "seeded": 40,
        "asked": 7,
        "answered": 3,
        "closed": 2,
        "fix_cycles": 1,
        "tbd_before": 128,
        "tbd_delta": -6,
        "touched_sections": ["7", "11"],
    }
    payload["questions"] = [
        {"id": 1, "subject": "Scope", "text": "confirm?", "purpose": "review", "budget_class": "confirmation"}
    ]
    state = SessionState.model_validate(payload)
    assert state.session_id == "s-loop"
    assert not hasattr(state, "confirmation")
    assert not hasattr(state.questions[0], "budget_class")
    # The question is still a review question, so the unified loop drains it on resume.
    assert state.questions[0].purpose == "review"


def test_a_state_from_before_the_fields_loads_with_defaults() -> None:
    payload = SessionState(session_id="s-legacy", title="legacy").model_dump(mode="json")
    payload.pop("confirmation", None)
    payload["questions"] = [{"id": 1, "subject": "Scope", "text": "q?", "emitted": True}]
    payload["ledger"] = [{"id": "OPEN-001", "kind": "open_question", "title": "gap", "body": "gap"}]
    state = SessionState.model_validate(payload)
    assert state.dirty_sections == []
    assert state.open_issues == []
    assert state.questions[0].resolved is False
    assert state.ledger[0].status == "open"
    assert state.ledger[0].target == ""


def test_an_unanswered_or_na_question_is_never_resolved() -> None:
    """`not_applicable` resolves a question (CR-17): an N/A answer used to leave it in the queue forever."""
    assert QuestionState(id=1, subject="s", text="?").resolved is False
    assert QuestionState(id=1, subject="s", text="?", skipped=True).resolved is True
    assert QuestionState(id=1, subject="s", text="?", not_applicable=True).resolved is True
    assert QuestionState(id=1, subject="s", text="?", answer="yes").resolved is True


def test_dirty_sections_and_register_lifecycle_survive_a_store_round_trip(tmp_path) -> None:
    store = Store(tmp_path / "state.db")
    try:
        state = store.create_session(brief="b", title="t")
        state.dirty_sections = ["non_functional_requirements", "integrations"]
        state.questions.append(
            QuestionState(id=1, subject="Scope", text="confirm?", purpose="review", not_applicable=True)
        )
        state.ledger.append(LedgerItem(id="OPEN-001", kind="open_question", title="g", status="asked", target="7"))
        store.save_state(state)
        back = store.load_state(state.session_id)
        assert back is not None
        assert back.model_dump(mode="json") == state.model_dump(mode="json")
        assert back.dirty_sections == ["non_functional_requirements", "integrations"]
        assert back.questions[0].resolved is True
    finally:
        store.close()

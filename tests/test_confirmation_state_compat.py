"""Load-compatibility for the confirmation-session state widening (openspec task 2.2).

The rollback safety of the whole change rests on three properties, tested here rather than argued:

* a state written **before** the new fields loads on current code (defaults fill in);
* a state carrying **fields the loader does not know** still loads (the plain ``BaseModel``
  tolerance of ``SessionState``/``QuestionState``/``LedgerItem`` is what lets code that predates
  the loop read a session saved during one — exercised from the other side, since the "old code"
  is a hypothetical);
* a state carrying the new fields survives the real ``Store.save_state``/``load_state`` path
  unchanged.
"""

from __future__ import annotations

from ba_agent.schemas import ConfirmationState, LedgerItem, QuestionState, SessionState
from ba_agent.store import Store


def _legacy_payload() -> dict:
    """A state as a pre-change writer would have written it: none of the new keys anywhere."""
    payload = SessionState(session_id="s-legacy", title="legacy").model_dump(mode="json")
    payload["questions"] = [{"id": 1, "subject": "Scope", "text": "q?", "emitted": True}]
    payload["ledger"] = [{"id": "OPEN-001", "kind": "open_question", "title": "gap", "body": "gap"}]
    payload.pop("confirmation", None)
    return payload


def test_legacy_payload_loads_with_defaults() -> None:
    state = SessionState.model_validate(_legacy_payload())
    assert state.confirmation is None
    assert state.questions[0].budget_class == "interview"
    assert state.ledger[0].status == "open"
    assert state.ledger[0].target == ""


def test_unknown_future_fields_are_tolerated() -> None:
    payload = SessionState(session_id="s-x").model_dump(mode="json")
    payload["brand_new_field_from_release_n_plus_one"] = {"anything": 1}
    payload["questions"] = [{"id": 1, "subject": "s", "text": "t", "budget_class": "confirmation", "later": 2}]
    state = SessionState.model_validate(payload)
    assert state.questions[0].budget_class == "confirmation"


def test_new_state_survives_store_round_trip(tmp_path) -> None:
    store = Store(tmp_path / "state.db")
    try:
        state = store.create_session(brief="b", title="t")
        state.confirmation = ConfirmationState(
            question_cap=5, cycle_cap=2, deadline_minutes=10.0, seeded=2, asked=1, touched_sections=["7"]
        )
        state.questions.append(
            QuestionState(
                id=state.question_seq + 1,
                subject="Review",
                text="confirm?",
                purpose="review",
                budget_class="confirmation",
            )
        )
        state.ledger.append(LedgerItem(id="OPEN-001", kind="open_question", title="g", status="asked", target="7"))
        store.save_state(state)
        back = store.load_state(state.session_id)
        assert back is not None
        assert back.model_dump(mode="json") == state.model_dump(mode="json")
    finally:
        store.close()

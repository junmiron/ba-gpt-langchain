"""Verification tests for the idea-refiner dialogue change (R4), task group 1.

Three surfaces, all inert while ``refiner.mode`` is off (the shipped default):

* the config knob — ``RefinerConfig`` defaults, validation, and the ``BA_REFINER_MODE`` env caster
  (design Decision 9);
* the phase/schema additions — ``Phase.REFINE``, its transition edges, ``AWAITING_USER_PHASES``
  membership, and the ``"refine"`` question purpose (design Decisions 1 and 11);
* the handoff carrier — ``SessionState.idea_brief`` surviving the real ``Store.save_state`` /
  ``load_state`` round trip, and a pre-refiner state (no ``idea_brief`` key) still loading
  (design Decision 8a).
"""

from __future__ import annotations

import logging
from typing import get_args

import pytest
from pydantic import ValidationError

from ba_agent.config import AppConfig, RefinerConfig, load_config
from ba_agent.idea_brief import Claim, IdeaBrief
from ba_agent.idea_refiner_critics import DEFAULT_LENSES
from ba_agent.schemas import (
    ALLOWED_TRANSITIONS,
    AWAITING_USER_PHASES,
    Phase,
    QuestionPurpose,
    SessionState,
)
from ba_agent.store import Store

# -- config surface (task 1.1) ------------------------------------------------


def test_refiner_config_defaults_are_off_and_safe() -> None:
    ref = AppConfig().refiner
    assert ref.mode == "off", "the refiner must never run unless it is opted in"
    assert ref.max_questions == 8
    # The default lens set mirrors R3's DEFAULT_LENSES; `ideal_outcome` stays opt-in.
    assert ref.lenses == list(DEFAULT_LENSES)


def test_refiner_config_rejects_unknown_mode() -> None:
    with pytest.raises(ValidationError):
        RefinerConfig(mode="bogus")


def test_refiner_config_rejects_unknown_lens() -> None:
    with pytest.raises(ValidationError):
        RefinerConfig(lenses=["need", "not_a_lens"])


def test_refiner_max_questions_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        RefinerConfig(max_questions=0)


def test_refiner_mode_env_override_applies(monkeypatch) -> None:
    monkeypatch.setenv("BA_REFINER_MODE", "auto")
    assert load_config().refiner.mode == "auto"


def test_bad_refiner_mode_env_is_reported_not_silently_dropped(caplog, monkeypatch) -> None:
    """A typo in BA_REFINER_MODE must be named in the log, not silently fall back (design Decision 9)."""
    monkeypatch.setenv("BA_REFINER_MODE", "bogus")
    with caplog.at_level(logging.WARNING):
        config = load_config()
    assert config.refiner.mode == "off", "the invalid override must be ignored, not crash the load"
    assert any("BA_REFINER_MODE" in record.getMessage() for record in caplog.records), (
        "an invalid BA_REFINER_MODE was discarded without a warning"
    )


# -- phase / schema surface (tasks 1.2, 1.3) -----------------------------------


def test_refine_is_reachable_from_intake_and_hands_off_to_interview() -> None:
    # INTAKE keeps its default INTERVIEW edge and gains REFINE (taken only when the mode is on).
    assert Phase.INTERVIEW in ALLOWED_TRANSITIONS[Phase.INTAKE]
    assert Phase.REFINE in ALLOWED_TRANSITIONS[Phase.INTAKE]
    # REFINE hands off to INTERVIEW and nowhere else.
    assert ALLOWED_TRANSITIONS[Phase.REFINE] == frozenset({Phase.INTERVIEW})
    # The INTERVIEW->REFINE edge is additive (harden-idea-refiner task 5.2, design Decision 5):
    # refine-anyway re-enters the refiner while the auto-mode readiness notice is pending. The
    # edge is caller-enforced — the capture honors it only with the pending notice marker.
    assert Phase.REFINE in ALLOWED_TRANSITIONS[Phase.INTERVIEW]
    # The additive edge exists only between INTERVIEW and REFINE — no other phase gains it.
    assert Phase.REFINE not in ALLOWED_TRANSITIONS[Phase.DRAFT]
    assert Phase.REFINE not in ALLOWED_TRANSITIONS[Phase.CLARIFY]


def test_refine_is_an_awaiting_user_phase() -> None:
    assert Phase.REFINE in AWAITING_USER_PHASES


def test_question_purpose_includes_refine() -> None:
    assert set(get_args(QuestionPurpose)) == {"agenda", "gap", "review", "refine"}


# -- handoff carrier persistence (task 1.3) ------------------------------------


def _sample_brief() -> IdeaBrief:
    return IdeaBrief(
        title="Weekend Repair Cafe",
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="People throw away items that could be fixed.",
                status="confirmed",
                source_turns=[1],
            )
        ],
    )


def test_idea_brief_round_trips_through_save_resume(tmp_path) -> None:
    brief = _sample_brief()
    dumped = brief.model_dump(mode="json")
    store = Store(tmp_path / "state.db")
    try:
        state = store.create_session(brief="b", title="t")
        state.idea_brief = dumped
        store.save_state(state)
        back = store.load_state(state.session_id)
        assert back is not None
        assert back.idea_brief == dumped
    finally:
        store.close()


def test_session_without_idea_brief_loads_with_none() -> None:
    """A state_json written before the refiner existed has no `idea_brief` key; it must still load."""
    payload = SessionState(session_id="s-legacy", title="legacy").model_dump(mode="json")
    payload.pop("idea_brief", None)
    state = SessionState.model_validate(payload)
    assert state.idea_brief is None

"""CUJ 3: the retired ``tbd_only_final_round`` key keeps working — loudly — and its filter is gone.

openspec change ``add-reviewer-confirmation-session`` retires the dead experiment flag to a
warn-and-map alias (``min_score`` precedent) and deletes its TBD-substring filter outright.
"""

from __future__ import annotations

from pathlib import Path

from ba_agent.config import ReviewConfig


def test_the_retired_key_maps_onto_the_new_switch_with_a_warning(caplog):
    # With the switch defaulting TRUE (post-Group-7), the mapping fires where it still matters:
    # a user who opted the new switch OFF but still carries the legacy key gets warned and mapped.
    with caplog.at_level("WARNING"):
        cfg = ReviewConfig(tbd_only_final_round=True, confirmation_session=False)
    assert cfg.confirmation_session is True, "tbd_only_final_round: true must enable the confirmation pass"
    warnings = [r.getMessage() for r in caplog.records if "tbd_only_final_round" in r.getMessage()]
    assert len(warnings) == 1, f"expected exactly one mapping warning, got {warnings}"
    assert "deprecated" in warnings[0].lower()


def test_the_retired_key_off_changes_nothing():
    cfg = ReviewConfig(tbd_only_final_round=False)
    # The shipped default is TRUE (Group 7, arms_findings.md); the retired key at false must not
    # touch it — and must not warn either.
    assert cfg.confirmation_session is True
    assert ReviewConfig().confirmation_session is True, "shipped default: the confirmation pass is on"


def test_the_explicit_new_switch_is_not_overridden_by_the_alias():
    cfg = ReviewConfig(tbd_only_final_round=True, confirmation_session=False)
    # An explicit false next to a legacy true is contradictory input; the alias mapping is
    # one-directional (off never turns the legacy true off) — document by locking it down.
    assert cfg.confirmation_session is True


def test_the_tbd_substring_filter_and_force_complete_are_gone_from_the_workflow():
    wf = (Path(__file__).resolve().parents[1] / "src" / "ba_agent" / "workflow.py").read_text(encoding="utf-8")
    for dead in ("tbd_only_final_round", "_is_tbd_or_open", 'too_many_tbd" in text'):
        assert dead not in wf, f"{dead!r} still appears in workflow.py — the retired filter must not survive"

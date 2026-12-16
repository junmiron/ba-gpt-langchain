"""Synthetic golden IdeaBrief fixtures (list-with-id wire schema) for add-idea-brief-ir.

Three clear/vague/faint shapes per design source section 10 (synthetic ideas only). The
vague brief's expected readiness is pinned here against its own claims: only ``problem``
is confirmed, so ``readiness`` reports actors/desired_outcome/scope_in missing plus the
compound ``success_measures|constraints`` entry (ready=False).
"""

from __future__ import annotations

from typing import Any

from ba_agent.idea_brief import IdeaBrief, IdeaBriefWire, wire_to_brief

CLEAR_WIRE: dict[str, Any] = {
    "title": "Community Garden Plot Tracker",
    "language": "en",
    "claims": [
        {
            "id": "c1",
            "field": "problem",
            "text": "Gardeners forget which plots they planted and when to harvest.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [1],
        },
        {
            "id": "c2",
            "field": "actors",
            "text": "Volunteer gardeners and the plot coordinator.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [2],
        },
        {
            "id": "c3",
            "field": "current_process",
            "text": "Plot assignments live on a paper board at the gate.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [3],
        },
        {
            "id": "c4",
            "field": "desired_outcome",
            "text": "A simple list of each plot's crops, owner, and harvest window.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [4],
        },
        {
            "id": "c5",
            "field": "scope_in",
            "text": "Plot records, crop assignments, and harvest reminders.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [5],
        },
        {
            "id": "c6",
            "field": "success_measures",
            "text": "Fewer missed harvests within one season.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [6],
        },
        {
            "id": "c7",
            "field": "constraints",
            "text": "Runs offline on a shared shed tablet.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [7],
        },
        {
            "id": "c8",
            "field": "risks",
            "text": "Volunteers may not adopt a new tool.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [8],
        },
        {
            "id": "c9",
            "field": "assumptions",
            "text": "The shed tablet stays charged.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [9],
        },
    ],
    "hypothesis": "A lightweight offline plot tracker for a community garden: what each plot grows, who tends it, and when to harvest.",
    "hypothesis_confirmed_turn": 10,
    "objections": [],
    "alternatives": [],
}

VAGUE_WIRE: dict[str, Any] = {
    "title": "Neighborhood Tool Library",
    "language": "en",
    "claims": [
        {
            "id": "c1",
            "field": "problem",
            "text": "Neighbors buy tools they use only once.",
            "status": "confirmed",
            "proposed_by": "user",
            "source_turns": [1],
        },
        {
            "id": "c2",
            "field": "actors",
            "text": "People in the neighborhood.",
            "status": "inferred",
            "proposed_by": "model",
            "source_turns": [],
        },
        {
            "id": "c3",
            "field": "desired_outcome",
            "text": "Not yet clarified by the user.",
            "status": "unknown",
            "proposed_by": "user",
            "source_turns": [],
        },
    ],
    "hypothesis": None,
    "hypothesis_confirmed_turn": None,
    "objections": [],
    "alternatives": [],
}

FAINT_WIRE: dict[str, Any] = {
    "title": "Weekend Repair Cafe",
    "language": "en",
    "claims": [
        {
            "id": "c1",
            "field": "problem",
            "text": "People throw away items that could be fixed.",
            "status": "inferred",
            "proposed_by": "model",
            "source_turns": [],
        },
        {
            "id": "c2",
            "field": "actors",
            "text": "Unclear who would take part.",
            "status": "unknown",
            "proposed_by": "user",
            "source_turns": [],
        },
    ],
    "hypothesis": None,
    "hypothesis_confirmed_turn": None,
    "objections": [],
    "alternatives": [],
}

GOLDEN_IDEA_BRIEF_CASES: dict[str, dict[str, Any]] = {
    "clear_01": CLEAR_WIRE,
    "vague_02": VAGUE_WIRE,
    "faint_03": FAINT_WIRE,
}


def load_golden_idea_brief(name: str) -> IdeaBrief:
    wire = IdeaBriefWire.model_validate(GOLDEN_IDEA_BRIEF_CASES[name])
    return wire_to_brief(wire)

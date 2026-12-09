"""Task 3.1-3.3: the coverage floors are a number, a finding, and a question.

Phase 3 measured a run that shipped 5 functional / 2 non-functional / 2 metrics rows against a reference
deliverable holding 66 functional requirements, and no lint said anything about the distance — `too_few_requirements`
fires at 5, so the run looked fine (`docs/baseline/09` §2). These tests pin the three parts the fix needs:

* the `coverage:` section exists, is in `config.yaml` (the drift test), and its numbers are the ones the plan chose;
* a shortfall per numbered kind, per NFR category, and per incomplete metric row is *named*, at a severity that
  follows `enforce_targets`, without disturbing the findings that already existed;
* the same numbers reach the interview as gaps and the open-questions register, not only the review report.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from ba_agent.config import AppConfig, CoverageConfig
from ba_agent.models import StructuredResult
from ba_agent.schemas import (
    LedgerItem,
    QuestionState,
    RequirementCategory,
    SubjectState,
    utcnow,
)
from ba_agent.spec import (
    NFR_TOPICS,
    assemble_spec,
    coverage_counts,
    coverage_gap_lines,
    deterministic_gaps,
    lint_spec,
    metric_row_gaps,
    nfr_category_census,
)
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "We need a portal for insurance brokers to submit and track claims. Today everything is email."

REPO = Path(__file__).resolve().parents[1]
#: The checklist task 4.3 generated from the pinned NFR family — 19 numbered categories, read here so a test cannot
#: quietly disagree with the file the product measures with.
CHECKLIST_PATH = REPO / "corpus" / "nfr_categories.yaml"

#: A stand-in universe, deliberately shorter than the generated one, so the counting rule is testable on its own.
CHECKLIST = [
    "Security",
    "Availability",
    "Performance",
    "Usability",
    "Scalability",
    "Auditability",
    "Compliance",
    "Maintainability",
    "Portability",
]


class _NoGapModelGateway(FakeGateway):
    """The gap-analysis call is unavailable: the deterministic checker's own gaps become the questions."""

    async def structured(self, schema, *, system_prompt="", user_prompt="", role="", step="", **kwargs):
        if step == "gap_analysis":
            return StructuredResult(
                parsed=None, raw_text="", method="failed", attempts=3, degraded=True, error="no gap analysis"
            )
        return await super().structured(
            schema, system_prompt=system_prompt, user_prompt=user_prompt, role=role, step=step, **kwargs
        )


def _requirement(state, category: RequirementCategory, n: int, *, acceptance: list[str] | None = None) -> None:
    state.ledger.append(
        LedgerItem(
            id=state.new_requirement_id(category),
            kind="requirement",
            title=f"{category.value.replace('_', '-')} requirement {n}",
            body=f"System shall do thing {n}.",
            category=category,
            acceptance=acceptance or [],
            subject="Scope In/Out",
            source_q=1,
        )
    )


def _state(services, *, functional: int = 0, non_functional: int = 0, reporting: int = 0, topics: str = ""):
    state = services.store.create_session(brief=BRIEF)
    state.title = "Claims portal"
    for index in range(functional):
        _requirement(state, RequirementCategory.FUNCTIONAL, index + 1)
    for index in range(non_functional):
        _requirement(state, RequirementCategory.NON_FUNCTIONAL, index + 1)
    for index in range(reporting):
        _requirement(state, RequirementCategory.REPORTING, index + 1)
    if topics:
        state.ledger.append(
            LedgerItem(
                id=state.mint_id("fact"), kind="fact", body=topics, subject="Non-Functional Requirements", source_q=1
            )
        )
    state.subjects = [SubjectState(name="Scope In/Out", priority="high", status="done", asked=1)]
    return state


def test_the_coverage_floors_are_the_numbers_the_plan_chose():
    """5.2: floor values are bound to the committed measurement, not free-standing constants.

    The 2026-12-02 re-base (candidate A, docs/baseline/11-floors-and-provenance.md §4) reads the
    20 post-floor substantive sessions in docs/baseline/10-floor-reachability-all.json and sets
    volume floors at the observed median, keeping nfr_categories as a breadth gate. Changing a value
    here means re-running the reading and updating the baseline doc in the same commit.
    """
    import json

    cov = AppConfig().coverage
    assert (cov.min_functional, cov.min_non_functional, cov.min_metrics) == (17, 10, 2)
    assert cov.min_nfr_categories == 7
    assert cov.enforce_targets is False, "targets warn by default; blocking them is a separate decision"

    # The value is not arbitrary: it is the candidate-A reading over the committed population.
    art = json.loads((REPO / "docs/baseline/10-floor-reachability-all.json").read_text(encoding="utf-8"))
    sessions = art["sessions"]
    KINDS = ("functional", "non_functional", "metrics", "nfr_categories")
    FLOORS = {"functional": 25, "non_functional": 12, "metrics": 5, "nfr_categories": 8}

    def sid_num(s):
        return s["session"][3:11] + s["session"][12:18]

    post = [s for s in sessions if sid_num(s) >= "20261124000000" and any((s["counts"].get(k) or 0) > 0 for k in KINDS)]
    assert len(post) == 20
    # Old floors clear only 2 distinct sessions / 3 records — the documented reason for the re-base.
    old_clear = [s for s in post if all((s["counts"].get(k) or 0) >= FLOORS[k] for k in KINDS)]
    assert len({s["session"] for s in old_clear}) == 2
    # New floors (candidate A) clear the 5 distinct sessions named in the baseline.
    new_floors = {
        "functional": cov.min_functional,
        "non_functional": cov.min_non_functional,
        "metrics": cov.min_metrics,
        "nfr_categories": cov.min_nfr_categories,
    }
    new_clear = {s["session"] for s in post if all((s["counts"].get(k) or 0) >= v for k, v in new_floors.items())}
    assert new_clear == {
        "ba-20261127-100910-1744d3",
        "ba-20261127-184925-8978b1",
        "ba-20261201-170611-f4d40c",
        "ba-20261201-235432-30530a",
        "ba-20261130-203440-1f8f3c",
    }


@pytest.mark.parametrize("enforce", [False, True])
def test_a_thin_register_names_every_shortfall_and_the_severity_follows_the_knob(services, enforce):
    state = _state(services, functional=5, non_functional=2, reporting=2)
    cov = CoverageConfig(enforce_targets=enforce)
    findings = {f.code: f for f in lint_spec(state, coverage=cov)}

    # With candidate-A floors (17/10/2/7) this register is short on FR and NFR only; 2 KPI rows meet the floor.
    assert {"functional_shortfall", "non_functional_shortfall"} <= set(findings), findings
    assert "metrics_shortfall" not in findings, (
        f"2 KPI rows meet the re-based floor of 2: {findings.get('metrics_shortfall')}"
    )
    assert "Only" not in findings["functional_shortfall"].message  # the target finding is not the hard-floor one
    assert "captured 5, target is 17 — 12 short" in findings["functional_shortfall"].message
    expected = "blocker" if enforce else "warning"
    assert {f.severity for f in findings.values() if f.code.endswith("_shortfall")} == {expected}
    assert all(f.kind == "user" for f in findings.values() if f.code.endswith("_shortfall"))


def test_the_old_findings_still_fire_alongside_the_new_ones(services):
    state = _state(services, functional=1)
    codes = {f.code for f in lint_spec(state, min_functional_requirements=5, coverage=CoverageConfig())}
    assert "too_few_requirements" in codes, "the hard floor must not be replaced by the target finding"
    assert "functional_shortfall" in codes


def test_a_register_that_meets_a_floor_is_silent_about_it(services):
    state = _state(services, functional=30, non_functional=12, reporting=5)
    cov = CoverageConfig(min_nfr_categories=0)  # category axis tested separately
    codes = {f.code for f in lint_spec(state, coverage=cov)}
    assert not {c for c in codes if c.endswith("_shortfall")}, codes
    assert coverage_counts(state) == {"functional": 30, "non_functional": 12, "metrics": 5}


def test_zero_floors_switch_the_report_off(services):
    state = _state(services, functional=0)
    codes = {f.code for f in lint_spec(state, coverage=CoverageConfig(min_functional=0))}
    assert "functional_shortfall" not in codes


def test_the_category_shortfall_names_the_categories_it_measured(services):
    state = _state(
        services, functional=30, non_functional=12, reporting=5, topics="roles must be authenticated and audited"
    )
    touched, untouched = nfr_category_census(state, checklist=CHECKLIST)
    assert len(untouched) > 0 and len(touched) + len(untouched) == len(CHECKLIST)
    findings = {f.code: f for f in lint_spec(state, coverage=CoverageConfig(), nfr_categories=CHECKLIST)}
    assert "nfr_category_shortfall" in findings
    message = findings["nfr_category_shortfall"].message
    assert f"the pinned NFR catalogue's {len(CHECKLIST)} categories" in message, message
    for category in untouched[:3]:
        assert category in message, (category, message)


def test_the_engine_measures_against_the_generated_checklist(services, tmp_path):
    """Task 4.4 wiring: the stick is the catalogue's 19 categories, and a missing file falls back out loud.

    The stand-in universe is smaller than the catalogue, so a run that never loads the file can still pass
    `min_nfr_categories: 7` — which is how a missing measuring stick would hide rather than fail.
    """
    engine = WorkflowEngine(services)
    engine.config = AppConfig(root=REPO)
    engine._nfr_categories = None
    titles = engine._coverage_kwargs()["nfr_categories"]
    assert titles is not None and len(titles) == 19, titles
    assert "Legal & Regulatory" in titles and "Data Management" in titles

    engine.config = AppConfig(root=tmp_path)  # a root with no corpus/nfr_categories.yaml
    engine._nfr_categories = None
    assert engine._coverage_kwargs()["nfr_categories"] is None


def test_the_untouched_list_is_capped_at_eight_categories(services):
    """19 categories, 8 named: this sentence also lands in the gap prompt, and the list was outrunning the ask."""
    engine = WorkflowEngine(services)
    engine.config = AppConfig(root=REPO)
    engine._nfr_categories = None
    checklist = engine._coverage_kwargs()["nfr_categories"]
    state = _state(services, functional=30, non_functional=12, reporting=5, topics="the portal must stay available")
    _, untouched = nfr_category_census(state, checklist=checklist)
    assert len(untouched) > 8, untouched
    findings = {f.code: f for f in lint_spec(state, coverage=CoverageConfig(), nfr_categories=checklist)}
    message = findings["nfr_category_shortfall"].message
    listed = message.split("Untouched: ", 1)[1].split(" — judged", 1)[0]
    names = [part.strip() for part in listed.split(" (+", 1)[0].split(", ")]
    assert names == untouched[:8], listed
    assert f"(+{len(untouched) - 8} more)" in message, message
    assert len(yaml.safe_load(CHECKLIST_PATH.read_text(encoding="utf-8"))["categories"]) == 19


def test_without_a_checklist_the_finding_says_it_used_the_stand_in(services):
    state = _state(services, functional=30, non_functional=12, reporting=5)
    findings = {f.code: f for f in lint_spec(state, coverage=CoverageConfig())}
    assert "nfr_category_shortfall" in findings
    assert "the quality-attribute topics we track" in findings["nfr_category_shortfall"].message
    _, untouched = nfr_category_census(state)
    assert set(untouched) <= set(NFR_TOPICS), untouched
    assert untouched, "a register with no quality-attribute rows must not read as fully covered"


def test_an_incomplete_metric_row_is_named_with_its_missing_fields(services):
    state = _state(services, functional=30, non_functional=12, reporting=2)
    doc = assemble_spec(state)
    gaps = dict(metric_row_gaps(doc))
    assert gaps, "two register metrics with nothing filled in must not read as complete"
    label, missing = next(iter(gaps.items()))
    assert label.startswith("KPI-")
    assert {"baseline", "owner", "cadence"} <= set(missing), missing
    findings = {f.code: f for f in lint_spec(state, coverage=CoverageConfig())}
    assert "metric_row_incomplete" in findings
    assert "KPI-" in findings["metric_row_incomplete"].message


def test_a_filled_metric_row_is_not_flagged(services):
    state = _state(services, functional=30, non_functional=12, reporting=1)
    metric = "Claims per day handled automatically"
    reporting_row = next(i for i in state.ledger if i.category == RequirementCategory.REPORTING)
    reporting_row.title = metric  # the drafted table merges into the register row by metric name
    state.sections["kpis"] = (
        "### Metrics\n\n| Metric | Baseline | Target | How measured | Owner | Cadence |\n"
        "|---|---|---|---|---|---|\n"
        f"| {metric} | 12% | 60% | monthly report count | Ops lead | Monthly |\n"
    )
    doc = assemble_spec(state)
    flagged = dict(metric_row_gaps(doc))
    assert metric not in flagged, flagged
    assert all(set(missing) != {"baseline", "target", "owner", "cadence"} for missing in flagged.values()), flagged


@pytest.mark.asyncio
async def test_an_unmet_category_becomes_a_gap_a_question_and_an_open_item(services):
    """Task 3.3's contract: the shortfall is not only a review finding."""
    from ba_agent.schemas import Phase

    engine = WorkflowEngine(services)
    state = _state(services, functional=30, non_functional=12, reporting=5, topics="authentication and audit logging")
    services.config.coverage.min_nfr_categories = 7
    services.config.interview.max_gap_questions_per_round = 5
    state.questions = [
        QuestionState(
            id=1, subject="Scope In/Out", text="What is in scope?", answer="Intake.", emitted=True, asked_at=utcnow()
        )
    ]

    gaps = deterministic_gaps(state, min_functional_requirements=5, **engine._coverage_kwargs())
    assert coverage_gap_lines(state, **engine._coverage_kwargs()), gaps
    assert any("categories still untouched" in line for line in gaps), gaps

    # The gap model is unavailable, so the deterministic checker's own wording reaches the stakeholder.
    services.gateway = _NoGapModelGateway()
    engine = WorkflowEngine(services)
    events: list[tuple[str, dict]] = []

    async def emit(event_type, payload=None):
        events.append((event_type, payload or {}))

    state.phase = Phase.CLARIFY
    await engine._step_clarify(state, emit=emit)

    asked = [q for q in state.questions if q.purpose == "gap"]
    assert asked, "no clarification question was queued for the uncovered categories"
    assert any("categories still untouched" in (q.text or "") for q in asked), [q.text for q in asked]
    open_rows = [item for item in state.ledger if item.kind == "open_question" and item.subject == "coverage"]
    assert open_rows, [item.kind for item in state.ledger]
    assert any("categories still untouched" in row.body for row in open_rows)


@pytest.mark.asyncio
async def test_the_open_item_is_not_written_twice(services):
    from ba_agent.schemas import Phase

    engine = WorkflowEngine(services)
    state = _state(services, functional=30, non_functional=12, reporting=5, topics="authentication and audit logging")

    async def emit(*_args, **_kwargs) -> None:
        return None

    state.phase = Phase.CLARIFY
    state.gap_round = 0
    await engine._step_clarify(state, emit=emit)
    first = [row.body for row in state.ledger if row.kind == "open_question" and row.subject == "coverage"]

    state.phase = Phase.CLARIFY
    state.gap_round = 1
    await engine._step_clarify(state, emit=emit)
    second = [row.body for row in state.ledger if row.kind == "open_question" and row.subject == "coverage"]

    assert first and first == second, (first, second)


def test_the_repair_hint_names_the_uncovered_categories(services):
    """Task 3.4: the writer gets the category names, not just 'section 4 is thin'."""
    engine = WorkflowEngine(services)
    state = _state(services, functional=30, non_functional=0, reporting=5)
    hint = engine._fix_hint_for(state, "non_functional_requirements")
    assert "Coverage: 0 of 10 non-functional requirements captured — 10 still missing." in hint, hint
    assert "Quality-attribute categories with no requirement behind them" in hint, hint
    named = [topic for topic in NFR_TOPICS if topic in hint]
    assert named, hint


def test_the_metrics_section_gets_its_own_shortfall_and_not_the_quality_hint(services):
    engine = WorkflowEngine(services)
    state = _state(services, functional=30, non_functional=12, reporting=0)
    hint = engine._fix_hint_for(state, "kpis")
    assert "Coverage: 0 of 2 reporting (KPI) requirements captured — 2 still missing." in hint, hint
    assert "Quality-attribute" not in hint


def test_the_coverage_hint_survives_a_long_critic_hint(services):
    from ba_agent.schemas import Issue

    engine = WorkflowEngine(services)
    state = _state(services, functional=30, non_functional=0, reporting=5)
    state.open_issues = [Issue(section_id="non_functional_requirements", kind="internal", fix_hint="restate §4 " * 200)]
    hint = engine._fix_hint_for(state, "non_functional_requirements")
    assert len(hint) <= 600
    assert hint.startswith("Coverage:"), hint[:80]

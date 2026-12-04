"""R3 (openspec: fix-deliverable-table-integrity): front-matter fields can be filled from evidence.

The re-arm leg (ba-20261204-181552-1ee5a4, docs/baseline/13-rearm-leg-20261204.md section 6, R3)
printed `Sponsor: TBD` in the front matter while its own register carried THREE observations that
the interview named "Dana Whitfield". The observations were real; the fix surface was not - the
final-pass writable fields were the KPI metric columns only, so no lane could ever write the header.

A front-matter fix is booked as `item_id="PLAN"` on `sponsor`/`related_area`/`project_name`. The
machine loop still never overwrites a recorded value (it lists a conflict instead); only an
approved gate fix may replace one.
"""

from __future__ import annotations

import pytest

from ba_agent.models import StructuredResult
from ba_agent.schemas import FinalFixItem, FinalPassReport, Phase, PlanResult, SessionState
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "A portal for insurance brokers to submit and track claims."


class _SponsorFixGateway(FakeGateway):
    def __init__(self) -> None:
        super().__init__()
        self.final_pass_calls = 0

    async def structured(self, schema, **kwargs):  # type: ignore[no-untyped-def]
        if kwargs.get("role") == "final_pass":
            self.final_pass_calls += 1
            self.usage["calls"] += 1
            fixes: list[FinalFixItem] = []
            if self.final_pass_calls == 1:
                fixes = [
                    FinalFixItem(
                        item_id="PLAN",
                        field="sponsor",
                        value="Dana Whitfield",
                        evidence="interview Q12: 'sponsor is Dana Whitfield'",
                    )
                ]
            return StructuredResult(
                parsed=FinalPassReport(fixes=fixes, observations=[]),
                raw_text="{}",
                method="test",
                attempts=1,
                model="scripted-final-pass",
            )
        return await super().structured(schema, **kwargs)


async def _run(services, sponsor: str) -> tuple[WorkflowEngine, SessionState, list]:
    services.gateway = _SponsorFixGateway()
    state = services.store.create_session(brief=BRIEF)
    state.plan = PlanResult(project_name="Claims portal")
    if sponsor:
        state.plan.sponsor = sponsor
    engine = WorkflowEngine(services)
    state.phase = Phase.FINAL
    state.spec_markdown = "# Functional Specification\n\n## 1. Introduction\n\n" + "x" * 400

    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    await engine._apply_final_approval(state, True, "", emit=emit)
    return engine, state, events


@pytest.mark.asyncio
async def test_an_evidenced_sponsor_replaces_the_tbd_header(services) -> None:
    """The leg's defect shape: TBD printed, name in the record, no writable path existed."""
    _engine, state, _events = await _run(services, sponsor="")
    assert state.plan is not None and state.plan.sponsor == "Dana Whitfield", state.machine_remediation
    assert "Dana Whitfield" in state.spec_markdown, "the remediated front matter must reach the published document"


@pytest.mark.asyncio
async def test_an_approved_gate_fix_may_replace_a_recorded_sponsor(services) -> None:
    """Goldfish #34 F34-4: the GATE is the human decision point - an approved PLAN fix replaces
    a value the machine loop would only have listed as a conflict."""
    from conftest import FakeGateway

    services.gateway = FakeGateway()  # scripted empty final-pass reports; no interference
    state = services.store.create_session(brief=BRIEF)
    state.plan = PlanResult(project_name="Claims portal")
    state.plan.sponsor = "Ops Board"
    state.phase = Phase.FINAL
    state.spec_markdown = "# Functional Specification\n\n## 1. Introduction\n\n" + "x" * 400
    state.final_fixes = [
        {
            "id": "FIX-001",
            "item_id": "PLAN",
            "field": "sponsor",
            "value": "Dana Whitfield",
            "evidence": "interview Q12",
            "reason": "the header prints a stale org where the record names a person",
        }
    ]
    engine = WorkflowEngine(services)

    async def emit(event_type: str, payload: dict | None = None) -> None:
        return None

    await engine._apply_final_approval(state, True, "", emit=emit)
    assert state.plan.sponsor == "Dana Whitfield", state.applied_fixes
    assert "FIX-001" in state.applied_fixes
    assert "Dana Whitfield" in state.spec_markdown


@pytest.mark.asyncio
async def test_a_recorded_sponsor_is_never_silently_overwritten(services) -> None:
    """The machine loop lists the conflict; it does not replace a value somebody stated."""
    _engine, state, _events = await _run(services, sponsor="Ops Board")
    assert state.plan is not None and state.plan.sponsor == "Ops Board", state.machine_remediation
    conflicts = (state.machine_remediation or {}).get("conflicts") or []
    assert any(c.get("item_id") == "PLAN" and c.get("field") == "sponsor" for c in conflicts), conflicts

"""Workflow wiring tests for the idea refiner (OpenSpec change ``add-idea-refiner-dialogue``, task
group 4).

The pure, stateless orchestration module is pinned in ``test_idea_refiner_flow.py``. These tests drive
the ``_step_refine`` handler through the real engine — the mode gate at ``_step_plan``'s exit, the
handler dispatch for ``Phase.REFINE``, the ``refine`` branch of ``_record_answer`` (Decision 11), and
the handoff to the interview (Decision 8). The invariants they protect: ``off`` is byte-for-byte the
pre-R4 behaviour, ``on`` enters the refiner and hands off exactly once, a resumed session never
re-triages, and a refiner answer updates the brief instead of running interview triage.
"""

from __future__ import annotations

from pathlib import Path

from ba_agent import idea_refiner
from ba_agent.config import load_config
from ba_agent.events import EventType
from ba_agent.idea_brief import Claim, IdeaBrief, IdeaBriefWire, brief_to_wire, lint_idea_brief, wire_to_brief
from ba_agent.knowledge import KnowledgeService
from ba_agent.models import StructuredResult
from ba_agent.schemas import LedgerItem, Phase, QuestionState
from ba_agent.services import Services
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "We need a portal for insurance brokers to submit and track claims. Today everything is email."

#: A triage reply with one confirmed claim, so the brief has gap fields left to ask about.
TRIAGE_REPLY = {
    "title": "Claims portal",
    "hypothesis": "Brokers want one place to submit and track claims.",
    "claims": [
        {"id": "c1", "field": "problem", "text": "Claims arrive by email today.", "status": "confirmed"},
    ],
}

#: A triage reply whose brief is READY (every required field confirmed + the compound measure
#: entry): the auto-mode notice path and the always-mode dialogue path both start from it.
#: ``current_process`` carries only an inferred claim — a verify seed and a dialogue gap.
READY_TRIAGE_REPLY = {
    "title": "Claims portal",
    "hypothesis": "Brokers want one place to submit and track claims.",
    "claims": [
        {"id": "c1", "field": "problem", "text": "Claims arrive by email today.", "status": "confirmed"},
        {"id": "c2", "field": "actors", "text": "Brokers and tenants.", "status": "confirmed"},
        {"id": "c3", "field": "desired_outcome", "text": "Fewer lost claims.", "status": "confirmed"},
        {"id": "c4", "field": "scope_in", "text": "Submission and tracking.", "status": "confirmed"},
        {"id": "c5", "field": "success_measures", "text": "Cycle time down.", "status": "confirmed"},
        {"id": "c6", "field": "current_process", "text": "Everything is email.", "status": "inferred"},
    ],
}


class _RefinerGateway(FakeGateway):
    """``FakeGateway`` plus scripted replies for the refiner's ``role=""`` calls.

    Every refiner gateway call uses ``role=""`` with a ``refiner_*`` step (triage, question,
    hypothesis, and one call per critic lens). An absent step yields a degraded result — the same
    graceful shape the real gateway uses on a parse failure — so an unscripted critic lens simply
    surfaces no objections. Everything else delegates to ``FakeGateway``.
    """

    def __init__(self, refiner_replies=None, **kwargs):
        super().__init__(**kwargs)
        self.refiner_replies = refiner_replies or {}

    async def structured(self, schema, *, system_prompt="", user_prompt="", role="", step="", **kwargs):
        if role == "":
            self.calls.append((role, step))
            self.prompts.append((role, step, system_prompt, user_prompt))
            self.usage["calls"] += 1
            reply = self.refiner_replies.get(step)
            if reply is None:
                return StructuredResult(parsed=None, degraded=True, latency_ms=1, attempts=1)
            if isinstance(reply, StructuredResult):
                return reply
            return StructuredResult(parsed=schema(**reply), degraded=False, latency_ms=1, attempts=1)
        return await super().structured(
            schema, system_prompt=system_prompt, user_prompt=user_prompt, role=role, step=step, **kwargs
        )


def _engine_with(services, gateway):
    """A fresh ``Services`` wired to ``gateway``; returns ``(engine, services)``.

    Mirrors the swap pattern in ``test_interview_boundaries``: the fixture's own gateway is left
    untouched so sibling tests are unaffected.
    """
    fresh = Services.create(services.config)
    fresh.gateway = gateway
    fresh.knowledge = KnowledgeService(fresh.store, gateway, services.config)
    return WorkflowEngine(fresh), fresh


async def _noop(event_type, payload=None):
    del event_type, payload


def _stored_brief(claims=None, hypothesis=None, confirmed_turn=None, title="Stored brief"):
    """Serialize an ``IdeaBrief`` onto the session the way ``_step_refine`` checkpoint it."""
    brief = IdeaBrief(
        title=title,
        language="en",
        claims=claims or [],
        hypothesis=hypothesis,
        hypothesis_confirmed_turn=confirmed_turn,
    )
    return brief_to_wire(brief).model_dump()


# -- 4.1 the mode gate: `off` is the old behaviour, `on` enters the refiner --------------------


async def test_mode_off_sends_intake_straight_to_the_interview(services):
    """The default (``off``) must be byte-for-byte the pre-R4 behaviour: no REFINE, no refiner call."""
    assert services.config.refiner.mode == "off", "the refiner ships off by default (design Decision 1)"
    engine, fresh = _engine_with(services, FakeGateway())
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.INTAKE

    await engine.advance(state, emit=_noop)

    assert state.phase is not Phase.REFINE
    assert not any(step.startswith("refiner_") for _role, step in fresh.gateway.calls)


async def test_mode_on_enters_the_refiner_from_intake(services):
    """``always`` engages the refiner; the session lands in REFINE with a refine-purpose question."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway(
        {"refiner_triage": TRIAGE_REPLY, "refiner_question": {"question": "Who feels the problem most?"}}
    )
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.INTAKE

    await engine.advance(state, emit=_noop)

    assert state.phase is Phase.REFINE, "mode on must route INTAKE through the refiner"
    assert any(step == "refiner_triage" for _role, step in gateway.calls)
    assert any(q.purpose == "refine" for q in state.questions), "the dialogue question rides the refine purpose"


# -- Decision 11: a refiner answer updates the brief, it does not run interview triage ----------


async def test_a_dialogue_answer_confirms_the_field_claim(services):
    """The ``refine`` branch of ``_record_answer`` folds the reply into the brief as a confirmed claim."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief()
    question = QuestionState(id=7, subject="actors", text="Who feels the problem most?", purpose="refine")

    await engine._record_refiner_answer(state, question, "The landlord and the tenants.")

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    assert len(reloaded.claims) == 1
    claim = reloaded.claims[0]
    assert claim.field == "actors"
    assert claim.status == "confirmed"
    assert claim.proposed_by == "user", "owner D1: a stakeholder-stated claim is user-proposed"
    assert claim.source_turns == [7]


async def test_the_hypothesis_answer_stamps_the_confirming_turn(services):
    """Decision 6: the gate's confirming turn is stamped on the brief; a correction replaces the text."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief(hypothesis="Original summary")
    question = QuestionState(id=9, subject="hypothesis", text="Is that right?", purpose="refine")

    await engine._record_refiner_answer(state, question, "Yes, exactly.")

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    assert reloaded.hypothesis_confirmed_turn == 9


async def test_a_verbose_dialogue_answer_is_clipped_to_the_ir_cap(services):
    """Live-leg finding (2026-12-18): the oracle answered a refine question with 3000+ chars. Used
    raw as claim text it blew the IR ``Text`` cap (400) and errored the whole session with a
    ``ValidationError``. A verbose reply must be clipped to the cap, still confirm the claim, and
    keep the session alive — the full reply stays in the transcript."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief()
    question = QuestionState(id=7, subject="actors", text="Who feels the problem most?", purpose="refine")
    verbose = "The landlords and the tenants feel it most, in different ways. " * 30
    assert len(verbose) > 400

    await engine._record_refiner_answer(state, question, verbose)  # must not raise

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    claim = reloaded.claims[0]
    assert claim.field == "actors"
    assert claim.status == "confirmed"
    assert len(claim.text) <= 400, "the claim text must respect the IR Text cap"
    # task 2.1 (harden-idea-refiner): the clip is marked, never silent
    assert claim.text_clipped is True
    assert claim.original_len == len(verbose)


async def test_a_verbose_answer_confirming_an_existing_claim_is_clipped(services):
    """The branch that actually killed the live leg: an existing inferred claim is confirmed by a
    verbose reply — its text is replaced (clipped) and ``brief_to_wire`` must not blow the cap."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief(
        claims=[Claim(id="c2", field="problem", text="Claims arrive by email.", status="inferred")]
    )
    question = QuestionState(id=7, subject="problem", text="Is that pain real?", purpose="refine")
    verbose = "Yes, brokers lose and delay claims every week. " * 30
    assert len(verbose) > 400

    await engine._record_refiner_answer(state, question, verbose)  # must not raise

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    claim = next(c for c in reloaded.claims if c.field == "problem")
    assert claim.status == "confirmed"
    assert claim.proposed_by == "user"
    assert len(claim.text) <= 400, "the confirmed claim text must respect the IR Text cap"
    # task 2.1 (harden-idea-refiner): replacing an existing claim's text marks the clip too
    assert claim.text_clipped is True
    assert claim.original_len == len(verbose)


async def test_a_verbose_hypothesis_correction_is_clipped_to_the_ir_cap(services):
    """A stakeholder hypothesis-gate correction can also run past the cap; it must be clipped."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief(hypothesis="Original summary")
    question = QuestionState(id=9, subject="hypothesis", text="Is that right?", purpose="refine")
    verbose = "Actually the summary is broader than that. " * 30
    assert len(verbose) > 400

    await engine._record_refiner_answer(state, question, verbose)  # must not raise

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    assert reloaded.hypothesis_confirmed_turn == 9
    assert reloaded.hypothesis is not None
    assert len(reloaded.hypothesis) <= 400, "the corrected hypothesis must respect the IR Text cap"
    # task 2.1 (harden-idea-refiner): the correction's clip mark rides the brief
    assert reloaded.hypothesis_clipped is True
    assert reloaded.hypothesis_original_len == len(verbose)


# -- 4.1/4.2 the hypothesis guard: extraction, not mutation (harden-idea-refiner) ----------------


async def test_confirming_the_hypothesis_changes_no_claim_status(services):
    """Task 4.1 / spec scenario "Confirming changes no claim status": a bare affirmation at the gate
    stamps the turn and nothing else — no extraction runs, no claim status moves, and an inferred
    claim stays inferred."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            ),
            Claim(id="c2", field="actors", text="Brokers and tenants feel it.", status="inferred"),
        ],
        hypothesis="Brokers want one place.",
    )
    question = QuestionState(id=9, subject="hypothesis", text="Is that right?", purpose="refine")

    await engine._record_refiner_answer(state, question, "Yes, exactly.")

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    assert reloaded.hypothesis_confirmed_turn == 9
    assert reloaded.hypothesis == "Brokers want one place.", "a confirmation keeps the draft text"
    statuses = {c.id: c.status for c in reloaded.claims}
    assert statuses == {"c1": "confirmed", "c2": "inferred"}, "confirming changes no claim status"
    assert not engine.services.gateway.calls, "confirming extracts nothing — no model call runs"


async def test_a_gate_correction_is_extracted_with_its_turn_as_source(services):
    """Task 4.2 / spec scenario "A gate correction is extracted with its turn as source": the
    correction replaces the summary AND goes through the normal extraction path — the extracted
    confirmed claim carries the gate turn as its source turn, and the merged brief stays lint-clean."""
    engine, fresh = _engine_with(
        services,
        _RefinerGateway(
            {
                "refiner_gate_extraction": {
                    "title": "T",
                    "hypothesis": "",
                    "claims": [
                        {
                            "id": "c1",
                            "field": "actors",
                            "text": "Brokers and notaries, not just brokers.",
                            "status": "confirmed",
                        },
                    ],
                }
            }
        ),
    )
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            )
        ],
        hypothesis="Brokers want one place.",
    )
    question = QuestionState(id=9, subject="hypothesis", text="Is that right?", purpose="refine")
    correction = "Not just brokers — the notaries are involved too."

    await engine._record_refiner_answer(state, question, correction)

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    assert reloaded.hypothesis_confirmed_turn == 9
    assert reloaded.hypothesis == correction, "the correction still replaces the summary"
    extracted = [c for c in reloaded.claims if c.id != "c1"]
    assert len(extracted) == 1
    assert extracted[0].field == "actors"
    assert extracted[0].status == "confirmed"
    assert extracted[0].source_turns == [9], "the gate turn is the source of the extracted claim"
    assert lint_idea_brief(reloaded) == [], "the merged brief stays lint-clean (unique ids, no dangling cites)"


async def test_an_addressed_inferred_claim_is_grounded_and_never_re_probed(services):
    """Task 4.2 / spec scenario "An addressed inferred claim is grounded by the user's turn": the
    gate turn stamps the addressing marker onto the inferred claim the extraction grounded; the
    handoff's verify channel then excludes it, while an unaddressed inferred claim stays inferred
    and still seeds verify."""
    engine, fresh = _engine_with(
        services,
        _RefinerGateway(
            {
                "refiner_gate_extraction": {
                    "title": "T",
                    "hypothesis": "",
                    "claims": [
                        {"id": "c1", "field": "actors", "text": "Brokers feel it most!", "status": "confirmed"},
                    ],
                }
            }
        ),
    )
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            ),
            Claim(id="c2", field="actors", text="Brokers feel it most.", status="inferred"),
            Claim(id="c3", field="current_process", text="Everything is email.", status="inferred"),
        ],
        hypothesis="Brokers want one place.",
    )
    question = QuestionState(id=9, subject="hypothesis", text="Is that right?", purpose="refine")

    await engine._record_refiner_answer(state, question, "The actors are brokers and notaries.")

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    by_id = {c.id: c for c in reloaded.claims}
    addressed = by_id["c2"]
    assert addressed.status == "inferred", "the old inferred claim keeps its inferred status"
    assert 9 in addressed.source_turns, "the gate turn is the addressing marker"
    unaddressed = by_id["c3"]
    assert unaddressed.status == "inferred"
    assert 9 not in unaddressed.source_turns, "an unaddressed inferred claim stays untouched"
    # The handoff's verify channel excludes the gate-addressed claim; the unaddressed one still seeds.
    block = idea_refiner.build_handoff_block(reloaded)
    verify_ids = {c.id for c in block["verify"]}
    assert "c2" not in verify_ids, "gate-grounded content is never re-probed"
    assert "c3" in verify_ids, "an unaddressed inferred claim still seeds verify"


async def test_a_failed_gate_extraction_degrades_to_summary_replacement(services):
    """Design Risks (Decision 3): a degraded extraction call must not crash the refiner — the
    correction still replaces the summary, nothing merges, and the degradation is logged."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))  # unscripted -> degraded extraction
    state = fresh.store.create_session(brief=BRIEF)
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            )
        ],
        hypothesis="Brokers want one place.",
    )
    question = QuestionState(id=9, subject="hypothesis", text="Is that right?", purpose="refine")
    warnings: list[dict] = []

    async def _capture(event_type, payload=None):
        if event_type == EventType.WARNING:
            warnings.append(payload or {})

    correction = "Not just brokers — the notaries too."

    await engine._record_refiner_answer(state, question, correction, emit=_capture)

    reloaded = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    assert reloaded.hypothesis == correction, "the degraded path keeps today's behaviour: summary replacement"
    assert reloaded.hypothesis_confirmed_turn == 9
    assert len(reloaded.claims) == 1, "nothing merges from a degraded extraction"
    assert warnings, "the degradation is logged, not swallowed"


# -- 4.3 the gate re-proposes only on material change (harden-idea-refiner) ----------------------


async def test_triage_captures_the_hypothesis_baseline(services):
    """Task 4.3 / Decision 4: the baseline is captured at triage, so the gate can tell an unchanged
    dialogue from a changed one."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway({"refiner_triage": TRIAGE_REPLY, "refiner_question": {"question": "Who else?"}})
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.INTAKE

    await engine.advance(state, emit=_noop)

    wire = IdeaBriefWire.model_validate(state.idea_brief)
    assert wire.hypothesis_baseline is not None, "triage captures the baseline"
    assert dict(wire.hypothesis_baseline.statuses) == {"c1": "confirmed"}, "the baseline snapshots the statuses"


async def test_an_unchanged_dialogue_presents_the_triage_draft_without_re_proposing(services):
    """Task 4.3 / spec scenario "An unchanged dialogue presents the triage draft": with nothing
    materially changed since the baseline, the gate presents the triage draft — no second proposal
    call is spent."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway({"refiner_hypothesis": {"hypothesis": "A SECOND proposal."}})
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    # The brief exactly as triage left it: baseline captured, nothing confirmed or changed since
    # (the dialogue was skipped).
    brief = wire_to_brief(
        IdeaBriefWire.model_validate(
            _stored_brief(
                claims=[
                    Claim(
                        id="c1",
                        field="problem",
                        text="Claims arrive by email today.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(id="c2", field="actors", text="Brokers and tenants.", status="inferred"),
                ],
                hypothesis="Brokers want one place to submit and track claims.",
            )
        )
    )
    brief.hypothesis_baseline = idea_refiner.hypothesis_baseline(brief)
    state.idea_brief = brief_to_wire(brief).model_dump()
    state.questions.append(
        QuestionState(id=1, subject="actors", text="Who feels it?", purpose="refine", answer="skip, good enough")
    )

    await engine._step_refine(state, _noop)

    assert not any(step == "refiner_hypothesis" for _role, step in gateway.calls), (
        "an unchanged dialogue does not spend a second proposal call"
    )
    asked = [q for q in state.questions if q.subject == "hypothesis"]
    assert asked, "the gate still presents the draft"
    assert "Brokers want one place to submit and track claims." in asked[-1].text


async def test_a_materially_changed_dialogue_re_proposes(services):
    """Task 4.3 / spec scenario "A materially changed dialogue re-proposes": a dialogue that changed
    claim statuses since the baseline triggers a fresh proposal at the gate."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway({"refiner_hypothesis": {"hypothesis": "A hypothesis rebuilt on the confirmed ground."}})
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    brief = wire_to_brief(
        IdeaBriefWire.model_validate(
            _stored_brief(
                claims=[
                    Claim(
                        id="c1",
                        field="problem",
                        text="Claims arrive by email today.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(id="c2", field="actors", text="Brokers and tenants.", status="inferred"),
                ],
                hypothesis="Brokers want one place to submit and track claims.",
            )
        )
    )
    # The baseline as triage left it: c2 was inferred then; the dialogue has since confirmed it.
    brief.hypothesis_baseline = {"statuses": {"c1": "confirmed", "c2": "inferred"}, "objections": 0}
    confirmed = next(c for c in brief.claims if c.id == "c2")
    confirmed.status = "confirmed"
    confirmed.proposed_by = "user"
    confirmed.source_turns = [7]
    state.idea_brief = brief_to_wire(brief).model_dump()
    # The dialogue ran: one answer confirmed the field, then the stakeholder signalled the skip.
    state.questions.append(
        QuestionState(id=7, subject="actors", text="Who feels it?", purpose="refine", answer="Brokers and tenants.")
    )
    state.questions.append(
        QuestionState(
            id=8,
            subject="current_process",
            text="How is it handled today?",
            purpose="refine",
            answer="skip, good enough",
        )
    )

    await engine._step_refine(state, _noop)

    assert any(step == "refiner_hypothesis" for _role, step in gateway.calls), (
        "a materially changed dialogue re-proposes"
    )
    asked = [q for q in state.questions if q.subject == "hypothesis"]
    assert asked
    assert "A hypothesis rebuilt on the confirmed ground." in asked[-1].text


async def test_a_missing_draft_is_proposed_fresh(services):
    """Task 4.3 / Decision 4 degenerate path: a degraded triage left no hypothesis draft (and no
    baseline) — the gate proposes fresh rather than presenting an empty prompt."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway(
        {"refiner_hypothesis": {"hypothesis": "A fresh hypothesis built from the triage claims."}}
    )
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    # No baseline (a pre-change brief): a missing baseline is a material change.
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email today.",
                status="confirmed",
                proposed_by="user",
                source_turns=[0],
            )
        ],
        hypothesis=None,
    )
    state.questions.append(
        QuestionState(id=1, subject="actors", text="Who feels it?", purpose="refine", answer="skip, good enough")
    )

    await engine._step_refine(state, _noop)

    assert any(step == "refiner_hypothesis" for _role, step in gateway.calls), "a missing draft proposes fresh"
    asked = [q for q in state.questions if q.subject == "hypothesis"]
    assert asked
    assert "A fresh hypothesis built from the triage claims." in asked[-1].text


# -- 4.2 the handoff ---------------------------------------------------------------------------


async def test_handoff_mints_confirmed_rows_seeds_probes_and_persists_the_brief(services):
    """The handoff stage: confirmed claims mint ledger rows, agenda seeds the subject channel, and the
    brief is persisted beside the session outputs; the session moves on to the interview."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway({})  # unscripted critic lenses surface no objections
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    # A brief already past the dialogue + hypothesis gate (Decision 11): the refiner resumes at the
    # critics + handoff stage.
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email today.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            )
        ],
        hypothesis="Brokers want one place to submit and track claims.",
        confirmed_turn=1,
    )

    await engine._step_refine(state, _noop)

    assert state.phase is Phase.INTERVIEW, "the handoff moves the session on to the interview"
    # the confirmed claim minted a ledger row (owner D1: confirmed only)
    assert any("Claims arrive by email today." in row.body for row in state.ledger)
    # an unknown required field seeded the subject channel as a probe (Decision 7 / handoff carrier)
    assert any(subj.name == "actors" for subj in state.subjects)
    # the brief is persisted beside the session outputs, reloadable without re-triaging
    out_dir = services.config.out_dir(state.session_id)
    assert (out_dir / "idea_brief.json").exists()
    assert (out_dir / "idea_brief.md").exists()


# -- 4.2 the handoff's seeding invariants (Decision 8 / Q4) -------------------------------------


async def test_handoff_does_not_duplicate_rows_intake_already_seeded(services):
    """Decision 8 / Q4: ``_step_plan`` seeds the plan's facts at INTAKE; the refiner reaches the
    handoff with that ledger already in place. The handoff must not re-mint the same confirmed fact —
    the ``has_similar`` guard is what keeps a mode-on session from double-seeding."""
    services.config.refiner.mode = "always"
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    # What ``_step_plan`` seeds at INTAKE for a mode-on session (ungated — see owner_questions Q4).
    state.ledger.append(
        LedgerItem(
            id=state.mint_id("fact"),
            kind="fact",
            body="Claims arrive by email today.",
            subject="brief",
            source_channel="brief",
        )
    )
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email today.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            )
        ],
        hypothesis="Brokers want one place to submit and track claims.",
        confirmed_turn=1,
    )

    await engine._step_refine(state, _noop)

    fact_rows = [row for row in state.ledger if "Claims arrive by email today." in row.body]
    assert len(fact_rows) == 1, "the handoff must dedupe against the row INTAKE already seeded"


async def test_a_skipped_dialogue_proceeds_to_the_hypothesis_gate(services):
    """Decision 5: the always-available skip ends the question loop and travels to the hypothesis
    gate — it does not drop the session and does not jump straight to the interview."""
    services.config.refiner.mode = "always"
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    # The stakeholder signalled the skip on an earlier dialogue turn; the hypothesis is not confirmed yet.
    state.questions.append(
        QuestionState(
            id=1, subject="actors", text="Who feels the problem most?", purpose="refine", answer="skip, good enough"
        )
    )
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email today.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            )
        ],
        hypothesis="Brokers want one place to submit and track claims.",
    )

    await engine._step_refine(state, _noop)

    assert state.phase is Phase.REFINE, "skip travels to the hypothesis gate, still inside REFINE"
    assert any(q.subject == "hypothesis" and q.purpose == "refine" for q in state.questions), (
        "the gate's confirmation question was asked"
    )


# -- 4.3 resume ---------------------------------------------------------------------------------


async def test_resuming_mid_refine_continues_from_the_stored_brief(services):
    """Decision 11: triage runs only while the brief is absent. A resumed session reloads it and
    continues — it must not re-triage the seed idea."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway({})  # no triage reply scripted: a re-triage would yield a degraded empty brief
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Stored problem.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            )
        ],
    )

    await engine._step_refine(state, _noop)

    assert not any(step == "refiner_triage" for _role, step in gateway.calls), "a stored brief must not be re-triaged"
    # the refiner continued from the stored brief: a dialogue question for a gap field was asked
    assert state.phase is Phase.REFINE
    assert any(q.purpose == "refine" for q in state.questions)


# -- 5.2 default-off regression (the shipped default must be the pre-R4 graph) ------------------


async def test_mode_off_end_to_end_keeps_the_pre_refiner_graph(services):
    """Task 5.2: with the refiner off (the shipped default), a session travels the pre-R4 path —
    ``_step_plan`` goes straight to INTERVIEW, no brief is ever created, and no refiner-derived
    ledger rows appear. The full offline suite (every pre-R4 test unchanged and passing at
    ``refiner.mode = off``) is the integration-level counterpart."""
    assert services.config.refiner.mode == "off", "the refiner ships off by default"
    engine, fresh = _engine_with(services, FakeGateway())
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.INTAKE

    await engine.advance(state, emit=_noop)

    # phases: the pre-R4 edge (INTAKE -> INTERVIEW), never the refiner
    assert state.phase is not Phase.REFINE
    assert any(q.purpose == "agenda" for q in state.questions), "the interview asked its first question"
    # no refiner state was ever created, and no refiner-derived ledger rows were minted
    assert state.idea_brief is None
    assert not any(step.startswith("refiner_") for _role, step in fresh.gateway.calls)
    assert not any(row.source_channel == "human" for row in state.ledger)
    # Q4 (owner ratification): ledger identity, row by row. Mode-off intake seeds exactly this
    # baseline from the seed idea; the regression fails if any row is missing, extra, or changed.
    baseline = [
        ("FACT-001", "fact", "Claims arrive by email today", "said"),
        ("ASSUMPTION-001", "assumption", "Existing policy system stays", "said"),
    ]
    actual = [(row.id, row.kind, row.body, row.provenance) for row in state.ledger]
    assert actual == baseline, f"mode-off ledger diverged from the pre-refiner baseline: {actual}"


# -- Q3/Q4 guard guarantees (harden-idea-refiner group 1) ----------------------------------------


async def test_shipped_config_defaults_off_and_intake_never_refines(services, monkeypatch):
    """Q3 / task 1.1: the shipped ``config.yaml`` defaults the refiner to ``off``; a session under
    it never enters REFINE and makes zero refiner gateway calls (design Decision 1)."""
    monkeypatch.delenv("BA_REFINER_MODE", raising=False)
    monkeypatch.delenv("BA_CONFIG", raising=False)
    repo_root = Path(__file__).resolve().parents[1]
    shipped = load_config(repo_root / "config.yaml")
    assert shipped.refiner.mode == "off", "the shipped config must default the refiner off"
    assert services.config.refiner.mode == "off", "the fixture mirrors the shipped default"
    engine, fresh = _engine_with(services, FakeGateway())
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.INTAKE
    await engine.advance(state, emit=_noop)
    assert state.phase is not Phase.REFINE
    assert not any(step.startswith("refiner_") for _role, step in fresh.gateway.calls)


async def test_open_question_draft_is_never_deduped_away(services):
    """Q4 / task 1.3: the ``has_similar`` dedupe guard never drops an OPEN- row. An open-question
    draft whose body resembles an existing ledger row still mints (design Decision 8)."""
    engine, fresh = _engine_with(services, FakeGateway())
    state = fresh.store.create_session(brief=BRIEF)
    # The readiness gap "desired_outcome" mints an OPEN- draft with exactly this body; seed an
    # existing row onto it so the guard would match, proving the OPEN- exemption is what saves it.
    state.ledger.append(LedgerItem(id="FACT-900", kind="fact", body="desired_outcome"))
    assert state.has_similar("desired_outcome"), "precondition: the draft body resembles the seeded row"
    brief = IdeaBrief(title="t", claims=[])  # no confirmed claims -> every readiness field is a gap
    engine._refine_handoff(state, brief)
    minted = [row for row in state.ledger if row.kind == "open_question"]
    assert any(row.body == "desired_outcome" and row.id for row in minted), (
        "an OPEN- draft resembling an existing row must still mint (exempt from has_similar)"
    )


async def test_handoff_minting_never_mutates_existing_rows(services):
    """Q4 / task 1.4: handoff minting only appends. Pre-existing rows keep their id, kind, body and
    provenance exactly (design Decision 8)."""
    engine, fresh = _engine_with(services, FakeGateway())
    state = fresh.store.create_session(brief=BRIEF)
    baseline = [
        LedgerItem(id="FACT-900", kind="fact", body="Claims arrive by email today.", provenance="said"),
        LedgerItem(id="ASSUMPTION-900", kind="assumption", body="Brokers adopt it gradually.", provenance="confirmed"),
    ]
    state.ledger.extend(baseline)
    before = [(row.id, row.kind, row.body, row.provenance) for row in state.ledger]
    brief = IdeaBrief(
        title="t",
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="A different problem statement.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            )
        ],
    )
    engine._refine_handoff(state, brief)
    after = [(row.id, row.kind, row.body, row.provenance) for row in state.ledger[: len(baseline)]]
    assert after == before, "pre-existing rows must be untouched by handoff minting"
    assert len(state.ledger) > len(baseline), "minting appended new rows"


# -- 5.1/5.2/5.3 mode tuning: the auto-mode readiness notice (harden-idea-refiner) ----------------


async def test_auto_ready_brief_shows_the_notice_and_proceeds_without_blocking(services):
    """Task 5.1 / spec scenarios "A ready brief can skip to the interview" + "The notice path skips
    the gate and the critics": under auto a ready brief gets the non-blocking notice, the handoff,
    and the interview — no gate, no critics, no blocking question, and the brief travels."""
    services.config.refiner.mode = "auto"
    gateway = _RefinerGateway({"refiner_triage": READY_TRIAGE_REPLY})
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    events: list[tuple] = []

    async def _capture(event_type, payload=None):
        events.append((event_type, payload or {}))

    await engine._step_refine(state, _capture)

    # the notice was shown (SESSION event carrying the i18n text) and nothing blocks on it
    notices = [p for t, p in events if t == EventType.SESSION and p.get("event") == "readiness_notice"]
    assert len(notices) == 1, "the auto-mode readiness notice is shown exactly once"
    assert "refine anyway" in notices[0]["message"], "the notice carries the refine-anyway control wording"
    assert not [q for q in state.questions if q.purpose == "refine"], "the notice never waits for an answer"
    assert state.phase is Phase.INTERVIEW, "the session proceeds to the interview"
    # the marker is stamped (the triage turn) — a resumed session does not re-notify
    wire = IdeaBriefWire.model_validate(state.idea_brief)
    assert wire.readiness_notice_turn == 0
    # the notice path runs no gate and no critics: triage is the only refiner call
    refiner_steps = {step for _role, step in gateway.calls}
    assert refiner_steps == {"refiner_triage"}
    # the brief travels: minted rows + verify seeds + persisted files
    assert state.ledger, "confirmed claims mint rows on the notice path"
    assert any(s.why.startswith("verify:") for s in state.subjects), "inferred claims seed verify"
    out_dir = services.config.out_dir(state.session_id)
    assert (out_dir / "idea_brief.json").exists() and (out_dir / "idea_brief.md").exists()


async def test_refine_anyway_re_enters_the_refiner_keeping_confirmed_ground(services):
    """Task 5.2 / spec scenario "Invoking refine-anyway re-enters the refiner": the trigger phrase
    re-enters REFINE without re-notice; the dialogue runs and the confirmed ground stays."""
    services.config.refiner.mode = "auto"
    gateway = _RefinerGateway(
        {
            "refiner_triage": READY_TRIAGE_REPLY,
            "refiner_dialogue": {"question": "Tell me about the current process."},
        }
    )
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    events: list[tuple] = []

    async def _capture(event_type, payload=None):
        events.append((event_type, payload or {}))

    await engine._step_refine(state, _capture)
    assert state.phase is Phase.INTERVIEW

    # The stakeholder answers an interview question with the trigger phrase: re-entry, no second notice.
    interview_q = QuestionState(id=1, subject="current_process", text="How does it work today?", purpose="agenda")
    state.questions.append(interview_q)
    await engine._record_answer(state, 1, answer="Actually, let me refine.", answer_source="human", emit=_capture)
    assert state.phase is Phase.REFINE, "the trigger phrase re-enters the refiner"
    notices = [p for t, p in events if t == EventType.SESSION and p.get("event") == "readiness_notice"]
    assert len(notices) == 1, "re-entry does not re-notify"

    # The re-entry dialogue runs (current_process is a gap) and keeps the confirmed ground.
    await engine._step_refine(state, _capture)
    refine_questions = [q for q in state.questions if q.purpose == "refine"]
    assert refine_questions, "the re-entry dialogue asks its gap questions"
    assert refine_questions[0].subject == "current_process"
    brief = wire_to_brief(IdeaBriefWire.model_validate(state.idea_brief))
    confirmed = {c.field for c in brief.claims if c.status == "confirmed"}
    assert {"problem", "actors", "desired_outcome", "scope_in"} <= confirmed, "confirmed ground kept"


async def test_the_edge_without_a_pending_marker_does_not_re_enter(services):
    """Task 5.2 caller enforcement: the INTERVIEW->REFINE edge is honored only with a pending
    notice marker — without one the trigger phrase is an ordinary answer and the phase stands."""
    services.config.refiner.mode = "auto"
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    # A brief that never noticed (the auto + gap path, or a pre-change checkpoint): no marker.
    state.idea_brief = _stored_brief(
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Claims arrive by email.",
                status="confirmed",
                proposed_by="user",
                source_turns=[0],
            )
        ],
        hypothesis="Brokers want one place.",
    )
    state.phase = Phase.INTERVIEW
    interview_q = QuestionState(id=1, subject="problem", text="Tell me more about the problem.", purpose="agenda")
    state.questions.append(interview_q)

    await engine._record_answer(state, 1, answer="Actually, let me refine.", answer_source="human", emit=_noop)

    assert state.phase is Phase.INTERVIEW, "no pending marker -> the edge is not honored"


def test_reentry_handoff_reconciles_seeds_and_consumes_the_marker(services):
    """Task 5.2 / spec scenario "Re-entry does not double-seed the handoff": the second pass's
    verify/agenda seeds are reconciled against the first pass's (no duplicates), the ledger rows
    keep the dedupe guard, and the pending marker is consumed (refine-anyway is one-shot)."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    brief = wire_to_brief(
        IdeaBriefWire.model_validate(
            _stored_brief(
                claims=[
                    Claim(
                        id="c1",
                        field="problem",
                        text="Claims arrive by email.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(
                        id="c2",
                        field="actors",
                        text="Brokers and tenants.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(
                        id="c3",
                        field="desired_outcome",
                        text="Fewer lost claims.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(
                        id="c4",
                        field="scope_in",
                        text="Submission and tracking.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(
                        id="c5",
                        field="success_measures",
                        text="Cycle time down.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(id="c6", field="current_process", text="Everything is email.", status="inferred"),
                ],
                hypothesis="Brokers want one place.",
            )
        )
    )
    brief.readiness_notice_turn = 0  # the notice was shown; the marker is pending

    engine._refine_handoff(state, brief)  # first pass (the notice path)
    first_seeds = [(s.name, s.why) for s in state.subjects]
    first_rows = len(state.ledger)
    assert first_seeds, "the first pass seeds verify"
    assert first_rows > 0

    engine._refine_handoff(state, brief, reentry=True)  # second pass (the re-entry handoff)
    second_seeds = [(s.name, s.why) for s in state.subjects]
    assert second_seeds == first_seeds, "the second pass reconciles, not appends blind"
    assert len(state.ledger) == first_rows, "the ledger rows keep the dedupe guard"
    assert brief.readiness_notice_turn is None, "the re-entry handoff consumes the marker"


def test_reentry_handoff_retires_a_gate_grounded_verify_subject(services):
    """harden-idea-refiner-verify-addressing task 2.1 (C3): a first-pass verify subject whose claim
    the gate correction grounded (content match) is retired at the re-entry handoff."""
    engine, fresh = _engine_with(services, _RefinerGateway({}))
    state = fresh.store.create_session(brief=BRIEF)
    brief = wire_to_brief(
        IdeaBriefWire.model_validate(
            _stored_brief(
                claims=[
                    Claim(
                        id="c1",
                        field="problem",
                        text="Claims arrive by email.",
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[0],
                    ),
                    Claim(id="c2", field="current_process", text="Everything is email.", status="inferred"),
                ],
                hypothesis="Brokers want one place.",
            )
        )
    )
    engine._refine_handoff(state, brief)  # first pass (the notice path)
    assert any(s.why == "verify: Everything is email." for s in state.subjects)

    # The hypothesis-gate correction grounds the inferred claim by content match.
    extracted = [
        Claim(
            id="c1",
            field="current_process",
            text="Everything is email",
            status="confirmed",
            proposed_by="user",
            source_turns=[9],
        ),
    ]
    idea_refiner.merge_gate_claims(brief, extracted, gate_turn=9)
    brief.hypothesis_confirmed_turn = 9
    engine._refine_handoff(state, brief, reentry=True)  # the re-entry handoff

    whys = [s.why for s in state.subjects]
    assert "verify: Everything is email." not in whys, "the gate-grounded subject is retired at the re-entry handoff"
    assert "c2" not in [c.id for c in idea_refiner.build_handoff_block(brief)["verify"]]


async def test_notice_path_gate_correction_retires_the_grounded_subject_and_keeps_the_sibling(services):
    """harden-idea-refiner-verify-addressing task 3.1 (the shared reachability test for C2 + C3):
    the notice-path handoff seeds verify subjects; a gate correction grounds one claim by content
    match (C2); the re-entry handoff retires the grounded subject (C3); an unaddressed sibling
    remains a verify subject and is not double-seeded."""
    services.config.refiner.mode = "auto"
    triage = {
        "title": "Claims portal",
        "hypothesis": "Brokers want one place to submit and track claims.",
        "claims": [
            {"id": "c1", "field": "problem", "text": "Claims arrive by email today.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Brokers and tenants.", "status": "confirmed"},
            {"id": "c3", "field": "desired_outcome", "text": "Fewer lost claims.", "status": "confirmed"},
            {"id": "c4", "field": "scope_in", "text": "Submission and tracking.", "status": "confirmed"},
            {"id": "c5", "field": "success_measures", "text": "Cycle time down.", "status": "confirmed"},
            {"id": "c6", "field": "current_process", "text": "Everything is email.", "status": "inferred"},
            {"id": "c7", "field": "risks", "text": "Adoption may lag.", "status": "inferred"},
        ],
    }
    gateway = _RefinerGateway(
        {
            "refiner_triage": triage,
            "refiner_dialogue": {"question": "Tell me about the current process."},
            "refiner_gate_extraction": {
                "title": "Claims portal",
                "hypothesis": "Everything is email.",
                "claims": [
                    {"id": "c1", "field": "current_process", "text": "Everything is email.", "status": "confirmed"},
                ],
            },
        }
    )
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    events: list[tuple] = []

    async def _capture(event_type, payload=None):
        events.append((event_type, payload or {}))

    # Step 1 — notice path: triage -> notice -> first-pass handoff seeds both verify subjects.
    await engine._step_refine(state, _capture)
    assert state.phase is Phase.INTERVIEW
    whys = [s.why for s in state.subjects]
    assert "verify: Everything is email." in whys
    assert "verify: Adoption may lag." in whys

    # Step 2 — an interview answer carrying the trigger phrase re-enters the refiner.
    state.questions.append(
        QuestionState(id=1, subject="current_process", text="How does it work today?", purpose="agenda")
    )
    state.question_seq = 1  # the appended question took id 1; the engine's next id is 2
    await engine._record_answer(state, 1, answer="Actually, let me refine.", answer_source="human", emit=_capture)
    assert state.phase is Phase.REFINE

    # Step 3 — the re-entry dialogue asks its gap question; the stakeholder skips it.
    await engine._step_refine(state, _capture)
    dialogue_q = [q for q in state.questions if q.purpose == "refine"][-1]
    assert dialogue_q.subject == "current_process"
    await engine._record_answer(state, dialogue_q.id, answer="skip", answer_source="human", emit=_capture)
    assert state.phase is Phase.REFINE

    # Step 4 — the hypothesis gate asks; a near-identical correction grounds the inferred claim.
    await engine._step_refine(state, _capture)
    gate_q = [q for q in state.questions if q.purpose == "refine"][-1]
    assert gate_q.subject == "hypothesis"
    await engine._record_answer(state, gate_q.id, answer="Everything is email.", answer_source="human", emit=_capture)

    # Step 5 — the re-entry handoff (after the one critic round) retires the grounded subject.
    await engine._step_refine(state, _capture)
    assert state.phase is Phase.INTERVIEW
    whys = [s.why for s in state.subjects]
    assert "verify: Everything is email." not in whys, "the gate-grounded subject is retired at the re-entry handoff"
    assert "verify: Adoption may lag." in whys, "the unaddressed sibling still seeds verify"
    assert whys.count("verify: Adoption may lag.") == 1, "the sibling is not double-seeded"


async def test_always_mode_ready_brief_shows_no_notice_and_runs_the_dialogue(services):
    """Task 5.3 / spec scenario "Always mode shows no notice": under always the notice is
    suppressed and the dialogue proceeds — even for a ready brief."""
    services.config.refiner.mode = "always"
    gateway = _RefinerGateway(
        {
            "refiner_triage": READY_TRIAGE_REPLY,
            "refiner_dialogue": {"question": "What does the current process look like?"},
        }
    )
    engine, fresh = _engine_with(services, gateway)
    state = fresh.store.create_session(brief=BRIEF)
    state.phase = Phase.REFINE
    events: list[tuple] = []

    async def _capture(event_type, payload=None):
        events.append((event_type, payload or {}))

    await engine._step_refine(state, _capture)

    notices = [p for t, p in events if t == EventType.SESSION and p.get("event") == "readiness_notice"]
    assert not notices, "always mode shows no notice"
    wire = IdeaBriefWire.model_validate(state.idea_brief)
    assert wire.readiness_notice_turn is None, "no marker is stamped under always"
    # the dialogue proceeds: the gap field is asked (current_process carries only an inferred claim)
    refine_questions = [q for q in state.questions if q.purpose == "refine"]
    assert refine_questions and refine_questions[0].subject == "current_process"
    assert state.phase is Phase.REFINE, "the dialogue is still running — no handoff yet"

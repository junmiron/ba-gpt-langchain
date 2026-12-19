"""Tests for the idea-refiner orchestration module ``ba_agent.idea_refiner`` (OpenSpec change
add-idea-refiner-dialogue, task group 3).

These exercise the pure/stateless orchestration functions — triage, the code-owned question policy,
the hypothesis-gate predicate, the one-round objection loop and the handoff — against a stub model
gateway. The turn-by-turn state machine (``_step_refine``, the question cap, skip, the awaiting
loop) is task group 4 and is tested with the workflow integration; here we pin the module
contract: provenance is stamped in code (owner D1), the target field is chosen by code, only
confirmed claims mint ledger rows, and the brief is data the code policy ignores.
"""

import json

from ba_agent.idea_brief import Claim, IdeaBrief, IdeaBriefWire, Objection, wire_to_brief
from ba_agent.idea_refiner import (
    FIELD_PRIORITY,
    build_handoff_block,
    changed_materially,
    extract_gate_claims,
    gap_fields,
    hypothesis_baseline,
    merge_gate_claims,
    mint_handoff_rows,
    persist_brief,
    phrase_question,
    propose_hypothesis,
    run_objection_round,
    texts_match_high_confidence,
    triage,
)
from ba_agent.models import StructuredResult

# --------------------------------------------------------------------------- helpers


def _brief(claims=None, hypothesis="H", title="T", objections=None):
    """Build an ``IdeaBrief`` for tests (mirrors the R3 test helper).

    Claims are given as dicts; provenance is stamped the way the engine stamps it — a confirmed
    claim is user-stated and carries its source turn, an inferred/unknown claim is model-proposed
    with no user turn (owner D1).
    """
    built = []
    for c in claims or []:
        status = c.get("status", "confirmed")
        built.append(
            Claim(
                id=c["id"],
                field=c["field"],
                text=c["text"],
                status=status,
                proposed_by=c.get("proposed_by", "user" if status == "confirmed" else "model"),
                source_turns=c.get("source_turns", [1] if status == "confirmed" else []),
                text_clipped=c.get("text_clipped", False),
                original_len=c.get("original_len"),
            )
        )
    return IdeaBrief(
        title=title,
        language="en",
        claims=built,
        hypothesis=hypothesis,
        objections=[Objection(**o) if isinstance(o, dict) else o for o in (objections or [])],
    )


class _StubGateway:
    """Scripts ``structured()`` replies keyed by step; records prompts/calls/usage and in-flight.

    Mirrors the R3 ``_StubGateway``: an absent step yields a degraded result, a ``StructuredResult``
    reply is returned verbatim, and a dict reply is constructed into the request's schema.
    """

    def __init__(self, replies: dict, tokens_per_call=(10, 5)):
        self.replies = replies
        self.tokens_per_call = tokens_per_call
        self.calls: list[tuple[str, str]] = []
        self.prompts: list[tuple[str, str, str, str]] = []
        self.usage = {"tokens_in": 0, "tokens_out": 0}
        self.in_flight = 0
        self.max_in_flight = 0

    async def structured(self, schema, *, system_prompt="", user_prompt="", role="", step="", **kwargs):
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            self.calls.append((role, step))
            self.prompts.append((role, step, system_prompt, user_prompt))
            tin, tout = self.tokens_per_call
            self.usage["tokens_in"] += tin
            self.usage["tokens_out"] += tout
            reply = self.replies.get(step)
            if reply is None:
                return StructuredResult(parsed=None, degraded=True, latency_ms=1, attempts=1)
            if isinstance(reply, StructuredResult):
                return reply
            return StructuredResult(parsed=schema(**reply), degraded=False, latency_ms=1, attempts=1)
        finally:
            self.in_flight -= 1

    def system_for(self, step: str) -> str:
        return next(p[2] for p in self.prompts if p[1] == step)


# --------------------------------------------------------------------------- 3.1 triage


async def test_triage_stamps_provenance_on_confirmed_and_inferred():
    gw = _StubGateway(
        {
            "refiner_triage": {
                "title": "Rental ledger",
                "hypothesis": "A landlord wants one record.",
                "claims": [
                    {"id": "c1", "field": "problem", "text": "Rent is tracked in spreadsheets.", "status": "confirmed"},
                    {"id": "c2", "field": "actors", "text": "The landlord and tenants.", "status": "inferred"},
                ],
            }
        }
    )
    brief = await triage(gw, "I track rent in sheets", source_turn=1, language="en")

    assert brief.title == "Rental ledger"
    assert brief.hypothesis == "A landlord wants one record."
    assert brief.language == "en"
    by_id = {c.id: c for c in brief.claims}
    # confirmed -> user-stated, carries its source turn (owner D1)
    assert by_id["c1"].status == "confirmed"
    assert by_id["c1"].proposed_by == "user"
    assert by_id["c1"].source_turns == [1]
    # inferred -> model-proposed, no user turn
    assert by_id["c2"].status == "inferred"
    assert by_id["c2"].proposed_by == "model"
    assert by_id["c2"].source_turns == []


async def test_triage_skips_hallucinated_field_or_status():
    gw = _StubGateway(
        {
            "refiner_triage": {
                "title": "T",
                "hypothesis": "H",
                "claims": [
                    {"id": "c1", "field": "problem", "text": "Real.", "status": "confirmed"},
                    {"id": "c2", "field": "not_a_field", "text": "Bogus.", "status": "confirmed"},
                    {"id": "c3", "field": "actors", "text": "Bad status.", "status": "maybe"},
                ],
            }
        }
    )
    brief = await triage(gw, "idea", source_turn=1)
    # only the fully-valid claim survives; the pass does not crash on bad tokens
    assert [c.id for c in brief.claims] == ["c1"]


async def test_triage_degraded_returns_empty_brief():
    gw = _StubGateway({})  # no triage reply -> degraded
    brief = await triage(gw, "idea", source_turn=1, language="en")
    assert brief.claims == []
    assert brief.hypothesis is None
    assert brief.title == "Idea brief"


async def test_triage_clips_a_verbose_model_claim():
    """A triage model can return a claim past the IR Text cap. TriageClaimWire.text is unbounded
    (str), so the overflow reaches ``Claim(text=...)`` — it must be clipped to the cap, not crash
    the triage pass (same class as the live leg's refiner-answer crash)."""
    verbose = "Brokers describe every claim by email and phone. " * 30
    assert len(verbose) > 400
    gw = _StubGateway(
        {
            "refiner_triage": {
                "title": "T",
                "hypothesis": "H",
                "claims": [{"id": "c1", "field": "problem", "text": verbose, "status": "inferred"}],
            }
        }
    )
    brief = await triage(gw, "idea", source_turn=1, language="en")
    assert len(brief.claims) == 1
    claim = brief.claims[0]
    assert len(claim.text) <= 400, "a verbose triage claim must be clipped to the IR Text cap"
    # task 2.2: the clip is marked, never silent (spec scenario "A clipped claim carries its mark")
    assert claim.text_clipped is True
    assert claim.original_len == len(verbose)


async def test_triage_marks_a_clipped_title_and_hypothesis():
    """Task 2.2: the title's only clip site is triage, and the triage hypothesis clip must carry
    its mark too (spec scenarios "A clipped title carries its mark" / "A clipped hypothesis
    carries its mark")."""
    verbose_title = "A very long title that keeps going and going. " * 20
    verbose_hypothesis = "A very long hypothesis that keeps going and going. " * 20
    assert len(verbose_title) > 400
    assert len(verbose_hypothesis) > 400
    gw = _StubGateway(
        {
            "refiner_triage": {
                "title": verbose_title,
                "hypothesis": verbose_hypothesis,
                "claims": [],
            }
        }
    )
    brief = await triage(gw, "idea", source_turn=1)
    # triage strips before clipping, so the mark records the stripped length
    assert brief.title_clipped is True
    assert brief.title_original_len == len(verbose_title.strip())
    assert len(brief.title) <= 400
    assert brief.hypothesis is not None
    assert brief.hypothesis_clipped is True
    assert brief.hypothesis_original_len == len(verbose_hypothesis.strip())
    assert len(brief.hypothesis) <= 400


# --------------------------------------------------------------------------- 3.2 question policy


def test_gap_fields_follow_code_priority_and_reach_beyond_readiness():
    brief = _brief([{"id": "c1", "field": "problem", "text": "P", "status": "confirmed"}])
    gaps = gap_fields(brief)
    # problem is confirmed -> not a gap; the rest follow the fixed priority order (a list)
    assert "problem" not in gaps
    assert gaps == [f for f in FIELD_PRIORITY if f != "problem"]
    # decoupled from readiness(): current_process and scope_out stay reachable
    assert "current_process" in gaps
    assert "scope_out" in gaps


async def test_phrase_question_uses_the_code_chosen_field():
    brief = _brief([{"id": "c1", "field": "problem", "text": "P", "status": "confirmed"}])
    gw = _StubGateway({"refiner_question": {"question": "Who feels the problem most?"}})
    question = await phrase_question(gw, brief, "actors", language="en")
    assert question == "Who feels the problem most?"
    # the field is code-owned and reaches the prompt; the model only phrases
    assert "actors" in gw.system_for("refiner_question")


async def test_phrase_question_degraded_returns_empty():
    brief = _brief([])
    gw = _StubGateway({})  # no question reply -> degraded
    assert await phrase_question(gw, brief, "problem") == ""


# --------------------------------------------------------------------------- 3.3 hypothesis gate


def test_changed_materially_detects_status_change():
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "P", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "A", "status": "inferred"},
        ]
    )
    baseline = hypothesis_baseline(brief)
    assert changed_materially(brief, baseline) is False

    # a claim status changed since the baseline
    brief.claims[1].status = "confirmed"
    brief.claims[1].source_turns = [2]
    assert changed_materially(brief, baseline) is True


def test_changed_materially_detects_objection_growth():
    brief = _brief([{"id": "c1", "field": "problem", "text": "P", "status": "confirmed"}])
    baseline = hypothesis_baseline(brief)
    brief.objections.append(
        Objection(
            lens="need",
            claim_ids=["c1"],
            objection="o",
            counter_argument="c",
            question_for_user="q",
            severity="major",
        )
    )
    assert changed_materially(brief, baseline) is True


async def test_propose_hypothesis_uses_dialogue_and_falls_back_when_degraded():
    brief = _brief([], hypothesis="Original hypothesis")
    gw = _StubGateway({"refiner_hypothesis": {"hypothesis": "Refined hypothesis."}})
    assert await propose_hypothesis(gw, brief) == "Refined hypothesis."

    gw_degraded = _StubGateway({})  # no reply -> degraded -> falls back to the brief's hypothesis
    assert await propose_hypothesis(gw_degraded, brief) == "Original hypothesis"


async def test_propose_hypothesis_clips_a_verbose_model_hypothesis():
    """The hypothesis gate's model proposal can run past the IR Text cap; propose_hypothesis must
    clip it so ``brief.hypothesis = ...`` + ``brief_to_wire`` cannot error the session."""
    brief = _brief([], hypothesis="Original")
    verbose = "A very long model hypothesis that keeps going. " * 30
    assert len(verbose) > 400
    gw = _StubGateway({"refiner_hypothesis": {"hypothesis": verbose}})
    result = await propose_hypothesis(gw, brief)
    assert len(result) <= 400, "a verbose proposed hypothesis must be clipped to the IR Text cap"
    # task 2.2: the mark rides the brief that holds the text (design Decision 1);
    # propose_hypothesis strips before clipping, so the mark records the stripped length
    assert brief.hypothesis_clipped is True
    assert brief.hypothesis_original_len == len(verbose.strip())


async def test_extract_gate_claims_stamps_the_gate_turn_as_source():
    """Task 4.2 (design Decision 3): the gate correction goes through the normal extraction path —
    provenance is stamped in code exactly like triage: an extracted confirmed claim carries the
    gate turn as its source turn, an inferred one carries none."""
    gw = _StubGateway(
        {
            "refiner_gate_extraction": {
                "title": "T",
                "hypothesis": "",
                "claims": [
                    {"id": "c1", "field": "actors", "text": "Brokers and notaries.", "status": "confirmed"},
                    {"id": "c2", "field": "success_measures", "text": "Fewer lost claims.", "status": "inferred"},
                ],
            }
        }
    )
    claims, degraded = await extract_gate_claims(gw, "The actors are brokers and notaries.", source_turn=9)
    assert degraded is False
    confirmed = next(c for c in claims if c.status == "confirmed")
    assert confirmed.field == "actors"
    assert confirmed.source_turns == [9], "the gate turn is the source of the extracted confirmed claim"
    inferred = next(c for c in claims if c.status == "inferred")
    assert inferred.source_turns == [], "an inferred extraction carries no user turn (owner D1)"


async def test_extract_gate_claims_degrades_without_claims():
    """A degraded extraction call yields no claims and the degraded flag — the caller degrades to
    summary replacement (design Risks), not a crash."""
    gw = _StubGateway({})  # unscripted step -> degraded
    claims, degraded = await extract_gate_claims(gw, "any correction", source_turn=9)
    assert degraded is True
    assert claims == []


def test_merge_gate_claims_renumbers_and_marks_addressed_inferred():
    """Task 4.2 (design Decision 3; C2 rework harden-idea-refiner-verify-addressing): merged claims
    get fresh ids (the extraction pass numbers from c1); an inferred claim whose text the extracted
    confirmed claim matches at high confidence is *addressed* — the gate turn stamps onto its source
    turns — while an unaddressed inferred claim stays untouched."""
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Rent lives in spreadsheets.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Brokers feel it most.", "status": "inferred"},
            {"id": "c3", "field": "current_process", "text": "Everything is email.", "status": "inferred"},
        ]
    )
    extracted = [
        Claim(
            id="c1",
            field="actors",
            text="Brokers feel it most",
            status="confirmed",
            proposed_by="user",
            source_turns=[9],
        ),
        Claim(id="c2", field="success_measures", text="Fewer lost claims.", status="inferred"),
    ]
    merge_gate_claims(brief, extracted, gate_turn=9)

    ids = [c.id for c in brief.claims]
    assert len(ids) == len(set(ids)) == 5, "every merged claim carries a fresh, unique id"
    by_id = {c.id: c for c in brief.claims}
    addressed = by_id["c2"]
    assert addressed.status == "inferred", "the addressed inferred claim keeps its inferred status"
    assert addressed.source_turns == [9], "the gate turn is the addressing marker"
    unaddressed = by_id["c3"]
    assert unaddressed.status == "inferred"
    assert unaddressed.source_turns == [], "an unaddressed inferred claim stays untouched"
    merged_confirmed = by_id["c4"]
    assert merged_confirmed.field == "actors"
    assert merged_confirmed.source_turns == [9]
    merged_inferred = by_id["c5"]
    assert merged_inferred.field == "success_measures"
    assert merged_inferred.source_turns == []


def test_handoff_verify_excludes_gate_addressed_claims():
    """Task 4.2 (design Decision 3): the handoff's verify channel excludes inferred claims whose
    source turns carry the gate turn — gate-grounded content is never re-probed — while unaddressed
    inferred claims still seed verify."""
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Rent lives in spreadsheets.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Brokers feel it most.", "status": "inferred", "source_turns": [9]},
            {"id": "c3", "field": "current_process", "text": "Everything is email.", "status": "inferred"},
        ]
    )
    brief.hypothesis_confirmed_turn = 9
    block = build_handoff_block(brief)
    verify_ids = [c.id for c in block["verify"]]
    assert "c2" not in verify_ids, "gate-addressed content is never re-probed"
    assert "c3" in verify_ids, "an unaddressed inferred claim still seeds verify"
    # no gate turn stamped -> nothing is excluded (the pre-change behaviour stands)
    brief2 = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Rent lives in spreadsheets.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Brokers feel it most.", "status": "inferred", "source_turns": [9]},
        ]
    )
    assert [c.id for c in build_handoff_block(brief2)["verify"]] == ["c2"]


def test_merge_gate_claims_leaves_a_same_field_sibling_unaddressed():
    """harden-idea-refiner-verify-addressing task 1.2 (C2 owner ruling, option b): addressing matches
    by content, not by field — the correction grounds the inferred claim it matches at high
    confidence; a sibling on the same field that does not match stays unaddressed and in verify."""
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Rent lives in spreadsheets.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Brokers feel it most.", "status": "inferred"},
            {"id": "c3", "field": "actors", "text": "Notaries handle the filings.", "status": "inferred"},
        ]
    )
    extracted = [
        Claim(
            id="c1",
            field="actors",
            text="Brokers feel it most",
            status="confirmed",
            proposed_by="user",
            source_turns=[9],
        ),
    ]
    merge_gate_claims(brief, extracted, gate_turn=9)
    by_id = {c.id: c for c in brief.claims}
    assert by_id["c2"].source_turns == [9], "the near-identical correction addresses c2"
    assert by_id["c3"].source_turns == [], "the unmatched same-field sibling is never stamped"
    brief.hypothesis_confirmed_turn = 9
    verify_ids = [c.id for c in build_handoff_block(brief)["verify"]]
    assert "c2" not in verify_ids, "the addressed claim is excluded from verify"
    assert "c3" in verify_ids, "the unaddressed sibling stays in verify"


def test_merge_gate_claims_does_not_address_a_paraphrase():
    """harden-idea-refiner-verify-addressing task 1.2 (C2 owner ruling): the threshold is not
    loosened for paraphrases — a paraphrase below 0.85 leaves the inferred claim unaddressed, in
    verify (the safe direction: a missed address repeats a question instead of losing a probe)."""
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Rent lives in spreadsheets.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Brokers feel it most.", "status": "inferred"},
        ]
    )
    extracted = [
        Claim(
            id="c1",
            field="actors",
            text="Brokers are the ones who feel it the most.",
            status="confirmed",
            proposed_by="user",
            source_turns=[9],
        ),
    ]
    assert texts_match_high_confidence("Brokers feel it most.", extracted[0].text) is False
    merge_gate_claims(brief, extracted, gate_turn=9)
    by_id = {c.id: c for c in brief.claims}
    assert by_id["c2"].source_turns == [], "a paraphrase below the threshold addresses nothing"
    brief.hypothesis_confirmed_turn = 9
    assert [c.id for c in build_handoff_block(brief)["verify"]] == ["c2"], "the paraphrase stays in verify"


# --------------------------------------------------------------------------- 3.4 objection loop


async def test_run_objection_round_runs_critics_sequentially_and_records_objections():
    brief = _brief([{"id": "c1", "field": "problem", "text": "P", "status": "confirmed"}])
    gw = _StubGateway(
        {
            "refiner_need": {
                "objections": [
                    {
                        "lens": "need",
                        "claim_ids": ["c1"],
                        "objection": "Is the problem real?",
                        "counter_argument": "It may be a workaround.",
                        "question_for_user": "Who feels it most?",
                        "severity": "major",
                    }
                ],
            }
        }
    )
    result = await run_objection_round(brief, gw, lenses=("need",))
    assert [o.lens for o in result.surfaced] == ["need"]
    # the R3 contract: the passed brief is mutated with the accepted objections
    assert len(brief.objections) == 1
    assert brief.objections[0].lens == "need"
    # owner D3: critics run sequentially, never in parallel
    assert gw.max_in_flight == 1


# --------------------------------------------------------------------------- 3.5 handoff


def test_build_handoff_block_partitions_given_verify_and_agenda():
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Confirmed problem.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Inferred actors.", "status": "inferred"},
        ]
    )
    block = build_handoff_block(brief)
    # given = confirmed claims (mint rows, ride known_facts)
    assert [c.id for c in block["given"]] == ["c1"]
    # verify = inferred claims (subject-channel probes, never known_facts per D5.4)
    assert [c.id for c in block["verify"]] == ["c2"]
    # agenda = unknown required fields from readiness() (actors/desired_outcome/scope_in unconfirmed)
    assert "actors" in block["agenda_fields"]
    assert "desired_outcome" in block["agenda_fields"]


def test_a_clipped_confirmed_claim_goes_to_verify_instead_of_minting():
    """Task 3.1 (option B, owner ruling 2026-12-18): a clipped confirmed claim does not mint a
    confirmed ledger row; it joins the verify subjects instead (scenario "A clipped confirmed
    claim produces no confirmed row and appears as a verify subject")."""
    brief = _brief(
        [
            {
                "id": "c1",
                "field": "problem",
                "text": "Confirmed problem with clipped tail.",
                "status": "confirmed",
                "text_clipped": True,
                "original_len": 520,
            },
            {"id": "c2", "field": "actors", "text": "Confirmed actors.", "status": "confirmed"},
        ]
    )
    block = build_handoff_block(brief)
    assert "c1" in [c.id for c in block["verify"]], "a clipped confirmed claim is a verify subject"
    assert "c1" not in [c.id for c in block["given"]], "a clipped confirmed claim is not settled ground"
    rows = mint_handoff_rows(brief)
    fact_bodies = [r.body for r in rows if r.kind == "fact"]
    assert brief.claims[0].text not in fact_bodies, "a clipped confirmed claim mints no ledger row"
    assert "Confirmed actors." in fact_bodies


def test_build_handoff_block_orders_objections_by_severity():
    brief = _brief(
        [{"id": "c1", "field": "problem", "text": "P", "status": "confirmed"}],
        objections=[
            {
                "lens": "scope",
                "claim_ids": ["c1"],
                "objection": "minor one",
                "counter_argument": "c",
                "question_for_user": "q",
                "severity": "minor",
            },
            {
                "lens": "need",
                "claim_ids": ["c1"],
                "objection": "blocking one",
                "counter_argument": "c",
                "question_for_user": "q",
                "severity": "blocking",
            },
        ],
    )
    block = build_handoff_block(brief)
    # the IR has no resolution flag, so every carried objection seeds the interview, highest first
    severities = [o.severity for o in block["agenda_objections"]]
    assert severities == ["blocking", "minor"]


def test_mint_handoff_rows_only_confirmed_claims_mint_kind_rows():
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Confirmed problem.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Inferred actors.", "status": "inferred"},
        ]
    )
    rows = mint_handoff_rows(brief)
    fact_rows = [r for r in rows if r.kind == "fact"]
    open_rows = [r for r in rows if r.kind == "open_question"]
    # only the confirmed problem claim mints a kind row; inferred actors never mints one (owner D1)
    assert len(fact_rows) == 1
    assert "Confirmed problem." in fact_rows[0].body
    # the unconfirmed required fields (actors, desired_outcome, scope_in) + the compound gap mint OPEN- drafts
    assert len(open_rows) == 4
    assert all(r.id == "" for r in rows)  # issuance is the session register's job (design Decision 8)


def test_persist_brief_writes_reloadable_json_and_markdown(tmp_path):
    brief = _brief(
        [
            {"id": "c1", "field": "problem", "text": "Rent lives in spreadsheets.", "status": "confirmed"},
            {"id": "c2", "field": "actors", "text": "Landlord and tenants.", "status": "inferred"},
        ],
        hypothesis="One record for the rental.",
    )
    out_dir = tmp_path / "session-outputs"
    json_path, md_path = persist_brief(brief, out_dir)

    assert json_path.name == "idea_brief.json"
    assert md_path.name == "idea_brief.md"
    assert json_path.exists() and md_path.exists()

    # the JSON is the list-with-id wire schema and reloads without re-running triage
    data = json.loads(json_path.read_text(encoding="utf-8"))
    reloaded = wire_to_brief(IdeaBriefWire(**data))
    assert reloaded.title == brief.title
    assert [c.id for c in reloaded.claims] == ["c1", "c2"]
    assert reloaded.hypothesis == brief.hypothesis

    md = md_path.read_text(encoding="utf-8")
    assert "Rent lives in spreadsheets." in md
    assert "One record for the rental." in md


def test_persist_brief_records_the_clip_count_and_visible_marks(tmp_path):
    """Tasks 2.4/2.5 (spec scenarios "The clip count is recorded" + the mark scenarios): the
    rendered document shows the clip mark beside the clipped text — outside the bounded text —
    and the derived clip count as a metric line; idea_brief.json stays strictly wire (no counter
    key), the marks being the single machine-readable source (design Decision 1)."""
    brief = IdeaBrief(
        title="T" * 399,
        title_clipped=True,
        title_original_len=520,
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="P" * 399,
                status="confirmed",
                source_turns=[1],
                text_clipped=True,
                original_len=620,
            ),
            Claim(id="c2", field="actors", text="Landlord and tenants.", status="inferred"),
        ],
        hypothesis="H" * 399,
        hypothesis_clipped=True,
        hypothesis_original_len=720,
    )
    out_dir = tmp_path / "session-outputs"
    json_path, md_path = persist_brief(brief, out_dir)

    md = md_path.read_text(encoding="utf-8")
    # 2.5: the mark appears beside the clipped text, outside the bounded text (rendered line)
    assert f"# {brief.title} *(clipped from 520 chars)*" in md
    assert f"**Hypothesis:** {brief.hypothesis} *(clipped from 720 chars)*" in md
    assert f"- [c1] (problem, confirmed) {brief.claims[0].text} *(clipped from 620 chars)*" in md
    # the unclipped claim carries no mark
    assert "- [c2] (actors, inferred) Landlord and tenants." in md
    # the mark never lands inside the stored text itself
    assert "clipped from" not in brief.claims[0].text
    assert "clipped from" not in (brief.hypothesis or "")
    # 2.4: the count derives from the marks — claims + hypothesis + title
    assert "- clipped_count: 3" in md
    # the JSON stays strictly wire: no counter key; the marks ride it
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert "clipped_count" not in data
    assert data["title_clipped"] is True
    assert data["claims"][0]["text_clipped"] is True
    assert data["claims"][0]["original_len"] == 620

    # an unclipped brief records zero
    plain = _brief([{"id": "c1", "field": "problem", "text": "P", "status": "confirmed"}], hypothesis="H")
    _, md_plain = persist_brief(plain, tmp_path / "plain")
    assert "- clipped_count: 0" in md_plain.read_text(encoding="utf-8")

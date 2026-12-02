# Tasks — machine-review-loop-and-swimlane-attribution

v2 (review-resolved): dispositions in `scratch/goldfish/23-resolution-log.md`.

## 1. Slice 1 — §7.3/§7.4 attribution (pure offline, zero model lane)

- [x] 1.0 Simulate D1's actor precedence **before coding** (`scripts/swimlane_probe.py`, frozen store read-only):
  done 2026-12-02 — measured shipped 3/10/15 (role/label/unnamed) vs simulated **label 6, linked_row 12,
  linked_row_target 6, lane_word 1, unattributed 3**; the simulation reversed link-first (it demoted
  label-named rows) and the design D1 now carries the measured order. Acceptance target: `Unattributed` ≤3 on this
  store, reserved-word actors 0, only suppression `Pre-storage virus`.
  *Verify: probe committed; design D1 records its numbers.*
- [x] 1.1 One shared swimlane derivation per design D1 (the measured precedence): single edge/row pass returning
  the row set + a deterministic verified `node → row` map (collision: first verified link in emitted order),
  consumed by `_swimlane_rows` actor precedence (known name in node label → linked row at source node → linked row
  at target node → gated lane word canonicalised to the known name → `Unattributed`), by `swimlane_link_coverage`
  and by the link emitter — no third copy. Footer **stacks** truncation + verified/dropped-link + actor-source
  counts. `swimlane_actor_sources` gains `linked_row`/`linked_row_target`/`lane_word`; the dead `["inferred"]` read
  at `roles/final_pass.py:48-53` is corrected; stale docstrings at `spec.py:1085` **and**
  `tests/test_units.py:2560-2568` rewritten.
  *Verify: unit tests updated to the new footer contract where they pin old strings (edit map in the review
  report: test_units ranges 1205-1231, 1270-1297, 2560-2634, 2896-2950; link-verdict and round-trip ranges
  2666-2731, 2766-2784 stay green unchanged) — link-driven actor wins ("Duplicate check result" step linked to an
  INT row names the system, not "Duplicate"); regex capture that is not a known role/system is suppressed.*
- [x] 1.2 §7.4 per the corrected design D2: recorded-model detector (state enumerations + `A -> B` transition
  pairs from any ledger row kind, citing the row ids read); channel decides the heading (all human/transcript →
  "Canonical Status Model"; otherwise "Status Model (recorded — awaiting human confirmation)"); when a recorded
  model exists the figure's state set becomes a one-line comparison finding, never a second table; nothing
  recorded → proposed heading + explicit gap line; `stateDiagram` transitions are never demoted.
  *Verify: unit tests — a fact row "lifecycle has exactly 2 states: Drafted, Closed" plus "Drafted -> Closed"
  renders the recorded table citing those ids; the same rows on the simulated channel yield the
  awaiting-confirmation heading, not Canonical; a diagram-only run shows the proposed heading and gap line; the
  stateDiagram fixture keeps the Canonical heading.*
- [x] 1.3 Zero-lane proof (complete 2026-12-02 — §7.3 in baseline §9, §7.4 in §10; probe/renderer actors equal,
  recorded 9 states / 11 transitions cited to FACT-453/454): re-render `ba-20261202-151233-5693eb`
  (reused store, read-only, no model calls); commit
  the before/after §7.3/§7.4 diff against the 1.0 target — `Unattributed` 15 → ≤3, reserved-word actors 0, and the
  renderer's per-row actors must equal `scripts/swimlane_probe.py --detail` output.
- [x] 1.4 Back-compat re-render: two archived pre-link stores render the old table shape (no links → precedence
  falls through unchanged); `test_state_load_compat` stays green.

## 2. Slice 2 — machine remediation loop

- [x] 2.1 Config: `review.machine_rounds` default 12, **config-only (not UI-settable)** — SETTABLE/BOUNDS/app.js
  untouched; `config.yaml` comment names the owner ruling of 2026-12-02. `_step_budget` (`workflow.py:1911-1942`)
  needs no term (measured: it bounds `advance()`'s step loop; the remediation loop sits inside one step — design
  D3 amended).
  *Verify: `test_config_audit` green (field live, parity checks untouched); `test_step_cap_stall.py` extended with
  a machine-rounds case (novel-fill spin ends at `machine_rounds=2`, run DONE, no stall).*
- [x] 2.2 Finding triage per D4: new `resolvable: "machine" | "human" | ""` field on review issues (default `""`
  behaves human; `Issue.kind` and `schemas.py:805-811` coercion untouched) + one prompt line in
  `prompts/critic.md.j2`; no extra model call. Classification rides the review payload into the event log.
  *Verify: unit test — a KPI owner/cadence blocker (FIX-001 class) triages machine; "no privacy regime stated"
  triages human; old payloads without the field load unchanged.*
- [x] 2.3 Remediation loop per D3/D4 **inside the FINAL handler, after the hold check and before
  `_publish_spec`**: writable surface exactly `WRITABLE_FIELDS` (`roles/final_pass.py:21`); progress only when an
  applied fix changes a value (dedupe per `(item_id, field)` per run); each round ends with
  reassemble → gate-lint refresh → republish; human-class findings route via `_append_open_question`
  (`workflow.py:1463`) to §14, never asked, never raw-appended to `open_issues`; `awaiting` never set by the loop.
  *Verify: spine test — a session with 2 machine + 1 human blocker ends with the 2 machine fields filled in the
  **published** document, the human one listed in §14, remediation rounds in metrics, and no `awaiting=answer`.*
  *Done 2026-12-02: `tests/test_machine_remediation.py` spine (2 evidenced fills land in the published document,
  `stop=no_progress`, no `awaiting`); the §14 route is the `_list_loop_findings` unit test (engine-channel
  `open_question` rows, idempotent); the loop carries the `WRITABLE_FIELDS` guard in code as well as schema.*
- [x] 2.4 Ordering guarantee: existing human loops (interview questions, gap rounds, summary rejections, review
  question budget, final-gate acknowledgement) all complete before the loop starts.
  *Verify: spine test asserts the phase/event order; no question event after the remediation start event.*
  *Done 2026-12-02: `test_the_machine_half_runs_after_the_human_halves_and_asks_nothing_there` drives the scripted
  full run — every question/answer event precedes the `machine_remediation` session event.*

## 3. Slice 3 — all-information rule + hand-off message

- [x] 3.1 Remediation rounds and the final-gate story pass receive full register + D1 link verdicts +
  `answer_context(kind="review")` (new counters `knowledge_review_{queries,chars,empty}`); the critique block stays
  `kind="critic"`; no call carries two corpus blocks. Witness/stakeholder retrieval stays absent
  (`rg 'kind="witness"' src/` empty; KR prohibition untouched).
  *Verify: unit test asserts `knowledge_review_queries > 0` after a remediation round with corpus present and
  `knowledge_witness_queries == 0`; `critic` counters still increment for critique; existing retrieval-free tests
  green.*
  *Done 2026-12-02: `test_the_machine_remediation_lane_retrieves_under_its_own_kind` (block reaches the final-pass
  prompt, labelled reference material, counters per kind); both `run_final_pass` call sites are machine passes, so
  `kind="review"` covers gate + remediation; the critique block stays `kind="critic"`; one block per call.*
- [x] 3.2 Interview hand-off message per D6: first pin the stakeholder-rendered channel + payload contract against
  `static/app.js` (LOG is debug — pick/confirm what renders), emit when the interview question phase closes (owner
  placement; the wording itself carries the remaining confirmations); completion notification unchanged.
  *Verify: spine test sees the note event with the exact contract wording before any remediation event; events-API
  payload shape asserted.*
  *Done 2026-12-02: pinned contract is `session` + `{event: "interview_handoff", message}` — `session` is already in
  `STREAM_EVENT_TYPES`, a new branch in the app.js session handler renders the card; emitted at all four interview
  exits; the ordering test asserts hand-off before `machine_remediation`. Wording keeps the gap-round caveat so it
  never claims more than the phase guarantees.*

## 4. Landing

- [x] 4.1 Offline gates on each commit: `ruff check`, `ruff format --check`, `mypy src`, full offline `pytest -q`,
  `scripts/doc_link_check.py`, `openspec validate --all --strict`.
- [x] 4.2 Re-arm-copy verification (owner go-ahead recorded 2026-12-02; the engine refuses `resume` on `done`):
  sqlite backup **copy** of `ba-20261202-151233-5693eb`, rewind the copy to FINAL/awaiting=APPROVAL, run the loop
  on the copy; census `knowledge_review_*` > 0, rounds spent, machine-closed vs §14-listed counts, §7.3/§7.4 as
  rendered; append to `docs/baseline/11-floors-and-provenance.md`. **Done 2026-12-02 (baseline §11-§12 incl. the review-24 crafted spin on `rearm4_20261202` — applied=4, stop=no_progress, knowledge_review 2q/2386c):** both legs on backup copies, original store
  never opened for write; counters and rendered tables recorded; the honest gap (no live spin — no archived store still
  holds gate-open machine-closable fields) stated there. The original store is never opened for write.
- [x] 4.3 Record the A3b 7.1 human-lane note interaction from this leg's review in the baseline doc (the owner's
  blocker rulings are human-channel attestations posted into the session's chat lane).

# Tasks: fix-deterministic-spine-and-telemetry

## 1. Make cost visible before changing anything

- [x] 1.1 Record prompt and completion size plus the call site for **streaming** calls
      (`ModelGateway.stream_text`, `models.py:768-796`), which today record nothing.
      *Verify:* a scripted run's usage totals account for every call (run #9 recorded 282,924 chars across 73
      calls while the writer pass alone renders 271,153); a unit test asserts a streamed writer call is counted.
      *Verified:* `stream_text` adds `prompt_chars` to `gateway.usage` and emits a `model_call` log with
      `method: "stream_text"`; `test_streaming_calls_report_their_prompt_size` asserts both.
- [x] 1.2 Add a per-register identifier census and a claims-coverage counter to the run metadata.
      *Verified:* `claim_provenance` (`spec.py`) feeds `spec_stats`, so `metadata.json` carries `registers`,
      `claims_total / claims_grounded / claims_ungrounded`, `claims_by_provenance`, `sections_generated`. On run
      #9's saved state it reproduces the pre-change census exactly — `FR 16, NFR 8, INT 6, DAT 2, KPI 1` against
      `FACT 60, DECISION 40, ASSUMPTION 28, OPEN 27, RISK 19, CONSTRAINT 8` (215 rows), which is the point: the
      metrics register held **one** row while §10 displayed nine metric identifiers.
      `docs/baseline/06-deterministic-spine-measurement.md`.

## 2. One identifier owner

- [x] 2.1 Give `SessionState` a counter **per kind** and one minting function; restrict
      `new_requirement_id` (`schemas.py:905`) to requirement categories.
      *Verified:* `ID_PREFIX_BY_KIND`, `_allocate`, `mint_id`, `_sync_id_counters` in `schemas.py`.
      *Verify:* unit tests allocate a fact and a requirement in the same pass and assert independent numbers.
- [x] 2.2 Delete the `len(state.ledger) + 1` minting sites — **nine, not six**: `roles/analysis.py:42,80,96,
      117,129,176`, the `workflow.py:348` block (five calls), `workflow.py:612,831`, `tools/chat_tools.py:160`.
      **Deviation from the task text:** the emitted shapes are `FACT- / RISK- / ASSUMPTION- / DECISION- /
      CONSTRAINT- / OPEN-`, not the guessed `ASM- / DEC- / CON- / OPN- / FCT-`; saved states already carry those
      ids and renaming would orphan their references. `_sync_id_counters` reads any `PREFIX-<n>` id from a loaded
      state, so a fresh mint cannot collide with a legacy `FACT-61`.
      *Verify:* grep for `len(state.ledger) + 1` in `src/` returns nothing; a legacy-parse helper still reads
      `ASSUMPTION-7`-style rows from saved states.
- [x] 2.3 Widen the deliverable checker (`artifacts/qa.py audit_pdf`) to the grammar the code emits.
      *Verified:* the pattern now covers `FACT|CONSTRAINT|ASSUMPTION|DECISION|OPEN|REP`; re-censusing run #9's
      markdown under it gives 42 distinct identifiers (`INT 6, FR 16, NFR 8, DAT 2, KPI 10`), 0 missing from the
      extracted PDF text.
      *Verify:* a fixture with an empty decision register is now reported; run #9's bundle still validates.
- [x] 2.4 Assembly: never mint from drafted prose; placeholder metric rows no longer consume the reporting
      counter.
      **Deviation:** no drafted table is "replaced" — the assembler already folds drafted §10 rows into the
      generated table (`_dedupe_drafted_metric_rows`, `ensure_kpi_subsections`). What was missing was a *report*,
      so the check is `drafted_identifiers_invented` (**blocker**), not a `drafted_identifiers_replaced` notice.
      `_unused_metric_ids` is deleted; a drafted-only row reads `(drafted only)` in the ID column.
      *Verified:* offline re-assembly of `scratch/live_state9` twice (`rebuild11_spine/`, `rebuild12_spine/`,
      byte-identical at sha256 `7f1a306b…`) shows 9 rows relabelled and 0 invented ids in the ID column. The
      gapless-register outcome (`FR-001…FR-016`) is proved by unit tests **only** — re-assembly cannot renumber a
      saved ledger by design — hence task 4.3.
      *Verify:* offline re-assembly of `scratch/live_state9` yields gapless per-kind registers, 0 `_missing_`,
      and a rebuilt §10 table; `openspec validate --specs --all --strict` still passes.

## 3. Claims carry their grounding

- [x] 3.1 Report the grounding of every rendered claim: register census plus grounded/ungrounded per kind.
      **Deviation:** the `(span, ledger id, source_q)` map is **not** built here — deterministic code can tie a
      ledger row to its question (`source_q`) but not a prose span; the span map belongs to the batched claims
      audit in `add-claims-and-coverage-review`, which ships the other half.
      *Verified:* run #9 → `claims_total 95, claims_grounded 95, claims_ungrounded 0`,
      `claims_by_provenance {said: 95}`, `sections_generated [process_flow, user_stories]`.
      *Verify:* metadata reports the mapped/unmapped split for a re-assembled run; the map is a triple, not a
      bare span.
- [x] 3.2 Render the three provenance classes (`said` / `confirmed` / `standard`) with distinct document voice
      and report a claim that states no origin.
      **Deviation:** `LedgerItem.provenance` defaults to `said`, so every rendered claim already carries a class;
      `ungrounded_claims` is a **warning** for a `said` claim with no `source_q` and no brief/chat subject — a
      missing origin is an interview gap, not a corrupt document. The blocker in this change is
      `drafted_identifiers_invented`, the deterministic proxy for "a claim matching no ledger row". Run #9 scores
      0 ungrounded, so the check is carried by unit tests rather than by that run.
      *Verify:* a standard-practice NFR added by the writer renders as a recommendation and is counted; a claim
      with no class and no row produces the blocker in a test.
- [x] 3.3 Add `auto_filled_subsections` so a section rebuilt from the ledger is labelled, not silent.
      *Verified on run #9:* flags **§7 End-to-End Process Flow** and **§9 User Stories by Role** — run #9 drafted
      nothing for `process_flow`/`user_stories` and shipped 15 generated user-story rows with no such label.
      **Correction to the task text:** "run #9's §4 body was `(empty)`" is false — §4 (Non-Functional
      Requirements) is drafted and populated. Its real defect is an identifier-less row (`| TBD | Availability,
      RTO/RPO, maintenance-window targets. | …`), invisible to `register_identifiers_gapped` because that inspects
      ledger ids, not drafted tables. Logged as a follow-up.

## 4. Record and gate

- [x] 4.1 `docs/baseline/06-deterministic-spine-measurement.md` (named for the `NN-*` evidence series, not
      `06-spine-before-after.md`): before/after measures from the offline re-assembly, the lint output on run #9's
      own state, the claims census, the QA grammar result and the corrections above. The two-run rule governs
      model-driven measurements; re-assembly is deterministic and was run twice with identical bytes.
- [x] 4.2 Final gate in one background job: full pytest suite, `ruff check`, `ruff format --check`, `mypy src`,
      `openspec validate --all --strict`.
      *Result:* **682 passed, 1 deselected** in 184.53 s; ruff "All checks passed"; `ruff format --check` "105
      files already formatted"; mypy "no issues found in 39 source files"; `openspec validate --all --strict`
      "Totals: 3 passed, 0 failed (3 items)".
- [x] 4.3 One live run on the new code, then archive: `openspec archive fix-deterministic-spine-and-telemetry
      --yes` and `openspec validate --all --strict`. The register-shape claim needs a live bundle, because
      re-assembly cannot renumber a saved ledger.
      *Verified:* bundle `outputs/ba-20261124-130147-cb396b` (27 questions, 268 ledger rows, `pdf_qa.json`
      `ok: true` 0 warnings). Live registers: `FR-001…FR-015`, `NFR-001…NFR-006`, `INT-001…INT-004`,
      `KPI-001…KPI-005` — **0 holes in every register**, against run #9's 15/18/9/27 holes.
      `register_identifiers_gapped` 4 → 0, `drafted_identifiers_invented` 1 → 0, and the new
      `identifier_section_mismatch` blocker fired on its own live defect (`FR-015` filed in §11 Integrations).
      `metadata.json` carries the register and claims census (`claims_total 128`, all `said`) and the usage figure
      now covers streaming: **1,111,039 prompt chars across 81 calls**. Table in
      `docs/baseline/06-deterministic-spine-measurement.md` §"Live run on the fixed code".

## Follow-ups found while applying this change (not blockers for it)

- Drafted register tables can carry a `| TBD |` identifier cell (§4 of run #9). Extend the id-column check to
  drafted tables in §4/§5, not only to metrics tables.
- `_constraints_block` renders `| Constraint | Type | Impact | Source |` with no id column, so constraint rows are
  untraceable by identifier even though the ledger mints `CONSTRAINT-###`.
- `too_many_tbd` counts the visible placeholder markers (`TBD — not captured`, `(drafted only)` rows), so the
  metric reads worse once a gap is made honest. Needs a drafted-only exclusion — WP8, measurement validity.

## Out of scope for this change (next phases)

- `add-cpu-embedding-corpus-phase` — the web-chunk truncation fix, ONNX embedder, corpus manifest and gate,
  `scripts/corpus_audit.py` (the measured eval lives in `docs/baseline/05-retrieval-corpus-measurement.md`).
- `ground-interview-questions-and-coverage` — elicitation depth and the realistic fixture (Transplant A shows
  rich input alone lifts requirement rows 33 → 47-70).
- `add-claims-and-coverage-review` — whole-document critic, per-kind coverage critic, budget accounting.
- `extend-spec-template-tiered` — the two-tier spine and conditional gap-closure sections.

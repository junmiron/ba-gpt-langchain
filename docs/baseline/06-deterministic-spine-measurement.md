# 06 — Deterministic spine: run #9 re-assembled with the fixed code

OpenSpec change: `fix-deterministic-spine-and-telemetry` (WP0 telemetry + WP3 deterministic lints + WP4
identifier authority from `docs/designs/2026-11-24-grounded-writer-reviewer-pinned-corpus.md`).

Method, per the design's verification rule: the **same saved state** (`cache/scratch/live_state9/ba_agent.db`,
session `ba-20261124-062828-4ecd92`) is re-assembled offline with `assemble_spec` — **zero model calls** — and
diffed against the artifact the run actually shipped (`outputs/ba-20261124-062828-4ecd92/`). Rebuild script:
`cache/scratch/rebuild_offline.py`; rebuilt document: `cache/scratch/rebuild11_spine/functional_specification.md`;
full log: `cache/scratch/rebuild11_spine.log`.

## What changed in the document

| Measure | Run #9 shipped | Re-assembled with the fix | Why |
|---|---|---|---|
| Metric identifiers invented for uncaptured rows | 9 (`KPI-001 … KPI-009` in the ID column) | 0; the ID column reads `(drafted only)` on 9 rows | `_unused_metric_ids` deleted; a drafted-only row keeps its content and loses the identifier |
| Real register id in §10 | `KPI-032` (shared counter) | `KPI-032` kept | assembly never renumbers; the id was already quoted in prose, use-case labels, diagram labels and the traceability appendix |
| `_missing_` sentinel printed | 5 (fixed earlier by `MISSING_ACCEPTANCE`) | 0 | unchanged by this change |
| `TBD` occurrences | 164 | 178 | the placeholder rows now spell their gaps out (`TBD — not captured` per empty cell) instead of hiding behind an id. `too_many_tbd` reads worse **because the placeholder is now visible** — the counter needs a drafted-only exclusion (WP8) |
| §7 / §9 generated content labelled | no | linted: 2 × `auto_filled_subsections` | run #9 drafted nothing for `process_flow` and `user_stories`; the shipped document carried **15 generated user-story rows** with no such label |

## What the new checks report on run #9's own state

```
[blocker/internal] drafted_identifiers_invented: Drafted prose carries 11 identifier(s) no ledger row owns:
                   KPI-001 (kpis), KPI-009 (kpis), KPI-001 … Assembly keeps the ledger-owned id.
[blocker/internal] identifier_section_mismatch: 8 register row(s) filed in the wrong section:
                   DAT-005 (non_functional_requirements), FR-017, FR-016, FR-009, FR-020 …
[warning/internal] register_identifiers_gapped: DAT register skips 27 number(s) between DAT-005 and DAT-033
[warning/internal] register_identifiers_gapped: FR  register skips 15 number(s) between FR-001 and FR-031
[warning/internal] register_identifiers_gapped: NFR register skips 18 number(s) between NFR-004 and NFR-029
[warning/internal] register_identifiers_gapped: INT register skips  9 number(s) between INT-011 and INT-025
[warning/internal] auto_filled_subsections: Section '7. End-to-End Process Flow …' ships without authored prose
[warning/internal] auto_filled_subsections: Section '9. User Stories by Role' ships without authored prose
[warning/user]     kpi_rows_uncaptured: Section 10 lists KPI-001 — TBD, … with no interview-captured
                   reporting requirement behind them
```

The four `register_identifiers_gapped` lines are the fingerprint of the old shared `requirement_seq`: run #9 held
16 functional rows numbered up to `FR-032`, 8 non-functional up to `NFR-029`, 6 integrations up to `INT-025` and
2 data rows up to `DAT-033`. Under the per-kind counters the same interview yields `FR-001…FR-016`,
`NFR-001…NFR-008`, `INT-001…INT-006`, `DAT-001…DAT-002`. **That half is proven by unit tests, not by this
rebuild**: re-assembling a saved state cannot renumber it by design, so the register-shape claim rests on
`test_identifiers_are_minted_from_a_counter_per_kind` and
`test_a_loaded_state_mints_past_the_identifiers_it_already_carries`. A live run on the new code is owed before
the change is archived.

`identifier_section_mismatch` reproduces, mechanically, the count `docs/baseline/03` §5 reached by hand: **8 of
run #9's 16 section-4 rows carry an identifier that is not `NFR-`** (`DAT-005`, `FR-009/016/017/020/023`, two
`INT-`). Those ids are owned by real ledger rows, which is why `drafted_identifiers_invented` cannot see them —
the row is genuine, the filing is wrong. The two blockers therefore cover different failures.

## Identifier grammar the deliverable gate now recognises

`artifacts/qa.py audit_pdf` previously matched `FR|NFR|INT|DAT|KPI|REQ|ASM|DEC|RISK|Q`. The capture path mints
`FACT- / CONSTRAINT- / ASSUMPTION- / DECISION- / OPEN-`, so six of the seven ledger kinds were invisible to the
PDF gate. Re-run of run #9's markdown under the widened pattern: 42 distinct identifiers
(`INT 6, FR 16, NFR 8, DAT 2, KPI 10`), 0 missing from the extracted PDF text. `FACT-/RISK-/CONSTRAINT-/
DECISION-/OPEN-` still do not appear in the document at all: `_constraints_block` renders
`| Constraint | Type | Impact | Source |` with no id column, so those rows remain untraceable by id — logged as
a follow-up, not silently covered.

## Claims census (task 1.2)

Measured on run #9's own state with the new `claim_provenance`:

| Register | Rows | | Claim kind | Rows | Grounded | Ungrounded |
|---|---|---|---|---|---|---|
| FACT | 60 | | constraint | 8 | 8 | 0 |
| DECISION | 40 | | assumption | 28 | 28 | 0 |
| OPEN | 27 | | decision | 40 | 40 | 0 |
| RISK | 19 | | risk | 19 | 19 | 0 |
| FR / NFR / INT / DAT / KPI | 16 / 8 / 6 / 2 / **1** | | **total** | **95** | **95** | **0** |

`spec_stats` now carries these (`registers`, `claims_total / claims_grounded / claims_ungrounded`,
`claims_by_provenance`, `sections_generated`). Two things the old metadata hid: the metrics register held **one**
row while §10 displayed nine metric identifiers, and `sections_generated` lists
`['process_flow', 'user_stories']` — the two sections shipped as generated tables with no authored prose.
Run #9's claim rows all carry a `source_q`, so `ungrounded_claims` correctly reports nothing here; the lint is
proved by unit test, and its target defect (a `Source` cell reading `TBD`) appears in §4's drafted register table
instead — see the correction below.


## Live run on the fixed code — run #10 (task 4.3)

Bundle `outputs/ba-20261124-130147-cb396b` (scratch state `cache/scratch/live_state10`): 27 questions, 268 ledger
rows, 2 review rounds, 2 gap rounds, `pdf_qa.json` `ok: true` with 0 warnings. Re-assembling run #9's saved state
cannot renumber a ledger, so this run is what proves the register shape.

| Measure | Run #9 (shared `requirement_seq`) | Run #10 (one counter per kind) |
|---|---|---|
| Functional register | 16 ids, highest `FR-032`, **15 holes**, first gap `FR-004` | `FR-001 … FR-015`, **0 holes** |
| Non-functional register | 8 ids, highest `NFR-029`, **18 holes** | `NFR-001 … NFR-006`, **0 holes** |
| Integration register | 6 ids, highest `INT-025`, **9 holes** | `INT-001 … INT-004`, **0 holes** |
| Reporting register | 1 id (`KPI-032`) while §10 printed ten | `KPI-001 … KPI-005` — 5 real rows, **0 holes** |
| `register_identifiers_gapped` findings | 4 | **0** |
| `drafted_identifiers_invented` findings | 1 (11 drafted ids) | **0**; §10 reads `(drafted only)` on 10 rows instead |
| Identifier authority | not checked | `identifier_section_mismatch` **blocker**: `FR-015` filed in §11 Integrations — a defect the hand review never reported |
| Generated content labelled | no | `auto_filled_subsections` ×2: §7 process flow, §9 user stories (the same two sections that drafted nothing in run #9) |
| Claims census in `metadata.json` | absent | `claims_total 128`, grounded 128, ungrounded 0 — `claims_by_provenance {said: 128}` = RISK 34 + CONSTRAINT 14 + ASSUMPTION 32 + DECISION 48 |
| Register census in `metadata.json` | absent | `FACT 82, DECISION 48, RISK 34, ASSUMPTION 32, OPEN 28, FR 15, CONSTRAINT 14, KPI 5, NFR 6, INT 4` |
| Cost telemetry | 282,924 prompt chars recorded across 50 of 73 calls; streaming invisible | **1,111,039 prompt chars / 95,896 completion chars across 81 calls**, streaming included |
| `_missing_` sentinel | 0 | 0 |

What is deliberately **not** claimed here: run #10's 30 requirement rows versus run #9's 33 is not a quality delta.
Transplant A measured a 33 % run-to-run swing on identical input and the elicitation work package (WP6) has not
been applied. Every row above is a deterministic code path — identifiers, lints, census, telemetry — so one run is
sufficient for it; nothing in this table is a model-behaviour claim.

Still open after run #10, and owned by later phases: §7 and §9 still ship without authored prose (labelled now,
authored by WP6), `too_many_tbd` still fires (110 placeholders), and every claim is still class `said` because
nothing writes `standard` yet — that is WP5's claims audit.

## Corrections carried out of this measurement

- The design note "run #9's §4 body was the literal `(empty)`" is **wrong**. Run #9's saved `sections` are all
  populated (`functional_requirements` 2,745 chars, `non_functional_requirements` 2,345). The empty-draft defect
  is real but lives in **`process_flow` and `user_stories`** (absent from `sections` entirely), and the register
  hole defect lives in §10. The `auto_filled_subsections` guard is written against those.
- The shipped §4 is *Non-Functional Requirements*, and it contains a row whose ID cell reads `TBD`
  (`| TBD | Availability, RTO/RPO, maintenance-window targets. | …`) — an identifier-less row inside a numbered
  register. `register_identifiers_gapped` does not catch it (it inspects ledger ids, not drafted tables);
  `metrics_table_without_ids` covers metrics only. Follow-up: extend the id-column check to drafted register
  tables in §4/§5.

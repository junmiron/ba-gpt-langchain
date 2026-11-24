# Gate 7 — live-run verification of `align-fsd-structure-and-layout`

The change's structural requirements are checked against the artifacts a real run left behind, not against
the driver's log prose. A full live run produced the bundle; each failing requirement was then reproduced and
re-verified **offline** by re-assembling the same saved state (`assemble_spec`, zero model calls) and
re-typesetting it, so the before/after difference is attributable to the assembler, not to model variance.

| | |
|---|---|
| Session | `ba-20261124-051342-4b9832` |
| Commit measured (live run) | `21d743e` (KPI-id migration, `21d743e` after `fa234ab`/`2bd5f22`) |
| Driver | `BA_CONFIG=…/live_config7.yaml .venv/Scripts/python.exe scripts/e2e_lmstudio.py --provider strata --model iq3_s --rag --deadline-minutes 90` |
| Backend | Strata-compatible server, model `iq3_s`; log `…/cache/scratch/live_gate7.log` |
| Store | scratch `live_state7` / `live_logs7` (fresh DB, so the pinned `state/ba_agent.db` provider did not override) |
| Bundle | `outputs/ba-20261124-051342-4b9832` — 11 artifacts registered 06:46:34 |
| Run shape | 23 question/answer pairs, 32 steps, 23 `spec` events, 5 review events, 4 warnings |
| Verdict | **Bundle complete and readable; two of the change's six requirements failed on live data** (KPI-016, KPI-017). Both fixed and re-verified offline. |
| Driver exit | crashed **after** artifact download: `httpx.ReadTimeout` at `scripts/e2e_lmstudio.py:342` (post-delivery chat POST, 30 s client timeout); exit status masked by the `tee` pipe |

## Findings

| # | Requirement (spec delta) | Evidence from artifacts | Status |
|---|---|---|---|
| KPI-016 | Metric rows carry their own identifiers | Live §10 had **four** subsections: the generated `10.1 Core KPIs` (3 rows) plus a stray `10.4 Success metrics` holding an **8-row, ID-less** metrics table (portal adoption, 400/month volume, 1,200 winter peak, 50 concurrent, 10 rps, upload resilience, email delivery, status history). A second, untraceable register inside the measured section. | **Fixed** |
| KPI-017 | Integration subsections — one per named system | Live §11 gave one external system **two** subsections with competing field tables: `11.2 Broker policy system` (register) and `11.3 Existing Policy System (REST)` (drafted). Ordering itself passed (summary then dependencies last). | **Fixed** |
| KPI-018 | (safety net) | New lint `metrics_table_without_ids`; proven by running the **new** linter against the **pre-fix** bundle, where it fires exactly once on the stray table. | **Added** |
| KPI-019 | Functional Requirements grouped into per-capability subsections | Baseline bundle's §3 headings were elicitation topics: `Business Processes`, `Non-Functional Requirements`, `Scope In/Out`, `Project Scope Boundary`, `Specification Review`. Live §3: `Claim Submission and Attachments`, `Authentication and Claim Visibility`, `Policy Validation and Payment Integration`, `Claim Lifecycle and Adjuster Actions`, `Notifications`, plus the single catch-all `Requirements`. Each subsection carries its own table. | **Pass** |
| KPI-020 | (measurement criterion from task 6.2) | `too_many_tbd` rose **115 → 132 → 141** (baseline → live → fixed rebuild); §10 alone carries 15 → 31 → 40. The +9 in the rebuild is the gap labels on the 8 metrics KPI-016 made visible: the placeholders were always owed, previously they were hidden inside an untracked table. | **Accepted, measured** |
| KPI-021 | User stories tabulated per role | 21 stories, 21 unique ids, **0** restatements; 5 role tables including `Unassigned` with a "Role as stated" column (`Portal user`); §8 carries use cases only (`UC-01`–`UC-07`), no story list. One register defect: `US-21` renders acceptance criteria as the literal `_missing_`. | **Pass**; `_missing_` parked |
| KPI-022 | Integration subsections — one per named system (residual) | A **second** live run (`ba-20261124-055840-ec94bf`, built with the KPI-016/017 fixes) split the same integration again: `11.1 REST API` (row `INT-015`, "Adjuster policy-data review via REST API") beside `11.2 Policy-system REST` (row `INT-024`, "call the existing policy system through its documented REST API"). Neither spelling contains the other and they share only the word "REST", so the two-word rule missed it: the row names the door, not the room. | **Fixed** |
| KPI-023 | (outside the delta — reader-facing wording) | A third live run printed the internal sentinel `_missing_` **five times** in the traceability matrix (`NFR-027`, `FR-030`, `FR-031`, `KPI-032`, `DAT-033`) and it had appeared once in run #7's §9 story table: a row the reviewer is being asked to sign off says nothing about why its acceptance field is empty. Every other unconfirmed field in this document is written as `TBD — <gap in words>`. | **Fixed** |
| — | Reporting cadence reflects the row | All three captured metrics state no rhythm, so §10.2 files them under `Cadence not stated` and adds the "captured without a review rhythm" note; the row that rules reports out (`KPI-029`, "not included in v1") is not filed under any cadence. | **Pass** |

## Measured deltas

| | baseline `b79116` | live `4b9832` | fixed rebuild |
|---|---|---|---|
| §3 subsections | 8 (5 elicitation-topic names) | 6 (5 capabilities + `Requirements`) | 6 |
| §10 subsections | 3 | **4** (stray `Success metrics`) | 3 |
| §11 subsections | 5 | **6** (one system twice) | 5 |
| Unique `KPI-` ids in md | 0 | 3 | **11** |
| `KPI-` ids in the PDF text layer | none | 3 | 11 (`KPI-001`…`KPI-008`, `KPI-012`, `KPI-022`, `KPI-029`) |
| Markdown pipe rows leaked into PDF | 0 | 0 | 0 |
| Typst `#table(` / `table.header(` | — | 35 / 35 | 34 / 34 |
| PDF pages / bytes | 35 / 704,272 | 32 / 706,572 | 29 / 580,203 |
| PDF QA audit | ok, 0 warnings | ok, 1 warning (diagram band cut weight 9) | `ok: true`, **0 warnings**, 42/42 requirements in text layer, 71 outline entries / 71 TOC links |
| Words / tables / TBD | 11,725 / 32 / 115 | 11,662 / 30 / 132 | 11,697 / 29 / 141 |
| Lint findings | — | 6 (`metrics_table_without_ids` when re-linted with the new code) | 6 (`kpi_rows_uncaptured` names `KPI-001`–`KPI-008`) |

## Second live run, on the fixed code (`ba-20261124-055840-ec94bf`)

`E2E RESULT: PASS — full pipeline reached done; all artifacts downloadable`, driver exit 0 (the chat-timeout fix
held). This is the independent live confirmation the offline rebuild was predicting:

| | value on live run #8 |
|---|---|
| §10 subsections | 3 — no stray metrics subsection (`10.4` never appeared) |
| Unique `KPI-` ids | 11 in md, 11 in the Typst source, **11 in the PDF text layer** |
| §11 subsections | 6 — but `11.1 REST API` and `11.2 Policy-system REST` are one system (finding `KPI-022`) |
| §11 after the `KPI-022` fix (same state, offline rebuild) | **5**: `Policy-system REST`, `Email Notification Service`, `Excluded Notification Channels`, `Integration Summary`, `Integration Dependencies` |
| `too_many_tbd` | **110** — below the 115 baseline, so the task 6.2 criterion holds on the fixed code (`KPI-020` closed) |
| Story register | 17 stories, 17 unique ids, 0 restatements, **no `_missing_` markers** this run |
| §3 subsections | 6 capabilities + the single catch-all `Requirements` |
| PDF QA (`pdf_qa.json`) | `ok: true`, **0 warnings**, 49/49 requirement ids in the text layer, 0 markdown leaks, 70 outline entries / 70 contents links, 4 diagram bands with band-cut weight 1 |
| Rebuilt + typeset offline | 32 pages, 599,478 bytes, 86,506 text chars, 0 warnings, 69 outline / 69 links |

## Third live run — the archive cite (`ba-20261124-062828-4ecd92`)

Built with every fix on this page except the `KPI-023` wording fix, which the same state reproduces afterwards.
`E2E RESULT: PASS — full pipeline reached done; all artifacts downloadable`, driver exit 0, session `done/done`.

| Archive criterion | Result on run #9's bundle |
|---|---|
| 3 §10 subsections, one generated metrics table | `10.1 Core KPIs`, `10.2 Reporting Cadence`, `10.3 Dashboard Requirements` — no stray table |
| One `KPI-` id per metric row | 12 metric rows, all id-bearing; 10 unique ids (`KPI-001`…`KPI-009`, `KPI-032`) in md, Typst source **and** PDF text layer |
| One §11 subsection per named system, Summary then Dependencies last | `11.1 Policy system REST documented API`, `11.2 Email notification service`, `11.3 Integration Summary`, `11.4 Integration Dependencies` — `integration_subsections` warning gone |
| `metrics_table_without_ids` | absent; `kpi_rows_uncaptured` fires only for rows the register labels draft-only |
| §3 capability subsections | 4 capabilities + the single catch-all `Requirements` |
| Story register once, per persona | 15 stories, 15 unique ids; §9 headings `Broker`, `Adjuster`, `Manager`, `On-duty adjuster`, `Internal claims processing staff`, `Unassigned` — exactly §5's personas plus `Unassigned` |
| Render gates | 36 pages, 0 pipe-row leaks, `pdf_qa.json` `ok: true` with **0 warnings**, 42/42 requirement ids in the text layer, 72 outline / 72 links, 5 diagram bands (band-cut weight 3) |
| Lint | 5 warnings, **0 blockers** (`untraceable_requirements` DAT-033, `kpi_subsections`, `swimlane_actors`, `kpi_rows_uncaptured`, `too_many_tbd`) |
| Rebuilt after `KPI-023` | `_missing_` 5 → **0** occurrences; §10 3 / §11 4 subsections unchanged |

## What the fixes are

* `ensure_kpi_subsections`: drafted blocks that read as the **same** canonical subsection are folded together
  instead of only the first being kept, and `_drafted_metric_rows` now reads **every** table in a block
  (new `_all_table_cells`). The eight drafted metrics now merge into `10.1` under fresh register ids
  (`KPI-001`–`KPI-008`) and are named out loud by `kpi_rows_uncaptured` as draft-only.
* `_same_system` (shared by `_integration_systems` and `_system_for_heading`): two names that share a
  two-word phrase name one system; one shared loose word ("Order API" / "Order Database") still keeps systems
  apart. A name made **entirely** of transport words (`REST API`) joins the one system that speaks that
  transport — a row can name the door without owning a room. Drafted prose about a named system is relocated
  into the register's subsection.
* `lint_spec`: `metrics_table_without_ids` warning for any §10 table with a `Metric` column and no `ID` column.
* `MISSING_ACCEPTANCE`: the internal `_missing_` sentinel in the traceability matrix and the by-role story tables
  is replaced by the document's own gap voice (`TBD — no acceptance criteria captured for this row`).
* `scripts/e2e_lmstudio.py`: 300 s timeout on the post-delivery chat POST (the agent turn is slower than the
  polling client's 30 s; the run lost its chat evidence after every artifact had been downloaded).

## Reproduce

```bash
# offline rebuild from the live state (no model calls)
.venv/Scripts/python.exe …/scratch/rebuild_offline.py …/live_state7/ba_agent.db \
    ba-20261124-051342-4b9832 …/scratch/rebuild_after2
# typeset + PDF QA of the rebuilt document
.venv/Scripts/python.exe …/scratch/typeset_after.py \
    …/scratch/rebuild_after2/functional_specification.md …/scratch/typeset_after
# gate assertions over md / typ / pdf text layer
.venv/Scripts/python.exe …/scratch/gate7_qa2.py …/live_state7 …/scratch/typeset_after
```

Harnesses stay in the scratch dir (not `scripts/`) so verification tooling does not enter the tracked tree.

## Suite after the fixes

`670 passed, 1 deselected in 177.05 s`, re-confirmed after the restated-row fix at **214.38 s**, and
**671 passed** after the transport-only-system fix (4 tests added by these fixes: metrics merged, id-less table
linted, one-system-one-subsection, transport row joins its system). `ruff check` clean,
`ruff format --check` 105 files clean, `mypy src` "no issues found in 39 source files".

## Still open

* The live run's own warnings are elicitation-side, not layout: on run #7 the gap-round budget was exhausted
  (1 open question), the review round budget closed with 7 unresolved blockers listed in the deliverable, and the
  `diagram:generate` `json_schema` rung timed out after 120 s before falling to the next rung. Run #8 finished
  with **0 PDF QA warnings**.
* `US-21`'s `_missing_` acceptance criteria appeared on run #7 and not at all on run #8 — an occasional register
  hole, not a structural one. The sentinel that printed it is fixed (`KPI-023`); the underlying hole (a captured
  row with no acceptance criteria) is an elicitation gap the linter does not yet name.
* The data behind `KPI-022` is still thin: row `INT-015` ("Adjuster policy-data review via REST API") names no
  system, so its subsection now borrows the transport-owning row's name. Elicitation should ask *which* system an
  integration row reaches, not only how.
* Run-to-run variance, not layout: `too_many_tbd` moved 110 (run #8) → 164 (run #9) on the same code, and the
  review round budget closed with 7 then 8 unresolved blockers listed in the deliverable. The spine is stable;
  what the interview captured is not.
* Not covered by this change and still owed: the reference document's sections 15–24.

# Explore: consistency review after new information — conflicts, changed sections, owner confirmation

Scheduled explore session (`openspec-explore` stance: read-only, nothing implemented, no change scaffolded),
2026-12-02. The owner's ask: *"A consistency review after new information: re-check the whole spec for conflicts, list
changed sections, and require the owner to confirm before accepting the update."*

## Elephant verification

Anchors re-checked after the run. One path was wrong in the raw report and is corrected throughout: the post-sign-off
ledger-edit lane lives in the `server` package (`src/ba_agent/server/app.py`; `deliverables_rebuilt` returns at
:562), not in a top-level module. Confirmed as cited: `critic_covered_mask` and `reset_covered_sections` in
`src/ba_agent/roles/review.py:89-102` and :237-244; `WRITABLE_FIELDS = {"baseline", "owner", "cadence"}` at
`src/ba_agent/roles/final_pass.py:21`; `_NEAR_DUPLICATE_OVERLAP = 0.8` at `src/ba_agent/spec.py:4546` (used at :4575,
reported at :5185); `LedgerItem.absorb` at `schemas.py:1108`.

The sentence smuggles in one claim the codebase argues against: **"re-check the WHOLE spec."** The bounded-critic
machinery that exists today — `critic_sections_seen/_total/_omitted`, `critic_covered_mask`, `critic_budget_chars` —
was built *because* an unbounded whole-spec critic was too expensive. The ask decomposes into three moves with
different costs and different existing hooks: **detect** conflicts, **list** what changed, **gate** acceptance on the
owner.

## 1. What exists today

### 1a. Where new information enters a finished or in-flight spec

```
                     IN-FLIGHT                                POST-SIGN-OFF
  +-----------------+    +--------------------+    +---------------------------+
  | interview answer|    | chat add_ledger_   |    | POST /api/sessions/{id}/  |
  | (ledger rows    |--->| note (chat_tools.  |    | ledger/{item_id}          |
  |  with target)   |    |  py:125-174)       |    | server/app.py:545-562     |
  +-----------------+               |                        |
        |                   find_similar + absorb    if phase==DONE:
        v                   (schemas.py:1108) --      "reopens it at DELIVER",
  _mark_dirty ->            ONLY for kind==           assembly is deterministic,
  dirty_sections            requirement; facts/       deliverables rebuilt
  (workflow.py:178-188)     decisions can still       silently. NO consistency
        |                   append dupes              check, NO changed-section
        v                   (chat_tools.py:155-171)   list, NO owner gate
  REVIEW regenerates
  only touched sections
```

- Uploads and the corpus (`server/app.py`, `knowledge.py`) feed prompts — visible in the `knowledge_<kind>_*` counters —
  but never mint ledger rows themselves; a new document becomes a conflict only once someone transcribes it into the
  register.
- The restatement path (`LedgerItem.absorb`) already has a settled *policy* for change: body stays as first captured,
  acceptance accumulates, metric columns fill only when empty — with an explicit refusal comment to the effect that
  "nobody restates a value to contradict it, and a silent overwrite of a stated number would be worse than a stale
  one." Today a contradicting baseline is therefore **not recorded at all** — neither applied nor flagged. That is the
  cleanest statement of what this feature must add.

### 1b. What "conflict" can mean, and which kinds are already detectable

| Conflict class | Detectable today? | Citation |
|---|---|---|
| Same commitment under two ids | yes — `near_duplicate_register_rows`, word overlap ≥ 0.80, severity `warning`/`user` | `spec.py:4546, 4563-4577, 5178-5190` |
| Two rows asserting **incompatible values** (dates, limits, counts) | **no** — the overlap metric finds agreement, not contradiction; `absorb` refuses both overwrite and flag | `schemas.py:1136-1143` |
| Prose/table row citing no register id | yes — `unowned_table_rows` (blocker), `untraceable_requirements` (warning) | `spec.py:4646-4655, 5149-5173` |
| Drafted ids invented / KPI trace broken | yes — `placeholder_table_row`, `kpi_trace_missing`: the two lint codes that hold the final gate | `spec.py:4660-4677`; `workflow.py:1641` |
| Section-10 metric with no captured reporting row behind it | yes — `kpi_rows_uncaptured`, `metrics_table_without_ids`, `metric_row_incomplete` (severity follows `coverage.enforce_targets`) | `spec.py:4844-4875, 4880-4882, 4931-4947` |
| Diagram vs the §7 swimlane table | structurally impossible within one assembly (the diagram renders from `_swimlane_rows`), but **possible after reopen**: `edit_ledger` on a DONE session advances from DELIVER and never re-runs the diagram phase, so the swimlane table can change under a kept diagram. `qa.py` stamps a `code_sha256` per rendered diagram — the raw material for a staleness check, not wired to this path | `spec.py:1386`; `qa.py:305` |
| Model-level semantic cross-check | the flag exists, ships off, with a measured cost rationale | `config.py:280-283` (`semantic_review: False`) |

The false-positive-flood warning is real and quantified: on the finished 2026-12-01 leg (888 ledger entries, 180 owned
ids) the near-duplicate lint fired **86 pairs at ≥ 0.80, including `KPI-003~KPI-017` and `FR-008~FR-020` at 1.00**
(`docs/baseline/10-coverage-floors-and-grounded-questions.md` §5.13), and some of those pairs sit in engine-minted
export rows. One correction to the raw report's framing: the O(n²) shape is not the problem — ~180 prepared rows × ~180
word-set comparisons is trivial CPU. **The cost of near-duplicate at scale is owner attention, not cycles.** A conflict
detector that floods worse than 86 pairs will be switched off within a week.

### 1c. Existing review machinery and its measured price

- Review is already the expensive phase: **2423.3 s of 2911.1 s accounted step time (83 %)** on the 75-minute enforced
  leg, and **709.5 s of 7938.1 model_seconds** on the finished oracle leg (`docs/baseline/10-arms-c1-oracle-dec1.json`).
- Coverage is budgeted by design: the critic sees a budget-limited slice of sections per round and needs three rounds to
  reach all of them on a 32k-char spec; `critic_covered_mask` rotates unseen sections first, and
  `reset_covered_sections` already encodes "a regenerated section has not been reviewed since it changed".
- The measured price of a pointless whole-spec re-critique sits in a code comment: **1,562 s inside one review phase
  re-critiquing an unchanged document**, ~30 identical warnings, 236 open-question rows with 45 exact duplicates
  (`workflow.py:1406-1410`).
- The critic prompt caps at 8 issues and classifies `internal` vs `user`; issue capping keeps lint blockers
  authoritative (`roles/review.py:207-217`).

### 1d. The owner-confirm lane

- **Phase.FINAL is already a "confirm before accepting the update" gate** for a narrow class: `final_pass` proposes
  register fixes restricted to `WRITABLE_FIELDS = {"baseline", "owner", "cadence"}` (`roles/final_pass.py:21`), the
  sponsor applies or skips each fix, confirms or discards derived stories, and acknowledges gate items; delivery holds
  while an item is unresolved and unacknowledged (`workflow.py:1584-1638, 1691-1807`). The fix-register pattern — id,
  item_id, field, value, applied/skipped — is the existing, tested shape for "agent proposes, owner accepts."
- Refusal destroys nothing: the gate re-parks at `AwaitKind.APPROVAL` and change-request notes become ledger rows with
  correct provenance (`workflow.py:1738-1759`).
- The human-lane invariant is shipped and tested (`tests/test_human_lane.py`; `workflow.py:685-744` as of 2026-12-02 — the range has since moved), and a modelled
  approver stamps `source: "simulated"`.
- Advisory-by-default precedent: coverage shortfalls are `warning` unless `coverage.enforce_targets: true` — "a small
  real project is told about the gap without being failed by it."
- **The hole is exactly where the feature points.** The post-sign-off lane (`server/app.py:558-562`) is the one update
  path that bypasses FINAL entirely. "Require the owner to confirm before accepting the update," read literally, would
  make the owner confirm *their own edit*; what actually needs confirming is the **cascade** — what the edit did to the
  document and which conflicts it surfaced.

## 2. Requirements sketch (house style — text only, nothing saved)

```
### Requirement: New information triggers an impact-closure re-check, not a whole-spec sweep
The session SHALL compute an impact closure — the changed register rows, every section whose narrative or register
table cites them, and every section sharing those ids — whenever a ledger row is added, absorbed or edited, and SHALL
re-check at least that closure. The full-spec critic rotation (the covered-section mask) SHALL remain the mechanism by
which sections outside the closure are still reached over rounds.

#### Scenario: A chat note refines an existing FR
- **WHEN** `add_ledger_note` folds a restatement into FR-012 via `absorb`
- **THEN** the re-check set contains FR-012's row, every section whose body cites "FR-012", and the register sections
  that render from it — and no section that cites none of the changed ids

#### Scenario: Nothing the closure can see changed
- **WHEN** a re-check request finds the ledger and document byte-identical to the last pass
- **THEN** no model call is spent and the previous verdict is reported as still current

### Requirement: A conflict finding names two statements and a kind
Every consistency finding SHALL carry the two conflicting statements verbatim, their register ids (or id plus document
line when the conflict is prose-vs-register), a conflict class (`value`, `coverage`, `staleness`, `placement`), a
severity, and an audience of `user` or `internal`. A finding whose only evidence is word overlap SHALL keep the existing
`near_duplicate_register_rows` class and SHALL NOT be raised at higher severity.

#### Scenario: A restated deadline contradicts a captured one
- **WHEN** new information states the reporting cutoff as 17:00 while DAT-005 records 12:00
- **THEN** one `value`-class finding quotes both, names both sources, and is not merged into a near-duplicate warning

#### Scenario: The owner dismisses a finding
- **WHEN** the owner acknowledges a conflict finding with a note
- **THEN** the acknowledgement persists as a gate acknowledgement and the finding stops holding, the way final-gate
  items do today

### Requirement: Every acceptance shows a changed-section list produced from recorded versions
The update flow SHALL present the list of sections whose bodies differ between the recorded pre-update document version
and the reassembled one, computed by section diff, never by model prose. With no recorded previous version the diff
SHALL degrade to the dirty-section list and say so.

#### Scenario: Post-sign-off edit
- **WHEN** a finished session's ledger row is edited through the API
- **THEN** the response and the gate payload name the sections whose rendered text changed, and flag any kept artifact
  (for example a diagram) whose source hash no longer matches

### Requirement: Accepting an update after sign-off is a gate the owner decides, advisory by default
A consistency finding at or after sign-off SHALL be advisory (`warning`) unless configured blocking, following the
`coverage.enforce_targets` precedent. The decision SHALL ride the existing APPROVAL event
(`source: "human" | "simulated"`), and a refusal SHALL re-park the gate and land the owner's notes in the ledger; it
SHALL NOT revert the owner's own edit.

#### Scenario: Simulated sponsor in a test leg
- **WHEN** an e2e leg with `--simulate-all` reaches the consistency gate
- **THEN** the simulated approver may decide it, stamped `source: "simulated"`, exactly as the final gate already does
```

## 3. Options

```
+---------------------------------------------------------------------------------+
|            WHERE A "CONFLICT" GETS CAUGHT                                       |
|                                                                                 |
|  register rows --[lint: free]--> [C] near-dup / unowned / KPI / trace codes      |
|       |                                                                         |
|       +-- closure(sections) --[critic on closure: 1-3 calls]--> [B] value /      |
|                                                               prose conflicts   |
|       |                                                                         |
|       +-- whole spec, every event --[critic x full sweep]--> [A] (the measured  |
|                                          2423 s / 83 % lane, again per event)   |
+---------------------------------------------------------------------------------+
```

| | Incremental section-delta review | Whole-spec re-check | Lint-only conflict detection |
|---|---|---|---|
| Trigger cost | 0.5-2 critic calls over the budget; seconds to tens of seconds on the local lane | 3+ rounds to cover 17 sections; 709-2423 s of review-class time **per triggering event** | ~free (pure Python; near-dup ≈ 16k set comparisons) |
| Catches | prose-vs-register, value contradiction inside the touched set, coverage regressions | the same, plus cross-section conflicts outside any closure | duplicate ids, unowned rows, KPI trace, register gaps — **not** value contradictions, not prose-vs-row semantics |
| Failure modes | closure too narrow: a constraint edited in chat that should have re-opened §6 never enters the set; needs the rotation mask to backstop | the 1,562-s re-critique-of-nothing pathology; review becomes 83 % of the run again; on 4k-8k local windows it silently truncates | the 86-pair flood returns as the headline signal, with zero recall on the contradiction class the owner described |

## 4. Recommendation and smallest slice

**Lint-first, closure-scoped model second, gate on the existing FINAL machinery.** The three asks decompose cleanly:
"list changed sections" is a deterministic diff (the versioning sibling's substrate), "require owner confirm" is already
shaped by the final gate's fix register and acknowledgements, and only "re-check for conflicts" needs a model — and that
model should run on the **impact closure** (changed rows → the sections citing them, via the same narrative id-scan
`untraceable_requirements` already performs → sections sharing those ids), with the existing rotation mask guaranteeing
the long tail still gets whole-spec coverage across rounds. Treat "whole spec" as *eventually covered*, never *re-read
per event*.

**Smallest first slice (no new model-call class):**

1. Impact-closure computation + changed-section list at the `spec_markdown` overwrite sites — consuming the
   `document_versions` / `approved_document_sha256` slice proposed in `add-deliverable-version-history`, rather than
   duplicating that storage.
2. One new lint class with the two-statement finding shape above, seeded narrowly (value contradictions only on rows
   sharing a KPI/metric id or an explicit field conflict), advisory by default per the `enforce_targets` precedent.
3. Wire the post-sign-off reopen (`server/app.py:558-562`) through a *lite* final gate: changed-section list + findings
   + one APPROVAL park with the acknowledgement lane. Fix the diagram-staleness case with the `code_sha256` the QA lane
   already stamps.

**Cheap falsifying spike (offline, no model lane — about one session):** load the finished corpus-on leg
(`ba-20261201-170611-f4d40c`, store preserved at `scratch_e2e/arms/c1-oracle-dec1/ba_agent.db`) and (i) hand-adjudicate a
sample of the 86 near-duplicate pairs plus every place §10's KPI rows and the ledger's baselines disagree, to compute
lint's *recall* on real contradictions — if it is under roughly a third, the model pass is not an add-on and the cost
model flips toward option B being mandatory; (ii) compute the closure size for each of the 180 owned ids and report the
distribution — if the median closure is a large fraction of the section set, incremental scoping buys nothing; (iii) fold
in the versioning sibling's determinism check, since both changes stand on it.

## 5. Owner questions

1. **After sign-off, does acceptance mean re-seal or amend?** Does confirming an update produce a new document version
   that must be re-approved (`approved_document_sha256` moves), or an amendment block that keeps the original approval
   valid? This is the same fork the versioning explore poses, and the two changes should make one joint decision.
2. **"Require the owner to confirm" — confirm what exactly?** Their own edit (which the shipped `edit_ledger` lane
   treats as self-approving), or the cascade: reassembled sections plus surfaced conflicts? The reading here is the
   cascade; a literal reading adds friction to the owner's fastest correction path.
3. **Blocking or advisory on day one?** Coverage warns by default; an 86-pair-grade flood arriving *blocking* would be
   worse than no review. Advisory-with-acknowledgement by default, switching to hold once finding precision is proven?
4. **Who may accept in legs?** Should a simulated sponsor be allowed to accept consistency updates (as FINAL already
   does, stamped `source: "simulated"`), or does this gate stay real-human-only like summary approval? That decides what
   the e2e legs can exercise at all.

## 6. Proposed capture (not created)

**`add-post-update-consistency-review`** — new capability `consistency-review` (findings, closure trigger, gate
semantics); touched: `functional-specification-document` (dirty/closure plumbing, assembler section diff),
`deliverable-qa` (final-gate items, diagram `code_sha256` staleness). It **depends on** the versioning sibling's
`deliverable-versioning` for the diff substrate: build that first, or make the version-record slice an explicit task
here.

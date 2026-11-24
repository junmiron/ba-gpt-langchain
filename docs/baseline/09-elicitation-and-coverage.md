# 09 — Corpus on vs corpus off, on today's code: what the pair measured, and what it did not

OpenSpec change `ground-interview-questions-and-coverage`, tasks **6.2** (live arms) and **6.3** (this record).
The machine-readable twin is committed beside this file: `docs/baseline/09-elicitation-and-coverage.json`, written
by `scripts/elicitation_measure.py` over all six arms in one pass. Every number below was read out of a bundle, a
run's own SQLite state database, or that JSON — none of it comes from a driver's log prose.

## 1. How the two new arms were driven

| | arm **A** | arm **B** |
|---|---|---|
| tag | `on3` | `off3` |
| session | `ba-20261124-221602-a0a6be` | `ba-20261124-223458-449791` |
| bundle | `outputs/ba-20261124-221602-a0a6be` (copy: `scratch_e2e/bundle_on3.zip`) | `outputs/ba-20261124-223458-449791` (copy: `scratch_e2e/bundle_off3.zip`) |
| state db | `scratch_e2e/live_state_on3/ba_agent.db` (3.7 MB) | `scratch_e2e/live_state_off3/ba_agent.db` (0.9 MB) |
| corpus | shipped: `corpus/manifest.json`, 22 sources, **594 chunks promised and 594 embedded** | control: only `docs_dir` → an empty dir, `corpus_manifest` → a path that does not exist, `require_corpus: false` |

The bundles, state databases, serve logs, generated per-arm configs (`scratch_e2e/live_config_on3.yaml`,
`live_config_off3.yaml`) and the driver itself (`scratch_e2e/live_b.py`) are retained under `scratch_e2e/` —
gitignored (`.gitignore:40`) but on disk. The Hermes scratch directory the arms ran in is pruned after 24 h idle, and
that is exactly how phase 2's `c1` evidence became unverifiable; this copy is the fix for that. The bundles are kept
**packed**, because an extracted copy of a bundle put a second `functional_specification.md` in the repo tree and the
doc-link checker resolved the design doc's bare artifact citation against it, reporting a false broken range.

Both arms run through the route the UI uses (`python -m ba_agent.cli serve` → `POST /api/sessions` → approve →
`GET …/export`), driven by `scratch_e2e/live_b.py` (untracked, but retained). Three rules make the pair mean something:

* **The shipped configuration is regenerated from the repo's own `config.yaml` at run time**, with only `state_dir`
  and `logs_dir` swapped (plus the three corpus keys for B). That means these arms — unlike the phase-2 arms — ran
  with **three** review rounds (raised in `8509159`), and with the WP1 corpus precondition, WP2 grounded prompts and
  WP5 critic packing already in the tree.
* **The interview is answered by the product's own stakeholder simulator** (`model_overrides={"human": "iq3_s"}`),
  so no external answer script drifts between arms.
* **A `--tiny` leg ran first and is excluded from every table.** Session `ba-20261124-220346-5b51f2`
  (scratch `bundle_smoke3`): it proved the plumbing — fresh state dir, corpus embedded on CPU inside 24 s
  (`document_count 21, chunks 594, bm25 true, vector_search true, embedding_provider auto->local_onnx:nomic-ai/nomic-embed-text-v1.5`)
  and a hybrid search returning 6 hits — in a run with 1 review round and 3 questions.

Model lane: **strata**, not LM Studio (`config.yaml` ships `provider: strata`; LM Studio was not running). The lane
serves exactly one model, verified against the endpoint before the runs: `iq3_s` ("Qwen3.8-Flash-Next IQ3_S",
`gpus: [0]`). The arms ran strictly sequentially because both the server port and `strata.max_concurrency: 1` allow
only one at a time.

## 2. Coverage, six arms, one instrument

`scripts/elicitation_measure.py` keeps two id counts apart on purpose: **printed** (any numbered identifier
appearing in `functional_specification.md`) and **owned** (rows a ledger row actually owns, from
`spec_stats.registers`). Coverage counts owned rows. The instrument's `KINDS` list is `(FR, NFR, INT, KPI)`, so a
`DAT` row is invisible there — arm B's `DAT-001` is footnoted rather than folded in.

| arm | answered by | questions | mean answer chars | ledger rows | ids printed | ids **owned** | owned by kind | rows w/ acceptance | TBD | lints (blockers) | corpus |
|---|---|---|---|---|---|---|---|---|---|---|---|
| phase-2 control `…130147-cb396b` | script transcript | 27 | 208 | 268 | 30 | 30 | FR 15, NFR 6, INT 4, KPI 5 | 30 | 163 | 7 (1) | not installed |
| phase-2 b1 `…154032-29d2b4` | simulator | 16 | 139 | 112 | 3 | 3 | FR 2, INT 1 | 0 | 112 | 9 (1) | 21 / 594 |
| phase-2 b2 `…160210-cdc158` | simulator | 17 | 252 | 179 | 4 | 4 | FR 3, INT 1 | 3 | 111 | 9 (1) | 21 / 594 |
| phase-2 b0 `…162532-efe6f3` (corpus off) | simulator | 18 | 299 | 193 | 9 | 4 | FR 2, NFR 1, INT 1 — the other 5 printed NFR ids were **invented** (`drafted_identifiers_invented`) | 4 | 92 | 8 (2) | corpus-free |
| **A `…221602-a0a6be`** (corpus on) | simulator | 16 | 458 | 157 | **9** | **9** | FR 5, NFR 2, INT 2 | 8 | 94 | 9 (1) | 21 / 594 |
| **B `…223458-449791`** (corpus off) | simulator | 19 | 442 | 187 | 8 | 8 | FR 4, INT 2, KPI 2 (+ `DAT-001`, outside `KINDS`) | 8 | 126 | 8 (1) | corpus-free |

Neither new arm invented an id (`invented_id_findings: []` for both) — the phase-2 corpus-off arm did, five of them.
The phase-2 rows are kept for scale, not for comparison: they ran on pre-WP1/2/5 code with two review rounds, and
the pair's answers (458 / 442 chars) sit far above theirs (139–299), which is code drift between phases rather than
a corpus effect.

## 3. The claim, and the verdict on it

The claim under test: *grounding the witness, gap and critic turns in the pinned corpus raises elicited coverage.*

**Not demonstrated.** Requirement-family rows are identical once the `DAT` row is counted honestly: **9 (A) vs 9 (B)**
— 9 vs 8 on the instrument's kinds. The one difference that changes a product outcome is the column it lands in:
**FR 5 in A against FR 4 in B**, which is why B trips `too_few_requirements: Only 4 functional requirements captured
(expected ≥5)` [blocker/user] and A does not. A's single blocker is mechanical instead —
`identifier_section_mismatch: INT-001 filed in non_functional_requirements` — so **both arms still fail their gate**,
and both remain far below the design's section-3 floors (A: FR 5 / NFR 2, B: FR 4 / NFR 0).

That +1 FR sits **inside the measured noise band**: the phase-2 arms `b1` and `b2` were the *same* configuration and
differed by exactly one FR (2 vs 3). One arm per side cannot separate a 1-FR effect from that. The honest statement is
*a directional signal, not a lift*: with the corpus available, the run reached the functional-requirement floor; without
it, it did not, and it also carried 32 more TBD placeholders (126 vs 94) and 8 more lints' worth of warnings.

## 4. What the pair does prove (all measured, first time recorded)

| telemetry | A (corpus on) | B (corpus off) |
|---|---|---|
| review rounds run | 3 | 3 |
| gap/clarify rounds | 2 | 1 |
| `knowledge_witness_queries / _chars / _empty / _refused` | 16 / 19,088 / 0 / 0 | 19 / 0 / 19 / 0 |
| `knowledge_gaps_…` | 2 / 3,186 / 0 / 0 | 1 / 0 / 1 / 0 |
| `knowledge_critic_…` | 4 / 4,772 / 0 / 0 | 4 / 0 / 4 / 0 |
| `kb_chunks` in the run's own database | 594 | 0 |
| `critic_sections_total / _seen / _omitted` | 17 / 34 / 34 | 17 / 31 / 37 |
| `critic_covered_mask` | 131071 = 2¹⁷−1 → **all 17 sections seen whole** | same |
| model calls (`llm_usage.calls`, failures 0) | 69 | 79 |
| prompt chars / completion chars | 659,814 / 118,296 | 706,418 / 136,290 |
| model minutes / wall minutes | 18.0 / 18.3 | 21.8 / 22.1 |
| review phase: calls / model minutes | 20 / 9.3 | 23 / 12.9 |
| claims by provenance | 61 `said`, 0 `confirmed`, 0 `standard` | 90 / 0 / 0 |
| corpus-exclusive-term citation (diagnostic, not a gate) | 0 / 16 = 0.0 % (mean 0.44 terms per answer, max 1) | 0 / 19 = 0.0 % (mean 0.32, max 2) |

1. **WP2's grounding is live on both sides of the toggle, and its telemetry distinguishes "nothing found" from
   "nothing looked up".** A fed 27,046 characters of corpus evidence across 22 queries; B made 24 queries and got
   0 characters, and the `_empty` counter — not silence — records that. `_refused` stayed 0 in both arms, so the
   closed-store failure mode fixed in `87fab1f` did not recur across two full runs.
2. **WP5's coverage is now measured in production, not only in a probe.** Both arms' masks say every one of the
   spec's 17 sections reached the critic whole at least once across three rounds. The fixed head/tail slice those
   arms replaced showed 10 whole and 6 entirely absent on this same kind of document
   (design `2026-11-24-grounded-writer-reviewer-pinned-corpus.md`, delivery status). The cost is visible and is not
   small: review consumed 9.3 of 18.0 model minutes in A and 12.9 of 21.8 in B — half or more of a run.
3. **The isolation control held.** B's `metrics["corpus"]` = `required false, indexed 0, chunks null` with
   `reason: "no corpus manifest at …no_such_manifest.json: the pinned corpus is not installed"`, `kb_chunks` 0 in its
   own database, and 0 characters of knowledge block across all 24 retrieval calls.

Provenance is the clear **failure**: both arms are 100 % `said` (61/61 and 90/90), zero `confirmed`, zero `standard`.
Task 5.2 says a run where every row is `said` is to be reported as a failure of that task, not a pass — reported as a
failure. The citation column remains a diagnostic: all six arms score 0.0 %, and the corpus-free arm B scores
*higher* on mean exclusive terms than arm A's maximum, which is the fourth independent reason that metric cannot gate
anything.

## 5. A defect this run exposes in the artifacts themselves

Every bundle's `metadata.json` carries `status: "running"` and `phase: "deliver"` for a run that finished. Both new
arms show it while the same session's own event log ends with `{"event": "completed", "artifacts": […]}`
(`events` id 253 in `live_state_on3`, id 286 in `live_state_off3`) and the driver's poll recorded
`status=done, phase=done`. Checked across all seven bundles produced that day — `bundle_b0`, `bundle_b1`,
`bundle_b2`, `bundle_smoke`, `bundle_smoke3`, `bundle_on3`, `bundle_off3` — the exported snapshot is `running/deliver`
in every one. So this is long-standing, not a phase-3 regression, and it matters because `metadata.json` is the
machine-readable file a reviewer trusts: the status column in §2 therefore comes from the session's events and the
driver's final poll, never from that field.

## 6. Reproduction

```bash
# from the repo root; S = scratch_e2e, the retained copy of everything the arms used
S="scratch_e2e"; export SCRATCH="$PWD/$S"
mkdir -p "$SCRATCH/empty_docs"        # arm B's docs_dir; $SCRATCH/no_such_manifest.json must stay absent
.venv/Scripts/python.exe "$S/live_b.py" smoke3 --tiny       # plumbing only, excluded from the tables
.venv/Scripts/python.exe "$S/live_b.py" on3                 # arm A
.venv/Scripts/python.exe "$S/live_b.py" off3 --no-corpus    # arm B  (the two must not overlap: one port, one slot)

.venv/Scripts/python.exe scripts/elicitation_measure.py \
  outputs/ba-20261124-130147-cb396b outputs/ba-20261124-154032-29d2b4 \
  outputs/ba-20261124-160210-cdc158 outputs/ba-20261124-162532-efe6f3 \
  outputs/ba-20261124-221602-a0a6be outputs/ba-20261124-223458-449791 \
  --corpus-db "$S/live_state_on3/ba_agent.db" \
  --json docs/baseline/09-elicitation-and-coverage.json
```

Arms may also be chained, which is how this pair actually ran: `scratch_e2e/chain_arms.sh` waits for the tiny leg's
`BUNDLE=` line, then runs A and B one after the other with 25 s gaps so the server can release port 8765.

Arm wall times: A 1,132.6 s, B 1,337.4 s (driver's own clock); the pair plus the tiny leg ran ~45 minutes end to end.
Not yet run for this change: **c2** (corpus on with `enforce_targets: true`) and a second run of each arm — task 6.2
asks for ≥2 per arm, so that box stays open.

# RS1 decision rule and run protocol — idea refiner baseline spike

Status: **COMMITTED BEFORE ANY RUN** (owner rule 2026-12-16). Branch `spike-idea-refiner-rs1`,
worktree `D:/Code/Tools/scratch/Ba_langchain/spikes/rs1` (locked). Product code: main @ `47b305f`
(config.yaml sha256[:16] `e9655d07d3790555`, byte-identical in worktree and main checkout).
This file is the pre-registered protocol. Amendments are allowed only before the batch and are
recorded here with date and evidence.

## 1. What is measured

The **current direct interview** (no refiner exists — design proposal 2026-12-12, nothing
implemented) against 6 synthetic ideas with hidden ground truth. Headroom question (design §11):
does the current interview already extract what the stakeholder knows, or does a refiner have
room to earn its cost?

## 2. Ideas and ground truth

- 6 synthetic ideas in `ideas.json`: 2 clear, 2 vague, 2 very faint (owner brief + design §11).
  All fictional; no real-customer material anywhere (design §10).
- Hidden ground truth: 15-25 atomic facts per idea, each tagged `spec_critical` or
  `nice_to_have` (owner D5). Facts live in `ideas.json` and embedded in the persona prompt; they
  NEVER enter the brief, the session state or any product input. Evaluator-side only.
- Live-test contract: the only scripted input is the idea brief. Interviewer questions and
  stakeholder answers come from the model. The persona constrains answer behaviour via prompt;
  answers are model-generated and stamped `answer_source: simulated` by the product.

## 3. Run protocol (identical for all 18 runs)

- **Lane:** owner-directed `http://127.0.0.1:8080/v1`, model `Qwen4-35B-A3B` (probe-verified
  served id, 2026-12-16). The repo `config.yaml` strata profile points at a dead `:47831`
  endpoint — owner D4: `config.yaml` is NOT touched; env overrides only; the discrepancy is
  reported in the R5 REPORT.md.
- **Session:** `store.create_session(brief, model_overrides={"default": model_id, "human": model_id}, language="en")`
  — the driver's simulation recipe (`scripts/e2e_lmstudio.py:479-499`): `model_overrides["human"]`
  is what `workflow._human_model` looks for; with it set the engine answers its own questions
  through the simulated-stakeholder path.
- **Persona:** limited-knowledge (`spike/personas/<idea-id>.md.j2`): the persona knows EXACTLY
  the embedded fact list and nothing else; outside it, it says it does not know / never decided
  it (owner D5-1). Level behaviour rules per clarity level (clear volunteers, vague answers as
  asked, faint is terse and confused by jargon). Staged by copying the repo prompt set into the
  RUN directory and overwriting `human.md.j2` there — no repo file is ever modified, and the
  harness asserts every ground-truth fact appears verbatim in the persona file.
- **Budgets:** shipped `config.yaml` values, identical for every run: `max_total_questions: 40`,
  `max_questions_per_subject: 3`, subjects 4-10, `max_gap_rounds: 2`, `max_gap_questions_per_round: 5`.
- **Turn cap and stopping rule (owner D5-3):** harness wall deadline 45 min/run, hard step cap
  300 `advance()` calls, stall guard (4 identical progress tuples). Completeness is measured at
  the **end of the interview phase**: the harness snapshots ledger/questions/plan at the
  `interview_handoff` SESSION event (`workflow._end_interview`, before CLARIFY gap rounds).
  Fallback: if no handoff event fires, snapshot at loop exit (first phase outside INTAKE/INTERVIEW)
  and record `fallback_used: true`.
- **Concurrency:** `max_concurrency` stays 1 (owner D3); all model calls are sequential.
- **Environment:** `BA_CONFIG` must be unset (harness asserts — LEG-F1). `load_config` reads
  `.env` via `load_dotenv`; pre-set env vars win over it; `run.json` records which env keys
  `.env` injected (names only, never values). Product code is the main checkout's editable
  install (same commit as the worktree base); the worktree holds spike assets only.
- **Artifacts per run** under `D:/Code/Tools/scratch/Ba_langchain/spikes/rs1-runs/<idea>-r<rep>/`:
  `run.json`, `events.jsonl` (TOKEN/REASONING counted, not stored), `interview.jsonl`,
  `ledger.json`, `plan.json`, `metrics.json`, `leak_check.json`, `match_report.md`,
  `judge_calls.jsonl`, `harness.log` (stderr/stdout redirect).

## 4. Metrics (definitions)

- **completeness** = matched facts / total facts (overall and per tag). "In the ledger" per §5.
- **turns** = questions at snapshot (`asked` = emitted; `answered` = answer non-null). Reported
  per run and per idea (mean of the 3 reps).
- **persona_invented** (owner D5-1): simulated-stakeholder answers asserting concrete content
  beyond the persona's fact list + brief. Verdicts from the judge (§5): `exceeds` or
  `contradicts`. Abstentions ("I do not know") are counted separately, never as invented.
  Measured and reported separately from `system_invented`; persona fidelity gate in §7.
- **system_invented** (owner D5-1, reported separately): ledger rows unsupported by
  facts ∪ persona answers ∪ brief/known_facts, EXCLUDING product-labeled engine rows
  (provenance `standard` on `assumption`/`open_question` kinds) which are reported separately
  as `engine_proposed`.
- **leaks** (owner D5-4): hidden facts visible in brief / plan.known_facts / plan.assumptions /
  plan.subjects / seed before elicitation. Target 0; deterministic check (§5).
- **timing:** wall per run; per-step timing derived from STEP_START/STEP_END events.

## 5. Matching protocol (owner D5-2: deterministic first, judge where needed and labelled)

- **Tokenization:** lowercase alphanumeric runs of length ≥ 3 (numbers kept as digit runs:
  "15,000" → `15`, `000` on both sides), minus a minimal English stopword list (function words
  only). Ledger item text = all scalar string/number fields concatenated (schema-agnostic).
- **Fact → ledger item:** item text = all scalar fields concatenated. containment =
  |fact ∩ item| / |fact|. **matched (deterministic)** if containment ≥ 0.60 AND shared ≥ 3.
  **judge_queue** if containment ≥ 0.40 OR shared ≥ 1. Otherwise **missing**.
- **Fact → persona answers / brief (support for system_invented):** same containment, threshold 0.40.
- **Qwen judge** (local model, same lane; every call logged to `judge_calls.jsonl` with prompt
  and raw reply, labelled as judge in the report): three judges —
  1. *fact match* (queued facts): `supports` / `partial` / `no` — does the candidate ledger item
     express the fact?
  2. *persona claim* (every substantive answer; pure abstentions pre-classified by regex and
     labelled "pre-classified abstention"): `abstention` / `consistent` / `exceeds` / `contradicts`.
  3. *system row* (unsupported candidates): `engine_labeled` / `fabricated` / `unsure`.
- **Spot-check sample:** 20 matches (fact, best ledger item, score, shared count, verdict,
  source det/judge) written to `match_report.md` for the owner (owner D5-2).
- **Threshold calibration:** if the calibration run shows obvious misses below the deterministic
  thresholds, thresholds may be adjusted ONCE before the batch, with the adjustment recorded here
  (dated, with the calibration evidence).

## 6. Decision rule (design §11, verbatim — committed before running)

> Decision: if vague and faint ideas already reach about 85% completeness with no more turns
> than clear ones, **do not build the refiner**. If completeness on vague/faint ideas is clearly
> lower (say below 80%) or turns blow up, proceed.

Applied to the mean of 3 reps per idea, per clarity level; turns compared as mean questions
asked per run (vague/faint vs clear).

## 7. Persona fidelity gate (owner D5-1)

Calibration run (`vague-1` rep 1) measures persona_invented. If the persona fabricates freely —
more than 20% of substantive answers judged `exceeds`/`contradicts`, or ANY `contradicts`
verdict — fix the persona prompt, re-run calibration, and record the fix here before the batch.

## 8. Shared-model caveat (stated plainly, per design §11 caveat + owner RS2 rule)

The simulated user, the interviewer and the measurement judge all run on the SAME local model
(Qwen4-35B-A3B). RS1 numbers are relative indicators on synthetic material, optimistic by
construction; they are not absolute product truth. Before any default flip: real-user pilots
(design §11).

## 9. Calibration and batch

- **Calibration:** 1 run — `vague-1` rep 1. Report: measured timing, batch estimate (17 remaining
  runs), persona fidelity results, leak check, match sample. Owner confirms the batch (owner D5).
- **Batch:** `run_batch.sh` runs the 17 remaining runs serially (all ideas × 3 reps minus
  `vague-1 r1`), one log per run, exit codes recorded, continues past a failed run (the failure
  is recorded; the batch continues).
- No push, no merge, no main (owner D5). The worktree stays locked; cleanup per AGENTS §9a only
  by the owning session.

## 10. Run results log (recorded post-batch, 2026-12-16 — a record, not an amendment)

- Calibration (vague-1 r1, valid re-run after the `ae44d8a` persona-staging fix; the first
  attempt is archived as `vague-1-r1-invalid-shipped-persona`): completeness 90.9%
  (spec_critical 100%, nice 77.8%), 14 questions, persona_invented 0, wall 243.7 s.
  Section 7 gate: **PASS** (0 exceeds, 0 contradicts, 0% invented). Thresholds NOT adjusted
  (section 5): no obvious sub-threshold misses in calibration.
- Batch (17 runs, spike commit `947f522`): **all exit 0**, 15:42:58–16:59:13 (68.2 min of
  model wall). The first launch attempt exited 2 on an MSYS-path bug in `run_batch.sh`
  (fixed in `947f522`; zero model calls lost, lane untouched).
- Aggregate (18 valid runs; `.scratch/reports/test/rs1_aggregate.json` in the main repo):
  completeness clear 96.15% / vague 72.73% / faint 39.42%; turns 11.17 / 12.17 / 12.33;
  system_invented 127 rows (4.5% of 2,819); persona invented 6/192 substantive (3.1%;
  5 exceeds + 1 contradicts, all clear/vague; faint clean); leaks 0 wiring (109 engine-side
  flags = 96 brief-derived plan-model re-expression + 13 plan-model domain coincidences).
- G1 owner decision (2026-12-16): **PROCEED** — the section 6 proceed-branch is met
  (vague+faint completeness 56.07% < 80%). Next phase: R2, change `add-idea-brief-ir`.
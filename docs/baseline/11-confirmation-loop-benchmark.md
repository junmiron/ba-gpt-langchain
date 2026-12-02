# 11 — The confirmation loop, live: five arms, what closed, and what the budgets really cost

OpenSpec change `add-reviewer-confirmation-session` (design:
`openspec/changes/archive/2026-12-02-add-reviewer-confirmation-session/design.md` — *the one design doc in this repo whose header
predates its own code; everything below was written after the code and the runs*). Every number here was read out of
an arm's output bundle (`scripts/gap_counters.py`, canonical counters incl. `product_tbd_recomputed`) or the arm's
own SQLite state database (`sessions.state_json`: `questions`, `open_questions`, `confirmation`), never from driver
prose. Recompute any bundle row with:

```
python scripts/gap_counters.py --json counts.json scratch/arms/<ARM>/outputs/<session-dir>
```

Machine-readable census kept beside this file: `11-arms-counts.json` (all five bundles; the void C record's
counts were captured before its scratch folder was reused by C′ — it is the one row that no longer recomputes).

## 1. How the arms were run

* **One lane for every system under test** (owner directive 2026-11-27): `http://127.0.0.1:8080/v1`, model id
  `Qwen3.8-Flash-Next NVIDIA-NVFP4` (`owned_by: basalt`). Both lanes of every run (agent + stakeholder simulator)
  hit it; topology declared `--simulate-all`.
* **One pinned brief** for the five-arm matrix (the same scenario the fill probe and reference run B used), staged
  per-arm into `scratch/arms/<ARM>/` with its own `state/`, `outputs/`, `prompts/` so a session record cannot leak
  between arms (`BA_CONFIG=live_config_<ARM>.yaml` rewrites `paths.*`; the repo-root pin file is never edited).
* **Two personas, sha256-audited into each bundle** (`persona_hash.txt`, `--persona-file`): *baseline* = the
  committed repo persona as the product shipped it (`29985f8e49785ac4…`); *parity* = autogen's `DEFAULT_PERSONA`
  copied verbatim through a staging file (`b006c11f2590cf51…`). Parity makes the two systems comparable; it is not
  proposed as a shipping default (Q4 proceeds as its own change).
* **Budgets**: arms C′/D ran the change's arm budgets — `confirmation_session: true`, max_questions 8,
  draft_cycles 2, confirmation deadline 40 min. A/B/D2 ran with the switch off. Arm wall-clock deadlines (runner):
  A 90, B/C/D2 150, D 240 min.

Honest failure log — the matrix needed retries, and the retries are themselves findings:

1. The first full cycle used a 45-min runner deadline copied from an older script: **arm A died at exactly 45 min**
   mid-review (the pre-change reference run itself needed 47m43s of model time). Budgets raised, cycle rerun.
2. The parity persona template carried a literal Jinja expression inside a `#` comment line; `StrictUndefined`
   killed both parity arms at the first interview question (`Human simulator failed: UndefinedError: 'vars' is
   undefined`). Fixed in the persona file (offline-verified through the product's template machinery before
   relaunch).
3. An inference-server outage (~15 min) killed one rerun of D and prevented C′ from starting that night; both
   relaunched.
4. **Arm D hit its 150-min runner deadline on attempt two** (mid-review, 38/77 questions, confirmation seeded 40,
   asked 1). Budget raised to 240; attempt three passed in 3h09m.

## 2. The matrix

FR/NFR are **distinct register ids** (`gap_counters`), which the notes on `10-coverage-floors-and-grounded-questions`
warned are writer-lottery numbers on this lane — read them with that grain of salt, never as a target.

| arm | persona | switch | interview ceiling | wall | TBD word / product | rendered open | OPEN rows | q (interview/confirmation asked) | confirmation close (asked/answered/cycles) | FR | NFR |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | baseline | off | 40 | 1h14m | 128 / 137 | 59 | 35 | 25 / 0 | — | 16 | 10 |
| B | parity | off | 40 | 1h46m | 212 / 234 | 66 | 34 | 31 / 0 | — | 115 | 92 |
| C′ | baseline | **on** | 40 | 49m | 134 / 143 | **39** | 35 | 23 / 8 | `question_cap` (8/8/0) | 1 | 0 |
| D | parity | **on** | 40 | 3h09m | 199 / 229 | **39** | 33 | 30 / 7 | **`deadline`** (7/7/0) | 83 | 106 |
| D2 | baseline | off | **1000** | 1h02m | 108 / 114 | 51 | 32 | 24 / 0 | ceiling never bound (24 ≪ 1000) | 2 | 0 |

Bundles: A `ba-20261127-013117-d755d4` · B `ba-20261127-100910-1744d3` · C′ `ba-20261127-170103-004a03` ·
D `ba-20261127-184925-8978b1` · D2 `ba-20261127-064608-690046`. All five `E2E RESULT: PASS`.

What the matrix says:

* **Switch ON halves *rendered* open items (59→39 baseline, 66→39 parity) and retires register rows with traced
  closure** — while full-document TBD counts stay within run-to-run noise (128↔134, 212↔199). TBD text in section
  bodies is only removed where a remediation pass regenerated the owning section, and (see §3) no live arm ever
  spent a remediation cycle.
* **Ceiling starvation does not bind production** (D2): a 1000-question ceiling changed nothing measurable against
  the 40-ceiling baseline (108/114 vs 128/137 TBD, 24 vs 25 questions). The hypothesis that killed the
  no-ceiling experiment (`3ff8011`) stays dead.
* **The persona is the dominant TBD driver** (B vs A: 212/234 vs 128/137). A simulator instructed *not* to invent
  produces **more** TBDs than the product's own persona, because the product persona volunteers concrete facts the
  writer never has to mark TBD.

## 2b. Why autogen's sample ships with 5 TBDs and ours ships with 134+ (measured 2026-11-27, after owner pushback)

Decomposing the anchor and our bundles with the same counter (all numbers re-counted from the files):

| artifact | "TBD" words in doc | …in body text | open items listed | interview/ask entries |
|---|---|---|---|---|
| autogen `examples/sample_session/functional_specification.md` (99,852 ch) | **5** | **0** (all 5 are *name* cells in the sign-off table) | ~12 (§14 six items + §23 six rows) | 33 |
| ours, C′ arm (44,352 ch) | 134 | **134** | 39 | 23+8 |
| ours, D arm | 199 | **199** | 39 | 30+7 |

So the honest anchor comparison is **~0 body-TBDs and ~12 open items (autogen) vs 134–199 body-TBDs and 39–66
open items (ours)** — a real order-of-magnitude gap, not noise. Two structural causes, both read out of the
prompt/config sources, not inferred:

1. **Our writer prompt mandates inline TBDs; autogen's forbids leaving the doc incomplete.**
   `prompts/section.md.j2:8`: "If required information is missing, write `TBD — <what is missing>` rather than
   guessing." In autogen (`lib/agents_config.yaml` "RULE FOR MISSING INFO LOOP") a checker `NEEDS_INFO` does NOT
   send the writer back — the interviewer asks the user, then the writer **"Always overwrite the entire Markdown
   file no partial updates"**, and the document returns to the checker. TBD-markers are never a legal end state.
2. **Exit gates differ.** autogen's diagram phase is gated on the checker's **READY** — the review↔ask↔rewrite
   cycle repeats until the reviewer is satisfied (its sample asked 33 questions and produced a 2.3× larger doc
   including §22-23 revision sections). Ours exits at `max_review_rounds: 2` + interview ceiling 40 and
   **"leftovers ship as open questions"** (our own config comment). The confirmation pass added by this change sits
   *after* that gate — it can only ask 7–8 questions about leftovers and (in these arms) never re-rendered a body
   section.

Consequence for this change's Group 7 reading: shipping the switch ON is still what the pre-registered rules
dictate, and §2's rendered-open-items result stands — but **the confirmation pass as scoped cannot reproduce
autogen's deliverable quality**. The levers that produced 5/12 are upstream of it: no-inline-TBD writer policy,
and a review loop gated on reviewer-satisfaction (ask→full-rewrite→re-check) rather than a 2-round budget that
ships leftovers. Recorded as the primary follow-up; §5's follow-up list leads with it.

## 3. The `target`-plumbing defect chain (found live, fixed live)

Arms C and C′ reached `confirmation_close` with all answers applied and **`fix_cycles = 0`** — the bounded
remediation pass names sections via `row.target`, and **five writers minted `open_question` rows with no target**:
the coverage-note, both clarify paths, and the review-ceiling writer (fixed together, "v1"), plus
`roles/analysis.py`, which turns every answer's `coverage_note` into a new row — the rows the confirmation queue
actually asks (fixed "v2": `section_id_for_title` for template-title subjects, prose-pattern fallback otherwise;
shared in `spec.py`). Evidence trail: `openspec/changes/archive/2026-12-02-add-reviewer-confirmation-session/arms_findings.md`.

Arm D (first run on v2) proves the plumbing live: **23 of 33 register rows carry a target** (v1 arms: 1/35), the
confirmation pass **recorded 4 touched sections** after applying answers (C/C′: 0). The mechanism is real; it had
just never had a live target to fire on before.

## 4. The budget finding, and one bug it exposes

At the 2026-11-27 shipped budgets the pass closes on the **question cap** (baseline: 8/8 asked, 100% answered,
26 questions seeded and never reached) or the **confirmation deadline** (parity: 7 asks in 40 min ≈ 5.7 min/ask;
19 of 26 seeded never reached). Per-ask cost is the binding resource, and it is persona-dependent (~4.4 min/ask
baseline). Answers that *were* applied sat on 4 touched sections when the deadline closed the pass **without
spending the 2 available remediation cycles** — `confirmation_deadline` is checked before any fix cycle can run.
A budget stop that discards completed elicitation is a defect worth its own change: the deadline should stop
*asking*, not skip regenerating sections the answers already touched. Seed **order** is the second lever: targeted
rows queue in register order, behind rows the remediation pass could never use.

## 5. Decision record (task 7.1) — the switch ships ON

Pre-registered rules, applied to the data above (criteria frozen in
`scripts/fill_probe.py::evaluate_fill_probe` and `scripts/tbd_openquestion_overlap.py` before numbers existed):

* **Rule (a) — persona-parity collapse — NOT triggered.** B's TBD (212/234) is far from the anchor 5 and above
  A's. So `confirmation_session` is not dead weight; §2's persona finding holds.
* **Rule (b) — resumed-session fill probe — fired (PASS).** On reference session `ba-20261126-191505-26f6bf` the
  loop asked 5 targeted questions, all answered, one remediation cycle closed 4/5 targeted gaps (**0.80 ≥ 0.80**),
  TBD 152→113. (`fill_probe_result.md`; caveat kept: OPEN-005 `roles_personas` 2→5.)
* **Rule (c) — both firing — did not apply** (only (b) fired).

Per the pre-registered table, (b) alone ⇒ **ship ON**. The live arms qualify it rather than overturn it: they show
the loop's *rendered*-open-item win and full-TBD neutrality **at budgets that never reached remediation** — the
mechanism's ceiling on fresh runs is unproven, not disproven. Shipped values (config.py + config.yaml):
`confirmation_session: true`, `confirmation_max_questions: 8`, `confirmation_max_draft_cycles: 2`,
`confirmation_deadline_minutes: 60.0` (measured 4.4–5.7 min/ask × 8 asks + cycle headroom; the 40-min arm budget
deadline-closed the parity arm early).

Known limits of this decision: shipped defaults ≠ arm budgets (60 vs 40 min), and no fresh live arm ran at exactly
the shipped values; the drift gate (`tests/test_config_audit.py`) passes and the scripted-gateway spine test
(`tests/test_confirmation_session.py::test_gaps_reach_the_customer_one_at_a_time_after_the_ceiling_is_spent`, which
drives a full offline session to `Phase.DONE` through the confirmation pass) shows shipped-shaped confirmation
telemetry end-to-end. The task's "fresh offline-spine session" check used that
test because `scripts/e2e_offline.py` crashes identically on pristine `HEAD` (pre-existing, out of scope).

### Follow-ups owned elsewhere

0. **The real quality gap vs the autogen anchor (§2b): a no-inline-TBD writer policy and a review loop gated on
   reviewer-satisfaction (NEEDS_INFO → ask → full rewrite → re-check) instead of `max_review_rounds: 2` shipping
   leftovers.** The confirmation pass is downstream of this gate and cannot substitute for it.
1. Deadline-stop should not skip pending remediation cycles (§4) — candidate small change.
2. Seed order: targeted rows first (§4).
3. The seed backlog vs cap-8 tension: 26–40 seeded, 7–8 asked — revisit cap only with (1) landed.
4. Q4 (persona default) stays its own change; this doc argues parity is a benchmark device, not a recommendation.

## 6. Artifact-quality fixes (same night, owner-approved after the arm D audit)

The owner audit of the arm D deliverable found three shipped-artifact defects. All three are fixed; the
satisfaction-gated rewrite loop (part of follow-up 0) is **not** — see the note.

1. **Register-id collisions — `align_register_rows` (spec.py), run at the end of `assemble_spec`.**
   Full enumeration (retracting the earlier "13" from the text-stem scan, which missed near-identical rows):
   the arm D body tables repeat register ids **18 times** inside register sections (13 KPI + 5 NFR rows
   restating an entry whose id was already used, plus rewrite/dedup effects). The pass rewrites an id cell
   whose requirement text matches a different ledger entry, keeps the first occurrence per section, and
   strips the id cell (`—`) of later restatements — rows survive as unlabelled prose; nothing is deleted.
   Only sections 3/4/10/11 are touched; §12+ cross-references and the appendix stay legal. Replay on the
   real arm D bundle + its real ledger: 18 stripped, collisions 18 → 0, document −109 chars (id cells only).
   A defensive `duplicate_register_ids` lint (`lint_spec`) fires if any path bypasses the alignment.
2. **The in-run mermaid flake — one automatic retry (`render_svg_local`, mermaid_utils.py).** The observed
   failure mode is exit-code 0, empty stderr, **no SVG written**; the same source renders fine seconds
   later (standalone probe: 232,217-byte SVG). One retry distinguishes the flake from a broken source.
3. **The E2E gate — `scripts/e2e_lmstudio.py` now fails on the artifact, not just its presence.** It reads
   `checks.diagram_render_failures` from `pdf_qa.json` (and a missing `pdf_qa.json` / failing `html.ok`).
   This matters because the product QA's own `ok` flag stayed **`true`** on arm D with both diagrams
   missing (warnings-only). Simulated against the real bundles: arm D → FAIL naming both diagrams;
   the render-fixed `-render2` bundle → PASS.
4. **Writer policy — `prompts/section.md.j2` no longer mandates inline `TBD —`.** The hard rule now forbids
   placeholder prose and points at the rendered Open-questions list (grounded: `writing.py:52` always passes
   `open_questions_lines(state)` to the template; the confirmation session seeds those rows). Generated-table
   placeholders (e.g. a `TBD` priority cell in the ledger tables) remain — they are honest product output.

Verification: `tests/test_register_id_alignment.py` (9 passed — dedup, rewrite, phantom-id strip, section
scoping, lint on/off, mermaid retry/give-up, prompt content); suite **4 failed (the pre-existing four) /
812 passed**; mypy clean; ruff clean except the pre-existing `SIM112`.

Still open from follow-up 0: the bounded **satisfaction-gated rewrite loop** (NEEDS_INFO → ask → full
rewrite → re-check) is not implemented — the shipped confirmation session approximates it by asking the
register's gaps within budget. The TBD-count effect of fix 4 is unmeasured until the next arm run.

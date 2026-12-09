# Design

## Context

See proposal.md — Why. Current state that shapes the approach (re-verified during the Phase 2 audit):

- `AGENTS.md` (combined policy, §1–13) and the §11 `.gitignore` entries are committed (`17b653b`);
  AGENTS.md is 17,390 chars (warn 18,000 / truncate 20,000 — thin headroom, do not grow it).
- Hygiene checker exists as a plan input (`.scratch/changes/_pending/inputs/check_workspace.py`);
  current tree: **13 errors / 4 warnings** — every error a `top-level-dir` disposition, every warning
  a tolerated cache. The `egm-stray` error cleared 2026-12-07 on direct owner instruction (untracked
  `8b4a0c6`, moved to `.scratch/reports/drift/`).
- `openspec/` is policy-conformant: only `config.yaml`, `specs/` (7 capabilities), `changes/`
  (`archive/` + this change). No `memory/`, `artifacts/`, `_scratch/`, `project.md`, no forbidden
  subfolders inside any change.
- Tool output at/around root: `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `__pycache__/`
  (tolerated, warned), `.coverage` (ignored file at root), `src/ba_agent.egg-info` and
  `src/ba_agent/__pycache__` (ignored). No tool config redirects any cache yet.
- CI (`.github/workflows/ci.yml`; ubuntu; py 3.11 + 3.13): ruff check + format --check over
  `src tests scripts`, `mypy src`, `scripts/config_audit.py`, `node --check` on the web app,
  `pytest -q` (addopts deselect `live`), `scripts/e2e_offline.py` offline acceptance.
  CI does **not** run `check_workspace.py` or `scripts/doc_link_check.py`.
- Harness shadow files: none of `.hermes.md`, `HERMES.md`, `AGENTS.override.md`, `CLAUDE.md`,
  `opencode.json`, `.opencode/`, `.hermes/`, `.agents/`, `.claude/` exist (Gate M1; re-verified in audit).
- READMEs exist in `scripts/`, `src/`, `src/ba_agent/` and `artifacts/`, `roles/`, `server/`, `tools/`,
  `web/`; none under `tests/`. Phase 4 bootstrap therefore uses `target_filename=EGM.md` wherever a
  README exists (AGENTS.md §7).
- Tracked root files that are legitimate project content: `AGENTS.md`, `README.md`, `CHANGELOG.md`,
  `config.yaml` (app config), `.env.example`, `pyproject.toml`, `uv.lock`, `.gitignore`.
  `.env` itself is ignored and must never be read.

Constraints: AGENTS.md §3 (`.scratch/` is the only temp home; subfolders `tmp/`, `changes/_pending/`,
`changes/<change>/`, `reports/drift/`, `reports/test/`, `cache/`), §7 (EGM artifact locations;
contracts hold no requirements), §8 (tiers; evidence per command), §13 (live E2E never part of this
change's verification). Plan ground rules: nothing moves or deletes before G1; the human commits after
each phase; untracked/ignored content removed by the migration goes to
`.scratch/changes/align-workspace-with-agents-policy/quarantine/` and is kept until G4.

## Goals / Non-Goals

**Goals:**
- Root, `openspec/` and tool output conform to AGENTS.md, proven by `scripts/check_workspace.py` exit 0
  (and `--strict` clean of findings once caches are redirected).
- A G1-approved `ALLOWED_TOP_LEVEL_DIRS` allowlist reflecting the real tree.
- Tool caches/output redirected under `.scratch/` with the smallest config edit per tool.
- The hygiene check promoted into `scripts/` and wired into the local Tier 2 command.

**Non-Goals:**
- No production code behavior change; prompts/personas stay FROZEN.
- No spec backfill, no drift-fix work (follow-up changes via the propose flow).
- No live E2E legs (§13: none is motivated by this change).
- No CI edits without separate human approval (plan phase 3 step 7).

## Decisions

- **D1 — Specs skipped.** The change alters no system behavior; `.openspec.yaml` declares
  `skip_specs: true`, the schema-sanctioned opt-out for pure tooling/docs changes. Alternative
  rejected: inventing a `workspace-hygiene` capability — that describes process, not system behavior,
  and inventing requirements to satisfy validation is forbidden.
- **D2 — Quarantine instead of delete for untracked/ignored content.** Anything the migration removes
  from the tree but that git cannot restore lands in the change's `quarantine/` folder until G4
  (plan rule 4). Tracked files are deleted from the working tree only as the G1 table approves.
- **D3 — Smallest config edits for tool output.** pytest `cache_dir` (+ `--basetemp`), coverage
  `data_file`/report path, mypy `cache_dir`, ruff `cache-dir` — each redirected under `.scratch/`,
  no behavior change, no new dependencies, no `addopts`/marker changes (`-m 'not live'` stays as is).
- **D4 — `check_workspace.py` promotes to `scripts/`.** The project's scripts home is `scripts/`
  (already hosts `config_audit.py`, `doc_link_check.py`, README). AGENTS.md §8 step 3 already names
  `scripts/check_workspace.py`, so no policy edit is needed. Allowlist set from the G1 table; cache
  entries leave `TOLERATED_TOP_LEVEL_DIRS` once redirected (D3).
- **D5 — This design.md is the decision log** (plan rule 7); working notes and the audit live in
  `.scratch/changes/align-workspace-with-agents-policy/`.

## Allowed top-level entries

Provisional table — frozen as the G1 allowlist after the audit classifies every entry:

| Entry | Class | Notes |
|---|---|---|
| `.git/`, `.github/` | KEEP | git metadata + CI workflow |
| `.scratch/` | KEEP | policy temp home (§3) |
| `openspec/` | KEEP | planning home (§1), already conformant |
| `src/`, `tests/`, `scripts/`, `docs/` | KEEP | project source, tests, tools, docs (§2/§5; `docs/e2e_*.md` are permanent §5 exceptions; `docs/designs/` disposition is a G1 item) |
| `prompts/` | KEEP (probable) | FROZEN prompt surface — real project content, tracked |
| `vendor/` | KEEP (probable) | vendored Typst binary + Inter fonts (tracked subset re-included via `.gitignore`) |
| `corpus/`, `data/` | pending audit | app data; audit determines the tracked/ignored split |
| root files: `AGENTS.md`, `README.md`, `CHANGELOG.md`, `config.yaml`, `.env.example`, `pyproject.toml`, `uv.lock`, `.gitignore` | KEEP | tracked project content |
| `.venv/`, `__pycache__/` | ecosystem | §3 rule 2 — gitignored in place, allowed |
| `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/` | redirect | tolerated now; move under `.scratch/cache/` (D3), then drop from tolerated list |
| `state/`, `logs/`, `outputs/`, `e2e_outputs/`, `uploads/` | pending audit | runtime output dirs — audit classifies KEEP/MIGRATE/DELETE-CANDIDATE |
| `scratch/`, `scratch_e2e/`, `scratch_probe/`, `.scratch_probe/` | pending audit | scratch-like — migrate needed content into `.scratch/`, quarantine the rest, remove empty dirs |
| `.coverage` | DELETE-CANDIDATE | ignored coverage data file at root; redirect (D3), then remove |

## Migration map

Old location → new location → decision. **Filled from the Phase 2 audit
(`.scratch/changes/align-workspace-with-agents-policy/audit.md`), frozen at Gate G1
(owner-approved 2026-12-07), executed in phase 3.** `quarantine/` below =
`.scratch/changes/align-workspace-with-agents-policy/quarantine/`.

| Old | New | Decision |
|---|---|---|
| `2026-11-23_DRIFT_REPORT.md` (root, tracked) | untracked in `8b4a0c6`, then `.scratch/reports/drift/` | done pre-change, owner-approved; §7-designated home |
| `e2e_outputs/` (893 files, 81 MB) | `quarantine/e2e_outputs/` | U1 quarantine, moved 2026-12-07. G4 record: newest mtime **2026-12-02 12:42** (`state/ba_agent.db-shm`); 11 top-level entries (`baseline`, `outputs`, `p0-live`, `p0-offline`, `state`, `v2-baseline-live{,2,3}`, `v2-baseline-offline`, `v2-baseline-offline-restore`, `v2-live-probe`); owner may back up the newest run outside the repo before G4 deletion |
| `scratch_probe/` (3 files) | `quarantine/scratch_probe/` | U2 quarantine — checks (a)–(e) all pass; zero references anywhere in scripts/configs/CI/src/tests |
| `.scratch_probe/` (10 files) | `quarantine/.scratch_probe/` | U2 quarantine — zero references anywhere |
| `scratch/` (2,335 files, 175 MB) | `quarantine/scratch/` | **Owner ruling #2 (2026-12-07)**: pre-check confirmed gate/CI/tests never invoke `scripts/qa/pagination_flow_acceptance.py` or `pagination_rerender_determinism.py` → quarantined; counts 2,335 before = 2,335 after, zero errors. Follow-up recorded: retire or re-point those qa scripts + remove the dead `doc_link_check.py` skip entry |
| `scratch_e2e/` (1,770 files) | **HELD — stays at root** | **Owner ruling #1 (2026-12-07)**: not moved in this change; temporary allowlist entry added with the owner's verbatim removal comment; nothing written into it; no AGENTS.md change |
| `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, root `__pycache__/`, `.coverage` | deleted; caches redirected to `.scratch/cache/{pytest,mypy,ruff,coverage}` via pyproject | owner table edits + U4/U5; verified: tool runs recreate caches **only** under `.scratch/cache/`, no `.coverage*` in root after a `--cov` run |

## G1 final allowlists (frozen 2026-12-07, as implemented in `scripts/check_workspace.py`)

`ALLOWED_TOP_LEVEL_DIRS` — every exception carries its removal condition in-file:
`.git`, `.github`, `.scratch`, `.venv`, `venv`, `src`, `tests`, `scripts`, `docs`, `openspec`,
`prompts` (FROZEN §13 oracle surface — never remove), `vendor`, `corpus`, `data`,
`state`, `logs`, `outputs`, `uploads` (U3 app runtime dirs — removal condition: the
"make runtime paths configurable" follow-up relocates them), `__pycache__` (owner table edit: allowed, not tolerated — F5: cannot be project-redirected;
removal condition: root `__pycache__` stops being created), `scratch_e2e` (ruling #1: temporary
exception — removal: after `redirect-e2e-outputs` is archived; that change re-points the driver,
preflight and qa readers and quarantines this folder).
`TOLERATED_TOP_LEVEL_DIRS` = **empty** (owner table edit: must be empty at the end of phase 3 —
the three tool caches are redirected, so a reappearance at root is now an ERROR by design).
`ALLOWED_ROOT_MARKDOWN` = `readme.md`, `agents.md`, `changelog.md` (trimmed from the script's
generic default to the three root docs this project has; a new root .md must arrive through an
OpenSpec change, not by extending this set).

## Finding disposition map (phase-2 baseline: 13 errors / 4 warnings)

| Phase-2 finding | Disposition | Phase-3 state |
|---|---|---|
| E `scratch_probe/` | quarantine (U2) | moved ✓ |
| E `.scratch_probe/` | quarantine (U2) | moved ✓ |
| E `e2e_outputs/` | quarantine (U1) | moved ✓ |
| E `corpus/` | allowlist — tracked app data | allowed ✓ |
| E `data/` | allowlist — tracked app data | allowed ✓ |
| E `prompts/` | allowlist — FROZEN §13 surface | allowed ✓ |
| E `vendor/` | allowlist — vendored Typst + fonts | allowed ✓ |
| E `state/`, `logs/`, `outputs/`, `uploads/` | allowlist — U3 app runtime dirs (gitignore confirmed: `.gitignore:7,10,8,13`) | allowed ✓ |
| E `scratch/` | quarantine (ruling #2 — clean invocation pre-check) | moved ✓ (2,335 = 2,335 files) |
| E `scratch_e2e/` | temporary allowlist entry (ruling #1) | allowed ✓ — removal after `redirect-e2e-outputs` |
| W `.pytest_cache/` | redirect (pyproject `cache_dir`) + delete | done ✓ |
| W `.mypy_cache/` | redirect (pyproject `cache_dir`) + delete | done ✓ |
| W `.ruff_cache/` | redirect (pyproject `cache-dir`) + delete | done ✓ |
| W `__pycache__/` | **allowed** per owner table edit (not tolerated) | allowed ✓ |

End state after owner rulings #1/#2 (verified 2026-12-07): **0 errors / 0 warnings** —
`python scripts/check_workspace.py --strict` exits 0.

## Out-of-scope follow-ups

- Spec backfill for current behavior; fixes for bootstrap/drift findings — separate OpenSpec changes.
- Adding `check_workspace.py` / `doc_link_check.py` to CI — only with human approval.
- Any production code change; any prompt/persona edit (FROZEN, explicit owner approval only).
- Live E2E legs — §13 triggers only; none motivated here.
- **Make runtime paths configurable** (`state/`, `logs/`, `outputs/`, `uploads/`) — optional
  follow-up recorded per owner U3. Until it lands, the four dirs are allowlisted as code-declared
  app runtime defaults (`config.py:359-361`, `config.py:428`, `tools/sandbox.py:88`), each
  confirmed gitignored.
- **`redirect-e2e-outputs` (class LOW — must land BEFORE the next live E2E leg)** — owner decision on
  U1, 2026-12-07: send E2E run output and `launch_record.txt` to `.scratch/reports/e2e/<run-id>/`.
  Scope inputs from the pre-move investigation (audit.md §12): `scripts/e2e_offline.py:258,261`
  (`--keep` → hardcoded `ROOT/"e2e_outputs"`), `scripts/baseline_sample.py:318,322-328`
  (`--root` default `e2e_outputs/baseline`, `--keep`-gated), `scripts/doc_link_check.py:52`
  (dead `_SKIP_DIRS` entry after the quarantine), `scripts/ceiling_postmortem.py:29` (stale
  docstring example), `scripts/README.md:75` + root `README.md:254` (stale doc prose), and the
  preflight/runbook `launch_record.txt` location (`<leg-root>/launch_record.txt` →
  `.scratch/reports/e2e/<run-id>/`). Live-leg output already lands in the leg root via the arm
  config's absolute `paths:` (enforced by `e2e_preflight.py:131-146`), so the driver itself needs
  no path change — only the opt-in `--keep` writers and the record location.
  Owner expansion (G1, 2026-12-07) adds: the arm-config templates and runbook examples that name
  `scratch_e2e/` leg roots; **removal of the `e2e_outputs/` line in `.gitignore:9`**; and the live
  `scratch_e2e/` references that block its quarantine (`e2e_lmstudio.py:265-266` driver-log
  mkdir/write, `e2e_preflight.py:22,226-237` check 6) — these must be re-pointed to
  `.scratch/reports/e2e/<run-id>/` **before** `scratch_e2e/` can move. New leg roots must still
  satisfy the preflight rule (four absolute `paths:` under the leg root, `e2e_preflight.py:131-146`)
  — verify that at implementation time.
  **Ruling #3 (2026-12-07): this is the FIRST follow-up to land**, and it must also quarantine
  `scratch_e2e/` and remove its temporary allowlist entry from `scripts/check_workspace.py`.
- **Retire or re-point the qa pagination scripts** (ruling #2 follow-up):
  `scripts/qa/pagination_flow_acceptance.py` + `pagination_rerender_determinism.py` read frozen
  evidence from the now-quarantined `scratch/` tree (`scratch/goldfish/28_adversarial/`,
  `scratch/goldfish/28_backup_control/`) — they break against the new location; retire them or
  re-point them at the quarantine tree (or wherever the evidence is kept), and remove the
  now-dead `"scratch"` entry from `doc_link_check.py`'s `_SKIP_DIRS`.

## G1 decisions (recorded as given)

**U1 — `e2e_outputs/`: QUARANTINE (owner, 2026-12-07).** Same treatment as the other scratch
folders: move into this change's `quarantine/`, kept until G4. **No allowlist entry; no AGENTS.md
exception.** The mandated pre-move investigation ran and is reported to the owner (audit.md §12):
the directory is entirely historical (893 files, 81 MB, mtimes 2026-11-09 → 2026-12-02; all 50
`ba-*` session dirs are November; zero December legs — the current regime writes leg roots under
`scratch_e2e/`). No CI, `config.yaml`, `pyproject.toml`, test or product-code reference exists.
The only script references are two opt-in `--keep` writers (which would recreate the directory —
still gitignored — until `redirect-e2e-outputs` lands), one dead skip-list entry, one stale
docstring example and stale README prose; all reported, none edited in this change. The ledger and
all three `docs/e2e_*.md` contain **zero** `e2e_outputs` references; historical mentions live only
in `docs/baseline/` (3 files) and `docs/designs/` (2 files).

Owner conditions attached to U1:
- At **G4**, show the quarantined tree's size, newest-modified date and top-level contents
  **before** permanent deletion; the owner may back up the newest run outside the repo first.
- When the owner hands over the phase-3 commit SHA, write **one single LOW ledger entry** noting
  that the `e2e_outputs/` evidence was removed and older cited paths no longer resolve; **never
  edit existing ledger rows.** Factual note for that entry: the ledger itself never cited an
  `e2e_outputs` path — the paths that stop resolving are the `docs/baseline/` and `docs/designs/`
  citations listed in audit.md §12; wording to be confirmed with the owner at entry time.

**U2 — quarantine the four scratch-like folders, checks first (owner, 2026-12-07).** Checks:
(a) nothing tracked — 0 tracked files in all five folders ✓. (c) `git worktree list` — single
worktree, none inside the folders ✓. (d) collect-only before **and** after the moves:
966/967 (1 deselected) — unchanged ✓. (e) no path-length or locked-file failures ✓.
(b) **fired for `scratch/` and `scratch_e2e/`**: script references block those two moves and are
reported to the owner (G1 blocker report below); `scratch_probe/`, `.scratch_probe/` and (per U1)
`e2e_outputs/` moved to `quarantine/` with zero failures.

**U3 — keep `uploads/`; allowlist the four app runtime dirs** (`state`, `logs`, `outputs`,
`uploads`) as code-declared paths with comments; each confirmed gitignored (`.gitignore:7,10,8,13`);
"make runtime paths configurable" recorded as an optional follow-up. `src/ba_agent.egg-info` is
**not** at the root → kept, no allowlist entry (owner table edit); gitignored (`.gitignore:23`
`*.egg-info/`), 0 tracked files.

**U4 — measured A/B; system temp accepted as a documented exception (owner rule applied).**
Representative subset: 9 tmp-heavy test files, 175 tests. Variant A (system temp, default):
**175 passed, 25.94 s pytest / 34 s wall, exit 0**. Variant B (`--basetemp=.scratch/tmp/pytest-ab`,
dedicated subfolder per the "never `.scratch/tmp` itself" rule): **rc=124 at the 200 s cap,
~52/175 done**. Variant C (`D:/Code/Tools/scratch/Ba_langchain/pytest`): **rc=124 at cap,
~54/175 done**. Both are ~25x slower per test (faulthandler dump: asyncio `windows_events._poll`
waits — consistent with F1's full-suite >600 s). No location is close → pytest tmp stays on the
system temp dir as a **documented pytest-only exception**. pyproject comment: applied ✓.
AGENTS.md §3 one-liner: **BLOCKED — the protected-file guard timed out without an owner response;
not retried, not worked around.** Ready text (244 chars → AGENTS.md 17,634, under the 18,000 warn
line) is in the phase-3 report for the owner to apply or approve a retry. Tools-scratch residue
cleared per §4 rule 8.

**U5 — coverage redirect applied and verified.** `[tool.coverage.run] data_file =
".scratch/cache/coverage/.coverage"` added; stale root `.coverage` (52 KB, gitignored, untracked)
deleted; one `--cov` run: exit 0, **no `.coverage` or `.coverage.*` in root**, data file present
under `.scratch/cache/coverage/` (53,248 B).

**U6 — branch + tag created.** `chore/align-workspace` created and `pre-alignment` tagged, both
at `8b4a0c6` (2026-12-07). Per-phase commits on the branch; the phase-3 commit is the owner's.
At merge, design.md records: **class LOW, no named question, no E2E proposed** (this paragraph is
that record, pre-filled at the owner's direction).

## G1 blocker report — `scratch/` and `scratch_e2e/` HELD (U2(b))

Per the owner's rule, script/config/CI references **block** the move and are reported here.
Ledger / `docs/e2e_*.md` / `docs/baseline/` / `docs/designs/` references are historical and did
**not** block; no references to either folder exist in `config.yaml`, `pyproject.toml` or CI.

**`scratch_e2e/` — functional references (a move breaks these):**
- `scripts/e2e_lmstudio.py:265-266` — the live driver mkdirs `scratch_e2e/` and writes
  `e2e_driver_*.log` there (the next leg would recreate the folder at root).
- `scripts/e2e_preflight.py:22,28,36,226-237` — check 6 requires `scratch_e2e/` + PID-suffixed
  driver logs; a move fails the next leg's preflight.
- `scripts/qa/pagination_confirm_numbers.py:15`, `pagination_flow_acceptance.py:55-71`,
  `pagination_rerender_determinism.py:17-21` — read frozen leg-root PDFs
  (`final_oracle_review_20261202/…`, `pagination_control_20261203/…` — both present on disk).
- Docstring/usage examples only: `arm_census.py:3,12`, `offline_spine_probe.py:21`,
  `ceiling_postmortem.py:29`. Comment: `row_provenance.py:109`.

**`scratch/` — functional references:**
- `scripts/qa/pagination_flow_acceptance.py:3,39` — reads `scratch/goldfish/28_adversarial/`.
- `scripts/qa/pagination_rerender_determinism.py:4,16,20` — reads
  `scratch/goldfish/28_backup_control/`.
- `scripts/doc_link_check.py:18,57-61` — `_SKIP_DIRS` entry `"scratch"`: becomes dead-but-harmless
  after a move (same class as the `e2e_outputs` entry).
- Docstring examples: `corpus_audit.py:30,32`, `ceiling_postmortem.py:30`. Prose:
  `tbd_openquestion_overlap.py:5-6`. **False positives** (local variable `scratch` over
  `tempfile`, unrelated to the repo folder): `src/ba_agent/artifacts/__init__.py:52-53`,
  `roles/diagram.py:54`.

**Options for the owner:** (i) hold both until `redirect-e2e-outputs` re-points the live refs,
then quarantine (recommended for `scratch_e2e/`); (ii) move now and accept the listed breakages
(the qa scripts' frozen-evidence reads are historical); (iii) allowlist both temporarily.
**Ledger-wording note:** the ledger-cited run `ba-20261204-210952-2b9ac6` resolves at
`scratch_e2e/leg_r34_20261204/outputs/ba-20261204-210952-2b9ac6` — still on disk. If
`scratch_e2e/` is later quarantined, that cited path stops resolving and the single LOW entry
must name it.

**Rulings (owner, 2026-12-07, after the report):** #1 `scratch_e2e/` HELD — temporary allowlist
entry with the owner's verbatim removal comment; nothing in AGENTS.md; no new files written
there. #2 `scratch/` — the invocation pre-check came back clean (no gate/CI/test references to
either qa script) → quarantined: 2,335 files before = 2,335 after, 175 MB, zero errors;
follow-up recorded to retire or re-point those scripts and remove the dead `doc_link_check.py`
skip entry. #3 `redirect-e2e-outputs` is the **first** follow-up and must also quarantine
`scratch_e2e/` and remove its temporary allowlist entry. #5 no AGENTS.md edits by the agent —
the owner pastes the §3 exception line personally. #6 the ledger row waits for the owner's
commit SHA **and** the owner's wording; one new row, never edits to existing rows.

## Risks / Trade-offs

- [A move breaks a tool that hardcodes the path] → only G1-approved moves; the audit records
  references to each item before it moves; Tier 2 + `check_workspace.py` re-run after the batch.
- [Redirected caches start cold, first runs slower] → acceptable; caches are regenerable. Phase 2
  baselines prove results, not cache warmth, are unchanged.
- [Quarantine accumulates in the ignored tree] → reviewed and disposed only at G4 with owner approval.
- [Allowlist too permissive hides future strays] → allowlist is set from the audited real tree and
  approved at G1; `--strict` fails on warnings too.
- [AGENTS.md headroom is thin (610 chars to the warn line)] → this change grows no policy file;
  §8 step 3 already names the promote target, so no AGENTS.md edit is required.

## Audit findings (phase 2, 2026-12-07)

Full audit with evidence: `.scratch/changes/align-workspace-with-agents-policy/audit.md`.
Decision-relevant findings:

- **F1 — repo-internal pytest tmp is catastrophically slow on this machine.** A full-suite run with
  `--basetemp=.scratch/tmp/pytest-baseline -o cache_dir=.scratch/cache/pytest` did not finish in 600 s
  (faulthandler 60 s dump fired; tmp dirs show it reached the u–z tests). The default-flag baseline
  re-run: **966 passed / 1 deselected / 222.58 s / exit 0**. Phase 3.5 must A/B each redirect with a
  measured run; fallback = redirect `cache_dir` only, keep pytest tmp at the system default, and record
  the machine-specific §3.5 exception here (owner decision **U4**).
  **RESOLVED (U4 A/B, 2026-12-07):** system temp accepted as the documented pytest-only exception;
  `cache_dir` redirected; measured numbers in "G1 decisions" above.
- **F2 — `--basetemp` parent must pre-exist.** The tmp machinery mkdirs without `parents=True`; a
  missing `.scratch/tmp/` produced 413 setup errors (`WinError 3`) in 19.8 s. Any Tier-2 wrapper using
  a repo-internal basetemp must `mkdir -p` first.
- **F3 — `scratch_probe/` is ignored via the `state/` pattern** (only content: `state/ba_agent.db*`
  probe residue) — quarantine candidate.
- **F4 — doc gate's `TFM_BA_GPT` baseline root is intentional** (`docs/ANALYSIS.md` reviews the parent
  folder; its citations resolve against that baseline). Not a misconfiguration.
- **F5 — `__pycache__` cannot be project-redirected**; it stays in `TOLERATED_TOP_LEVEL_DIRS`. The
  plan's "move tolerated caches once redirected" applies to `.pytest_cache/`, `.mypy_cache/`,
  `.ruff_cache/` only.
- **F6 — root `.coverage` and stray caches are bare-python tool-run residue**; phase 3 cleanup targets;
  no config or CI step depends on them today.
- **F7 — `config_audit.py` requires the project env** (`uv run python scripts/config_audit.py`); bare
  `python` fails on `import ba_agent`. CI is unaffected (it installs the package first).

## Local Tier 2 command set (frozen in phase 3; run from the repository root)

```text
uv run --frozen ruff check src tests scripts
uv run --frozen ruff format --check src tests scripts
uv run --frozen mypy src
uv run --frozen python scripts/config_audit.py
uv run --frozen python scripts/doc_link_check.py
openspec validate --all
uv run --frozen pytest -q
uv run --frozen python scripts/check_workspace.py
```

pytest addopts carry `-m 'not live'` (never pass a custom `-m`); no `--basetemp` — pytest tmp
stays on the system temp per the U4 exception; coverage (`--cov`) writes under
`.scratch/cache/coverage/`. `check_workspace.py` is **local-only**; CI wiring is a recorded
follow-up (owner: "local Tier 2 only").

Closing run (2026-12-07, after rulings #1–#6, from the repository root):
`check_workspace.py --strict` → **0 errors / 0 warnings, exit 0** (ruling #4 satisfied);
ruff check + format --check exit 0 (163 files); mypy exit 0 (41 files); config_audit exit 0
(77/0/0); doc_link_check exit 0 (49 documents, 0 broken); `openspec validate --all` 8/0;
collect-only 966/967 unchanged; full offline suite **966 passed / 1 deselected / 235.48 s /
exit 0** (log: `.scratch/reports/test/phase3-closing-suite.log`). The `gate.py` closing
evidence named in ruling #4 was **not** produced: no such file exists in this repository (full
search documented under Open Questions) — no run id has been fabricated.

## Migration Plan

Phases 1–3 of `WORKSPACE_ALIGNMENT_PLAN.md`, gated: G1 (disposition table) before any move; the human
commits after each phase as rollback points. Phase 0 was the human's preparation: AGENTS.md, .gitignore,
OpenSpec init are confirmed done; phases 1–2 proceeded on `main` by owner direction, and from U6
(2026-12-07) phase-3 work lives on branch `chore/align-workspace`, tagged `pre-alignment` at
`8b4a0c6`. Rollback: revert the phase commit; quarantine restores ignored content. Phases 4–7 follow separately under their own authorizations and gates (G2–G4).

## Open Questions

- Phase 0 item 2 (branch `chore/align-workspace`, tag `pre-alignment`) — **done via U6 (2026-12-07)**,
  both at `8b4a0c6`. Items 7–8: the tools directory exists (`D:\Code\Tools`); the only outside-repo
  artifact phase 3 created was the U4 variant-C basetemp, cleared per §4 rule 8. Not blocking.
- **Resolved by owner rulings (2026-12-07):** the HELD-folder ruling (#1 `scratch_e2e/`
  temporary allowlist entry; #2 `scratch/` quarantined after a clean invocation pre-check);
  the AGENTS.md §3 line (#5 — the owner pastes it personally; the agent does not edit
  AGENTS.md); the ledger flow (#6 — one new row after the owner's SHA + the owner's wording;
  never edit existing rows).
- **Awaiting owner:** the phase-3 commit (task 3.8); the ledger wording + SHA (#6).
- **Discrepancy — rulings #4/#6 name files that do not exist in this repo:** there is no
  `gate.py` project gate and no `scripts/check_gate_claims.py` — not at the root, not in
  `scripts/` (full inventory checked), not anywhere in the repo (all-depth find, `.venv`
  excluded), not in the complete git history of any branch (added or deleted), and not in any
  sibling project under `D:\Code\Ba_gpt` (depth-3 search). The only `gate.py` in the tree is
  `scratch_e2e/final_oracle_review_20261202/gate.py` — a one-off December-2 leg-metadata
  printer (no claim check, no run id), inside the HELD folder. The quarantined goldfish notes
  mention `cache/scratch/gf31_probe_gate.py` / `scratch/gf32/probe_gate.py` — historical
  ad-hoc gate probes, likewise not claim-check gates emitting run ids. No run id has been
  fabricated; the closing Tier 2 evidence recorded below stands in for it.

  **Ruled out (owner, 2026-12-08):** the owner confirmed that no `gate.py` project gate and no
  `scripts/check_gate_claims.py` exist in this repo — the ruling #4/#6 references were a mistake;
  the files belong to another project. The item is closed: no claim-check run is performed and
  no run id applies.

## §5 drift triage and follow-ups (2026-12-09)

§5.1–§5.3 ran as Direct Execution; the full report is
`.scratch/reports/drift/2026-12-09_DRIFT_REPORT.md` (Run 1 = contracts, Run 2 = docs/designs,
Run 3 = the spec trial). Triage follows the drift skill's item/status/where pattern. The
Non-Goals hold: no drift fix lands inside this change — open items become follow-up changes
or owner decisions.

| Item | Status | Where / next |
|---|---|---|
| §5.1 — 5 contract divergences (artifacts PNG/mmdc mis-attributions ×2; scripts flat/"Twenty-eight"/guard claims ×3 missing `scripts/qa/`) | **closed** | fixed in-run, committed `a946ad6`; round 2 re-verified all green |
| §5.2 — SITEMAP 5 edits + 3 design-doc status lines (11-24 header + `:168`, 11-29 header, 12-01-diagram) | **closed** | applied 2026-12-09 on the owner's direction ("apply the proposed SITEMAP/status-line fixes first"); committed `b081e51`; read-back verified word-for-word; gates 0/0 |
| §5.2 report item 3 — 4 minor anchor/metric notes: post-leg `:208` (`workflow.py:1244`→`1354`); explore-post-update `:94` (anchor `:685-744` gone); print-parity "six requirements" now 24; 11-28 cites the renamed `prompts/probe.md.j2` | **open — owner decision** | one small docs commit if approved; each is a date-note or an anchor correction, no settled decision record touched |
| §5.2 report item 4 — optional implementation notes (post-leg + orphan-row docs) | **open — owner decision** | same batch as item 3 if approved |
| §5.2 dated-column minors — delivery-table row 2 (`add-cpu-embedding-corpus-phase`) missing "archived"; the 11-24 doc's design-index row says "implemented as five OpenSpec changes" while only 3 are archived (4-5 named-only) | **open — owner decision** | recorded in Run 2; outside the owner-approved fix scope |
| §5.3 — stale anchor in the `deliverable-qa` spec R13: `workflow.py:1363` (now a comment); the real source gate is `askable_text()` at `workflow.py:1425-1429` | **open — needs an OpenSpec change** | §1 rule 4 forbids direct spec edits; propose a small anchor-fix change or fold it into the first change touching that requirement. Recommended fix shape: cite the function, not the line |

Gate G3 (§5.5) presents this triage for owner approval. No item above motivates a live E2E
leg (§13: none; ledger has 0 unverified HIGH entries, oldest pending `fe5b385`, 2026-12-05,
LOW).
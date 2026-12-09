# Design

## Context

See proposal.md — Why. Constraints that shape the approach:

- The corpus manifest is a committed artifact generated on Windows (`scripts/corpus_manifest.py`); its
  document paths render with `str(PurePath)` → backslashes, while checklist entries already use
  `.as_posix()` (the comment at `corpus_manifest.py:142-145` anticipated a cross-OS reader).
- The product gate resolves manifest paths by joining with `AppConfig.root` (`knowledge.py:741` for
  sources, `:698` for checklists); the script's `check` command joins with `ROOT` (`:190`, `:203`). On
  Linux a backslash string is one literal filename component, so every source reads as missing.
- CI installs with unpinned `pip install -e ".[dev]"`; `pyproject.toml` carries floors only
  (`httpx>=0.27`, `langchain-openai>=1.0`). The locked stack (`uv.lock`: openai 3.46.0, httpx 0.28.1,
  httpx2 2.16.0) tolerates the project's `httpx.Timeout` objects; a freshly resolved newer openai SDK
  rejects them.
- `uv.lock` is already the project's tested environment (the local suite runs against it) and is kept in
  sync by project practice (the 885fa11 episode).
- The two `test_step_cap_stall.py` failures are deterministic on both Linux legs and green on Windows;
  the logs alone do not identify the mechanism. Candidates: diagram re-entry step consumption with mmdc
  absent, dependency drift, a step budget that became marginal after the Phase.FINAL gate.
- WSL is available on the dev host (AGENTS.md §4 references `/mnt/d/...` paths).
- CI is ubuntu-latest and `vendor/typst/` is gitignored (a Windows binary, fetched on demand), so every
  Linux run — CI included — renders its PDF with the ReportLab fallback
  (`RETROSPECTIVE-2026-11-10` records the same environment fact). The apply-time WSL verification
  (task 1.4) then exposed four pre-existing fallback-lane defects — class 5 (D5/D6 below) — that no
  Windows run can reach and no past CI run could reach, because the suite never got that far on Linux.

## Goals / Non-Goals

**Goals:**

- CI runs the same locked environment the local suite validates, so a green local suite and a green CI
  run mean the same thing.
- The corpus manifest is readable and regenerable on any supported OS, with content identity preserved.
- CI keeps the coverage the mmdc-free tests provide (shims, not skips).
- The step-cap stall fix is evidence-driven, never speculative.
- The fallback lane's deliverable passes its own QA gate, with reader-text semantics the Typst and HTML
  lanes already promise (class 5 — owner-approved expansion after the apply-time discovery).

**Non-Goals:**

- No prompt or persona changes (FROZEN); no model-config changes.
- No dependency re-pins or upgrades; `uv.lock` stays as-is.
- No product behaviour change on Windows.
- No src-side openai-SDK compatibility work (the lock-based CI removes the divergence at its root).
- No live E2E leg is implied by this change (§13: LOW-class harness work; the HIGH caveat applies only
  if the stall diagnosis names the engine budget).

## Decisions

### D1 — Manifest paths: write POSIX, normalize on read (both ends)

Writer: `corpus_manifest.py` emits `.relative_to(ROOT).as_posix()` for document sources (lines 70, 93),
matching the checklist entries at line 145. Readers: a single normalization seam (backslashes → slashes
before joining with the root) used by the product gate (`knowledge.py` source + checklist resolution),
the script's `check` command, and any test that resolves manifest paths directly.

Why both ends: the writer fix makes new manifests clean; the reader fix makes already-committed and
legacy manifests read correctly on Linux — including the window before regeneration lands, and the
`check` command run against an older manifest. Alternatives considered: reader-only (rejected — keeps
perpetuating the mixed-shape manifest the checklist comment already calls confusing); writer-only
(rejected — every consumer of the old manifest stays broken on Linux until regeneration, and tolerance
is cheap and pinned by the delta spec's legacy scenario).

Regeneration safety: sources are untouched, so bytes/sha256/chunk counts/totals cannot move. Evidence
required by tasks: `corpus_manifest.py check` exits 0, and `git diff corpus/manifest.json` shows path
strings only. The manifest's own sha256 changes, which triggers exactly one re-index at next start —
the designed drift response (`CORPUS_MANIFEST_SETTING`), not a break.

**Checklist discovery (apply-time finding):** the builder globbed `corpus/*.yaml` and required every
YAML to be a category checklist — a rule written before `corpus/nfr_category_needles.yaml` joined (the
census's evidence file, owned by name at `spec.py` `NEEDLE_FILE`). The first `build` on the current
tree failed on that file (CI and the suite only ever ran `check`, so the collision stayed latent). The
builder now discovers the checklist at the configured path (`knowledge.nfr_checklist`, the same file
`workflow.py` reads), mirroring the engine; the glob's stray-YAML flagging is dropped because corpus/
legitimately holds product-owned YAML. Manifest output is unchanged: one checklist entry, same
bytes/hashes. LOW class (deterministic script plumbing); surfaced to the owner per apply guardrails.

**Content hashes are canonical, not checkout-bound (acceptance-time finding, 2026-12-09, group 8).**
The first pushed CI run that got that far (run 48352419042 died earlier at `uv: command not found`,
exit 127, both legs — fixed pinned in 8fd0eac) then failed exactly one test per leg:
`test_units.py::test_the_pinned_corpus_manifest_carries_every_listed_source`, 9 drift problems — 8
web `.md` sources and the category checklist. Mechanism, measured byte-for-byte: `core.autocrlf`
stores LF in the index but checks the Windows worktree out as CRLF, and `_sha256` hashed raw worktree
bytes — so the manifest pinned the authoring lane's bytes (`b15f83fe4e52…`, the worktree) while a
Linux checkout hashes the index blob (`80d5e6b245af…`, CI's value; the 209-byte delta is exactly the
CR count). Both local lanes passed because the WSL lane shares the Windows worktree. The product gate
never compares per-source manifest hashes (its idempotency keys on the manifest file's own digest),
so only `corpus_manifest.py`'s build/check seam was affected. Fix: `_sha256` folds CRLF → LF for text
(no NUL byte anywhere — git's own binary signal) and hashes binary raw; the manifest was regenerated
and exactly 10 sha256 lines moved — the 9 drifted entries plus `modernanalyst…md`, which git
classifies binary so its bytes are lane-stable and the fold keeps it consistent; totals, chunk counts
and paths unchanged. Alternatives rejected: `.gitattributes` eol pinning (touches line endings — the
owner's settled ruling) and hashing index-blob bytes (makes git a runtime dependency of the checker).
Evidence: targeted corpus sets 29 passed on Windows and on WSL; `check` rc=0 both lanes; CI
simulation — every entry hashed from its `git cat-file` index-blob bytes under the fold rule — 0
mismatches over 22 entries; ruff check + format clean; the legacy-manifest test fixture now writes
LF bytes so its recorded hash is the canonical one. LOW class (deterministic script + artifact
regeneration; no product surface).

### D2 — CI installs the lock: `uv sync --frozen --extra dev`, steps via `uv run`

`ci.yml` replaces `pip install -e ".[dev]"` with `uv sync --frozen --extra dev`; ruff, mypy,
`config_audit.py`, pytest and `e2e_offline.py` run through `uv run`. Interpreter selection per matrix
leg goes through uv (`--python ${{ matrix.python-version }}`); `setup-python`'s pip cache step is
dropped with pip. uv is preinstalled on ubuntu-latest runners.

Why: the failure class is environment drift — floors-only pins let CI resolve a newer SDK than the one
the suite was verified against. `--frozen` makes the lock the single source of truth and turns lock
drift into a loud CI failure (a feature: it enforces the existing `uv lock` practice). Alternatives
considered: upper-bounding `openai` in pyproject (rejected — fights drift forever, local/CI divergence
remains); making src pass SDK-compatible timeouts (rejected for this change — product code bending to
an SDK version the project does not pin; revisit only if a deliberate dependency update needs it).
Fallback if a runner ever lacks uv: a pinned `pip install uv==<version>` step, recorded in the workflow
comment.

### D3 — mmdc-free tests: monkeypatch the availability check, never skip

`test_register_id_alignment.py` and `test_session_parity.py` patch the production availability seam
(`mermaid_utils.mermaid_cli`, the pattern already used at `test_mermaid_render.py:91`) so the existing
fake runners drive the same code paths CI should exercise. Skip guards were rejected: they would drop
four tests from CI coverage — the retry and QA-logic assertions are exactly what the runner without
mmdc used to short-circuit. The exact seam per file is confirmed during implementation against each
test's existing fake infrastructure; `test_session_parity`'s findings-list assertion must come out
identical to the mmdc-present path.

### D4 — Step-cap stall: reproduce under WSL with locked deps, then fix what the evidence names

No speculative edit. Reproduction protocol: WSL, python 3.11 (and 3.13 if the first leg is clean),
`uv sync --frozen --extra dev` — the locked environment removes dependency drift as a variable, so a
reproduction isolates OS/Python behaviour. Evidence to collect: which `advance` exhausts the budget,
the per-step event trace (`STEP_END` + `step_phase`), and an A/B with `mermaid_cli` patched to see
whether diagram re-entry step consumption with mmdc absent is the driver.

Fix classes and escalation, decided in advance: test-side shim (LOW, same as D3); engine robustness in
warning/status semantics (classify at that time); **engine step-budget change → HIGH under §13
("agent-loop budgets")** — ledger row, §13 flow, and any live leg only with a named question. If the
repro is inconclusive, report with the trace and ask; skipping, xfailing or loosening the assertions is
not a resolution (§8 step 2).

**Outcome (2026-12-09): test-side false positive, not an engine defect.** The WSL repro confirmed both
failures deterministically (locked deps, python 3.11.18); the same tree is green on Windows 3.14.9. The
per-step trace (`.scratch/changes/fix-ci-portability/d4_stall_diagnosis.md`) shows no `advance` ever
came near the budget — the largest consumed 54 of 307 steps and the run finished `done/done` — and the
guard (workflow.py:344-363, message prefix `stalled:`) never fired. The events matching the tests'
bare `"stalled" in message` detector were the legitimate diagram warning
`"1 diagram(s) are missing from the PDF — … mermaid-cli (mmdc) not installed"` (qa.py:1210):
"in·stalled" contains "stalled". The lane asymmetry is mmdc availability, not step consumption:
`mermaid_cli()` (mermaid_utils.py:327-359) falls back to npm global bins, and the Windows dev host has
`%APPDATA%\npm\mmdc.cmd` (npm bin off PATH — `which` misses it), while WSL/CI have no node/npm at all,
so the diagram legitimately warns there. The diagram re-entry hypothesis is disproved; the planned
A/B became unnecessary. Fix: the three detectors in `test_step_cap_stall.py` now match the guard's
exact `stalled:` prefix — tightened, not loosened (§8 step 2); the forced-stall test (budget → 6)
proves the detector still fires on a real guard trip, on both lanes. Class LOW (test-side, D3 pattern);
the §13 HIGH caveat does not trigger (no budget change).

### D5 — Fallback typesetting parity (class 5a/5b — apply-time discovery)

**Discovery (evidence chain).** The WSL verification run (task 1.4) failed
`test_session_parity.py::test_a_finished_run_reports_what_it_was_built_with` on `qa_ok`. The run's
`pdf_qa.json` shows the mechanism: `markdown_leaks` — a hard failure (qa.py:1256-1263) — held
`_Actions recorded: 1 · role coverage — Broker 1/1_`, `_TBD: …_`, `_Mermaid source — Claim
submission._` and `flowchart TD`, while the only *warning* was an unrelated object-count line (D6).
Two fallback-lane renderer defects, neither reachable on Windows (Typst engine):

- `_paragraph` (reportlab_pdf.py:28-32) converts `**bold**` and `*italic*` but never `_emphasis_`,
  while spec.py emits `_…_` in 25+ places (the November EGM review flagged exactly this gap:
  `docs/baseline/12-egm-code-review-report.md:111`). Both sibling lanes convert it with
  word-boundary guards — html.py:213 (its docstring records the CR-06 fix: "the deliverable printed
  raw underscores") and typst.py's `_INLINE_TOKEN_RE`. Literal underscores reach reader text →
  `_UNRENDERED_EMPHASIS_RE` → hard failure. The gate is right; the renderer is wrong.
- The fence handler (reportlab_pdf.py:155-167) renders every fenced block as visible text, so the
  `_Mermaid source — {title}._` disclosure fence that spec.py:1730 prints leaks `flowchart TD` into
  the text → `_SOURCE_LEAK_RES` → hard failure. The Typst lane drops mermaid fences (typst.py:574 —
  "diagrams are rendered as figures elsewhere"), and test_pdf_export.py:1334 already pins the intent
  ("the Mermaid source must not appear as text in the PDF") — its SPEC just carries no fences.

**F1 — mirror the sibling regex, one seam.** Add html.py:213's guarded
`(?<!\w)_([^_\s][^_]*?)_(?!\w)` conversion to `_paragraph`, emitting `<i>` (the fallback's existing
italic tag). Mirroring, not inventing: the word-boundary guards are the proven CR-06 fix and keep
`FR_001` / `snake_case` literal. Every reader-text path — prose, headings, lists, quotes, table cells
(via `_split_row`), captions — already routes through `_paragraph`, so one seam covers the lane.

**F2 — drop mermaid fences exactly like the Typst lane.** The fence handler captures the info string
(typst.py:567's pattern); a `mermaid` block is dropped from the body — the figure travels via the
`diagrams=` parameter into `_diagram_block`, as in the Typst lane — while every other fence still
renders as readable text (test_reportlab_fallback.py's json-fence test stays green).

Rejected: a QA-side carve-out (exempting `_…_` or shown Mermaid from the leak scan on this lane). The
underscores and the source line genuinely reach the reader — CR-06/CR-07-class defects the gate exists
to catch; exempting them would silence the instrument instead of fixing the lane.

Class: MEDIUM — fallback-lane PDF output changes; deterministic offline coverage pins both engines.
No prompts, no Windows/Typst rendering change.

### D6 — QA visibility and an honest figure-presence signal (class 5c/5d)

**5c — silent hard failures.** `hard_failures` (qa.py:1256-1263) includes `markdown_leaks` and
`requirements_missing`, but the warning assembly (qa.py:1193-1254) has no line for either: a verdict
can fail on a leak while `qa_warnings` shows only unrelated warnings — exactly what the WSL run
presented (the assertion message blamed the object warning; the killer was invisible). The module
docstring promises the audit "fails loudly enough to show up in the timeline and the deliverable
folder" (qa.py:4-5). F3 adds both warning lines at the top of the assembly — `qa_warnings` is
truncated to six downstream (server/app.py:787-801), so the verdict-killing cause must lead.
Consumers are unchanged: `e2e_offline.py` gates on `report["ok"]` (these verdicts already failed),
and `e2e_lmstudio.py:670` fails on any warning (a leaking run failed anyway; now it fails
informatively).

**5d — the dead object-count premise.** The diagram warning (qa.py:1242-1245) fires when the engine
is not Typst and the pages hold no form/image XObjects, on the stated premise "the fallback renderers
attach a figure as an object, and none means no figure in the document." Empirically false: svglib
returns a Drawing the page draws inline (reportlab_pdf.py:240-242 — "no rasterising is needed";
test_pdf_export.py:1335 asserts drawing operators in the content stream), and a five-shape experiment
measured zero XObjects for every SVG, drawn or not. Every fallback run with diagrams therefore
carried a false "the diagrams are not in the document" warning — in the WSL run it was the only
visible warning, masking the real cause.

F4 replaces the premise with the renderer's own failure marker: when svglib cannot parse a band,
`_fallback_note` (reportlab_pdf.py:277-279) prints "<title> could not be drawn by the fallback
engine; …" into the text. The audit counts that marker in whitespace-normalized extracted text and
warns naming the missing figure — the true positive the old check produced by accident, now exact (it
fires only when a band actually went undrawn). `form_objects`/`images` stay in `checks` as reported
data; no verdict rides on them anymore.

Windows lane: F3's new warnings fire only on verdicts that already failed the same check; F4's branch
keeps the `engine != "typst"` guard. Typst rendering is untouched.

### Apply-time findings — the WSL verification lane (full suite, 2026-12-09)

The owner-accepted WSL full suite (13 failed / 950 passed / 5 skipped) triaged into this change's
classes (2 step-cap = group 4, 1 session-parity = class 5 = group 6) plus four lane facts:

1. **The S10 guard pins the installer (D2 follow-through).** `test_server_fixes.py`'s
   `test_s10_ci_workflow_matrix_and_offline_steps_are_declared` asserted the literal
   `pip install -e ".[dev]"` shape; the uv workflow broke it on every OS. The pin now asserts
   `uv sync --frozen --extra dev` + `pytest -q` + `scripts/e2e_offline.py` — the last one what the
   test's name always promised but the body never checked. Test-side only, LOW (task 3.2).
2. **`find_typst()` sees the dev host's Windows binary on Linux.** The vendor rglob
   (`typst.py:159-173`) matches `vendor/typst/**/typst*.exe` regardless of host OS, and the vendored
   directory is gitignored but visible through `/mnt/d` — so on WSL the guard finds the Windows PE,
   the compile fails, the typst branch swallows the error, and the dispatcher falls back to
   ReportLab (measured: the WSL run's `metadata.json` reports `engine=reportlab`). Net engine on WSL
   is the lane class 5 targets; the cost is that seven typst-lane tests in `test_pdf_export.py`
   neither skip (CI: clean checkout, no vendor dir → `find_typst()` → None) nor pass (WSL: fallback
   geometry). GitHub runners are unaffected. A platform-aware guard is a src change beyond this
   change's approved scope — reported to the owner, not fixed here.
3. **WSL has no `node`.** `test_stream_event_types.py::test_app_js_parses` shells out to
   `node --check` → `FileNotFoundError` on the WSL lane only; ubuntu-latest runners ship node and CI
   runs the same check as a workflow step. Environment gap, documented; installing node in the WSL
   lane is the owner's call, not a blocker.
4. **The citation gate's skip list was exact-match.** `scripts/doc_link_check.py`'s `_SKIP_DIRS`
   excluded `.venv` by name only, so the `.venv-wsl/` environment leaked its `site-packages` into
   the bare-name index: citations like `spec.py:2744` in `docs/designs/` bound to a 24-line
   `docx/opc/spec.py` and reported "past end of file" —
   `test_units.py::test_evidence_documents_cite_paths_that_exist` failed on WSL only (the test skips
   on CI, where no `TFM_BA_GPT` checkout sits beside the repo; the dev host's copy exists on both
   OSes). Fixed by prefix-skipping `.venv*` directories in the walk (task 7.1); the Windows gate
   stays green.

Findings 2-3 are lane-environment facts, not product defects: CI's clean checkout and runners never
see them. They are recorded so the WSL lane's expected failure set is explicit when group 5 runs.

**Lane relocation follow-up (2026-12-09, task 5.1).** `check_workspace --strict` rejects `.venv-wsl/`
at the repository root (the G1 allowlist is frozen; the checker's own tolerance message points to
`.scratch/cache/`), so the WSL environment was recreated at `.scratch/cache/venv-wsl/` from the same
lock. The relocation exposed a second gap in `doc_link_check`'s walk: the skip list carried the legacy
`scratch` name but not `.scratch`, and the venv prefix rule missed bare `venv*` names — site-packages
under the new location re-leaked into the bare-name index (`spec.py:1709-1725`, cited from
`docs/designs/archive/2026-11-24-…`, bound to a 24-line `docx/opc/spec.py`; the Windows full suite
caught it: 1 failed / 971 passed). The walk now skips `.scratch` and any `.venv*`/`venv*` prefix
(task 7.3); the script gate and the pytest gate share one implementation — the test imports the
script. Windows full suite after the fix: 972 passed, 1 deselected, exit 0.

### Apply-time finding — the offline acceptance script had drifted from the product (group 9)

Run `48352419042` reached the workflow's last step for the first time (Test had always failed before
it) and the `e2e_offline.py` gate failed on both legs: the script drives the real engine against a
bare temp root and had drifted from the product in four ways — each latent on every lane (Windows
reproduced them all; CI was simply the first lane to reach the step):

1. **The corpus gate starved the intake.** `ensure_pinned_corpus` resolves the manifest and every
   source under `config.root` (knowledge.py), so a temp root with no corpus makes intake error
   ("the pinned corpus is not in the knowledge index") — the exact state the gate exists to prevent.
   Fix: the script ships the real corpus into its root (`shutil.copytree`, 1.6 MB / 29 files;
   `dirs_exist_ok` keeps `--keep` runs idempotent).
2. **The QA verdict check ignored host capability.** On an mmdc-less host the bundle legitimately
   lacks rendered figures and the product QA calls a missing figure a hard failure (qa.py
   `diagram_render_failures` flips `ok`), so `metadata.json` honestly carries `ok: false` — while the
   script asserted a pass. Fix: the check is host-aware like the `.typ` expectation: with mmdc the
   verdict must pass; without it, the verdict must fail honestly naming mmdc as the ONLY cause (no
   other hard-failure list may be non-empty).
3. **`edit_ledger` went async (CR-38) and the script never followed.** The bare call left the
   coroutine unawaited ("coroutine ... was never awaited"), the edit silently unapplied, and the
   rebuild check failed. Fix: `asyncio.run(manager.edit_ledger(...))` — the session lock never
   contends in this single-threaded script, and `drive()` already re-enters the manager across runs.
4. **A missing-directory crash replaced the gate report.** `directory.iterdir()` died with
   `FileNotFoundError` when the run errored before any artifact landed, breaking the script's own
   contract ("prints the failing checks"). Fix: an explicit failed check plus early return.

A fifth, Windows-only divergence surfaced while proving the fix: with `fastembed` installed in the dev
venv, `embedding_provider: auto` embeds all 594 chunks at intake (~60 s of CPU — 21.7 s per 191
chunks, config.py — plus a first-run model download), which outruns the drive loop's 150-round
budget: the session sat at `intake/running` on Windows while CI and WSL (no fastembed) finished. Fix:
the script pins `embedding_provider = "off"` (BM25-only), honouring its own "no model, no VRAM, no
network" contract and making the lane identical on every host; the corpus gate reports BM25-only as a
degrade it keeps working through.

Evidence: `e2e_offline.py` PASSED (rc=0) on Windows (typst engine, mmdc present → verdict-pass branch,
48 ok checks) and on WSL (mmdc absent → honest-degrade branch, PASSED in 18.5 s); the pre-fix failures
reproduced on both lanes (intake corpus error on WSL via a probe; `FileNotFoundError` on Windows);
ruff check + format clean. Class LOW — harness-script plumbing; no product behaviour changed (the
product's honest degradations are asserted, not altered).

## Risks / Trade-offs

- [Regeneration moves a source hash] → `check` exit 0 + diff audit (paths only) + full suite before
  commit; the one-time re-index is by design.
- [`--frozen` fails on lock drift] → loud by intent; remedy is a committed `uv lock` refresh (project
  practice), never a CI bypass.
- [Shims hide a real mmdc regression in CI] → the shim patches only the availability check; the Windows
  lane keeps the real-mmdc tests (`test_mermaid_validation.py` stays pinned to actual `mmdc` and keeps
  its own skip where absent).
- [WSL repro inconclusive or WSL environment differs from GitHub runners] → bounded diagnosis task with
  a report-and-ask exit; GitHub Actions run remains the final acceptance evidence.
- [Trade-off] reader-side tolerance keeps legacy manifests working indefinitely → accepted; it is one
  seam, pinned by a spec scenario, and costs nothing on the clean path.
- [F1's underscore conversion mangles identifiers] → the mirrored regex carries word-boundary guards
  (html.py:213, proven since the CR-06 fix); a test pins `FR_001`/`snake_case` literal beside an
  emphasized phrase.
- [F2 drops content the reader needs] → Mermaid source travels as the rendered figure and
  `process_diagrams.md`; other fences are unaffected (the json-fence test stays green).
- [F3's new warnings break list-pinned tests] → they appear only on verdicts that already failed on
  the same check; any test pinning exact warning lists is updated in the same commit, and
  `e2e_lmstudio`'s any-warning gate already failed those runs.

## Migration Plan

Single-repo change, no data migration. Order: (1) reader normalization + writer `as_posix` + regenerate
+ local evidence; (2) test shims; (3) `ci.yml` switch; (4) class 5 — fallback parity + QA visibility
(owner-approved expansion, discovered during task 1.4); (5) stall diagnosis/fix; (6) push — the green
CI run on the pushed SHA is the acceptance evidence. Rollback is `git revert` per commit (manifest
regeneration, workflow file, test shims and the class-5 renderer/QA fixes are all independently
revertible).

## Open Questions

- The stall diagnosis outcome (D4) — resolved 2026-12-09: test-side false positive (the substring
  "stalled" inside "not installed"), fix LOW and test-side only; see D4's outcome and
  `.scratch/changes/fix-ci-portability/d4_stall_diagnosis.md`.
- Whether the unpushed ledger-intro commit (`64863a6`) rides this change's push or goes first —
  logistics, owner's call at push time.

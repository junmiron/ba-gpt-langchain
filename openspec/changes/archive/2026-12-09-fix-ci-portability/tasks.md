# Tasks

## 1. Corpus manifest portability (design D1, spec delta scenarios 1-4)

- [x] 1.1 Writer emits POSIX paths: change `scripts/corpus_manifest.py` document-source path writing
  (lines 70, 93) from `str(PurePath)` to `.as_posix()`, matching the checklist entries at line 145.
  Add a test in `tests/test_pinned_corpus.py` asserting every `path` field in the committed
  `corpus/manifest.json` contains no backslash (scenario "The builder writes one path shape"); verify:
  the new test passes and `python scripts/corpus_manifest.py build --out <tmp>` writes a manifest whose
  paths are all forward-slash.
- [x] 1.2 Reader normalization seam: normalize backslash separators to forward slashes before joining
  with the root, at the product gate (`src/ba_agent/knowledge.py` source resolution ~line 741 and
  checklist resolution ~line 698), the script's `check` command (`scripts/corpus_manifest.py` lines
  190, 203), and any test that resolves manifest paths directly. Add a tolerance test in
  `tests/test_pinned_corpus.py`: a manifest listing a source with Windows separators still resolves to
  the same file (scenario "A legacy backslash manifest still reads"); verify: targeted pytest for the
  corpus test files passes.
- [x] 1.3 Regenerate `corpus/manifest.json` with the fixed writer; verify: `python
  scripts/corpus_manifest.py check` exits 0, `git diff corpus/manifest.json` shows path-string changes
  only — every sha256, chunk count and the `total_sources`/`total_chunks`/`chunk_size`/`chunk_overlap`
  values unchanged (scenario "Regeneration changes path shape, not content") — and the full corpus test
  files pass.
- [x] 1.4 Linux-side verification of scenario "A non-authoring OS indexes the full corpus": prepare a
  WSL environment (python 3.11-class interpreter; pinned deps via `uv export --frozen --extra dev` on
  Windows + venv pip install inside WSL — exact lock versions, no fresh resolution); run the corpus
  test files there; verify: `tests/test_pinned_corpus.py`, `tests/test_corpus_quality.py` and
  `tests/test_units.py::test_the_pinned_corpus_manifest_carries_every_listed_source` pass on Linux.
  Keep the environment prepared — group 4 reuses it.

## 2. mmdc-free test shims (design D3)

- [x] 2.1 `tests/test_register_id_alignment.py`: patch the production availability seam
  (`mermaid_utils.mermaid_cli`, pattern at `tests/test_mermaid_render.py:91`) so the existing fake
  runners drive the retry paths regardless of host mmdc; verify: the three previously failing tests
  pass locally after the patch (CI run without mmdc is the acceptance evidence, group 5).
- [x] 2.2 `tests/test_session_parity.py`: apply the same seam patch; verify the finished-run findings
  list comes out identical to the mmdc-present path and `test_a_finished_run_reports_what_it_was_built_with`
  passes locally.

## 3. CI runs the locked environment (design D2)

- [x] 3.1 `.github/workflows/ci.yml`: replace `pip install --upgrade pip` + `pip install -e ".[dev]"`
  with `uv sync --frozen --extra dev` (uv-managed interpreter per matrix leg, `--python
  ${{ matrix.python-version }}`); run ruff, mypy, `scripts/config_audit.py`, `node --check`, pytest and
  `scripts/e2e_offline.py` through `uv run`; drop the pip cache step; update the header comment.
  Verify: workflow diff reviewed against the design (no `--no-verify`-style bypasses), and the green CI
  run on the pushed SHA (group 5) confirms it end-to-end.
- [x] 3.2 S10 guard pin follows D2: `tests/test_server_fixes.py::test_s10_ci_workflow_matrix_and_offline_steps_are_declared`
  asserted the literal `pip install -e ".[dev]"` shape, so the rewritten workflow broke it on every OS.
  The pin now asserts `uv sync --frozen --extra dev` + `pytest -q` + `scripts/e2e_offline.py` (the
  offline step the test's name always promised but the body never checked). Verify: the test passes
  against the rewritten workflow on both lanes (group 5 targeted runs).

## 4. Step-cap stall: reproduce, diagnose, fix (design D4)

- [x] 4.1 Reproduce under WSL (environment from 1.4, python 3.11 first, 3.13 if 3.11 is clean): run
  `tests/test_step_cap_stall.py`; verify: both failures reproduce on Linux with the locked dependency
  set — or, if they do not, document that the WSL environment differs from the GitHub runner and
  report before any fix.
- [x] 4.2 Diagnose with evidence: capture the per-step trace (which `advance` exhausts the budget,
  `STEP_END` + `step_phase` events) and run an A/B with `mermaid_cli` patched to test the diagram
  re-entry hypothesis; write the diagnosis note to `.scratch/changes/fix-ci-portability/` (§3) naming
  the mechanism and the fix class per design D4's escalation rules; verify: the note identifies the
  cause with trace evidence, not speculation.
- [x] 4.3 Apply the minimal fix the diagnosis names. Test-side shim → LOW, same pattern as group 2.
  Engine step-budget change → HIGH under §13: draft the ledger row, present the wording to the owner
  before writing (ledger rules), no live leg without a named question. Verify: the two stall tests pass
  under WSL and the full offline suite passes on Windows.

## 5. Integration, classification and acceptance (§8, §13)

- [x] 5.1 Tier 2 statics + full offline suite after the last edit: `ruff check src tests scripts`,
  `ruff format --check src tests scripts`, `mypy src`, `openspec validate --all --strict`,
  `python scripts/check_workspace.py --strict`, `python scripts/doc_link_check.py`, `pytest`; verify:
  all exit 0 and the report states exact commands, exit codes and pass/fail counts (§8 step 6).
- [x] 5.2 Classify and commit per §13 (one class per commit): manifest portability + regeneration,
  test shims, CI workflow, stall fix — each with its `docs/e2e_pending.md` ledger row drafted and the
  wording presented to the owner before writing (date, SHA, class, offline coverage); verify: commits
  carry single classes and the ledger rows match the approved wording.
- [x] 5.3 Push (owner's call whether the unpushed ledger-intro commit `64863a6` rides along or goes
  first) and confirm acceptance: `gh run list` shows the run on the pushed SHA green on both matrix
  legs; verify: report run ids and the green conclusion; any remaining failure is diagnosed before
  claiming done.

## 6. Fallback-lane QA parity (class 5 — apply-time discovery, owner-approved 2026-12-09)

- [x] 6.1 F1 underscore-emphasis parity: mirror html.py:213's word-boundary-guarded `_…_` conversion
  into `reportlab_pdf._paragraph` (`<i>` tag; prose, headings, lists, quotes, table cells and captions
  all route through it). Verify: new test — a spec with `_TBD: …_` prose renders through the fallback
  with no literal underscores in the extracted text and `audit_pdf` reports `markdown_leaks == []`;
  `FR_001` / `snake_case` beside an emphasized phrase stay literal.
- [x] 6.2 F2 mermaid-fence drop: the fence handler captures the info string (typst.py:567 pattern); a
  `mermaid` block is dropped from the body (the figure travels via `diagrams=`), every other fence still
  renders. Verify: new test — a `_Mermaid source — X._` label plus a `mermaid` fence yields no
  "flowchart" in the PDF text; the json-fence test (test_reportlab_fallback.py) and the fallback tests
  in test_pdf_export.py stay green.
- [x] 6.3 F3 silent hard failures name their cause: warning lines for `markdown_leaks` and
  `requirements_missing` at the top of qa.py's warning assembly (count + first occurrences / missing
  ids; `qa_warnings` truncates to six downstream). Verify: unit tests — each hard failure yields
  `ok=false` AND a warning naming it; any test pinning exact warning lists is updated in the same
  commit.
- [x] 6.4 F4 honest figure-presence signal: replace the object-count diagram warning (qa.py:1242-1245)
  with detection of the renderer's "could not be drawn by the fallback engine" note in
  whitespace-normalized text; `form_objects`/`images` remain reported data. Verify: an unparseable-SVG
  band warns naming the missing figure; an svglib-drawn band produces no false warning; the typst lane
  is unchanged.
- [x] 6.5 Cross-lane verification: the targeted sets are green on BOTH engines — Windows (typst) and
  WSL (reportlab): test_pdf_export.py, test_reportlab_fallback.py, test_artifact_rendering.py,
  test_session_parity.py and the new class-5 tests; every class-5 failure in the WSL full-suite log
  (.scratch/reports/test/wsl_full_suite.log) clears.
- [x] 6.6 Artifacts + classification: D5/D6 recorded (this pass); deltas in `deliverable-rendering` +
  `deliverable-qa`; `openspec validate --all --strict` green; class MEDIUM — ledger-row wording
  presented to the owner before writing (5.2 flow).

## 7. WSL-lane findings (full suite 2026-12-09; design "Apply-time findings")

- [x] 7.1 `scripts/doc_link_check.py` skips virtual-environment directories by `.venv` prefix in the
  file-index walk: exact-match `_SKIP_DIRS` let `.venv-wsl/` site-packages hijack bare-name citations
  like `spec.py:2744`, so `test_units.py::test_evidence_documents_cite_paths_that_exist` failed on
  WSL only (it skips on CI — no `TFM_BA_GPT` beside the repo). Verify: the test passes on WSL and
  `python scripts/doc_link_check.py` stays green on Windows.
- [x] 7.2 Lane-environment divergences recorded in design.md (find_typst vendor `.exe` detection on
  Linux hosts; no `node` on WSL; baseline-root presence semantics) — documentation only; the
  platform-aware `find_typst` guard and a WSL node install are reported to the owner, not fixed
  without approval. Verify: the design section is present; `openspec validate --all --strict` green.
- [x] 7.3 `scripts/doc_link_check.py` walk hardening after the lane relocation (design "Apply-time
  findings", follow-up paragraph): the WSL environment moved from `.venv-wsl/` (root — rejected by
  the frozen G1 allowlist) to `.scratch/cache/venv-wsl/`, which the walk then indexed: the skip list
  lacked `.scratch` (it carried the legacy `scratch`) and the venv prefix rule missed bare `venv*`
  names, so `spec.py:1709-1725` re-bound to a 24-line `docx/opc/spec.py` (Windows full suite:
  1 failed / 971 passed). The walk now skips `.scratch` and `.venv*`/`venv*` prefixes. Verify:
  `python scripts/doc_link_check.py` rc=0 (50 docs / 0 broken), the citation test passes, and the
  full offline suite is green after the last edit (972 passed, 1 deselected, exit 0).

## 8. Corpus hashes: one value across checkouts (acceptance-time discovery, run 48352419042)

- [x] 8.1 `scripts/corpus_manifest.py` `_sha256` hashes canonical bytes: fold CRLF → LF for text (no
  NUL byte anywhere — git's binary signal), raw for binary; regenerate `corpus/manifest.json`; the
  legacy-manifest test fixture writes LF bytes. Verify: `git diff corpus/manifest.json` shows sha256
  lines only (10 — the 9 CI-drifted entries + `modernanalyst…md`); `check` exits 0; totals, chunk
  counts and paths unchanged.
- [x] 8.2 Cross-lane + CI simulation: targeted corpus sets pass on Windows and WSL; every manifest
  entry hashed from its index-blob bytes under the fold rule equals the recorded hash (the Linux
  checkout CI sees); ruff check + format clean on the touched files. Verify: report the counts.

## 9. Offline acceptance script vs product drift (acceptance-time discovery, runs 48352419042 / 48355238048)

- [x] 9.1 `scripts/e2e_offline.py` ships the real corpus into its temp root (the pinned-corpus gate
  resolves manifest and sources under `config.root`) and reports a missing deliverable directory as a
  failed check instead of crashing in `iterdir`. Verify: intake no longer errors; the script prints a
  gate report on every lane.
- [x] 9.2 The metadata QA verdict check is host-aware: with mmdc it must pass; without mmdc it must
  fail honestly naming mmdc as the only cause (same host-capability logic as the `.typ` expectation).
  Verify: the WSL run (mmdc absent) passes the degrade branch; the Windows run (mmdc present) passes
  the verdict branch.
- [x] 9.3 `edit_ledger` is awaited (`asyncio.run`) — the CR-38 async change had left the coroutine
  unawaited and the rebuild check failing. Verify: "ledger edit on a finished run rebuilds the spec"
  passes on both lanes.
- [x] 9.4 `embedding_provider` pinned to `off`: a dev venv with fastembed embeds 594 chunks at intake
  and outruns the drive loop's round budget (Windows sat at intake/running). Verify: the Windows run
  PASSED (rc=0, 48 ok checks); the WSL run PASSED (rc=0, 18.5 s).

## Workflow follow-up

- Archive the change with the OpenSpec archive command only after §8 step 6 sign-off reaches the human
  and the owner approves.
- Verify the archived result (delta merged into `openspec/specs/knowledge-retrieval/spec.md`,
  `.scratch/changes/fix-ci-portability/` emptied per §3 rule 6).

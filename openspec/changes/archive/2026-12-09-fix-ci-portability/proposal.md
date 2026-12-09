# Proposal

## Why

CI has failed on every push since 2026-11-30 — the run on `bababe4` (46534850011) shows the identical
15-test failure set, per Python leg, as the merge run of PR #1 (48328156384). The local suite is green
because local and CI are three different environments: Windows vs Linux, uv.lock-pinned vs freshly
pip-resolved dependencies, and mermaid-cli installed vs absent. Until the pipeline is green, every push
and merge carries a red signal, and "run locally what CI runs" is currently impossible.

## What Changes

- **Corpus manifest portability** (`knowledge-retrieval`): `scripts/corpus_manifest.py` writes
  POSIX-relative paths for every source — document paths currently use `str(PurePath)`, which renders
  Windows backslashes, while the checklist entries already use `.as_posix()` with a comment anticipating
  exactly this cross-OS reader. Every reader of manifest paths (the product corpus gate in
  `src/ba_agent/knowledge.py`, the script's `check` command, the tests that resolve sources) normalizes
  separators so a legacy backslash manifest also reads on any OS. `corpus/manifest.json` is regenerated:
  path strings only — source bytes, sha256s, chunk counts and totals are unchanged.
- **CI runs the locked environment**: `.github/workflows/ci.yml` replaces the unpinned
  `pip install -e ".[dev]"` with `uv sync --frozen --extra dev` and runs its steps through `uv run`, so
  CI installs exactly what `uv.lock` pins (the openai 3.46.0 / httpx 0.28.1 stack) instead of resolving
  a newer SDK that rejects the project's `httpx.Timeout` objects.
- **mermaid-cli-free tests**: `tests/test_register_id_alignment.py` and `tests/test_session_parity.py`
  get the `mermaid_cli` monkeypatch pattern already used in `tests/test_mermaid_render.py`, so a CI
  runner without mmdc exercises the same retry and QA logic instead of short-circuiting on the PATH
  check.
- **step-cap stall: reproduce before fixing**: the two `tests/test_step_cap_stall.py` failures (a
  "stalled" warning where none is expected) are deterministic on both Linux legs and green on Windows.
  The work is scoped as: reproduce under WSL with the locked dependencies, identify the cause
  (candidates: diagram re-entry step consumption with mmdc absent, dependency drift, a budget that
  became marginal after the Phase.FINAL gate steps), then apply the minimal fix the evidence names. If
  the fix turns out to touch the engine's step budget, that part is HIGH class under AGENTS.md §13
  ("agent-loop budgets") and follows that flow before any live leg.
- **Fallback-lane QA parity (class 5, surfaced by the apply-time WSL verification — owner-approved
  expansion)**: CI is ubuntu-latest and `vendor/typst/` is gitignored, so every Linux run renders
  with the ReportLab fallback — and that lane fails its own QA gate on a real assembled spec. Two
  renderer defects: `_paragraph` never converts `_…_` emphasis (both sibling lanes convert it, since
  the CR-06 fix), and fenced Mermaid prints as reader text (the Typst lane drops it). Both are
  `markdown_leaks` hard failures with no warning line, so the only visible warning was an unrelated
  false positive: the object-count diagram check assumes the fallback attaches figures as XObjects,
  but svglib draws inline paths and never produces any. The fix mirrors the sibling lanes' guarded
  `_…_` conversion, drops mermaid fences like the Typst lane, gives the two silent hard failures
  warning lines, and replaces the dead object-count premise with the renderer's own "could not be
  drawn" note as the figure-presence signal.

No breaking changes: the product's Windows behaviour is unchanged (reader normalization is tolerant,
regeneration is a no-op locally apart from path strings, and the Typst engine's rendering is
untouched). The fallback lane's PDF output changes on Linux only — toward what the other lanes
already promise — and the new QA warnings appear only on verdicts that already failed.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `knowledge-retrieval`: the corpus manifest contract gains a platform-neutrality requirement —
  manifest source and checklist paths SHALL be POSIX-relative and SHALL resolve identically on every
  supported OS, and a manifest carrying legacy Windows separators SHALL still be read correctly. The
  delta adds one requirement with scenarios; the existing ship/drift/precondition requirements are
  untouched.

- `deliverable-rendering` (class 5): the fallback lane gains a typesetting-parity requirement —
  underscore emphasis converts on word boundaries, register identifiers stay literal, mermaid fences
  drop while other fences still render. The existing fallback scenarios are untouched.
- `deliverable-qa` (class 5): the audit gains two requirements — a failed verdict names its cause in
  `warnings`, and the fallback's figure-presence claim rides on the renderer's own failure marker
  instead of dead XObject counts.

Classes 2–4 (CI installer, test shims, stall diagnosis) are harness and test plumbing with no
spec-level behaviour change, so they carry no delta of their own (precedent: the archived
`align-workspace-with-agents-policy` and `fix-e2e-ledger-hygiene` changes). Class 5 is product
behaviour in the fallback renderer and the audit, so it carries the two deltas above.

## Impact

- **Code**: `scripts/corpus_manifest.py` (writer + checker path handling), `src/ba_agent/knowledge.py`
  (gate source/checklist path resolution), `.github/workflows/ci.yml` (installer + step runner),
  `tests/test_register_id_alignment.py`, `tests/test_session_parity.py`, `tests/test_step_cap_stall.py`
  (only if the repro names a test-side cause), possibly `src/ba_agent/workflow.py` (only if the repro
  names the budget — HIGH flag applies). Class 5 adds `src/ba_agent/artifacts/reportlab_pdf.py`
  (underscore-emphasis conversion, mermaid-fence drop) and `src/ba_agent/artifacts/qa.py` (warning
  lines for the two silent hard failures; note-based figure-presence signal), plus their tests.
- **Committed artifact**: `corpus/manifest.json` regenerated (paths only). The manifest's own sha256 is
  stored in config after indexing (`corpus_manifest_sha256`), so the next start re-indexes once — that
  is the designed drift response, not a break.
- **Dependencies**: none added, none re-pinned. CI's installer changes from pip to uv (preinstalled on
  ubuntu-latest runners); `uv.lock` stays the single source of truth.
- **Untouched**: prompts and personas (FROZEN), model configuration, retrieval behaviour, the Windows
  lane. Verification is the offline suite plus the CI run itself; no live leg is implied (§13: this is
  LOW-class harness/deterministic work, with the one HIGH caveat above).

# scripts

## Overview

Standalone operational, development, end-to-end acceptance and offline-measurement
utilities for the Ba_langchain project. They live outside `src/` and are **not part of the
shipped package**. They drive the real workflow engine and web server, audit configuration,
check workspace hygiene against the AGENTS.md policy, exercise API/UI surfaces, fetch the
optional Typst binary, and measure finished runs offline. Twenty-eight of them are
top-level scripts invoked as `python scripts/<name>.py`; one subdirectory, `qa/`, holds the
committed pagination evidence probe (see Interface).

Each top-level script is a `__main__`-guarded command-line entry; the `qa/` probe instead
runs as a top-level statement when invoked directly, as its docstring instructs. Most resolve
repository paths relative to `__file__` (`parents[1]`) so they do not depend on the working
directory; a few take a root/path argument or target a running server instead.

## Interface

Twenty-eight top-level scripts, grouped by what they drive, plus the committed
probe under `qa/`.

### Acceptance, end-to-end and demos

Drive the real workflow engine and/or web server. The offline variants run on `FakeGateway`
(no model, no VRAM, no network); the live variants drive a real server or model backend.

- `baseline_sample.py` — baseline of the current engine: run a fixed sample brief through it
  and record the numbers.
- `demo_offline.py` — run the real web UI with a scripted gateway (no LM Studio, no VRAM).
- `e2e_live.py` — live acceptance pass against a running server: exercise every Phase 3
  UI/API surface end to end.
- `e2e_lmstudio.py` — real end-to-end test against a live model backend (the DESIGN §8 manual
  checklist, automated).
- `e2e_offline.py` — offline end-to-end acceptance run: no model, no VRAM, no network.
- `e2e_preflight.py` — preflight gate for live E2E legs: the arm checklist, enforced instead
  of prose. Check 8 (added 2026-12-16, `add-preflight-pdf-engine-gate` / fc90a54) fails the
  arm when the leg's PDF engine would resolve to ReportLab: it must resolve to Typst via
  `BA_TYPST_BIN` (an existing file) → `typst` on PATH → the tree's `vendor/typst/`. The
  module-level helper `resolve_pdf_engine()` (`e2e_preflight.py:resolve_pdf_engine`) mirrors
  `ba_agent.artifacts.typst.find_typst` without importing `ba_agent`, keeping the script
  standalone; exercised by `tests/test_e2e_preflight_pdf_engine.py` (5 tests).

### Workspace, config and docs hygiene

Read-only gates over the repository surface.

- `check_workspace.py` — workspace hygiene check for the OpenSpec workspace policy
  (AGENTS.md).
- `config_audit.py` — audit the configuration surface: nothing declared may be unread, and
  `config.yaml` may not drift. A thin wrapper that delegates to `ba_agent.config_audit.main()`.
- `doc_link_check.py` — check that file paths cited in the evidence chain actually resolve.

### Corpus and retrieval

The pinned reference corpus and the optional Typst asset.

- `corpus_audit.py` — measure retrieval quality on the pinned corpus: lexical, dense and
  weighted fusion.
- `corpus_fetch.py` — fetch the pinned reference corpus's web sources into checked-in text.
- `corpus_manifest.py` — build (and check) the pinned corpus manifest.
- `nfr_categories.py` — extract the numbered non-functional categories from the pinned corpus
  and write the checklist.
- `fetch_typst.py` — download the Typst binary into `vendor/typst` so PDF export can use the
  primary engine.

### Offline measurement probes

Read stored sessions or run bundles and make no model calls; used to analyse finished legs.

- `arm_census.py` — one command, one arm: read a live arm's SQLite session store and print
  what the run actually did.
- `ceiling_postmortem.py` — ceiling post-mortem over every stored session.
- `duplicate_asks.py` — does the shipped duplicate guard find duplicates among the questions
  a live run actually asked?
- `elicitation_measure.py` — measure what a finished run actually elicited, from the bundle
  alone.
- `floor_reachability.py` — would the configured coverage floors have blocked the runs this
  project has actually produced?
- `gap_ask_yield.py` — what did an ask actually buy? Rows attributed to each question's
  answer window.
- `gap_counters.py` — canonical gap counters over one or more finished run bundles.
- `gap_question_grounding.py` — did the generated checklist reach the stakeholder, or only the
  analyst's prompt?
- `offline_spine_probe.py` — measure the deterministic spine over finished sessions.
- `probe_state_isolation.py` — guard: a test run must not grow the product's own state
  database.
- `row_provenance.py` — offline provenance audit: who labelled a row, who wrote it, and what
  channel stands behind the label.
- `swimlane_probe.py` — which evidence level can answer each swimlane actor.
- `table_pagination_control.py` — control probe for the `harden-table-pagination-instrument`
  task 2.2.
- `tbd_openquestion_overlap.py` — TBD-row ↔ open-question overlap census.

### Committed pagination evidence probe (`qa/`)

Baseline evidence cited by `docs/baseline/11-table-pagination.md`; run from the repo root as
`.venv/Scripts/python scripts/qa/pagination_confirm_numbers.py`, reading a frozen leg-root
PDF/markdown. The frozen input (run `ba-20261202-151233-5693eb`) lived under the retired
`scratch_e2e/` root and was removed from the disk in the 2026-12-09 cleanup; re-running the
probe needs that bundle restored.

- `pagination_confirm_numbers.py` — re-derive the pagination baseline's measured numbers.

## Invariants

- Every top-level script is a `__main__`-guarded CLI entry; exit codes are per-script (for example
  `e2e_live.py` returns `2` when the target server is unreachable, `1` on a failed check and
  `0` when all pass).
- The hygiene gates (`check_workspace.py`, `config_audit.py`, `doc_link_check.py`) are
  read-only: they run `git`, the OpenSpec CLI or AST/parse checks and write nothing.
- The offline measurement probes read stored sessions or run bundles and make no model calls.
- The acceptance/E2E scripts drive the real engine: the offline variants use `FakeGateway`,
  the live variants call a real model backend or server.
- `e2e_preflight.py` fails the arm unless the leg's PDF engine resolves to Typst (check 8,
  added 2026-12-16, `add-preflight-pdf-engine-gate`): a ReportLab resolution means DO NOT
  LAUNCH. Its `resolve_pdf_engine()` helper mirrors `ba_agent.artifacts.typst.find_typst`
  without importing `ba_agent`, so the gate stays standalone.

## Side Effects

- Hygiene gates, offline probes and the `qa/` evidence probe: read-only (no writes, no
  model calls).
- Acceptance/E2E and demos: may create session output directories, bind an HTTP port, make
  network requests, write deliverable bundles, and (for the live variants) call models.
- `corpus_fetch.py` and `fetch_typst.py`: download over HTTPS and write into the repository
  (`vendor/`); `nfr_categories.py` writes the checklist.

## Verification

- Full offline suite: `uv run pytest` (`pyproject.toml` `addopts` carries `-m 'not live'`).
- The top-level scripts are invoked directly as `python scripts/<name>.py`; the hygiene
  gates and offline probes are safe to run without a model or network.
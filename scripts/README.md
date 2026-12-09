# scripts

## Overview

Standalone operational, demo, and end-to-end acceptance utilities for the Ba_langchain
project. These scripts live outside `src/` and are not part of the shipped package; they
drive the real workflow engine, audit configuration, check workspace hygiene against the
AGENTS.md policy, run the web UI with a scripted gateway, exercise API/UI surfaces, and
fetch the optional Typst binary. Most insert
`src/` and `tests/` onto `sys.path` — ten never mention it (`check_workspace`, `config_audit`, `doc_link_check`, `e2e_live`, `e2e_preflight`, `fetch_typst`, `nfr_categories`, `probe_state_isolation`, `swimlane_probe`, `table_pagination_control`); all are invoked directly with `python scripts/<name>.py`.

This directory contains direct source files plus one tracked subdirectory, `qa/` — the
committed pagination evidence tooling described in `EGM.md`; `__pycache__` is ignored, so
there are no child contract links.

## Interface

- `baseline_sample.py`
  - `git_sha() -> str` — [baseline_sample.py:git_sha]
  - `collect_diagrams(directory: Path) -> list[dict]` — [baseline_sample.py:collect_diagrams]
  - `drive(manager: SessionManager, session_id: str, *, deadline_seconds: float = 1800.0) -> dict` — [baseline_sample.py:drive]
  - `count_events(store, session_id: str) -> dict[str, int]` — [baseline_sample.py:count_events]
  - `measure_run(manager, gateway, label, *, brief="", transcript="", deadline_seconds=1800.0) -> dict` — [baseline_sample.py:measure_run]
  - `markdown(runs, mode, engine) -> str` — [baseline_sample.py:markdown]
  - `main() -> int` — [baseline_sample.py:main]
  - Constants: `ROOT`, `GOAL`, `TRANSCRIPT`, `ANSWER`, `DELIVERABLES` — [baseline_sample.py:ROOT]
- `check_workspace.py`
  - `main(argv: list[str]) -> int` — [check_workspace.py:main]
  - `Finding` — [check_workspace.py:Finding]
  - `check_top_level_dirs(root: Path) -> list[Finding]` — [check_workspace.py:check_top_level_dirs]
  - Constants: `ALLOWED_TOP_LEVEL_DIRS`, `TOLERATED_TOP_LEVEL_DIRS`, `ALLOWED_ROOT_MARKDOWN` — [check_workspace.py:ALLOWED_TOP_LEVEL_DIRS]
- `config_audit.py`
  - No functions or classes defined locally; delegates to `ba_agent.config_audit.main()` — [config_audit.py:__main__]
  - Constants: none local.
- `demo_offline.py`
  - `main() -> int` — [demo_offline.py:main]
  - Constants: `ROOT` — [demo_offline.py:ROOT]
- `e2e_live.py`
  - `call(base, method, path, payload=None) -> tuple[int, dict]` — [e2e_live.py:call]
  - `check(condition, label, detail="") -> bool` — [e2e_live.py:check]
  - `drive(base, session_id, deadline_s=1800.0, answer=ANSWER) -> dict` — [e2e_live.py:drive]
  - `bundle(base, session_id) -> zipfile.ZipFile` — [e2e_live.py:bundle]
  - `main() -> int` — [e2e_live.py:main]
  - Module globals: `ANSWER`, `passes`, `fails` — [e2e_live.py:ANSWER]
- `e2e_lmstudio.py`
  - `canned_answer(question: dict) -> str` — [e2e_lmstudio.py:canned_answer]
  - `free_port() -> int` — [e2e_lmstudio.py:free_port]
  - `log(msg: str) -> None` — [e2e_lmstudio.py:log]
  - `main() -> int` — [e2e_lmstudio.py:main]
  - Constants: `ROOT`, `BRIEF`, `DEFAULT_ANSWER`, `CONFIRM_ANSWER`, `ANSWER_RULES` — [e2e_lmstudio.py:ROOT]
- `e2e_offline.py`
  - `Gate` — [e2e_offline.py:Gate]
    - `check(condition, label, detail="") -> None` — [e2e_offline.py:Gate.check]
  - `drive(manager, session_id, answer, rounds=150) -> dict` — [e2e_offline.py:drive]
  - `collect_diagrams(directory: Path) -> list[dict]` — [e2e_offline.py:collect_diagrams]
  - `run_session(manager, gate, label, *, transcript="", brief="") -> str` — [e2e_offline.py:run_session]
  - `main() -> int` — [e2e_offline.py:main]
  - Constants: `ROOT`, `TRANSCRIPT`, `BRIEF`, `EXPECTED_FILES` — [e2e_offline.py:ROOT]
- `fetch_typst.py`
  - `asset_name() -> str` — [fetch_typst.py:asset_name]
  - `main() -> int` — [fetch_typst.py:main]
  - Constants: `REPO_ROOT`, `VENDOR_DIR`, `RELEASE` — [fetch_typst.py:REPO_ROOT]

### Other top-level scripts (purpose level)

Purpose-level entries for the remaining 20 of the 28 top-level scripts (the 8 above carry
per-function detail). `EGM.md` in this directory is the contract; it groups all 28 by what
they drive.

- Acceptance / end-to-end:
  - `e2e_preflight.py` — preflight gate for live E2E legs: the arm checklist, enforced instead of prose.
- Workspace / config / docs hygiene:
  - `doc_link_check.py` — check that file paths cited in the evidence chain actually resolve.
- Corpus / retrieval:
  - `corpus_audit.py` — measure retrieval quality on the pinned corpus: lexical, dense and weighted fusion.
  - `corpus_fetch.py` — fetch the pinned reference corpus's web sources into checked-in text.
  - `corpus_manifest.py` — build (and check) the pinned corpus manifest.
  - `nfr_categories.py` — extract the numbered non-functional categories from the pinned corpus and write the checklist.
- Offline measurement probes:
  - `arm_census.py` — one command, one arm: read a live arm's SQLite session store and print what the run actually did.
  - `ceiling_postmortem.py` — ceiling post-mortem over every stored session.
  - `duplicate_asks.py` — does the shipped duplicate guard find duplicates among the questions a live run actually asked?
  - `elicitation_measure.py` — measure what a finished run actually elicited, from the bundle alone.
  - `floor_reachability.py` — would the configured coverage floors have blocked the runs this project has actually produced?
  - `gap_ask_yield.py` — what did an ask actually buy? Rows attributed to each question's answer window.
  - `gap_counters.py` — canonical gap counters over one or more finished run bundles.
  - `gap_question_grounding.py` — did the generated checklist reach the stakeholder, or only the analyst's prompt?
  - `offline_spine_probe.py` — measure the deterministic spine over finished sessions.
  - `probe_state_isolation.py` — guard: a test run must not grow the product's own state database.
  - `row_provenance.py` — offline provenance audit: who labelled a row, who wrote it, and what channel stands behind the label.
  - `swimlane_probe.py` — which evidence level can answer each swimlane actor.
  - `table_pagination_control.py` — control probe for the `harden-table-pagination-instrument` task 2.2.
  - `tbd_openquestion_overlap.py` — TBD-row ↔ open-question overlap census.

## Invariants

- Most scripts resolve repository paths from `Path(__file__).resolve().parents[1]`, so they do not depend on the current working directory; four do not (`check_workspace`, `config_audit`, `e2e_live`, `swimlane_probe` — each resolves or receives its paths differently).
- `baseline_sample.py`: `main()` returns `0` only when every run reaches phase `done` and has no missing deliverables; otherwise returns `1`. Offline mode uses `FakeGateway`; live mode uses providers from `config.yaml`.
- `check_workspace.py`: exit `0` only when there are no ERROR findings (warnings also fail under `--strict`); the allowlist constants were frozen at gate G1 (2026-12-07) and every exception carries its removal condition in-file. Runs `openspec validate --all` unless `--skip-openspec` is passed. Read-only: runs `git ls-files`/`git rev-parse` and the OpenSpec CLI, writes nothing.
- `config_audit.py`: returns `0` only when there are no dead `AppConfig` fields and no `config.yaml` drift; returns `1` on any finding.
- `demo_offline.py`: replaces `ba_agent.server.app.Services` with a factory backed by `FakeGateway`; the server runs until interrupted and the function returns `0` after `uvicorn.run` exits.
- `e2e_live.py`: returns `2` when the target server cannot be reached, `1` when any acceptance check fails, and `0` when all checks pass.
- `e2e_lmstudio.py`: requires `/api/health` to report `ok` and at least one available chat model; supports `--resume` for an existing session and `--request-changes-first` for the approval gate path.
- `e2e_offline.py`: uses `FakeGateway` and does not require a model, GPU, or network; expects the Typst-derived `.typ` deliverable only when `find_typst()` succeeds. Temp output is removed unless `--keep` is passed.
- `fetch_typst.py`: returns `0` immediately if a Typst binary is already present under `vendor/typst`; otherwise downloads the platform-specific release asset and returns `1` if no binary is found after extraction.

## Side Effects

- `baseline_sample.py`: invokes `git rev-parse --short HEAD`; reads SVG/MMD deliverables; may create session output directories; writes `docs/baseline/baseline_metrics.json` and `docs/baseline/00-baseline.md`; runs PDF QA.
- `check_workspace.py`: read-only; runs `git ls-files`/`git rev-parse` and `openspec validate --all` (skippable); writes nothing.
- `config_audit.py`: reads every `*.py` under `src/` and `config.yaml`; prints findings to stdout; performs no writes.
- `demo_offline.py`: binds an HTTP port; reads `config.yaml`; creates or updates session state under the configured state directory; serves the web UI.
- `e2e_live.py`: makes HTTP requests to the supplied base URL, including session creation, answering, approval, ledger edits, settings patches, pagination, rename, and delete; downloads the session export ZIP in memory.
- `e2e_lmstudio.py`: starts a local uvicorn server in a daemon thread; performs HTTP client calls; creates session outputs; optionally uploads knowledge and performs post-delivery chat; reads spec and metadata files; stops the server in `finally`.
- `e2e_offline.py`: creates either a temporary directory or `.scratch/reports/e2e/offline/`; writes full deliverable bundles for two sessions; mutates and restores run settings; edits a finished ledger and rebuilds deliverables; deletes the temporary directory unless `--keep` is set.
- `fetch_typst.py`: may create `vendor/typst`; downloads a release archive over HTTPS and extracts it; reads the vendored binary location.

## Verification

- Run: `uv run pytest` (`pyproject.toml`: `addopts` carries `-m 'not live'`; `testpaths = ["tests"]`)
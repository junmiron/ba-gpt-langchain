# Tasks

## 1. Lift the LangGraph prohibition (enforcement + statements)

- [x] 1.1 In `tests/test_architecture_rules.py`: drop `langgraph` from `FORBIDDEN_MODULES`; remove
  `FORBIDDEN_NAMES` (`create_agent`, `StateGraph`, `interrupt`, `Command`) and the dead
  `ALLOWED_NAME_EXCEPTIONS`; remove the langgraph dependency assertion; rename the two guards to
  `test_no_forbidden_modules_are_imported` / `test_umbrella_langchain_is_not_an_installed_dependency`;
  rewrite the module docstring and failure messages to record the owner decision of 2026-12-09.
  Kept: the `deepagents` ban, the umbrella `langchain` pin (message rewritten), and the
  deterministic state-machine test. Verify: `pytest tests/test_architecture_rules.py` → 3 passed, rc 0.
- [x] 1.2 Update the now-false rule statements: `src/ba_agent/retriever.py` docstring (rule sentence
  "The plan's rule is that no LangGraph may be imported" removed) and the `docs/DESIGN.md`
  trigger-gated paragraph (owner lifted the gate 2026-12-09; the three 2026-11-28 triggers demoted
  from rule to checklist). Factual stack statements left untouched — still true (langgraph is not a
  dependency and not used): `pyproject.toml` description, `README.md`, `src/ba_agent/README.md`,
  `src/ba_agent/EGM.md`, `__init__`/`agent_loop` docstrings. Verify: diff review +
  `scripts/doc_link_check.py` → 0 broken citations, rc 0.

## 2. Verification (AGENTS.md section 8 — all re-run after the final edit)

- [x] 2.1 Guard tests: `pytest tests/test_architecture_rules.py` → 3 passed, rc 0 (re-run after the
  final `ruff format` touched one long assert line).
- [x] 2.2 Statics: `ruff check src tests scripts` → all checks passed; `ruff format --check src tests`
  → 138 files already formatted; `mypy src` → Success, no issues in 41 source files. All rc 0.
- [x] 2.3 Full offline suite: `pytest` (addopts carry `-m 'not live'`) → 972 passed, 1 deselected,
  rc 0, 3m33s.
- [x] 2.4 Guardrails: `scripts/check_workspace.py --strict` → 0 errors, 0 warnings (openspec
  validate --all passed inside, this change folder included).

## 3. Ledger (AGENTS.md section 13 step 4)

- [x] 3.1 Append the E2E ledger row to `docs/e2e_pending.md` (wording presented to the owner
  2026-12-09, approved with the commit authorization): `2026-12-09 | cd8061e |
  chore(arch): lift the no-LangGraph prohibition — owner decision; guards keep deepagents ban +
  umbrella-langchain pin + state-machine rule | LOW | guard tests 3 passed; full offline suite
  972 passed; statics + docs gates green`. Written in the ledger commit carrying this tick.

## Workflow follow-up

- Commit: the working tree holds two uncommitted workstreams — this lift (`tests/test_architecture_rules.py`,
  `src/ba_agent/retriever.py`, `docs/DESIGN.md`, plus this change folder) and the design-v5 edits
  (`docs/designs/2026-12-05-spec-versioning-and-git.md`, `docs/designs/SITEMAP.md`,
  `docs/.link-check-allow`). The owner decides one commit or two.
- Archive with the OpenSpec archive skill only after Tier 2 has passed after the last edit and the
  sign-off report went to the human (AGENTS.md section 8 step 6).
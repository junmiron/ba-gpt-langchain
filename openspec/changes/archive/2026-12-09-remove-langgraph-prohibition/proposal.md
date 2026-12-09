# Proposal

## Why

The "no LangGraph" prohibition — enforced by `tests/test_architecture_rules.py` and stated in
package docs — traces to the owner's 2026-11-07 decision ("idioms only: pure langchain-core") and
the 2026-11-28 trigger-gated Phase 5 deferral, where both Goldfish reviewers already recommended
retiring the ideological "never LangGraph" framing. The owner lifted the gate on 2026-12-09:
`langgraph` may be adopted when a concrete need arises instead of being banned by default. Leaving
the prohibition in place would keep enforcement and documentation contradicting the owner's
decision, and would force any future adoption to first repeal a ban nobody wants.

## What Changes

- Drop `langgraph` from `FORBIDDEN_MODULES` in `tests/test_architecture_rules.py`; remove
  `FORBIDDEN_NAMES` (`create_agent`, `StateGraph`, `interrupt`, `Command` — all LangGraph API) and
  the dead `ALLOWED_NAME_EXCEPTIONS`; remove the langgraph dependency assertion.
- Rename the two guards to what they now enforce: `test_no_forbidden_modules_are_imported`,
  `test_umbrella_langchain_is_not_an_installed_dependency`.
- Keep the adjacent rules that were never part of the LangGraph ban: the `deepagents` ban, the
  umbrella `langchain` dependency pin (message rewritten — it no longer cites LangGraph rationale,
  only the langchain-core standardization), and the deterministic state-machine test (control flow
  lives in `workflow.py`, not an implicit graph inside `agent_loop.py`).
- Update the rule statements that are now false: the `src/ba_agent/retriever.py` docstring ("The
  plan's rule is that no LangGraph may be imported") and the `docs/DESIGN.md` trigger-gated
  paragraph (owner lifted the gate 2026-12-09; the three 2026-11-28 triggers remain a useful
  checklist, not a rule).
- Leave the factual stack statements untouched — they remain true (langgraph is not a dependency
  and not used): the `pyproject.toml` description, `README.md`, `src/ba_agent/README.md`,
  `src/ba_agent/EGM.md`, and the `__init__`/`agent_loop` docstrings.
- No product behavior change, no dependency added, no runtime code path touched.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

(none)

No spec-level behavior changes: the agent's observable behavior is identical before and after
(langgraph is neither installed nor imported either way); only dev-time enforcement and
documentation change. The change therefore sets `skip_specs: true` in its `.openspec.yaml`.

## Impact

- `tests/test_architecture_rules.py` (guard scope), `src/ba_agent/retriever.py` (docstring only),
  `docs/DESIGN.md` (policy paragraph).
- Future work: adopting `langgraph` (adding the dependency, using its APIs) becomes an ordinary
  change — nothing has to repeal a ban first. The 2026-11-28 triggers (parallel subgraph fan-out
  with `max_concurrency > 1`, time-travel checkpoint branching, per-tool HITL interrupts) stay as
  the adoption checklist in `docs/DESIGN.md`.
- Untouched: the `deepagents` ban, the umbrella `langchain` pin, the state-machine placement rule;
  `docs/designs/2026-11-28-deliverables-latency-and-agents-redesign.md` and all archive/baseline
  documents (historical records of the original decision).
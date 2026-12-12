## 1. OpenSpec & Golden Baseline

- [x] 1.1 Run full offline `pytest -q` baseline on `spike-s2-golden-set` (`a32d6e4`: `1154 passed, 1 deselected`), branch `add-process-diagram-ir` from `add-eval-harness` (`666441b`), and import `tests/golden/diagrams/`.
- [x] 1.2 Validate `openspec/changes/add-process-diagram-ir` strictly with `openspec validate add-process-diagram-ir --strict`.

## 2. Core IR & Review Modules (`src/ba_agent/`)

- [x] 2.1 Implement `src/ba_agent/process_ir.py` (`ProcessDiagram`, `lint_process_diagram`, `enforce_node_budget`, `FidelityLedgerEntry`, `canonical_json`, `ir_sha256`, `to_mermaid`, `step_link_verdicts`, `coverage_errors`, `derived_process_steps`, `narration`).
- [x] 2.2 Implement `src/ba_agent/process_review.py` (`PatchOp` union, `Finding`, `Review`, `grounded`, `apply_patches`).
- [x] 2.3 Repoint `scripts/eval/s2/` to import `ba_agent.process_ir`, `ba_agent.process_review`, and `ba_agent.prompts.render` (confirm zero imports from `scripts/` inside `src/`).

## 3. Config, Prompts, Pipeline & Traceability Integration

- [x] 3.1 Add `DiagramConfig.authoring` (`"mermaid" | "ir"`, default `"mermaid"`) to `src/ba_agent/config.py` and `config.yaml` (passes `ba_agent.config_audit`).
- [x] 3.2 Add `prompts/process_author.md.j2`, `prompts/process_fix.md.j2`, `prompts/process_review.md.j2` (with S2 rubric fixes) and contracts in `src/ba_agent/prompt_context.py` without editing any existing prompt template.
- [x] 3.3 Wire IR authoring (`process_author` + `process_fix` + `enforce_node_budget`), opt-in `process_review` (`semantic_review`), `ir_sha256`, and `process_diagram.json` artifact output into `src/ba_agent/roles/diagram.py` and `src/ba_agent/workflow.py`.
- [x] 3.4 Wire IR set-membership step links and deterministic `derived_process_steps` walk into `src/ba_agent/spec.py` while keeping legacy Mermaid parsing intact.
- [x] 3.5 Wire `process_diagram_{n}.json`, `diagram_fidelity_ledger`, HTML `<details class="diagram-src ir-src">` disclosure, and QA canonical-hash + IR/DOT leak checks into `export.py`, `artifacts/html.py`, and `artifacts/qa.py`.

## 4. Verification & Sign-Off

- [x] 4.1 Add `tests/test_process_diagram_ir.py` covering every OpenSpec scenario and adversarial check (default unchanged, lint, budget collapse ledger, traceability set-membership & cycles, atomic patches, `unresolved` shipping, disclosed vs leaked IR JSON/DOT, stale IR hash, no `src -> scripts` imports).
- [x] 4.2 Run end-of-P5 smoke S2 against shipped `src/` code on `http://127.0.0.1:8080/v1` (`Qwen4-35B-A3B`, `12/12` runs, `0` FP on `order_checkout_01`, `2/2` seeded defects caught).
- [x] 4.3 Run full Tier 2 (`ruff check`, `ruff format --check`, `mypy src`, `config_audit`, `check_workspace.py`, `openspec validate --all --strict`, full offline `pytest -q`) after final edit (`1164 passed, 1 deselected`, all static checks 0) and log P5 in `docs/e2e_pending.md` (`HIGH`, gated by `diagram.authoring=ir`).

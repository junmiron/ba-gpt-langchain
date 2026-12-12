## Context

- Design source: `docs/designs/2026-12-12-design-diagram-ir-and-renderers.md` (Decisions D1–D12, Sections 7, 8.1, 9, 10, 11, 12, 15.1–15.2).
- Gate G4 rulings (2026-12-12):
  1. **Option B (default `mermaid`)**: Ship `diagram.authoring: mermaid | ir` defaulting to `"mermaid"`. Flipping default to `"ir"` requires all flip-gate items: (a) S2 evaluated on the local `Qwen4-35B-A3B` model (already satisfied — it is the sole model); (b) `>= 6` harder golden cases (large, loops, parallel branches, ambiguous specs, long labels) until variant `A` fails some runs (`0` flips on a tie); (c) P6 width budget in place; (d) P7 end-to-end passes.
  2. **Equal cost framing**: Spike S2 (`192` runs, `241` calls on `Qwen4-35B-A3B`) showed `48/48` vs `48/48` at `0` fix rounds and `0` coverage gaps (`A` total ~2365 tokens / 2.69 s vs `B` ~2307 tokens / 2.60 s); do not claim token or latency savings for `B_ir`.
  3. **Opt-in reviewer + S2 rubric fixes**: Ship `process_review` behind `diagram.semantic_review` (`false` by default). **Known permanent limitation**: in this local setup the reviewer always shares the author's model (`Qwen4-35B-A3B`), so S2's `95.8%` (`23/24`) catch rate on single-mutation synthetic defects is permanently optimistic relative to cross-model review; there is no separate reviewer model to benchmark. Bake two S2 error-analysis fixes into `prompts/process_review.md.j2`:
     - *Notification lane rule* (from `order_checkout_01` 3/3 false positives): do not flag notification handoff steps (`Notify X` / `Send X` in sender lane or recipient lane) as `wrong_actor` unless a substantive business action runs in the wrong lane.
     - *Decision citation & placeholder rule* (from `ticket_triage_05` rep 2 miss): cite the exact gateway/branch `spec_ref` in `evidence`, and treat duplicate/placeholder `xor` branch labels (`"option"`, `"branch"`, `"next"`) as `unlabelled_outcome`.

## Decisions

1. **Separated IR and review modules (`process_ir.py`, `process_review.py`)**: Keep pure Pydantic IR models, lint, budget collapse, canonical JSON hashing, `to_mermaid`, traceability, and narration independent of `scripts/eval/s2/`. Nothing in `src/` imports from `scripts/`.
2. **Canonical JSON hash**: Compute `code_sha256` over `canonical_json(ir)` (sorted keys, compact JSON, utf-8) when `authoring == "ir"`. `process_diagram.mmd` and `process_diagram_{n}.mmd` are derived compatibility outputs regenerated from the IR on every render, paired with `process_diagram.json` and `process_diagram_{n}.json`.
3. **Node budget with explicit fidelity ledger**: `enforce_node_budget(ir, max_nodes=24)` deterministically collapses excess non-terminal steps into a single summary step when `len(ir.nodes) > 24`, keeping graph connectivity valid and appending `FidelityLedgerEntry(kind="collapse", ids=..., reason=...)` to the diagram item and `metadata.json`.
4. **Traceability separation**: `spec.py:_swimlane_derivation` checks `diagram.get("ir")`: IR-authored diagrams use `derived_process_steps(ir)` (deterministic walk from `start` with `xor` branches and loop `"returns to"` rows) and `step_link_verdicts(ir, ledger_ids)` by set membership; Mermaid-authored diagrams keep the existing `_mermaid_graph` path untouched.
5. **Atomic review patches & bounded rounds**: `process_review` filters findings via `grounded()` (must cite an in-scope `FR-`/`INT-` or known register id), applies `PatchOp` batches atomically in fixed priority order, and rejects any batch whose resulting IR fails `lint_process_diagram`. Unresolved runs after `max_revision_rounds + 1` ship cleanly with `review_status="unresolved"` and `open_findings` recorded in metadata.
6. **Leak-audit & source disclosure**: HTML deliverables fold IR JSON in `<details class="diagram-src ir-src">` alongside Mermaid `<details class="mermaid-src">`. `qa.py` excludes both disclosure classes (plus `dot-src`) before scanning prose, while flagging raw unescaped IR JSON or DOT syntax that leaks into prose or PDF text.

## Detailed Implementation

1. Add `DiagramConfig.authoring` (`Literal["mermaid", "ir"] = "mermaid"`) in `src/ba_agent/config.py` and `authoring: mermaid` in `config.yaml`.
2. Port `process_ir.py` (`ProcessDiagram`, `lint_process_diagram`, `enforce_node_budget`, `canonical_json`, `ir_sha256`, `to_mermaid`, `step_link_verdicts`, `coverage_errors`, `derived_process_steps`, `narration`) and `process_review.py` (`PatchOp` union, `Finding`, `Review`, `grounded`, `apply_patches`) into `src/ba_agent/`.
3. Repoint `scripts/eval/s2/` to import shipped `ba_agent.process_ir` and `ba_agent.process_review`.
4. Add `prompts/process_author.md.j2`, `prompts/process_fix.md.j2`, `prompts/process_review.md.j2` and `PROMPT_CONTRACTS` in `src/ba_agent/prompt_context.py` without altering any existing template in `prompts/`.
5. Update `roles/diagram.py` (`generate_diagrams`, `render_diagram`, `review_process_ir`) and `workflow.py` (`_step_diagram`) to dispatch on `cfg.authoring` and write `process_diagram.json`.
6. Update `spec.py` (`_swimlane_derivation`), `export.py` (`process_diagram_{n}.json`, `diagram_fidelity_ledger`, `diagram_review_status`), `artifacts/html.py`, and `artifacts/qa.py`.
7. Cover every scenario and adversarial check in `tests/test_process_diagram_ir.py` and re-run smoke S2 against shipped `src/` code.

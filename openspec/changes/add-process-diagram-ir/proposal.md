## Why

Today process diagrams are authored directly as raw Mermaid text (`prompts/diagram.md.j2`). Models spend tokens and repair rounds escaping Mermaid punctuation, `<br/>` markup can leak if left uncleaned, derived swimlane tables rely on shallow regex parsing, and step-to-requirement traceability is inferred from fragile node syntax.

Spike S2 verified that `ProcessDiagram` IR JSON authored deterministically by schema + code lint + compatibility `to_mermaid` matches Mermaid authoring (`48/48` first-try clean, `0` coverage gaps) while unlocking verified set-membership traceability and atomic typed review patches (`23/24` seeded catch rate, `0.125` clean false positives). This change ports `ProcessDiagram` IR behind `diagram.authoring: mermaid|ir` (defaulting to `mermaid`) with opt-in `process_review` (`semantic_review: false`).

## What Changes

- Add `DiagramConfig.authoring` (`"mermaid" | "ir"`, default `"mermaid"`) in `src/ba_agent/config.py` and `config.yaml`. Default output stays byte-identical until the post-P6/P7 flip gate passes.
- Add `src/ba_agent/process_ir.py` (`ProcessDiagram`, `lint_process_diagram`, `enforce_node_budget`, `FidelityLedgerEntry`, `canonical_json`, `ir_sha256`, `to_mermaid`, `step_link_verdicts`, `coverage_errors`, `derived_process_steps`, `narration`).
- Add `src/ba_agent/process_review.py` (`PatchOp` union, `Finding`, `Review`, `grounded()`, atomic `apply_patches`).
- Add new Jinja templates `prompts/process_author.md.j2`, `prompts/process_fix.md.j2`, `prompts/process_review.md.j2` and register contracts in `src/ba_agent/prompt_context.py` (leaving existing frozen `prompts/` unchanged).
- Wire IR authoring, opt-in bounded review (`diagram.semantic_review`), and `process_diagram.json` bundle output into `roles/diagram.py`, `workflow.py`, `export.py`, `spec.py`, `artifacts/html.py`, and `artifacts/qa.py`.

## Capabilities

- `functional-specification-document`: IR-authored process diagrams behind `diagram.authoring`, fidelity ledger disclosure, `process_diagram.json`, and opt-in semantic review.
- `spec-traceability`: Set-membership `step_ref` verification and deterministic IR walk for derived process steps while keeping Mermaid traceability for Mermaid-authored diagrams.
- `deliverable-qa`: Canonical-JSON `ir_sha256` verification and leak/disclosure rules extended to IR JSON, derived Mermaid, and DOT.

## Impact

- Affected source files: `src/ba_agent/{config,prompt_context,process_ir,process_review,spec,workflow,export}.py`, `src/ba_agent/roles/diagram.py`, `src/ba_agent/artifacts/{html,qa}.py`, `config.yaml`, plus 3 new `prompts/process_*.md.j2` templates.
- Existing `diagram.authoring: mermaid` path keeps legacy behavior untouched; `scripts/eval/s2/` is repointed at `src/ba_agent/` with zero imports from `scripts/` inside `src/`.

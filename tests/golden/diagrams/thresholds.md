# Spike S2 — Pre-Registered Thresholds & Decision Rules

> Committed BEFORE any live S2 LLM call (`docs/designs/2026-12-12-spike-plan-s1-s2.md`, Section 5.2 & Section 5.5). Do NOT tune these thresholds after observing S2 outputs.

## Protocol
- **Dataset**: 16 synthetic cases (`tests/golden/diagrams/cases/`), plus 8 seeded-defect variants and 8 clean references for reviewer scoring.
- **Variants**:
  - `A_mermaid_text`: existing prompt (`prompts/diagram.md.j2`) + `validate_mermaid` / auto-fix / `mermaid_review` repair.
  - `B_ir`: LLM authors `ProcessDiagram` IR JSON -> deterministic lint & coverage checks -> up to 2 author fix rounds -> `to_mermaid` -> render/QA.
  - `C_ir_review`: `B_ir` + skeptical IR reviewer (`Review` with mandatory cited spec `evidence` and typed `PatchOp` batches) -> `grounded()` + atomic `apply_patches()`, up to 2 rounds.
- **Repetitions**: 3 repetitions per case and variant (with model, temperature, and spec input held constant across variants).
- **Reporting**: Report raw **counts** alongside rates (`passed / total`) — 16 cases × 3 repetitions establishes "clearly better", "clearly worse", or "unclear", not statistical significance claims.

## Pre-Registered Acceptance Thresholds (Plan §5.2)

| Metric | Pre-Registered Threshold |
|---|---|
| `B_ir` lint-clean after `<= 1` fix round (share of runs) | `>=` share of `A_mermaid_text` runs passing `validate_mermaid` with `<= 1` repair round |
| `B_ir` coverage gaps per diagram | `<=` `A_mermaid_text` (where `A`'s coverage gaps are derived from parsed Mermaid nodes vs `spec_rows`) |
| `C_ir_review` seeded-defect catch rate | `>= 70%` (`>= 17 / 24` seeded runs or `>= 6 / 8` cases across 3 reps) |
| `C_ir_review` false positives per clean diagram | `<= 0.5` grounded spurious findings per clean diagram |
| `C_ir_review` cost and latency vs `B_ir` | Report tokens, latency, and findings counts; accept review only if quality gain justifies cost |

## Decision Table (Plan §5.5)

| Outcome | P5 Action |
|---|---|
| `B_ir` meets thresholds | Proceed with `add-process-diagram-ir` as the default authoring path for the process diagram (pending owner confirmation at GATE G4). |
| `B_ir` is worse than `A_mermaid_text` | Keep Mermaid authoring for existing kinds; use the IR for new kinds only (`add-bpmn-c4-diagram-kinds`), and narrow `add-process-diagram-ir`. |
| `C_ir_review` meets thresholds | Include reviewer loop behind config flag (default off, opt-in) and continue rubric tuning. |
| `C_ir_review` fails (low catch rate or high false positives) | Ship only the deterministic lint, coverage, and atomic patch validation stages in P5; hold or rework the LLM reviewer prompt/model separately. |

# Spike PS2 Pre-Registered Thresholds (Design Section 13)

Committed **before** any PS2 LLM evaluation run on branch `spike-prototype-ps2`, and promoted alongside `specs.py` and `runner.py` to `scripts/eval/ps2/`.

> **Promoted Runner Note (`A_html` baseline)**
> The promoted `scripts/eval/ps2/runner.py` targets the shipped `src/ba_agent/` authoring, IR, renderer, and QA modules (`B_ir` only).
> The one-shot **`A_html` baseline is NOT reproducible from the promoted code**, because its pinned `daisyui_llms.txt` (`SHA-256`), `a_html_check.mjs`, and spike prompt helpers remain on the scratch branch `spike-prototype-ps2` (`239e191`). Historical comparative runs and the held-out tie/comparison verdict are recorded in `docs/prototype_generator_report.md`.

## 1. Test Matrix & Protocol
- **Model**: Local OpenAI-compatible server `http://127.0.0.1:8080/v1`, model `Qwen4-35B-A3B`.
- **Cases**: 6 original (`PS2_CASES`) + 4 harder held-out (`PS2_HELDOUT_CASES`, added prior to prompt tuning in Spike PS2) synthetic specifications.
- **Repetitions**: `3` repetitions per spec (`6 x 3 = 18` original; `4 x 3 = 12` held-out).
- **Fix Loop**: Up to `2` deterministic fix rounds when QA/lint checks fail. Both first-pass (`round 0`) and final (`<= 2` fix rounds) acceptance counts are reported.
- **Observability**: Logged via `ba_agent.eval_harness` with `BA_EVAL_ENABLED=1` to JSONL only (no Langfuse server, no external calls).

## 2. Pre-Registered Acceptance & Quality Thresholds

| ID | Criterion | Pre-Registered Threshold |
|---|---|---|
| **T1** | **Accepted (`B_ir` vs `A_html`)** | `B_ir` passes schema/lint + QA Gates 1 (HTML structure), 2/3 (Headless Chromium offline load & runtime + geometry), 5 (determinism), and 7 (size `< 3 MB`) within `<= 2` fix rounds in **`>= 90%` of runs (`>= 17 / 18` original, `>= 11 / 12` held-out)**, and is **not worse than `A_html`**. |
| **T2** | **UI Spec Coverage** | `B_ir` UI-relevant row coverage (`FR-`/`US-`/`KPI-` excluding human-auditable `non-ui` classifications: `(shown + noted) / (shown + noted + gap)`) **`>= 80%`** average across runs. |
| **T3** | **External Refs / Active Content** | Raw model output AND shipped HTML in `B_ir` contain **`0` external HTTP(S) references (`http://`/`https://` non-xmlns), `<script src>`, `javascript:`, `eval(`, `new Function(`, inline `on*=` attributes**, and **`0` blocked Chromium network requests**. |
| **T4** | **Human Utility Rubric (GATE G4)** | Average **`>= 4 / 5`** rated by the owner on rendered `B_ir` prototypes answering *"could a customer give useful feedback on this?"*. |

## 3. Decision & Tie Rules (Design Section 13)
- If `B_ir` falls below `90%`, fix archetypes/catalog/prompts before advancing.
- If `A_html` matches `B_ir` on acceptance and fails by token truncation rather than content quality, do not claim the IR beats a per-screen HTML pipeline (scope comparisons strictly to small one-shot HTML specs).

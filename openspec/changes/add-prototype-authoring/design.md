# Design: Prototype Authoring (`add-prototype-authoring`)

## Context
Q2 (`add-prototype-ir`) and Q3 (`add-prototype-renderer`) delivered deterministic IR schemas/lint and offline `daisyui@5.8.3` rendering + Chromium geometry QA. Spike PS2 validated two-stage schema-constrained IR authoring (`B_ir`) on the local `Qwen4-35B-A3B` endpoint against one-shot single-file HTML authoring (`A_html`):

- **PS2 Held-out verdict (measured before adding `empty_screen_slots` error)**: `B_ir` achieved **`11 / 12` (`91.7%`)** acceptance (`11/12` first-pass, `0/12` external/active leaks, `100.0%` UI coverage), meeting the pre-registered `>= 90%` (`T1`), `>= 80%` (`T2`), and `0` leaks (`T3`) bars. Because `empty_screen_slots` was identified from the single held-out failure (`ps2_10` rep 1) and single original-6 failure (`ps2_03` rep 3), the held-out suite is treated as tuned-on for the empty-slot failure mode.
- **Comparison scope vs `A_html`**: `A_html` failed (`8/12` held-out, `8/18` original) strictly by token truncation of one-shot HTML under the 16k output cap, not by external leaks (`0/12`, `0/18`). Accordingly, this design does **not** claim that the IR pipeline outperforms a hypothetical per-screen HTML authoring pipeline.
- **Customer gate (T4)**: Human utility rubric (`>= 4 / 5`) remains open and gates customer enablement; no default pipeline behavior changes.

## Goals / Non-Goals
- **Goals**:
  - Generate `prototype.html`, `prototype_ir.json`, `prototype_coverage.json`, and `prototype_metadata.json` cleanly on demand from a persisted `SessionState` via CLI and HTTP without running in `Phase.DIAGRAM` or `write_deliverables`.
  - Enforce `<= 2` deterministic fix rounds, `120`/`400`/`40` lint text caps without silent truncation, `empty_screen_slots` blocking lint, and session-language script hygiene.
  - Keep product code (`src/ba_agent/`) completely isolated from `scripts/` and keep `BA_EVAL_ENABLED=0` / `1` outputs byte-identical.
- **Non-Goals**:
  - No edits to `write_deliverables`, `spec.py`, `Phase.DIAGRAM`, `diagram_role`, or `/api/artifacts/{session_id}/{name}`.
  - No `prototype.enabled` flag (per G0 decision #4, explicit invocation IS the opt-in).
  - No feedback ingestion or IR patching CLI (`add-prototype-feedback`, Q6).

## Decisions
1. **On-Demand Invocation Only (G0 #3 & #4)**: Prototypes run only when requested explicitly via `ba-agent prototype generate <session_id>` or `POST /api/sessions/{session_id}/prototype`. `PrototypeConfig` carries only active knobs: `skin`, `max_screens`, `max_fix_rounds`, and `review`.
2. **Flat Bundle Layout (G0 #2)**: Every generated prototype writes exactly four flat files in `config.out_dir(session_id)`: `prototype.html`, `prototype_ir.json`, `prototype_coverage.json`, and `prototype_metadata.json` (which records `model_id`, `renderer_version`, `daisyui_version`, `daisyui_license`, `ir_sha256`, `html_sha256`, `raw_bytes`, `gzip_bytes`, `chrome_version`, `unverified_browsers`, `flow_ledger`, `lint_*`, `qa_*`, `stage1_fix_rounds`, `stage2_fix_rounds`, `review`, and `t4_rubric_status: "open"`). Existing deliverables (`functional_specification.md`, `metadata.json`, etc.) remain untouched.
3. **Session Language Resolution**: `resolve_session_language(state, override)` prefers explicit `override`, then `getattr(state, "language", None)` / `model_extra` (`language` / `lang`), falling back to `"en"` so it works independently of `add-spanish-support` while honouring session language once present.
4. **Two-Stage Authoring, Batching & Error-Routed Fix Loop**:
   - Stage 1 calls `ScreenPlanWire` (`<= 60` coverage rows) or `RowClassificationBatchWire` batches (`<= 60` rows/call) + `ScreenPlanOutlineWire` (`> 60` coverage rows) in `strict: true` JSON Schema mode, using a tightened `non-ui` rubric (KPI/SLA/reporting/training/operations/platform/background jobs only) plus code-enforced `enforce_user_story_not_non_ui` (`US-` -> `noted`, `forced_noted=True` in `non_ui_audit`), and runs `lint_screen_plan(..., max_screens=cfg.max_screens, language=lang)` with at most `min(cfg.max_fix_rounds, 2)` fix rounds.
   - Stage 2 calls `Stage2ScreenOutput` per planned screen (`<= cfg.max_screens`; prompt soft cap `<= 18` elements/screen vs lint hard cap `MAX_ELEMENTS_PER_SCREEN = 40`), enforces bounded length retry `min(server_ctx - prompt_tokens - 1024, 65536)` + wall-clock timeout, converts via `wire_to_screen`, and runs `lint_prototype(..., max_screens=cfg.max_screens, language=lang)` with at most `min(cfg.max_fix_rounds, 2)` fix rounds targeting only screens with errors (skipping `budget_flow_width` / `budget_flow_nodes` errors, which `_render_screen_flow` resolves deterministically). Note in `prototype_coverage.json`, `"shown"` means referenced by at least one non-note element's `req_refs`, not demonstrated or simulated behaviour.
5. **Optional Review (`prototype.review`, default `false`)**: When enabled, executes one structured `PrototypeReviewResult` pass, filters findings to those citing known spec row IDs (grounded), and records open findings plus `model_caveat: "reviewer shares the author's local model"` in `prototype_metadata.json`.

## Risks / Trade-offs
- **Shared reviewer model**: Optional `prototype.review` uses the same local model that authored the IR; self-review catch rate is optimistic and documented as a permanent limitation in `prototype_metadata.json` and design docs.
- **T4 human utility gate remains open**: Prototypes are not automatically exposed to end-user workflows until the owner completes T4 scoring (`>= 4 / 5`).
- **Multi-minute HTTP behavior (`POST /api/sessions/{id}/prototype`)**: Calls run asynchronously (`httpx.AsyncClient` for LLM + `asyncio.to_thread` for Chromium/Graphviz QA) so other FastAPI routes stay unblocked while the endpoint waits synchronously for completion (measured ~1–2 min on local Qwen4). Per-session guards enforce path hygiene (`400`), `_require_same_origin` CSRF check (`403`), bearer auth (`401` when `auth_token` configured), active workflow busy rejection (`409`), in-flight double-start rejection (`409`), and atomic `.tmp -> replace` writes so `/api/artifacts` and `/export` never observe partial files. If browser/proxy HTTP timeouts become an issue in multi-user deployments, converting this route to an async job + SSE stream is a clean follow-up.

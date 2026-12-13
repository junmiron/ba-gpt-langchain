# Proposal: Add Prototype Authoring (`add-prototype-authoring`)

## Why
With `add-prototype-ir` (IR schemas, deterministic lint, coverage, flow IR, and hashing) and `add-prototype-renderer` (deterministic `daisyui@5.8.3` offline renderer and Chromium geometry QA) verified, the product needs an on-demand LLM authoring pipeline that turns a finished session's persisted specification state into a stakeholder-ready HTML prototype without changing `Phase.DIAGRAM`, `write_deliverables`, or default deliverable outputs.

## What Changes
- Extend `PrototypeConfig` in `src/ba_agent/config.py` and `config.yaml` with `max_screens` (`12`), `max_fix_rounds` (`2`), and `review` (`false`) alongside `skin` (`wireframe`). Per G0, there is NO `prototype.enabled` flag: prototype generation is an explicit on-demand action (`cli.py prototype generate` and `POST /api/sessions/{id}/prototype`).
- Implement `src/ba_agent/prototype_authoring.py`:
  - Extracts `FR-`/`US-`/`INT-`/`NFR-`/`DAT-`/`KPI-` rows, actors, and `UC-` context from a persisted `SessionState`, resolving session language without coupling to `add-spanish-support`.
  - Runs Stage 1 (`ScreenPlanWire`) + Stage 2 (`Stage2ScreenOutput` per screen) using OpenAI/llama.cpp `strict: true` JSON Schema, `<= 2` deterministic lint-driven fix rounds, zero silent truncation, and no empty screen slots.
  - Supports an optional opt-in grounded reviewer (`prototype.review`, default `false`) that shares the author's local model (documented permanent caveat).
  - Computes `compute_prototype_coverage`, `plan_to_flow_ir` (with `flow_ledger`), and `run_prototype_qa`, and writes flat `prototype_*` artifacts (`prototype.html`, `prototype_ir.json`, `prototype_coverage.json`, `prototype_metadata.json`) into the session's output directory.
  - Instruments all authoring calls through `eval_harness` (`BA_EVAL_ENABLED=1` JSONL-only parity; byte-identical output when off/on).
- Add on-demand CLI command `ba-agent prototype generate <session_id>` and FastAPI route `POST /api/sessions/{session_id}/prototype`.
- Add comprehensive offline tests in `tests/test_prototype_authoring.py`.

## Capabilities

### New Capabilities
- `prototype-authoring`: On-demand Stage 1 + Stage 2 Prototype IR authoring from persisted sessions, bounded fix loop, optional grounded review, flat `prototype_*` bundle emission, and CLI/HTTP entrypoints.

### Modified Capabilities
- None. `Phase.DIAGRAM`, `write_deliverables`, `spec.py`, `deliverable-qa`, and `/api/artifacts/{session_id}/{name}` remain unchanged.

## Impact
- **Code**: `src/ba_agent/{config.py,prototype_authoring.py,cli.py,server/app.py}`, `config.yaml`.
- **Tests**: `tests/test_prototype_authoring.py`.
- **Gate / Release Note**: T4 human rubric scoring remains open and gates enabling prototypes for customers; shipped defaults are NOT flipped or auto-enabled.

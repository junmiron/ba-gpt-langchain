# Proposal: Add Prototype Feedback Ingestion (`add-prototype-feedback`)

## Why
Stakeholders review `prototype.html` offline via `file://` or `/api/artifacts`, leave anchored comments (`change`, `question`, `bug`, `approve`), and export a `*-feedback.json` bundle. The BA needs a deterministic ingestion command to validate the bundle, warn on IR hash drift, join comments back to IR screens/elements and specification rows without mutating `SessionState`, and emit a structured report plus open questions list.

## What Changes
- Implement `src/ba_agent/prototype_feedback.py`:
  - Strict Pydantic v2 schema matching `prototype_renderer.py`'s exported payload (`prototype_id`, `ir_sha256`, `reviewer`, `created`, `items` with `screen`, `element`, `state`, `req_refs`, `kind`, `text`).
  - `ingest_prototype_feedback(feedback, proto, state, *, output_dir=None)`: checks `ir_sha256` against `prototype_ir_sha256(proto)` (emitting a clear mismatch warning instead of aborting), normalizes DOM-scoped element IDs (`el-{screen}--{el}` / `dlg-{screen}--{el}` → `{el}`), joins items against `Prototype` screens/elements and `SessionState` spec rows read-only, groups results per requirement and per screen, and writes `prototype_feedback_report.json`, `prototype_feedback_report.md`, and `prototype_open_questions.md`.
- Add CLI command `ba-agent prototype ingest-feedback <session_id> <feedback_file> [--ir-path PATH] [--out-dir DIR]` in `src/ba_agent/cli.py` without mutating `SessionState`.
- Add headless Chromium round-trip + unit/adversarial tests in `tests/test_prototype_feedback.py`.
- Typed IR patches (`apply_patches`) are explicitly deferred to a later change.

## Capabilities

### New Capabilities
- `prototype-feedback`: Deterministic validation, hash-mismatch warning, IR+spec join, and read-only reporting + open-questions extraction for exported prototype feedback JSON.

### Modified Capabilities
- None. `SessionState` schema, SQLite store, and deliverable assembly remain unchanged.

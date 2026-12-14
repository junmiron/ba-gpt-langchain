# Design: Prototype Feedback Ingestion (`add-prototype-feedback`)

## Context
`prototype_renderer.py` embeds an interactive review overlay (`buildPayload()`) producing JSON bundles keyed by `ir_sha256` with `items[]` carrying `screen`, `element` (raw IR element id from `data-proto-el`, while DOM elements use `id="el-{screen}--{el}"`), `state`, `req_refs`, `kind` (`change | question | bug | approve`), and `text`. Q6 ingests those exported bundles deterministically for BA triage.

## Goals / Non-Goals
- **Goals**:
  - Validate the feedback schema (`PrototypeFeedbackBundle` / `PrototypeFeedbackItem`), warn explicitly if `ir_sha256 != prototype_ir_sha256(proto)`, normalize scoped DOM IDs cleanly, and join comments per specification row (`FR-`, `US-`, `INT-`, `NFR-`, `DAT-`, `KPI-`) and per IR screen.
  - Emit `prototype_feedback_report.json`, `prototype_feedback_report.md`, and `prototype_open_questions.md` on disk via `ba-agent prototype ingest-feedback <session_id> <feedback_file>`.
  - Keep `SessionState` and SQLite store **strictly read-only** (`store.save_state` is never called during ingestion).
- **Non-Goals**:
  - **Typed IR patches deferred**: Automatically mutating or patching `Prototype` IR from feedback comments is out of scope for Q6 and deferred to a subsequent change.
  - No `PrototypeConfig` changes, no web UI changes, and no `Phase.DIAGRAM` / `write_deliverables` hooks.

## Decisions
1. **Hash Mismatch Is a Warning, Not a Hard Error**: Older stakeholder feedback captures from an earlier prototype revision should still be readable against the latest IR; `ingest_prototype_feedback` records `ir_sha256_match = False` and prepends a prominent warning in both stdout/stderr and the generated Markdown reports.
2. **Scoped DOM ID Normalisation**: While `data-proto-el` records the raw element ID (`el_id`), callers or manual edits supplying DOM IDs `el-{screen}--{el}` or `dlg-{screen}--{el}` are normalised cleanly via prefix stripping to `{el}` while always computing `dom_id = f"el-{screen}--{el}"`.
3. **Effective Requirement Refs Union**: An ingested comment inherits `req_refs` attached on the feedback item itself plus any `req_refs` recorded on the matched IR element (and screen if element has none, falling back conservatively only when matched). Unknown `req_refs`, screens, or elements produce explicit warnings in the report rather than failing silently.

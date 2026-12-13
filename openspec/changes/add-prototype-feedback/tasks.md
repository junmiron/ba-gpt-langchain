# Tasks: `add-prototype-feedback`

- [x] **6.1 Feedback schema & ingestor (`src/ba_agent/prototype_feedback.py`)**: Implement `PrototypeFeedbackBundle`, `PrototypeFeedbackItem`, scoped DOM ID normalisation (`el-{screen}--{el}`), `ir_sha256` mismatch warning, read-only `SessionState` + IR join per requirement & per screen, and atomic emission of `prototype_feedback_report.json`, `prototype_feedback_report.md`, and `prototype_open_questions.md` (with IR patching deferred).
- [x] **6.2 CLI wiring (`src/ba_agent/cli.py`)**: Add `ba-agent prototype ingest-feedback <session_id> <feedback_file> [--ir-path PATH] [--out-dir DIR]` without mutating `SessionState`.
- [x] **6.3 Tests (`tests/test_prototype_feedback.py`)**: Add headless Chromium render -> comment -> export -> ingest round-trip test verifying mapping to scoped DOM IDs (`el-{screen}--{el}`), IR screen/element, and spec rows, plus `ir_sha256` mismatch warning, read-only SQLite non-mutation, and validation/error cases.
- [x] **6.4 Tier 2 verification**: Run `ruff check`, `ruff format --check`, `mypy src`, `config_audit.py`, `check_workspace.py`, `openspec validate --all --strict`, and full offline `pytest -rs -q`.

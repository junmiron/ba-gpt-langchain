# src Blueprint

## System Overview
The source root for the repository. It contains a single Python package, `ba_agent` (the business-analyst interview agent), alongside its generated build metadata (`ba_agent.egg-info`). All application code lives under `ba_agent/`; this Blueprint is the high-altitude index for the source tree, and `ba_agent/EGM.md` carries the package-level contract.

## Subdirectories & System Boundaries
- `ba_agent`: [`./ba_agent/EGM.md`](./ba_agent/EGM.md) — the interview-agent package: configuration, the deterministic workflow engine and agent loop, the model gateway, knowledge ingestion and retrieval, the spec renderer with QA, schemas, SQLite storage, and the `artifacts/`, `roles/`, `server/`, `tools/` and `web/` subpackages.

## Global Invariants
- The interview workflow is deterministic: the LLM never decides the phase.
- Configuration is loaded once through `ba_agent.config.load_config`; all LLM access goes through the model gateway.
- Session state and events persist in SQLite (`ba_agent.store`), the source of truth for a run.
- The spec is assembled deterministically and gated by lint/coverage QA before export.

## Global Side Effects
- SQLite database writes (`ba_agent.store`).
- Outbound LLM and embedding-provider calls (`ba_agent.models`, `ba_agent.embeddings`).
- Filesystem writes for the deliverables and the QA record (`ba_agent.export`).
- Guarded network fetches for corpus URLs (`ba_agent.knowledge`).

## System Verification
- Run: `uv run pytest` — the offline suite; the `pyproject.toml` `addopts` already exclude the live tests (`-m 'not live'`).
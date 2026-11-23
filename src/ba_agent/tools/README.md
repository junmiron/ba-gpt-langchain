# ba_agent.tools

## Overview
Interactive chat tooling and filesystem sandbox used by the chat agent and runtime: session-state queries, requirement listing, knowledge search, artifact reads, ledger notes, subject skipping, and path-safe file access.

## Interface
- `tools/__init__.py`: (none)
- `tools/chat_tools.py`: `ChatContext`, `build_chat_tools(ctx)`, tool functions `get_session_state`, `list_requirements`, `search_knowledge`, `read_artifact`, `add_ledger_note`, `skip_subject`; helper `_artifacts(ctx)`
- `tools/sandbox.py`: `SandboxError`, `Sandbox(writable_roots, readable_roots)`, `Sandbox._inside(path, roots)`, `Sandbox.resolve(path, *, write=False)`, `Sandbox.read_text(path, max_chars)`, `Sandbox.write_text(path, content)`, `get_sandbox(config=None)`

## Invariants
- Sandbox enforces read/write roots; writes only within configured writable roots.
- Chat tools mutate state via `SessionManager.mutate` and emit events.
- Tool results are capped (`MAX_TOOL_RESULT_CHARS` in agent_loop).

## Side Effects
- Reads/writes files within sandbox roots.
- Mutates session state and persists via store.
- Knowledge search hits the SQLite knowledge base.

## Verification
- Run: `python -m pytest -q`

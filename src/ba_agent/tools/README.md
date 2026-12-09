# ba_agent.tools

## Overview
Interactive chat tooling and filesystem sandbox used by the chat agent and runtime: session-state queries, requirement listing, knowledge search, artifact reads, ledger notes, subject skipping, and path-safe file access.

## Interface
- `tools/__init__.py`: re-exports `Sandbox`, `build_chat_tools`, `get_sandbox` (declared in `__all__`)
- `tools/chat_tools.py`: `ChatContext`, `build_chat_tools(ctx)`, tool functions `get_session_state`, `list_requirements`, `search_knowledge`, `read_artifact`, `add_ledger_note`, `skip_subject`; helper `_artifacts(ctx)`
- `tools/sandbox.py`: `SandboxError`, `Sandbox(writable_roots, readable_roots)`, `Sandbox._inside(path, roots)`, `Sandbox.resolve(path, *, write=False)`, `Sandbox.read_text(path, max_chars)`, `Sandbox.write_text(path, content)`, `get_sandbox(config=None)`

## Invariants
- Sandbox enforces read/write roots; writes only within configured writable roots.
- The two mutating tools (`add_ledger_note`, `skip_subject`) run under the per-session lock through `ChatContext.mutate` (`chat_tools.py:25-26`), which persists the result; no event machinery in this package.
- The package's own caps: `read_artifact` truncates at 12,000 chars; `search_knowledge` clamps `max_results` into 1..8; `Sandbox.read_text` truncates at `max_chars` (default 20,000). (`MAX_TOOL_RESULT_CHARS` lives in `agent_loop.py`, outside this package.)

## Side Effects
- Reads/writes files within sandbox roots.
- Mutates session state and persists via store.
- Knowledge search hits the SQLite knowledge base.

## Verification
- Run: `uv run pytest` (`pyproject.toml`: `addopts` carries `-m 'not live'`; `testpaths = ["tests"]`)

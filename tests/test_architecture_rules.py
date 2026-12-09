"""Phase-boundary and dependency-hygiene guard rails for orchestration in the current phase.

`WorkflowEngine` uses plain async Python + `langchain-core` for single-SQLite
atomicity, `Last-Event-ID` SSE replay, and `max_concurrency=1` local-VRAM simplicity. The
"no LangGraph" prohibition was lifted by owner decision on 2026-12-09: `langgraph` is now an
allowed dependency and its API names (`StateGraph`, `interrupt`, `Command`, `create_agent`) are
no longer banned. These guards keep what the project still stands on: no `deepagents`, no
umbrella `langchain` package (the project standardizes on `langchain-core`), and orchestration
control flow in `workflow.py` rather than an implicit graph inside `agent_loop.py`."""

from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "ba_agent"

#: `deepagents` stays banned — an opinionated LangGraph-based agent framework the project has
#: not adopted. `langgraph` itself was unbanned by owner decision on 2026-12-09 (see `docs/DESIGN.md`).
FORBIDDEN_MODULES = {"deepagents"}


def _python_files() -> list[Path]:
    return list(SRC.rglob("*.py"))


def test_no_forbidden_modules_are_imported():
    offenders: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_module = alias.name.split(".")[0]
                    if root_module in FORBIDDEN_MODULES:
                        offenders.append(f"{path.relative_to(SRC.parent)}:{node.lineno} import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                root_module = (node.module or "").split(".")[0]
                if root_module in FORBIDDEN_MODULES:
                    offenders.append(f"{path.relative_to(SRC.parent)}:{node.lineno} from {node.module}")
    assert not offenders, f"forbidden orchestration imports found: {offenders}"


def test_umbrella_langchain_is_not_an_installed_dependency():
    """A package can be imported only if it is a dependency; pin the dependency list instead of trusting CI."""
    manifest = (SRC.parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    dependencies = re.search(r"dependencies\s*=\s*\[(.*?)\]", manifest, re.S)
    assert dependencies, "pyproject.toml has no dependencies block"
    block = dependencies.group(1).lower()
    assert '"langchain"' not in block, (
        "the project standardizes on langchain-core; the umbrella package is not a dependency"
    )


def test_orchestration_is_a_deterministic_state_machine_not_an_agent_loop():
    """Control flow must live in workflow.py rather than an implicit graph inside agent_loop.py."""
    loop = (SRC / "agent_loop.py").read_text(encoding="utf-8")
    assert not re.search(r"\b(CompiledGraph|StateGraph|\.invoke\(\s*state\s*\))", loop)


if __name__ == "__main__":
    test_no_forbidden_modules_are_imported()
    test_umbrella_langchain_is_not_an_installed_dependency()
    test_orchestration_is_a_deterministic_state_machine_not_an_agent_loop()
    print("Orchestration guard rails: clean")

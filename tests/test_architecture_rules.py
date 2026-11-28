"""Phase-boundary and dependency-hygiene guard rails for orchestration in the current phase.

`WorkflowEngine` uses plain async Python + `langchain-core` rather than LangGraph for single-SQLite
atomicity, `Last-Event-ID` SSE replay, and `max_concurrency=1` local-VRAM simplicity. These tests
prevent silently pulling in `langgraph` or the umbrella `langchain` package until one of the
explicit Phase 5 re-evaluation triggers in `docs/DESIGN.md` and
`docs/designs/2026-11-28-deliverables-latency-and-agents-redesign.md` is met."""

from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "ba_agent"

#: `create_agent` compiles to LangGraph; guard against silent dependency/import drift in the current
# phase while leaving Phase 5 open under documented re-evaluation triggers in `docs/DESIGN.md`.
FORBIDDEN_MODULES = {"langgraph", "deepagents"}
FORBIDDEN_NAMES = {"create_agent", "StateGraph", "interrupt", "Command"}

#: Identifiers explicitly exempted from `FORBIDDEN_NAMES` if ever needed.
ALLOWED_NAME_EXCEPTIONS: set[str] = set()


def _python_files() -> list[Path]:
    return list(SRC.rglob("*.py"))


def test_no_langgraph_or_agent_factory_is_imported():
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
                for alias in node.names:
                    if alias.name in FORBIDDEN_NAMES:
                        offenders.append(f"{path.relative_to(SRC.parent)}:{node.lineno} {alias.name}")
    assert not offenders, f"forbidden orchestration imports found: {offenders}"


def test_langgraph_is_not_an_installed_dependency_of_the_project():
    """A package can be imported only if it is a dependency; pin the dependency list instead of trusting CI."""
    manifest = (SRC.parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    dependencies = re.search(r"dependencies\s*=\s*\[(.*?)\]", manifest, re.S)
    assert dependencies, "pyproject.toml has no dependencies block"
    block = dependencies.group(1).lower()
    assert "langgraph" not in block, "langgraph must not be a dependency"
    assert '"langchain"' not in block, "the umbrella `langchain` package pulls in LangGraph; use langchain-core"


def test_orchestration_is_a_deterministic_state_machine_not_an_agent_loop():
    """Control flow must live in workflow.py rather than an implicit graph inside agent_loop.py."""
    loop = (SRC / "agent_loop.py").read_text(encoding="utf-8")
    assert not re.search(r"\b(CompiledGraph|StateGraph|\.invoke\(\s*state\s*\))", loop)


if __name__ == "__main__":
    test_no_langgraph_or_agent_factory_is_imported()
    test_langgraph_is_not_an_installed_dependency_of_the_project()
    test_orchestration_is_a_deterministic_state_machine_not_an_agent_loop()
    print("LangGraph guard rails: clean")

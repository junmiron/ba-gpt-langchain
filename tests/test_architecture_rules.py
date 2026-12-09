"""Phase-boundary and dependency-hygiene guard rails for orchestration in the current phase.

`WorkflowEngine` uses plain async Python + `langchain-core` for single-SQLite
atomicity, `Last-Event-ID` SSE replay, and `max_concurrency=1` local-VRAM simplicity. The
"no LangGraph" prohibition was lifted by owner decision on 2026-12-09: `langgraph` is now an
allowed dependency and its API names (`StateGraph`, `interrupt`, `Command`, `create_agent`) are
no longer banned. These guards keep what the project still stands on: no `deepagents`, no
umbrella `langchain` package (the project standardizes on `langchain-core`), and orchestration
control flow in `workflow.py` rather than an implicit graph inside `agent_loop.py`.

The document-versioning guards (change `add-document-versioning`, task 2.5) pin two more
invariants: the recorder covers every engine assembly boundary (six `assemble_spec` sites —
five recording functions paired with a `record()` call, the `_step_draft` glossary feeder
unpaired), and `git` is never invoked via subprocess under `src/ba_agent/` (git export was
ruled out by the owner; general subprocess use stays allowed)."""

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


# -- document-versioning guards (change add-document-versioning, task 2.5) --------

#: The five engine functions that record a document boundary and must each carry a
#: ``VersionRecorder.record()`` call (tasks 2.2/2.5). Identified by name, never line.
RECORDING_FUNCTIONS = ("_step_review", "_apply_final_approval", "_remediate", "_step_deliver", "_publish_spec")

#: The exempted assembly site: the glossary feeder in ``_step_draft`` assembles to feed the
#: writer and never ships, so it records no boundary and must stay unpaired (task 2.2).
EXEMPT_ASSEMBLY_FUNCTION = "_step_draft"

#: The design pins exactly six ``assemble_spec`` call sites in ``workflow.py`` (the five
#: recording boundaries plus the exempted glossary feeder). A seventh — or a removed one —
#: is a regression the recorder coverage must catch.
EXPECTED_ASSEMBLE_SITES = 6

#: subprocess entry points the git guard watches: the ``subprocess.run(...)`` attribute form
#: and the ``from subprocess import run`` bare-name form.
SUBPROCESS_COMMANDS = {"run", "call", "check_call", "check_output", "Popen"}


def _boundary_call_counts(tree: ast.Module) -> tuple[dict[str, int], dict[str, int]]:
    """``(assemble_spec sites, self._recorder.record sites)``, each keyed by enclosing function."""
    assemble: dict[str, int] = {}
    record: dict[str, int] = {}

    class _Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self._stack: list[ast.AST] = []

        def _enclosing(self) -> str:
            for node in reversed(self._stack):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return node.name
            return "<module>"

        def _enter(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            self._stack.append(node)
            self.generic_visit(node)
            self._stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._enter(node)

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self._enter(node)

        def visit_Call(self, node: ast.Call) -> None:
            target = node.func
            if isinstance(target, ast.Name):
                name: str | None = target.id
            elif isinstance(target, ast.Attribute):
                name = target.attr
            else:
                name = None
            where = self._enclosing()
            if name == "assemble_spec":
                assemble[where] = assemble.get(where, 0) + 1
            elif (
                name == "record"
                and isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Attribute)
                and target.value.attr == "_recorder"
            ):
                record[where] = record.get(where, 0) + 1
            self.generic_visit(node)

    _Visitor().visit(tree)
    return assemble, record


def test_recorder_covers_every_engine_boundary():
    """Change task 2.5(b): the recording coverage is pinned, not incidental.

    Three assertions: exactly six ``assemble_spec`` sites in ``workflow.py``; each of the
    five recording functions paired with a ``VersionRecorder.record()`` call; the exempted
    ``_step_draft`` glossary-feeder site remains unpaired.
    """
    tree = ast.parse((SRC / "workflow.py").read_text(encoding="utf-8"), filename="workflow.py")
    assemble, record = _boundary_call_counts(tree)

    # (1) exactly six assembly sites — a seventh (or a removed one) is a regression.
    assert sum(assemble.values()) == EXPECTED_ASSEMBLE_SITES, (
        f"expected {EXPECTED_ASSEMBLE_SITES} assemble_spec sites in workflow.py, found "
        f"{sum(assemble.values())}: {dict(assemble)}"
    )
    # (2) every recording function carries its record() call.
    unpaired = [fn for fn in RECORDING_FUNCTIONS if not record.get(fn)]
    assert not unpaired, f"recording boundary without a VersionRecorder.record() call: {unpaired}"
    # (3) the exempted glossary-feeder site keeps its assembly and stays unpaired.
    assert assemble.get(EXEMPT_ASSEMBLY_FUNCTION) and not record.get(EXEMPT_ASSEMBLY_FUNCTION), (
        f"{EXEMPT_ASSEMBLY_FUNCTION} must keep its assemble_spec site and stay unpaired"
    )


def test_recorder_guard_flags_a_seventh_unpaired_site():
    """The coverage guard is not vacuous: a synthetic seventh unpaired site trips it.

    Mirrors the task's verification ("a synthetic seventh unpaired site fails the guard")
    against an in-memory source shaped like the real call-site map, so the guard cannot
    silently stop catching regressions.
    """
    synthetic = """
def _step_draft(state):
    return assemble_spec(state)

def _step_review(state):
    assembled = assemble_spec(state)
    self._recorder.record(state, "review_round", "critic_seen", assembled)

def _apply_final_approval(state):
    state.spec_markdown = assemble_spec(state)
    self._recorder.record(state, "final_gate", "stored", state.spec_markdown)

def _remediate(state):
    state.spec_markdown = assemble_spec(state)
    self._recorder.record(state, "remediation", "stored", state.spec_markdown)

def _step_deliver(state):
    state.spec_markdown = assemble_spec(state)
    self._recorder.record(state, "deliver", "shipped", state.spec_markdown)

def _publish_spec(state):
    assembled = assemble_spec(state)
    self._recorder.record(state, "publish", "stored", assembled)

def _step_extra(state):
    return assemble_spec(state)
"""
    assemble, record = _boundary_call_counts(ast.parse(synthetic))
    # the seventh site is present and unpaired, so the guard's count assertion (sum == 6) fails
    assert sum(assemble.values()) == EXPECTED_ASSEMBLE_SITES + 1
    assert sum(assemble.values()) != EXPECTED_ASSEMBLE_SITES
    assert not record.get("_step_extra"), "the synthetic seventh site is unpaired"


def _subprocess_bindings(tree: ast.Module) -> tuple[set[str], set[str]]:
    """``(module names, bare names)`` bound to the ``subprocess`` module in this file."""
    module_names: set[str] = set()
    bare_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "subprocess":
                    module_names.add(alias.asname or "subprocess")
        elif isinstance(node, ast.ImportFrom) and (node.module or "") == "subprocess":
            for alias in node.names:
                bare_names.add(alias.asname or alias.name)
    return module_names, bare_names


def _subprocess_command_text(node: ast.Call) -> str:
    """The literal command text of a subprocess call's first argument, or ``''`` when not literal."""
    if not node.args:
        return ""
    first = node.args[0]
    if isinstance(first, (ast.List, ast.Tuple)) and first.elts:
        first = first.elts[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return ""


def test_no_git_subprocess_under_src():
    """Change task 2.5(a): git export was ruled out by the owner, so no module under
    ``src/ba_agent/`` may invoke ``git`` via subprocess. General subprocess use stays
    allowed — the typst and mmdc renderers are legitimate — only the ``git`` command is
    banned.
    """
    offenders: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        module_names, bare_names = _subprocess_bindings(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            target = node.func
            matched = False
            if isinstance(target, ast.Attribute):
                obj = target.value
                if isinstance(obj, ast.Name) and obj.id in module_names and target.attr in SUBPROCESS_COMMANDS:
                    matched = True
            elif isinstance(target, ast.Name) and target.id in bare_names and target.id in SUBPROCESS_COMMANDS:
                matched = True
            if not matched:
                continue
            command = _subprocess_command_text(node)
            if command and re.search(r"\bgit\b", command):
                offenders.append(f"{path.relative_to(SRC.parent)}:{node.lineno}: {command!r}")
    assert not offenders, f"git invoked via subprocess under src/ba_agent (ruled out by the owner): {offenders}"


if __name__ == "__main__":
    test_no_forbidden_modules_are_imported()
    test_umbrella_langchain_is_not_an_installed_dependency()
    test_orchestration_is_a_deterministic_state_machine_not_an_agent_loop()
    test_recorder_covers_every_engine_boundary()
    test_recorder_guard_flags_a_seventh_unpaired_site()
    test_no_git_subprocess_under_src()
    print("Orchestration guard rails: clean")

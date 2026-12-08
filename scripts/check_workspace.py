#!/usr/bin/env python3
"""Workspace hygiene check for the OpenSpec workspace policy (AGENTS.md).

Run it from anywhere inside the repository:

    python scripts/check_workspace.py              # errors fail, warnings are shown
    python scripts/check_workspace.py --strict     # warnings fail too
    python scripts/check_workspace.py --skip-openspec

Exit codes: 0 = clean, 1 = violations found, 2 = could not run.

Standard library only. Works on Windows, Linux and WSL. Needs `git` on PATH.
The allowlist constants were frozen at gate G1 (owner-approved 2026-12-07);
the disposition mapping for every finding lives in the change's design.md
(openspec/changes/align-workspace-with-agents-policy/). Part of the local
Tier 2 command set; CI wiring is a recorded follow-up, not yet done.
"""

from __future__ import annotations

import argparse
import fnmatch
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

# --------------------------------------------------------------------------
# Frozen at gate G1 (owner-approved 2026-12-07). Names are compared
# case-insensitively (Windows). Every exception carries its removal condition.
# --------------------------------------------------------------------------

ALLOWED_TOP_LEVEL_DIRS = {
    # version control + CI
    ".git",
    ".github",
    # policy-mandated scratch home (AGENTS.md sections 2-3)
    ".scratch",
    # python ecosystem dirs (section 3 rule 2; gitignored in place)
    ".venv",
    "venv",
    # project source, tests, tools and docs (sections 2 and 5)
    "src",
    "tests",
    "scripts",
    "docs",
    # OpenSpec planning home (section 1)
    "openspec",
    # FROZEN prompt surface - the oracle instrument home (section 13); never remove
    "prompts",
    # vendored Typst binary + Inter fonts (scripts/fetch_typst.py; gitignored in place)
    "vendor",
    # app knowledge data: tracked BM25 corpus + local claims_policy corpus (tracked)
    "corpus",
    "data",
    # app runtime dirs - code-declared defaults (config.py state_dir/outputs_dir/logs_dir,
    # tools/sandbox.py uploads; all gitignored). Removal condition: drop from this set if
    # the "make runtime paths configurable" follow-up relocates them or config.yaml
    # repoints them outside the repository.
    "state",
    "logs",
    "outputs",
    "uploads",
    # root bytecode cache - CPython writes __pycache__ beside imported sources and it
    # cannot be project-redirected (audit finding F5). Removal condition: drop if the
    # root __pycache__ ever stops being created (e.g. PYTHONDONTWRITEBYTECODE everywhere).
    "__pycache__",
    # Temporary exception (owner ruling, phase 3, 2026-12-07): live E2E leg roots, driver
    # logs and frozen qa evidence; moving it breaks e2e_lmstudio/e2e_preflight/qa readers.
    # removal: after redirect-e2e-outputs is archived; that change re-points the driver, preflight and qa readers and quarantines this folder
    "scratch_e2e",
}

# Empty at the end of phase 3 (owner G1 table edit, 2026-12-07): the three tool caches
# are redirected to .scratch/cache/{pytest,mypy,ruff} via pyproject.toml and the stale
# root copies were removed. If one reappears at the root it is now an ERROR - that is
# the enforcement working, not a regression to tolerate.
TOLERATED_TOP_LEVEL_DIRS: set[str] = set()

# Markdown files allowed in the repository root. Trimmed to the three root docs this
# project actually has (section 5: no parallel documentation; the former default set
# carried files this project does not and never will). A NEW root markdown file must
# arrive through an OpenSpec change, not by being added to this set.
ALLOWED_ROOT_MARKDOWN = {
    "readme.md",  # project README (section 5 permanent exception, on request)
    "agents.md",  # the workspace policy itself (sections 1-13)
    "changelog.md",  # release history
}

# --------------------------------------------------------------------------
# Fixed by the policy. Change only if AGENTS.md changes.
# --------------------------------------------------------------------------

EGM_STRAY_FILES = {
    "concepts_brief.md",
    "discussion_summary.md",
    "design_draft.md",
}
# egm-review writes zoom_out_report.md, comprehension_report.md,
# critic_report.md, intermediate_zoom_out_report.md,
# implementation_readiness_report.md, consolidated_review_report.md and
# goldfish_review_report.md: all match *_report.md.
EGM_STRAY_GLOBS = ["*_report.md"]

GITIGNORE_REQUIRED = [".scratch/"]
GITIGNORE_SAFETY_NET = [
    "/concepts_brief.md",
    "/discussion_summary.md",
    "/design_draft.md",
    "/*_report.md",
    "/*_DRIFT_REPORT.md",
]

OPENSPEC_ROOT_ALLOWED = {"config.yaml", "specs", "changes", "schemas", "project.md"}
CHANGE_FORBIDDEN_DIRS = {
    "scratch",
    "tmp",
    "temp",
    "artifacts",
    "memory",
    "notes",
    "drafts",
    "work",
    "workspace",
}

# Hermes Agent truncates a project context file above this many characters.
HERMES_CONTEXT_LIMIT = 20_000
HERMES_CONTEXT_WARN = 18_000
HERMES_SHADOW_FILES = {".hermes.md", "hermes.md", "agents.override.md"}


class Finding(NamedTuple):
    level: str  # ERROR | WARN | INFO
    code: str
    message: str


def run_git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def find_root(start: Path) -> Path:
    proc = run_git(start, "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        raise RuntimeError("not inside a git repository (or git is not installed)")
    return Path(proc.stdout.strip())


def short(items: list[str], limit: int = 8) -> str:
    shown = ", ".join(items[:limit])
    more = len(items) - limit
    return shown + (f" (+{more} more)" if more > 0 else "")


def check_scratch_tracked(root: Path) -> list[Finding]:
    proc = run_git(root, "ls-files", "--", ".scratch")
    files = [line for line in proc.stdout.splitlines() if line.strip()]
    if files:
        return [Finding("ERROR", "scratch-tracked", f"files under .scratch/ are tracked by git: {short(files)}")]
    return []


def check_gitignore(root: Path) -> list[Finding]:
    path = root / ".gitignore"
    if not path.is_file():
        return [Finding("ERROR", "gitignore", ".gitignore is missing")]
    lines = {ln.strip() for ln in path.read_text(encoding="utf-8", errors="replace").splitlines()}
    out: list[Finding] = []
    for entry in GITIGNORE_REQUIRED:
        variants = {entry, entry.rstrip("/"), "/" + entry, "/" + entry.rstrip("/")}
        if not variants & lines:
            out.append(Finding("ERROR", "gitignore", f".gitignore must contain {entry}"))
    missing = [e for e in GITIGNORE_SAFETY_NET if e not in lines]
    if missing:
        out.append(Finding("WARN", "gitignore-safety-net", f".gitignore lacks safety-net entries: {short(missing)}"))
    return out


def check_root_files(root: Path) -> list[Finding]:
    out: list[Finding] = []
    for entry in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
        if not entry.is_file():
            continue
        name = entry.name.casefold()
        is_egm_stray = name in EGM_STRAY_FILES or any(fnmatch.fnmatch(name, pat) for pat in EGM_STRAY_GLOBS)
        if is_egm_stray:
            out.append(
                Finding(
                    "ERROR",
                    "egm-stray",
                    f"EGM output in the repository root: {entry.name} (belongs in .scratch/, see AGENTS.md section 7)",
                )
            )
        elif name in HERMES_SHADOW_FILES:
            out.append(
                Finding(
                    "WARN",
                    "hermes-shadow",
                    f"{entry.name} takes priority over AGENTS.md in Hermes (only one project context file is loaded)",
                )
            )
        elif name.endswith(".md") and name not in ALLOWED_ROOT_MARKDOWN:
            out.append(
                Finding(
                    "ERROR",
                    "root-doc",
                    f"unexpected Markdown file in the repository root: {entry.name} "
                    "(planning and design documents belong in OpenSpec)",
                )
            )
    return out


def check_top_level_dirs(root: Path) -> list[Finding]:
    out: list[Finding] = []
    allowed = {n.casefold() for n in ALLOWED_TOP_LEVEL_DIRS}
    tolerated = {n.casefold() for n in TOLERATED_TOP_LEVEL_DIRS}
    for entry in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
        if not entry.is_dir():
            continue
        name = entry.name.casefold()
        if name in allowed:
            continue
        if name in tolerated:
            out.append(
                Finding(
                    "WARN",
                    "top-level-dir-tolerated",
                    f"{entry.name}/ is tolerated but should move under .scratch/cache/",
                )
            )
        else:
            out.append(Finding("ERROR", "top-level-dir", f"top-level directory not in the allowlist: {entry.name}/"))
    return out


def check_agents_md(root: Path) -> list[Finding]:
    path = root / "AGENTS.md"
    if not path.is_file():
        return [Finding("ERROR", "agents-md", "AGENTS.md is missing from the repository root")]
    size = len(path.read_text(encoding="utf-8", errors="replace"))
    if size > HERMES_CONTEXT_LIMIT:
        return [
            Finding(
                "ERROR",
                "agents-md-size",
                f"AGENTS.md has {size} characters; Hermes truncates context files "
                f"above {HERMES_CONTEXT_LIMIT}, which drops rules from the middle",
            )
        ]
    if size > HERMES_CONTEXT_WARN:
        return [
            Finding(
                "WARN",
                "agents-md-size",
                f"AGENTS.md has {size} characters, close to the Hermes limit of {HERMES_CONTEXT_LIMIT}",
            )
        ]
    return [Finding("INFO", "agents-md-size", f"AGENTS.md has {size} characters")]


def check_openspec_tree(root: Path) -> list[Finding]:
    base = root / "openspec"
    if not base.is_dir():
        return [Finding("ERROR", "openspec-missing", "openspec/ directory not found")]
    out: list[Finding] = []
    allowed = {n.casefold() for n in OPENSPEC_ROOT_ALLOWED}
    for entry in sorted(base.iterdir(), key=lambda p: p.name.casefold()):
        if entry.name.casefold() in allowed or entry.name == ".gitkeep":
            continue
        level = "WARN" if entry.name.startswith(".") else "ERROR"
        out.append(Finding(level, "openspec-extra", f"openspec/{entry.name} is not part of the OpenSpec layout"))
    changes = base / "changes"
    if changes.is_dir():
        for entry in sorted(changes.iterdir(), key=lambda p: p.name.casefold()):
            if entry.is_file():
                if entry.name != ".gitkeep":
                    out.append(
                        Finding(
                            "ERROR", "openspec-changes-file", f"file directly under openspec/changes/: {entry.name}"
                        )
                    )
                continue
            if entry.name == "archive":
                for archived in sorted(entry.iterdir()):
                    out.extend(_forbidden_in_change(root, archived, "WARN"))
            else:
                out.extend(_forbidden_in_change(root, entry, "ERROR"))
    return out


def _forbidden_in_change(root: Path, change_dir: Path, level: str) -> list[Finding]:
    if not change_dir.is_dir():
        return []
    out: list[Finding] = []
    for sub in sorted(change_dir.iterdir()):
        if sub.is_dir() and sub.name.casefold() in CHANGE_FORBIDDEN_DIRS:
            rel = sub.relative_to(root).as_posix()
            out.append(
                Finding(
                    level,
                    "change-scratch",
                    f"non-OpenSpec folder inside a change: {rel}/ (scratch belongs in .scratch/changes/<change>/)",
                )
            )
    return out


def check_openspec_validate(root: Path) -> list[Finding]:
    exe = shutil.which("openspec")
    if exe is None:
        return [Finding("INFO", "openspec-validate", "openspec CLI not found on PATH; validation skipped")]
    try:
        proc = subprocess.run(
            [exe, "validate", "--all"],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [Finding("ERROR", "openspec-validate", f"could not run openspec validate: {exc}")]
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-15:]
        return [Finding("ERROR", "openspec-validate", "openspec validate --all failed:\n    " + "\n    ".join(tail))]
    return [Finding("INFO", "openspec-validate", "openspec validate --all passed")]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Workspace hygiene check (AGENTS.md policy).")
    parser.add_argument(
        "--root", type=Path, default=Path.cwd(), help="a path inside the repository (default: current directory)"
    )
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--skip-openspec", action="store_true", help="do not run `openspec validate --all`")
    args = parser.parse_args(argv)

    try:
        root = find_root(args.root.resolve())
    except (RuntimeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    findings: list[Finding] = []
    for check in (
        check_scratch_tracked,
        check_gitignore,
        check_root_files,
        check_top_level_dirs,
        check_agents_md,
        check_openspec_tree,
    ):
        findings.extend(check(root))
    if not args.skip_openspec:
        findings.extend(check_openspec_validate(root))

    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    for f in sorted(findings, key=lambda f: order[f.level]):
        print(f"{f.level:<5} [{f.code}] {f.message}")

    errors = sum(1 for f in findings if f.level == "ERROR")
    warnings = sum(1 for f in findings if f.level == "WARN")
    print(f"\nworkspace check: {errors} error(s), {warnings} warning(s)")
    failed = errors > 0 or (args.strict and warnings > 0)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

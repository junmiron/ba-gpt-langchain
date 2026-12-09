#!/usr/bin/env python3
"""Check that file paths cited in the evidence chain actually resolve.

The documents under `docs/` carry the measurements this project's design is argued from, and they cite the code and
documents those numbers came from (`src/ba_agent/spec.py:216`, `knowledge.py:646-710`). A citation to a file that no
longer exists — or to a line past the end of a file that moved — is how a stale argument keeps looking authoritative,
so this script turns the citation list into a gate.

Usage:
    python scripts/doc_link_check.py [--baseline-root DIR] [--allow-file FILE] [path ...]

Resolution order for a citation:
    1. this repository
    2. `--baseline-root` (the AutoGen reference project at D:/Code/Ba_gpt/TFM_BA_GPT) — the baseline evidence
       documents quote that codebase on purpose, so a citation resolving only there is legitimate
    3. the allow-list (default `docs/.link-check-allow`): paths a named OpenSpec change has not created yet

`.scratch/` (the policy scratch home: working drafts, probe scripts, tool caches — AGENTS.md §3) and the legacy
`scratch/` (archived source snapshots) are excluded from the file index, as is any `.venv*`/`venv*` environment
directory, so bare-name cites resolve against the live tree only and never bind to a stale or dependency copy of
a `src/` module.

Recognised citation forms:
    src/ba_agent/spec.py            docs/baseline/03-notes.md        (a repo-rooted path)
    knowledge.py:646-710            CONTRIBUTING.md:29               (a bare name with a line anchor)

Exit status: 0 when every citation resolves, 1 when any does not, 2 on a usage error.
"""

from __future__ import annotations

import os
import re
import sys
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: A path fragment must look like a repo path, not prose or a URL.
_PATH_RE = re.compile(
    r"(?P<path>(?:src|tests|scripts|docs|openspec|corpus|data)/[\w./-]+\.(?:py|md|json|yaml|yml|toml|txt|html|js|css|pdf))"
    r"(?::(?P<lines>\d+(?:-\d+)?))?"
)
#: `knowledge.py:646` — a bare module name with a line anchor, common in prose.
_BARE_RE = re.compile(r"(?<![\w./-])(?P<name>[\w-]+\.(?:py|md)):(?P<lines>\d+(?:-\d+)?)")
_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "outputs",
    "state",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    # Untracked working scratch (EGM/design drafts, probe scripts, and archived
    # source snapshots under scratch/goldfish/*/src*, scratch/gf32/src_pre).
    # Bare-name cites must never bind to those stale copies of src/ modules —
    # they resolve against the live tree only. (Q5.4, owner-confirmed 2026-12-07.)
    "scratch",
    # The policy scratch home (AGENTS.md §3): working drafts, reports and tool caches —
    # including the WSL verification lane's venv under cache/. §10 gives .scratch/ no
    # authority, so nothing under it may enter the citation index.
    ".scratch",
}
_index: dict[Path, dict[str, list[Path]]] = {}


def _file_index(root: Path) -> dict[str, list[Path]]:
    """One pruned walk per root, cached — a bare-name citation must not trigger its own filesystem scan."""
    cached = _index.get(root)
    if cached is not None:
        return cached
    found: dict[str, list[Path]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        # Virtual environments by prefix, not just the exact `.venv`: any environment directory
        # (`.venv-wsl` at the root, or the WSL lane's `venv-wsl` under `.scratch/cache/`) must not
        # leak its site-packages into the bare-name index, or a citation like `spec.py:2744` binds
        # to a 24-line dependency file instead of the project module.
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith((".venv", "venv"))]
        for name in filenames:
            found.setdefault(name, []).append(Path(dirpath) / name)
    _index[root] = found
    return found


def _iter_docs(argv: list[str]) -> list[Path]:
    out: list[Path] = []
    for arg in argv:
        p = Path(arg)
        if p.is_dir():
            out.extend(sorted(p.rglob("*.md")))
        elif p.suffix == ".md":
            out.append(p)
    return out or sorted((ROOT / "docs").rglob("*.md"))


def _allow_list(path: Path) -> set[str]:
    """Planned paths, one glob per line, `#` introducing the change that will create it."""
    if not path.exists():
        return set()
    return {line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def _allowed(rel: str, allow: set[str]) -> bool:
    return any(fnmatch(rel, pattern) for pattern in allow)


def _line_count(target: Path) -> int:
    return len(target.read_text(encoding="utf-8", errors="replace").splitlines())


def _resolve_bare(name: str, cited_in: Path, root: Path) -> list[Path]:
    hits = _file_index(root).get(name, [])
    # A citation of `04-y.md` inside `docs/baseline/03-x.md` means its neighbour, not a same-named file elsewhere.
    same_dir = [p for p in hits if p.parent == cited_in.parent]
    return same_dir or hits


def check(doc: Path, baseline_root: Path | None, allow: set[str]) -> list[str]:
    problems: list[str] = []
    text = doc.read_text(encoding="utf-8", errors="replace")
    rel_doc = doc.relative_to(ROOT)

    for match in _PATH_RE.finditer(text):
        rel = match["path"]
        target = ROOT / rel
        if not target.exists() and baseline_root is not None:
            target = baseline_root / rel
        if not target.exists():
            if not _allowed(rel, allow):
                problems.append(f"{rel_doc}: missing path `{rel}`")
            continue
        if match["lines"] and int(match["lines"].split("-")[0]) > _line_count(target):
            problems.append(f"{rel_doc}: `{rel}:{match['lines']}` past end of file ({_line_count(target)} lines)")

    for match in _BARE_RE.finditer(text):
        name = match["name"]
        hits = _resolve_bare(name, doc, ROOT)
        if not hits and baseline_root is not None:
            hits = _resolve_bare(name, doc, baseline_root)
        if not hits:
            if not _allowed(name, allow):
                problems.append(f"{rel_doc}: missing file `{name}` (line anchor {match['lines']})")
            continue
        target = hits[0]
        if int(match["lines"].split("-")[0]) > _line_count(target):
            problems.append(f"{rel_doc}: `{name}:{match['lines']}` past end of {target} ({_line_count(target)} lines)")
    return problems


def _default_baseline_root() -> Path | None:
    """The AutoGen reference checkout, if it is sitting next to this repo.

    Evidence documents quote it deliberately (`lib/pipeline.py:128-148` and friends), so the checker resolves
    citations against it too. Override with `--baseline-root DIR` or `BA_BASELINE_ROOT=DIR`; pass an empty
    value to switch the second root off. Absent checkout => those citations must be repo-rooted to resolve.
    """
    import os

    env = os.environ.get("BA_BASELINE_ROOT")
    if env is not None:
        candidate = Path(env)
    else:
        candidate = ROOT.parent / "TFM_BA_GPT"
    return candidate.resolve() if candidate and candidate.is_dir() else None


def main(argv: list[str]) -> int:
    baseline_root: Path | None = _default_baseline_root()
    allow_file = ROOT / "docs" / ".link-check-allow"
    paths: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--baseline-root":
            value = argv[i + 1].strip()
            baseline_root = Path(value).resolve() if value else None
            i += 2
        elif argv[i] == "--allow-file":
            allow_file = Path(argv[i + 1]).resolve()
            i += 2
        else:
            paths.append(argv[i])
            i += 1

    docs = _iter_docs(paths)
    if not docs:
        print("no markdown documents found", file=sys.stderr)
        return 2
    allow = _allow_list(allow_file)
    problems: list[str] = []
    for doc in docs:
        problems.extend(check(doc, baseline_root, allow))

    note = f"; baseline root {baseline_root}" if baseline_root else ""
    total = f"checked {len(docs)} document(s), {len(allow)} allow-listed pattern(s){note}"
    print(f"{total}: {len(problems)} broken citation(s)")
    for line in problems:
        print(f"  {line}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

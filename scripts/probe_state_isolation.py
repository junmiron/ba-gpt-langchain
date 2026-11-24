#!/usr/bin/env python3
"""Guard: a test run must not grow the product's own state database.

`AppConfig.root` defaults to `PROJECT_ROOT` (src/ba_agent/config.py:316), so a test that builds a bare
`AppConfig()` and reaches `Services`/`KnowledgeService` runs the real product against the real
`state/ba_agent.db`. That is not cosmetic: before the fixtures were rooted at `tmp_path`, 108 of the 112
sessions in that DB carried `tests/test_auth.py`'s brief string, and every such run re-validated the real
pinned corpus at app start-up.

This script snapshots the newest session id plus the session/event row counts, runs pytest over the paths
you name, and re-snapshots. Exit 0 means the run touched no product state; exit 1 names the growth.

    python scripts/probe_state_isolation.py tests/test_auth.py tests/test_diagram_selection.py
"""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "state" / "ba_agent.db"


def snapshot(db: Path) -> tuple[str, int, int]:
    """(newest session id, session rows, event rows) — read-only, never creates the DB."""
    if not db.exists():
        return ("<no db>", 0, 0)
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        newest = con.execute("select id from sessions order by created_at desc limit 1").fetchone()
        sessions = con.execute("select count(*) from sessions").fetchone()[0]
        events = con.execute("select count(*) from events").fetchone()[0]
    finally:
        con.close()
    return (newest[0] if newest else "<no sessions>", sessions, events)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guard a test run against growing the product's own state DB.")
    parser.add_argument("paths", nargs="*", default=["tests"], help="pytest targets (default: tests)")
    args = parser.parse_args(argv)

    targets = args.paths or ["tests"]
    before = snapshot(DB)
    print(f"before: newest={before[0]} sessions={before[1]} events={before[2]}")

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-cov", *targets],
        cwd=ROOT,
    )

    after = snapshot(DB)
    print(f"after:  newest={after[0]} sessions={after[1]} events={after[2]}")
    print(f"pytest exit={proc.returncode}")

    grew = after[1] != before[1] or after[2] != before[2]
    if grew:
        print(
            f"FAIL: the run changed product state ({before[1]}->{after[1]} sessions, "
            f"{before[2]}->{after[2]} events). A fixture is building a bare AppConfig(); give it "
            "conftest's tmp-root `config` fixture or AppConfig(root=tmp_path)."
        )
        return 1
    print("OK: product state untouched.")
    return 0 if proc.returncode == 0 else proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())

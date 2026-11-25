#!/usr/bin/env python3
"""Would the configured coverage floors have blocked the runs this project has actually produced?

`coverage.enforce_targets` is a boolean that turns four configured floors into sign-off blockers. Before it is promoted
to `true` (task 6.4 of `ground-interview-questions-and-coverage`), one number has to be known: how many finished
sessions on this machine clear those floors today? If the answer is none, the knob is not a quality gate — it is a
guarantee that every run ends blocked, and the thing to change is the floors or the question budget they compete with,
not the boolean.

It also answers a suspicion the numbers raise on their own. `coverage_counts` counts **ledger** rows by category; the
reader sees numbered FR-/NFR-/KPI- rows in the document. Those are different objects, so `--ids` re-assembles the
document, counts its distinct numbered ids and compares them with the ledger rows. On current code they agree exactly
(33 ledger rows / 33 ids, 38/38); on the one `done` session from 2026-11-23 they do not (7 rows / 12 ids), which is
why floors applied to an older session under-count what its deliverable contains.

Read-only, no model call. Usage::

    python scripts/floor_reachability.py state/ba_agent.db                       # floors only
    python scripts/floor_reachability.py --ids state/ba_agent.db                 # + document id cross-check
    python scripts/floor_reachability.py --json docs/baseline/10-floor-reachability.json <db> ...
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ba_agent.config import CoverageConfig, load_config  # noqa: E402
from ba_agent.schemas import SessionState  # noqa: E402
from ba_agent.spec import assemble_spec, coverage_counts, coverage_shortfalls, nfr_category_census  # noqa: E402

#: A numbered register row the reader sees: the id sits first in the table row.
REGISTER_ROW = re.compile(r"^\|\s*((?:NFR|FR|KPI|UC|INT|DAT)-[A-Za-z0-9-]+)\s*\|")

KINDS = ("functional", "non_functional", "metrics", "nfr_categories")


def checklist_titles(path: Path) -> list[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [str(entry["title"]) for entry in (data.get("categories") or [])]


def probe(state: SessionState, titles: list[str], floors: CoverageConfig) -> dict[str, Any]:
    """One session: the four counts the floors apply, and which of them miss."""
    counts = coverage_counts(state)
    short = coverage_shortfalls(state, coverage=floors)
    touched, _untouched = nfr_category_census(state, checklist=titles)
    counts["nfr_categories"] = len(touched)
    if floors.min_nfr_categories > 0 and len(touched) < floors.min_nfr_categories:
        short["nfr_categories"] = (len(touched), floors.min_nfr_categories)
    return {"counts": counts, "shortfalls": {k: list(v) for k, v in sorted(short.items())}}


def document_ids(state: SessionState) -> dict[str, int]:
    """Distinct numbered ids in the re-assembled document — the register the reader actually gets."""
    ids = {m.group(1) for line in assemble_spec(state).splitlines() if (m := REGISTER_ROW.match(line))}
    return dict(Counter(i.split("-")[0] for i in ids))


def main() -> int:
    ap = argparse.ArgumentParser(description="Would the configured coverage floors have blocked these runs?")
    ap.add_argument("databases", nargs="+")
    ap.add_argument("--ids", action="store_true", help="cross-check ledger rows against document ids")
    ap.add_argument("--json", dest="json_out", help="write the per-session readings here")
    args = ap.parse_args()

    cfg = ROOT / "state/config.yaml"
    if cfg.exists():
        load_config(cfg)
    floors = CoverageConfig()
    titles = checklist_titles(ROOT / "corpus/nfr_categories.yaml")

    rows: list[dict[str, Any]] = []
    for arg in args.databases:
        db = Path(arg)
        if not db.exists():
            print(f"SKIP {db}: not a file")
            continue
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        sql = "select id, phase, status, state_json from sessions order by created_at"
        for sid, phase, status, state_json in con.execute(sql):
            state = SessionState.model_validate_json(state_json)
            p = probe(state, titles, floors)
            if args.ids and any(p["counts"].values()):
                p["document_ids"] = document_ids(state)
            rows.append({"db": str(db), "session": sid, "phase": phase, "status": status, **p})
            c = p["counts"]
            miss = ",".join(sorted(p["shortfalls"])) or "none"
            print(
                f"{sid}  {phase:<10} {status:<12}  FR {c['functional']:>3}  NFR {c['non_functional']:>3}  "
                f"KPI {c['metrics']:>2}  cats {c['nfr_categories']:>2}/{len(titles)}  -> {miss}"
            )
            if args.ids and any(p["counts"].values()):
                ledger = sum(1 for r in state.requirements())
                doc = sum(p["document_ids"].values())
                flag = "match" if ledger == doc else "DIFFER"
                print(f"    ledger rows {ledger:>3}  document ids {doc:>3}  {flag}  {p['document_ids']}")
        con.close()

    substantive = [r for r in rows if any(r["counts"].values())]
    clear = [r for r in substantive if not r["shortfalls"]]
    print(
        f"\nfloors: FR>={floors.min_functional} NFR>={floors.min_non_functional} KPI>={floors.min_metrics} "
        f"categories>={floors.min_nfr_categories} (of {len(titles)} in the catalogue)  "
        f"enforce_targets={floors.enforce_targets}"
    )
    print(f"all sessions in the given stores: {len(rows)}; sessions that captured any requirement: {len(substantive)}")
    print(f"{len(clear)} of {len(substantive)} substantive sessions clear every floor with enforcement on.")
    for kind in KINDS:
        vals = sorted(r["counts"][kind] for r in substantive)
        if not vals:
            continue
        need = getattr(floors, f"min_{kind}")
        print(
            f"  {kind:<15} floor {need:>2}  min {vals[0]:>3}  median {vals[len(vals) // 2]:>3}  max {vals[-1]:>3}  "
            f"under floor {sum(1 for v in vals if v < need):>2}/{len(vals)}"
        )
    # Which floor is doing the blocking: a kind that misses in most sessions is the binding constraint.
    binds = Counter(kind for r in substantive for kind in r["shortfalls"])
    print("  misses per kind: " + ", ".join(f"{k}={binds.get(k, 0)}" for k in KINDS))
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"floors": floors.model_dump(), "sessions": rows}, indent=2), encoding="utf-8")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

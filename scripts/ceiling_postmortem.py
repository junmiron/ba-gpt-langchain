"""Ceiling post-mortem over every stored session — offline, no model calls.

Answers Q2 of ``openspec/changes/add-reviewer-confirmation-session``: has the interview question
ceiling ever actually refused a question at review close, in any session this project has stored?
The change's ceiling-exemption (and whether a no-ceiling measurement arm is mandatory) hinges on
this census, not on vibes from one run.

The change itself was retired (design D3, option A: one review loop, no post-draft confirmation pass).
The census stays and its preregistered criterion is untouched: the interview still spends the questions it
budgets, so "did the ceiling ever refuse a question?" remains the question this script answers.

Preregistered criterion — fixed at authoring (2026-11-26), do not edit after numbers exist:
    If no stored session reaches the ceiling (questions asked >= ceiling) AND none of the code's
    close/refusal strings (``question budget (N) reached``, ``question ceiling (N) spent``,
    ``question ceiling (N) reached``) appears in any stored warning event, then the
    ceiling-starvation hypothesis is recorded as ``unsupported-by-stored-evidence``: the no-ceiling
    arm D2 runs only as part of the confirmation-loop evaluation and this change ships no ceiling
    raise. If at least one session hit the ceiling while review/gap blockers remained unasked
    (``review round budget`` or unasked-blocker warnings present), D2 is mandatory and its result
    feeds the Phase-6 decision record.

Ceilings: per-session configs can differ; this census reads the shipped
``InterviewConfig.max_total_questions`` default and reports it alongside each session — sessions
whose store shows a different ceiling via warning text are flagged ``ceiling_from_warning``.
Read-only everywhere; writes only ``--json``.

Usage::

    python scripts/ceiling_postmortem.py --root state --root e2e_outputs --root scratch_e2e \
        --root ../scratch/live_state_on_a --outputs outputs [--json report.json]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from gap_counters import counters_for  # noqa: E402  one source of gap numbers

from ba_agent.config import InterviewConfig  # noqa: E402  the shipped ceiling default

CEILING_REFUSAL_RE = r"question (budget|ceiling) \((\d+)\) (reached|spent)"
ROUND_BUDGET_RE = r"(review round|gap-round) budget"


def find_dbs(roots: list[Path]) -> list[Path]:
    dbs: list[Path] = []
    for root in roots:
        if root.is_file():
            dbs.append(root)
        elif root.is_dir():
            dbs.extend(sorted(root.rglob("ba_agent.db")))
            own = root / "ba_agent.db"
            if own.exists() and own not in dbs:
                dbs.append(own)
    return sorted(set(dbs))


def sessions_from(db: Path) -> list[dict[str, Any]]:
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT id, title, phase, status, created_at FROM sessions ORDER BY created_at").fetchall()
        out = []
        for sid, title, phase, status, created in rows:
            asked = con.execute("SELECT COUNT(*) FROM qa_pairs WHERE session_id = ?", (sid,)).fetchone()[0]
            warnings = [
                json.loads(p).get("message", "")
                for (p,) in con.execute("SELECT payload FROM events WHERE session_id = ? AND type = 'warning'", (sid,))
            ]
            out.append(
                {
                    "db": str(db),
                    "session_id": sid,
                    "title": (title or "")[:60],
                    "phase": phase,
                    "status": status,
                    "created_at": created,
                    "questions_asked": asked,
                    "warnings": [w for w in warnings if w],
                }
            )
        return out
    finally:
        con.close()


def census(dbs: list[Path], outputs: list[Path], ceiling: int) -> list[dict[str, Any]]:
    import re

    refusal_re = re.compile(CEILING_REFUSAL_RE)
    round_re = re.compile(ROUND_BUDGET_RE)
    bundle_by_id = {b.name: b for root in outputs for b in root.glob("ba-*") if b.is_dir()}
    rows = []
    for db in dbs:
        for s in sessions_from(db):
            msgs = " || ".join(s["warnings"])
            ceiling_hit = refusal_re.search(msgs) is not None or s["questions_asked"] >= ceiling
            rows.append(
                {
                    **s,
                    "ceiling_default": ceiling,
                    "ceiling_hit": ceiling_hit,
                    "ceiling_warning": bool(refusal_re.search(msgs)),
                    "round_budget_warning": bool(round_re.search(msgs)),
                    "bundle_gap_counters": (
                        counters_for(bundle_by_id[s["session_id"]]) if s["session_id"] in bundle_by_id else None
                    ),
                }
            )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ceiling post-mortem over stored sessions.")
    parser.add_argument("--root", action="append", type=Path, default=[], help="dir/file containing ba_agent.db")
    parser.add_argument("--outputs", action="append", type=Path, default=[Path("outputs")], help="bundle parent dirs")
    parser.add_argument("--ceiling", type=int, default=InterviewConfig().max_total_questions)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args(argv)

    dbs = find_dbs(args.root)
    if not dbs:
        print("no ba_agent.db found under the given roots", file=sys.stderr)
        return 1
    rows = census(dbs, args.outputs, args.ceiling)
    hits = [r for r in rows if r["ceiling_warning"]]
    at_or_over = [r for r in rows if r["questions_asked"] >= args.ceiling]
    verdict = (
        "supported: sessions hit the ceiling — D2 arm mandatory"
        if hits
        else ("asked>=ceiling without warning strings — inspect: " + ", ".join(r["session_id"] for r in at_or_over[:5]))
        if at_or_over
        else "unsupported-by-stored-evidence"
    )
    report = {
        "ceiling_default": args.ceiling,
        "dbs_scanned": len(dbs),
        "sessions_scanned": len(rows),
        "sessions_at_or_over_ceiling": len(at_or_over),
        "sessions_with_ceiling_warning": len(hits),
        "sessions_with_round_budget_warning": sum(1 for r in rows if r["round_budget_warning"]),
        "verdict_preregistered": verdict,
        "sessions": rows,
    }
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.json:
        args.json.write_text(payload + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    print(
        f"sessions={report['sessions_scanned']} dbs={report['dbs_scanned']} "
        f"at_or_over_ceiling={report['sessions_at_or_over_ceiling']} "
        f"ceiling_warnings={report['sessions_with_ceiling_warning']} "
        f"verdict={report['verdict_preregistered']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

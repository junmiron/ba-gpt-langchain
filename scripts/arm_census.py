"""One command, one arm: read a live arm's SQLite session store and print what the run actually did.

The arm legs under `scratch_e2e/arms/` are driven by `scripts/e2e_lmstudio.py` and frequently end on their own
deadline rather than on `Phase.DONE`, so their bundles have no `metadata.json` and the export-time instruments
(`scripts/elicitation_measure.py`) cannot read them. This script closes that gap from the store the engine itself
writes: it reads the database read-only, straight from the live path (never a copy — a `cp` of a database whose writer
still holds the `-wal` loses the newest rows), and reports per session what the run reached, what its claims are
labelled, how long each phase took, and which engine warnings fired.

Nothing here calls a model, and nothing here writes to the arm.

    python scripts/arm_census.py --arm c1 --db scratch_e2e/arms/c1/state/ba_agent.db [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ba_agent.schemas import SessionState
from ba_agent.spec import claim_provenance

_WARNING_HINTS = ("budget", "ceiling", "empty", "fallback", "timed out", "interrupted", "refused", "thick")


def _state(row: sqlite3.Row) -> SessionState:
    return SessionState.model_validate(json.loads(row["state_json"]))


def _phase_seconds(cur: sqlite3.Cursor, session_id: str) -> tuple[dict[str, float], dict[str, int]]:
    """Wall seconds per phase, summed from the engine's own `step_end` events."""
    seconds: dict[str, float] = {}
    steps: dict[str, int] = {}
    for r in cur.execute(
        "select step, payload from events where session_id = ? and type = 'step_end'", (session_id,)
    ).fetchall():
        payload = json.loads(r["payload"] or "{}")
        ms = payload.get("ms")
        if not isinstance(ms, (int, float)):
            continue
        phase = str(payload.get("phase") or r["step"] or "?")
        seconds[phase] = seconds.get(phase, 0.0) + float(ms) / 1000.0
        steps[phase] = steps.get(phase, 0) + 1
    return seconds, steps


def _warnings(cur: sqlite3.Cursor, session_id: str) -> list[dict[str, object]]:
    counts: Counter[str] = Counter()
    for r in cur.execute("select payload from events where session_id = ?", (session_id,)).fetchall():
        text = (json.loads(r["payload"] or "{}") or {}).get("message", "")
        if not isinstance(text, str):
            continue
        if any(h in text for h in _WARNING_HINTS) and ("reached" in text or "exhausted" in text or "spent" in text):
            counts[text[:120]] += 1
    return [{"count": n, "message": m} for m, n in counts.most_common()]


def census(db: Path) -> dict[str, object]:
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    sessions: list[dict[str, object]] = []
    for row in cur.execute(
        "select id, phase, status, created_at, updated_at, state_json from sessions order by created_at"
    ).fetchall():
        state = _state(row)
        spine = claim_provenance(state)
        claims = spine["claims_by_provenance"]
        # `claim_provenance` counts only `_CLAIM_KINDS` (constraint / assumption / decision / risk), which is not the
        # set the document puts suffixes on (the requirement register is the other one). Count both, or a live run that
        # labelled two requirements reads as 0 non-`said` in the spine metric and the discrepancy looks like a bug here.
        kinds = Counter(item.kind for item in state.ledger)
        ledger_provenance = Counter(str(item.provenance or "said") for item in state.ledger)
        kchars = [int(q.knowledge_chars or 0) for q in state.questions]
        seconds, steps = _phase_seconds(cur, row["id"])
        duplicates = Counter(
            item.body.strip() for item in state.ledger if item.kind == "open_question" and item.body.strip()
        )
        sessions.append(
            {
                "session": row["id"],
                "phase": row["phase"],
                "status": row["status"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "review_rounds": state.review_rounds,
                "questions": len(state.questions),
                "ledger_rows": len(state.ledger),
                "ledger_kinds": dict(kinds),
                "claims_by_provenance": dict(claims),
                "claims_total": spine["claims_total"],
                "claims_grounded": spine["claims_grounded"],
                "ledger_by_provenance": dict(ledger_provenance),
                "empty_sections": spine["sections_generated"],
                "knowledge_chars": {
                    "questions": len(kchars),
                    "zero": sum(1 for v in kchars if v == 0),
                    "nonzero": sum(1 for v in kchars if v > 0),
                    "total": sum(kchars),
                    "max": max(kchars) if kchars else 0,
                },
                "open_question_duplicates": {
                    "rows_duplicated": sum(n - 1 for n in duplicates.values() if n > 1),
                    "texts_duplicated": sum(1 for n in duplicates.values() if n > 1),
                },
                "phase_seconds": {k: round(v, 1) for k, v in sorted(seconds.items(), key=lambda kv: -kv[1])},
                "phase_steps": steps,
                "warnings": _warnings(cur, row["id"]),
            }
        )
    con.close()
    return {"database": str(db.resolve()), "sessions": sessions}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()

    if not args.db.exists():
        print(f"{args.arm}: no database at {args.db}")
        return 1
    data = {"arm": args.arm, **census(args.db)}
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{args.arm}: wrote {args.json}")
    for s in data["sessions"]:
        print(
            f"{args.arm} {s['session']} phase={s['phase']} status={s['status']} "
            f"questions={s['questions']} ledger={s['ledger_rows']} claims={s['claims_by_provenance']}"
        )
        print(f"    phase_seconds={s['phase_seconds']}")
        print(f"    knowledge_chars={s['knowledge_chars']} dup_open_questions={s['open_question_duplicates']}")
        for w in s["warnings"]:
            print(f"    x{w['count']} {w['message']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

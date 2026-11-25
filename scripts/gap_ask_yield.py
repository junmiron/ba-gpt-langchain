"""What did an ask actually buy? Rows attributed to each question's answer window.

`docs/baseline/10-coverage-floors-and-grounded-questions.md` §5.5b observed an umbrella gap question that named eight
checklist categories in one sentence and produced no non-functional rows. That is an observation about one question.
This probe makes it a rate, because the decision it informs — whether to split coverage-gap asks into one question per
category (costing question budget) or keep umbrella asks (costing rows) — needs a per-ask yield on both sides.

Mechanism, read-only, no model call. The event log gives both sides of the ledger:

* `type='question'` events carry `{id, subject, question, rationale}` at the moment the ask was made;
* `type='ledger'` events carry `added: [{id, kind, title, body}]` at the moment triage wrote rows.

A row is attributed to the ask whose window contains the write, where a window runs from one question event to the next
(and to the end of the session for the last one). Attribution is therefore to the *ask window*, not provenance: a row
written after answer A may have been triggered by an earlier answer that triage had not reached yet. The window widths
are printed so the noise can be seen rather than assumed — on these legs windows are 3-90 s and triage follows its
answer closely.

"Names a category" uses `ba_agent.spec._mentions` against the 19 titles in `corpus/nfr_categories.yaml`, the same
matcher `nfr_category_census` uses (with the haystack lowered, as the census does for ledger text). "Bought a row" is
read from the ledger's own ids: a row numbered `NFR-…` is the unit the 12-row and 8-category floors count.

Usage: python scripts/gap_ask_yield.py <db> [<db> ...]
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ba_agent.schemas import SessionState  # noqa: E402
from ba_agent.spec import _mentions  # noqa: E402


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _bucket(named: int) -> str:
    if named == 0:
        return "names no category"
    if named == 1:
        return "names exactly one category"
    return "names two or more (umbrella)"


def main() -> int:
    titles = [
        str(e["title"])
        for e in yaml.safe_load((ROOT / "corpus/nfr_categories.yaml").read_text(encoding="utf-8"))["categories"]
    ]
    stats: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    window_widths: list[float] = []
    per_ask: list[tuple[str, str, int, int, int]] = []  # (session, ask, named, req_rows, named_and_landed)

    for arg in sys.argv[1:]:
        db = Path(arg)
        if not db.exists():
            print(f"SKIP {db}: not a file")
            continue
        arm = db.parts[-3] if len(db.parts) >= 3 else db.stem
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        sessions = list(con.execute("select id, state_json from sessions order by created_at"))
        for sid, state_json in sessions:
            gap_texts = {
                q.text
                for q in SessionState.model_validate_json(state_json).questions
                if (q.purpose or "") == "gap" and q.emitted and q.text
            }
            asks = [
                (row[0], _ts(row[1]), json.loads(row[2]))
                for row in con.execute("select session_id, ts, payload from events where type='question' order by ts")
                if row[0] == sid
            ]
            writes = [
                (_ts(row[1]), item)
                for row in con.execute("select session_id, ts, payload from events where type='ledger' order by ts")
                if row[0] == sid
                for item in json.loads(row[2]).get("added", [])
            ]
            last_write = max((ts_ for (ts_, _it) in writes), default=None)
            for i, (_s, when, payload) in enumerate(asks):
                # The window ends at the next ask; for the final ask it ends at that session's last ledger write, so a
                # trailing question cannot claim the whole rest of the store's history.
                stop = asks[i + 1][1] if i + 1 < len(asks) else (last_write or when)
                window_widths.append(max((stop - when).total_seconds(), 0.0))
                text = str(payload.get("question") or "")
                named = [t for t in titles if _mentions(text.lower(), t.lower())]
                rows = [it for (ts_, it) in writes if when <= ts_ <= stop and it.get("kind") == "requirement"]
                # An NFR row is one the register numbers `NFR-…` — the same rows the 12-row / 8-category floors count,
                # so "did the ask buy floor-relevant content" is answered with the ledger's own ids, not a keyword guess.
                nfr_rows = [it for it in rows if str(it.get("id", "")).startswith("NFR")]
                bucket = _bucket(len(named))
                stats[bucket]["asks"] += 1
                stats[bucket]["req_rows"] += len(rows)
                stats[bucket]["nfr_rows"] += len(nfr_rows)
                stats[bucket]["named"] += len(named)
                stats[bucket]["got_req"] += 1 if rows else 0
                stats[bucket]["got_nfr"] += 1 if nfr_rows else 0
                if text in gap_texts:
                    stats[bucket]["gap_asks"] += 1
                per_ask.append((f"{arm}/{sid[-6:]}", text[:60], len(named), len(rows), len(nfr_rows)))

    print(
        f"{'ask window':>10}  median={sorted(window_widths)[len(window_widths) // 2]:.1f}s "
        f"max={max(window_widths):.1f}s  n={len(window_widths)}"
    )
    print(
        "\nbucket                     | asks | gap asks | req rows/ask | NFR rows/ask | asks buying >=1 req | "
        "asks buying >=1 NFR | categories named/ask"
    )
    for bucket in sorted(stats, key=lambda b: -stats[b]["asks"]):
        s = stats[bucket]
        asks = s["asks"]
        print(
            f"{bucket:<26} | {asks:4.0f} | {s['gap_asks']:8.0f} | {s['req_rows'] / asks:12.2f} | "
            f"{s['nfr_rows'] / asks:12.2f} | {100 * s['got_req'] / asks:19.0f}% | {100 * s['got_nfr'] / asks:19.0f}% | "
            f"{s['named'] / asks:20.2f}"
        )
    print("\nper ask (arm/session, question, categories named, requirement rows, NFR rows in the window)")
    for arm_sid, text, named, rows, nfr in per_ask:
        if named:
            print(f"  {arm_sid}  named={named} rows={rows} nfr_rows={nfr}  {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""TBD-row ↔ open-question overlap census — offline, no model calls.

Q3 of ``openspec/changes/add-reviewer-confirmation-session``: are the open-question register rows a
sufficient question source for the confirmation loop, or do TBD cells hide gaps the register never
saw? A scratch census on run B reported "28 of 40 overlap"; that recipe was never recorded, so this
is the canonical one — its numbers supersede the scratch figure.

The confirmation loop this was written for was retired (design D3, option A: one review loop). The census
stays because the register's sufficiency is still load-bearing: it feeds the interview's gap rounds and
section 14, and a TBD cell the register cannot name is still invisible to both.

Recipe (canonical)::

    tokens(text)   = lowercase runs of >= 3 ASCII letters, stop words removed
    jaccard(a, b)  = |tokens(a) & tokens(b)| / |tokens(a) | tokens(b)|
    tbd row        = a line of functional_specification.md containing case-sensitive \\bTBD\\b
    open item      = a numbered item of the Open Questions section of the shipped markdown; when
                     --db supplies the session's state_json, the ledger's open_question bodies and
                     the analyst summary's open_questions are census'd as separate sources

Preregistered Q3 criterion — fixed at authoring (2026-11-26), do not edit after numbers exist:
    If TBD rows WITHOUT any open item at ``--threshold`` (default 0.25) exceed 25 % of all TBD rows
    on the majority of censused bundles, cell enumeration must enter the question source (follow-up
    change with its own spec amendment). Otherwise the register is declared sufficient and the
    confirmation loop stays register-seeded.

Usage::

    python scripts/tbd_openquestion_overlap.py outputs/ba-…26f6bf \
        --db "/c/Users/…/live_state_on_b/ba_agent.db" [--threshold 0.25] [--json report.json]
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from gap_counters import _spec_md  # noqa: E402  shared bundle anatomy

_TOKEN_RE = re.compile(r"[a-z]{3,}")
_TBD_LINE_RE = re.compile(r"\bTBD\b")
_STOP = {
    "the",
    "and",
    "for",
    "that",
    "this",
    "with",
    "from",
    "are",
    "was",
    "were",
    "have",
    "has",
    "not",
    "but",
    "can",
    "will",
    "its",
    "who",
    "what",
    "when",
    "where",
    "which",
    "about",
    "into",
    "over",
    "they",
    "them",
    "their",
    "there",
    "then",
    "than",
    "once",
    "while",
    "should",
    "would",
    "could",
    "before",
    "after",
    "under",
    "against",
    "through",
    "during",
    "above",
    "below",
    "out",
    "own",
    "same",
    "only",
    "both",
    "each",
    "all",
    "any",
    "such",
    "more",
    "most",
    "other",
    "some",
    "been",
    "being",
    "does",
    "did",
    "done",
    "still",
    "must",
    "may",
    "also",
    "because",
    "until",
    "whether",
}


def tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOP}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def tbd_rows(md_text: str) -> list[str]:
    rows = []
    for line in md_text.splitlines():
        if _TBD_LINE_RE.search(line):
            clean = line.replace("|", " ").strip()
            if clean:
                rows.append(clean)
    return rows


def open_questions_section(md_text: str) -> list[str]:
    sec = re.search(r"^##\s+\d+\.\s+Open Questions.*$", md_text, re.M)
    if sec is None:
        return []
    nxt = re.search(r"^##\s+\d+\.", md_text[sec.end() :], re.M)
    body = md_text[sec.end() : sec.end() + (nxt.start() if nxt else len(md_text))]
    return [re.sub(r"^\s*\d+\.\s*", "", ln).strip() for ln in body.splitlines() if re.match(r"^\s*\d+\.\s+\S", ln)]


def ledger_sources(state_db: Path, session_id: str) -> dict[str, list[str]]:
    con = sqlite3.connect(f"file:{state_db.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT state_json FROM sessions WHERE id = ?", (session_id,)).fetchone()
    finally:
        con.close()
    if row is None:
        return {}
    state = json.loads(row[0])
    ledger_open = [
        (e.get("body") or e.get("title") or "").strip()
        for e in state.get("ledger", [])
        if e.get("kind") == "open_question"
    ]
    summary_oq = ((state.get("summary") or {}).get("open_questions")) or []
    return {"ledger_open": [x for x in ledger_open if x], "summary_open_questions": [x for x in summary_oq if x]}


def census_items(items: list[str], tbd: list[str], threshold: float) -> dict[str, Any]:
    tbd_tok = [tokens(t) for t in tbd]
    matched, details = 0, []
    for it in items:
        best_j = 0.0
        ti = tokens(it)
        for tt in tbd_tok:
            j = jaccard(ti, tt)
            if j > best_j:
                best_j = j
        hit = best_j >= threshold
        matched += hit
        details.append({"item": it[:90], "best_jaccard": round(best_j, 3), "overlaps_tbd": hit})
    return {
        "items": len(items),
        "overlapping": matched,
        "pct": round(100 * matched / len(items), 1) if items else None,
        "details": details,
    }


def reverse_gap(items: list[str], tbd: list[str], threshold: float) -> dict[str, Any]:
    it_tok = [tokens(i) for i in items]
    orphans = 0
    for t in tbd:
        tt = tokens(t)
        if not any(jaccard(tt, i) >= threshold for i in it_tok):
            orphans += 1
    pct = round(100 * orphans / len(tbd), 1) if tbd else None
    return {"tbd_rows": len(tbd), "rows_without_open_parent": orphans, "pct": pct}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TBD/open-question overlap census.")
    parser.add_argument("bundles", nargs="+", type=Path)
    parser.add_argument("--db", type=Path, default=None, help="state db holding the session's state_json")
    parser.add_argument("--threshold", type=float, default=0.25)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args(argv)

    report = []
    for bundle in args.bundles:
        md = _spec_md(bundle)
        if md is None:
            report.append({"bundle": str(bundle), "error": "no functional_specification.md"})
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        tbd = tbd_rows(text)
        sources: dict[str, list[str]] = {"rendered_section14": open_questions_section(text)}
        if args.db is not None:
            sources.update(ledger_sources(args.db, bundle.name))
        forward = {name: census_items(items, tbd, args.threshold) for name, items in sources.items()}
        report.append(
            {
                "bundle": str(bundle),
                "threshold": args.threshold,
                "tbd_rows": len(tbd),
                "forward": forward,
                "reverse_gap": reverse_gap(sources["rendered_section14"], tbd, args.threshold),
            }
        )

    # preregistered verdict against the reverse gap of the rendered (sponsor-visible) source
    pcts = [r["reverse_gap"]["pct"] for r in report if r["reverse_gap"]["pct"] is not None]
    material = sum(1 for p in pcts if p > 25.0)
    verdict = (
        "material-gap: cells enter the question source (follow-up change)"
        if pcts and material * 2 > len(pcts)
        else "register-sufficient: loop stays register-seeded"
    )
    out = {"verdict_preregistered": verdict, "bundles": report}
    payload = json.dumps(out, indent=2, ensure_ascii=False)
    if args.json:
        args.json.write_text(payload + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    print(payload if not args.json else "")
    for r in report:
        if "error" in r:
            continue
        f = r["forward"]["rendered_section14"]
        print(
            f"{r['bundle']}: tbd_rows={r['tbd_rows']} rendered_items={f['items']} "
            f"overlap={f['overlapping']} ({f['pct']}%) orphan_tbd={r['reverse_gap']['rows_without_open_parent']} "
            f"({r['reverse_gap']['pct']}%)"
        )
    print("verdict:", verdict)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

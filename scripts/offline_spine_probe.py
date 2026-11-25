#!/usr/bin/env python3
"""Measure the deterministic spine over finished sessions — offline, with no model calls.

The live arms of an elicitation change measure what an interview captures. This measures what the shipped
deterministic layer *does* with what was captured: the coverage floors, the NFR-category census against the
generated checklist, the claim-provenance census, and — the part that cannot be seen from a unit test — whether the
provenance label actually reaches the rendered document, counted from the FR-/NFR- register rows the reader sees.

It also runs the linter twice per session, once with `coverage.enforce_targets: false` and once with `true`, and
prints the difference. That is the revert-path claim of the coverage floors made testable on real data: the four
`*_shortfall` findings are warnings today and sign-off blockers when the knob is flipped, and a run that actually
shipped should gain exactly the blockers its own numbers imply.

The session database is opened strictly read-only (`mode=ro`). The `Store` constructor runs `PRAGMA journal_mode=WAL`
and the schema migration, which is a write: pointing this at a live arm's database must not perturb the run.

Usage::

    python scripts/offline_spine_probe.py                       # newest sessions in the configured database
    python scripts/offline_spine_probe.py --session ba-20261123-124713
    python scripts/offline_spine_probe.py --db scratch_e2e/arms/c2/state/ba_agent.db --json out.json
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ba_agent.config import CoverageConfig, load_config  # noqa: E402
from ba_agent.schemas import SessionState  # noqa: E402
from ba_agent.spec import (  # noqa: E402
    assemble_spec,
    claim_provenance,
    coverage_shortfalls,
    lint_spec,
    nfr_category_census,
)

#: The renderer's provenance suffixes. Counting them in the shipped markdown is what separates a label that exists in
#: the ledger from one the reader of the document can actually see.
LABELLED_CONFIRMED = "agent-proposed, stakeholder confirmed"
LABELLED_STANDARD = "standard practice, not stakeholder-stated"


def checklist_titles(path: Path) -> list[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [str(entry["title"]) for entry in (data.get("categories") or [])]


def probe(state: SessionState, titles: list[str], floors: CoverageConfig) -> dict[str, Any]:
    """One session, both settings of the enforcement knob."""
    doc = state.spec_markdown or assemble_spec(state)
    out: dict[str, Any] = {
        "session_id": state.session_id,
        "phase": state.phase.value if getattr(state.phase, "value", None) else str(state.phase),
        "status": getattr(state.status, "value", str(state.status)),
        "ledger_rows": len(state.ledger),
        "doc_chars": len(doc),
    }

    register = [line for line in doc.splitlines() if line.startswith("| FR-") or line.startswith("| NFR-")]
    out["register_rows"] = len(register)
    out["labelled_standard"] = sum(1 for line in register if LABELLED_STANDARD in line)
    out["labelled_confirmed"] = sum(1 for line in register if LABELLED_CONFIRMED in line)

    for arm, enforce in (("enforce_off", False), ("enforce_on", True)):
        arm_floors = floors.model_copy(update={"enforce_targets": enforce})
        findings = lint_spec(state, coverage=arm_floors, nfr_categories=titles, document=doc)
        out[arm] = {
            "findings": {f.code: f.severity for f in findings},
            "coverage_findings": {f.code: f.severity for f in findings if f.code.endswith("_shortfall")},
            "blockers": [f.code for f in findings if f.severity == "blocker"],
        }

    out["shortfalls"] = {
        kind: {"captured": have, "floor": floor}
        for kind, (have, floor) in coverage_shortfalls(state, coverage=floors).items()
    }
    touched, untouched = nfr_category_census(state, checklist=titles)
    out["census"] = {
        "checklist": len(titles),
        "touched": len(touched),
        "touched_titles": touched,
        "untouched": untouched,
    }
    out["claims"] = claim_provenance(state)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the shipped linters and censuses over finished sessions, without any model call."
    )
    parser.add_argument("--db", type=Path, help="session database (default: the configured state database)")
    parser.add_argument("--session", action="append", default=[], help="only sessions whose id contains this")
    parser.add_argument("--limit", type=int, help="how many of the newest sessions to probe (default 40)")
    parser.add_argument("--checklist", type=Path, default=ROOT / "corpus" / "nfr_categories.yaml")
    parser.add_argument("--json", type=Path, help="write the full measurement here")
    args = parser.parse_args(argv)

    cfg = load_config()
    db = args.db or cfg.db_path
    if not db.is_file():
        print(f"no database at {db}")
        return 1

    # With an explicit id the newest-N window is the wrong scope: the rich finished sessions this probe exists for
    # are older than the throwaway demo sessions the test suite leaves behind.
    limit = args.limit or (100000 if args.session else 40)
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT id FROM sessions ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close()

    titles = checklist_titles(args.checklist)
    floors = cfg.coverage
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for row in rows:
        if args.session and not any(needle in row["id"] for needle in args.session):
            continue
        ro = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        blob = ro.execute("SELECT state_json FROM sessions WHERE id=?", (row["id"],)).fetchone()[0]
        ro.close()
        try:
            state = SessionState.model_validate(json.loads(blob))
        except Exception as exc:  # noqa: BLE001 - a session written by older code is not a crash
            errors.append(f"{row['id']}: {type(exc).__name__}: {exc}")
            continue
        try:
            results.append(probe(state, titles, floors))
        except Exception as exc:  # noqa: BLE001 - one unreadable session must not stop the census
            errors.append(f"{row['id']}: probe {type(exc).__name__}: {exc}")

    payload: dict[str, Any] = {
        "database": str(db),
        "floors": floors.model_dump(),
        "checklist": {"path": str(args.checklist), "categories": len(titles)},
        "results": results,
        "errors": errors,
    }
    for result in results:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    if errors:
        print("\nunreadable sessions:")
        for line in errors[:10]:
            print("  " + line)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nwrote {args.json}")
    print(f"{len(results)} session(s) probed, {len(errors)} unreadable")
    return 0


if __name__ == "__main__":
    sys.exit(main())

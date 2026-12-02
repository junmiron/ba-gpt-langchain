#!/usr/bin/env python3
"""Does any ledger row anywhere carry a provenance other than `said`?

The `interview-elicitation` delta's fourth requirement wants a row that came from a retrieved reference standard to
carry provenance naming that origin, and the run record to report the split. `scripts/arm_census.py` answers that only
for `spec.py._CLAIM_KINDS` (constraint/assumption/decision/risk), which excludes the register rows where the extractor
has actually been observed to write `confirmed`. This probe reads every ledger row in every session of the given stores
and reports the split by row kind, so both halves of the question - the census the run reports and the rows it does not
report - are measurable from one command. Read-only; no model call.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from ba_agent.schemas import SessionState  # noqa: E402

# Row kinds that own a numbered id, i.e. the rows the coverage floors count.
REGISTER_KINDS = ("requirement", "non_functional", "metric", "interface", "data_item")


def _provenance(row: dict) -> str:
    """The origin label on a ledger row, however it is stored (field, nested dict, or absent)."""
    for key in ("provenance", "origin"):
        val = row.get(key)
        if isinstance(val, dict):
            val = val.get("provenance") or val.get("origin")
        if val:
            return str(val)
    return "unlabelled"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        print("usage: row_provenance.py <session-store.db> [<more stores> ...]")
        return 2

    split: dict[tuple[str, str], int] = defaultdict(int)
    per_store: dict[str, dict[str, int]] = {}
    for arg in sys.argv[1:]:
        conn = sqlite3.connect(f"file:{Path(arg).as_posix()}?mode=ro", uri=True)
        # The arm label is the store's own directory. `parts[-3]` looked like the right pick and was not: for
        # `scratch_e2e/arms/<arm>/ba_agent.db` it returns the literal `arms`, so two stores collapsed onto one key and
        # the per-store line silently reported the last store's tally as if it were the pair's. The summed block below
        # was always correct; only the per-store breakdown lied.
        arm = Path(arg).parts[-2] if len(Path(arg).parts) >= 2 else arg
        if arm in per_store:  # same-named parent dirs: never merge two stores into one label
            arm = Path(arg).resolve().as_posix()
        tally: dict[str, int] = defaultdict(int)
        for (state_json,) in conn.execute("select state_json from sessions"):
            state = SessionState.model_validate_json(state_json)
            for row in state.ledger:
                kind = str(row.kind)
                prov = _provenance(row.model_dump(mode="json")) if hasattr(row, "model_dump") else "unlabelled"
                split[(kind, prov)] += 1
                tally[prov] += 1
        conn.close()
        per_store[arm] = dict(tally)

    print("ledger rows by provenance, every kind, per store")
    for arm, tally in per_store.items():
        print(f"  {arm}: " + "  ".join(f"{k}={v}" for k, v in sorted(tally.items(), key=lambda kv: -kv[1])))

    print("\nregister rows (the kinds the coverage floors count) by provenance")
    reg: dict[str, int] = defaultdict(int)
    for (kind, prov), n in split.items():
        if kind in REGISTER_KINDS:
            reg[prov] += n
    print("  " + "  ".join(f"{k}={v}" for k, v in sorted(reg.items(), key=lambda kv: -kv[1])))

    print("\nall rows by kind and provenance (kind: provenance=n)")
    by_kind: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for (kind, prov), n in split.items():
        by_kind[kind][prov] += n
    for kind in sorted(by_kind, key=lambda k: -sum(by_kind[k].values())):
        inner = "  ".join(f"{p}={n}" for p, n in sorted(by_kind[kind].items(), key=lambda kv: -kv[1]))
        print(f"  {kind:22s} {inner}")

    non_said = sum(n for (kind, prov), n in split.items() if prov not in ("said",) and kind in REGISTER_KINDS)
    print(f"\nregister rows carrying anything other than `said`: {non_said}")
    print(json.dumps({"register_split": dict(reg)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

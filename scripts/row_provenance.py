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

#: Row kinds that own a numbered id, i.e. the rows the coverage floors count.
REGISTER_KINDS = ("requirement", "non_functional", "metric", "interface", "data_item")

#: Row kinds the claims census (`spec.py._CLAIM_KINDS`) covers: the population task 5.2 rules on.
CLAIM_KINDS = ("constraint", "assumption", "decision", "risk")


def _producer(row: dict, confirm_ids: set[str]) -> str:
    """Which code path put this label on the row — as an artifact, not as prose in a review note.

    Task 5.2's ruling rests on a producer split, and three earlier drafts of that split were wrong, so the
    attribution is derived from fields the engine actually writes rather than asserted in a note:
    `source_q` (an answer's triage pass), `subject == "summary review"` (the approval-notes lane),
    membership of a question's `confirm_ids` (the propose-and-confirm restamp, upgrade-only), and
    `source_channel == "engine"` with no question behind it (the export-time mint).
    """
    prov = str(row.get("provenance") or "")
    channel = str(row.get("source_channel") or "")
    # `confirm_ids` carries ledger **identifiers** ("ASSUMPTION-008"), not database row ids: an int-check here silently
    # missed all seven restamped rows on the December pair and reported them as extractor output.
    rid = str(row.get("id") or "")
    if channel == "human":
        return "human lane"
    if rid and rid in confirm_ids and prov == "confirmed":
        return "propose-and-confirm restamp"
    if row.get("subject") == "summary review" and row.get("source_q") is None:
        return "approval-notes lane"
    if row.get("source_q") is not None:
        return "answer triage (extractor)"
    if channel == "engine" and row.get("source_q") is None:
        return "export-time mint"
    if prov == "confirmed":
        return "keyword mint (_coerce_origin)"
    return "unattributed"


def _row_writer(row: dict) -> str:
    """Who created the row, regardless of who set its label.

    The two columns answer different questions and both were needed after the review: a row the extractor wrote and a
    stakeholder acceptance later restamped is *written* by the triage pass and *labelled* by `confirm_ids`. Reporting one
    number for both is how "32 of 36" and "24 of 36" were both defensible and both misread.
    """
    if str(row.get("source_channel") or "") == "human":
        return "human lane"
    if row.get("subject") == "summary review" and row.get("source_q") is None:
        return "approval-notes lane"
    if row.get("source_q") is not None:
        return "answer triage (extractor)"
    if str(row.get("source_channel") or "") == "engine" and row.get("source_q") is None:
        return "export-time mint"
    return "unattributed"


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
    producers: dict[str, int] = defaultdict(int)
    claim_producers: dict[str, int] = defaultdict(int)
    writers: dict[str, int] = defaultdict(int)
    claim_writers: dict[str, int] = defaultdict(int)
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
            #: ids the engine offered to the stakeholder for accept/defer; acceptance restamps exactly these.
            confirm_ids = {str(i) for q in state.questions for i in (getattr(q, "confirm_ids", None) or [])}
            for row in state.ledger:
                kind = str(row.kind)
                data = row.model_dump(mode="json") if hasattr(row, "model_dump") else {}
                prov = _provenance(data) or "unlabelled"
                split[(kind, prov)] += 1
                tally[prov] += 1
                if prov != "said":
                    who = _producer(data, confirm_ids)
                    writers[_row_writer(data)] += 1
                    producers[who] += 1
                    if kind in CLAIM_KINDS:
                        claim_producers[who] += 1
                        claim_writers[_row_writer(data)] += 1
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

    print("\nnon-`said` rows, by the code path that SET the label (then by the path that WROTE the row)")
    for label, allmap, claimmap in (
        ("labelled by ", producers, claim_producers),
        ("written by  ", writers, claim_writers),
    ):
        print(
            f"  {label} all kinds   " + "  ".join(f"{k}={v}" for k, v in sorted(allmap.items(), key=lambda kv: -kv[1]))
        )
        print(
            f"  {label} claim kinds "
            + "  ".join(f"{k}={v}" for k, v in sorted(claimmap.items(), key=lambda kv: -kv[1]))
        )
    print(
        "\nreading: `answer triage (extractor)` labels its OWN draft through `provenance=draft.origin`, coerced by "
        "\n`_coerce_origin` (`schemas.py:546-555`) from the model's own wording; `propose-and-confirm restamp` moves "
        "\n`standard` to `confirmed` on stakeholder acceptance and is guarded so it can never touch a `said` row; "
        "\nthe `human lane` line is the only producer that would evidence a person, and it is 0 on every leg measured."
    )
    print(
        json.dumps(
            {
                "register_split": dict(reg),
                "producer_split_all": dict(producers),
                "producer_split_claims": dict(claim_producers),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Offline provenance audit: who labelled a row, who wrote it, and what channel stands behind the label.

This is the read-only instrument behind the A1/A3 provenance change. The run record (`spec.claim_provenance` /
`spec_stats.claims_by_provenance*`) reports class x channel for claim-kind rows; this script reports the deeper
producer/writer split by code path and can replay committed stores without a model call. The two views must agree on
class totals and on the fact that a self-labelled row is model-channel unless a human channel stands behind it.

Verify (Dec pair): replaying over the stores named in docs/baseline/10-row-provenance-dec-pair.txt reproduces
labelled-by claim kinds 25 / 7 / 4 (extractor / restamp / approval-notes) and written-by claim kinds 32 / 4
(extractor / approval-notes). Read-only; no model call.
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
    channel_split: dict[tuple[str, str, str], int] = defaultdict(int)  # (kind, prov, channel)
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
                channel = str(data.get("source_channel") or "unknown")
                split[(kind, prov)] += 1
                channel_split[(kind, prov, channel)] += 1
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
    # A1-aligned view: class x channel for claim-kind rows (same population spec.claim_provenance reports).
    by_class_channel: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for (kind, prov, channel), n in channel_split.items():
        if kind in CLAIM_KINDS:
            by_class_channel[prov][channel] += n
    print("\nclaim-kind rows by provenance × channel (A1-aligned)")
    for prov in ("said", "confirmed", "standard"):
        inner = by_class_channel.get(prov, {})
        if inner:
            print(f"  {prov:10s} " + "  ".join(f"{c}={n}" for c, n in sorted(inner.items(), key=lambda kv: -kv[1])))
    non_said_claims = [(p, c, n) for (k, p, c), n in channel_split.items() if k in CLAIM_KINDS and p != "said"]
    self_labelled = bool(non_said_claims) and all(c not in {"human", "transcript"} for _, c, _ in non_said_claims)
    print(f"  claims_self_labelled={self_labelled}")

    print(
        json.dumps(
            {
                "register_split": dict(reg),
                "producer_split_all": dict(producers),
                "producer_split_claims": dict(claim_producers),
                "claim_provenance_by_channel": {p: dict(c) for p, c in by_class_channel.items()},
                "claims_self_labelled": self_labelled,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

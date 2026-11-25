#!/usr/bin/env python3
"""Does the shipped duplicate guard find duplicates among the questions a live run actually asked?

The `interview-elicitation` delta requires that a queued gap question "is not a duplicate of any question already asked
in the session". The engine implements that with `schemas.question_is_duplicate` inside `interview.gap_candidate_questions`
— i.e. on the *candidate pool*, before the model rewrites anything. Whether the emitted questions satisfy the same
definition has never been measured, and the pool guard has a documented exemption (`distinct_subjects`): two checklist
asks naming different categories are never duplicates, because a batch of ten such asks scored as one question.

This probe runs the guard's own code over the emitted questions of each session in the given stores, pairwise
(earlier vs later), twice: once the way the candidate pool calls it, with the 19 catalogue categories as
`distinct_subjects`, and once without the exemption. Read-only; no model call.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from ba_agent.roles.interview import category_question  # noqa: E402
from ba_agent.schemas import SessionState, question_is_duplicate  # noqa: E402


def _titles(path: Path) -> list[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [str(entry["title"]) for entry in data["categories"]]


def main() -> int:
    stores = [Path(a) for a in sys.argv[1:]]
    if not stores:
        print(__doc__)
        print("usage: duplicate_asks.py <session-store.db> [<more stores> ...]")
        return 2

    titles = _titles(ROOT / "corpus" / "nfr_categories.yaml")
    # Positive controls, printed first so a zero result below can be read as a measurement rather than a broken probe:
    # the guard's own docstring example, and two checklist asks that differ only by category name.
    example = (
        "Will the portal replace email for claim submission and tracking only, or also "
        "replace manual review and payment steps?",
        "For scope, does the portal replace email for submission/tracking only, or also "
        "replace manual review and payment execution?",
    )
    pair = (category_question("Availability"), category_question("Backup"))
    print(
        "controls: docstring re-ask flagged="
        f"{question_is_duplicate(example[0], example[1], [example[0]])}; "
        f"two category asks flagged without exemption={question_is_duplicate(pair[0], pair[1], [pair[0]])}, "
        f"with the catalogue exemption={question_is_duplicate(pair[0], pair[1], [pair[0]], distinct_subjects=titles)}"
    )
    pool_guard = category_question("Availability")
    tot = {"pairs": 0, "with_exempt": 0, "no_exempt": 0, "gap_pairs": 0, "gap_with_exempt": 0}
    for store in stores:
        conn = sqlite3.connect(f"file:{store.as_posix()}?mode=ro", uri=True)
        for sid, state_json in conn.execute("select id, state_json from sessions"):
            state = SessionState.model_validate_json(state_json)
            asked = [q for q in state.questions if q.emitted and q.text.strip()]
            with_x = no_x = 0
            gap_x = 0
            for i, later in enumerate(asked):
                corpus = [q.text for q in asked[:i]]
                for earlier in asked[:i]:
                    tot["pairs"] += 1
                    if question_is_duplicate(later.text, earlier.text, corpus, distinct_subjects=titles):
                        with_x += 1
                        tot["with_exempt"] += 1
                        if later.purpose == "gap" or earlier.purpose == "gap":
                            gap_x += 1
                            tot["gap_with_exempt"] += 1
                    if question_is_duplicate(later.text, earlier.text, corpus):
                        no_x += 1
                        tot["no_exempt"] += 1
                    if later.purpose == "gap" or earlier.purpose == "gap":
                        tot["gap_pairs"] += 1
            n = len(asked)
            print(
                f"  {store.parts[-3] if len(store.parts) >= 3 else store} {sid[-6:]}: "
                f"{n} questions, {n * (n - 1) // 2} pairs, "
                f"guard-with-exemption={with_x}, guard-without-exemption={no_x}"
            )
            for i, later in enumerate(asked):
                corpus = [q.text for q in asked[:i]]
                for j, earlier in enumerate(asked[:i]):
                    if question_is_duplicate(later.text, earlier.text, corpus, distinct_subjects=titles):
                        print(f"      DUP pair: Q{j + 1}[{earlier.purpose}] vs Q{i + 1}[{later.purpose}]")
                        print(f"        earlier: {earlier.text[:110]}")
                        print(f"        later  : {later.text[:110]}")
        conn.close()

    print(
        f"\nTOTAL over {len(stores)} stores: {tot['pairs']} question pairs, "
        f"{tot['with_exempt']} flagged duplicates with the catalogue exemption, "
        f"{tot['no_exempt']} without it"
    )
    print(f"  gap-involved pairs {tot['gap_pairs']}, of which flagged with exemption: {tot['gap_with_exempt']}")
    print(f"  candidate-pool reference ask: {pool_guard[:80]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

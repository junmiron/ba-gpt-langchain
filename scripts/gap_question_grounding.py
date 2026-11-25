"""Did the generated checklist reach the stakeholder, or only the analyst's prompt?

`gap_candidate_questions` turns every untouched checklist category into `category_question(category)` and appends it to
the deterministic gap list, which is both the gap analyst's seed set and the fallback when the model returns nothing.
So there are two distinct claims, and only one of them is measured by `category_template`:

* the verbatim template reached the question text — measured, and it is 0 in every live session so far;
* the checklist's *categories* shaped what the analyst asked — unmeasured, and it is the one that decides whether
  task 4.5's candidate pool does anything at all.

This probe separates them. For each session it takes the questions the stakeholder was actually asked
(`QuestionState.text`, with `emitted` true — queued questions exist before they reach anyone) with `purpose == "gap"`,
the checklist categories the register still had not touched at the end of the run, and counts a gap question as
grounded in the checklist when it names a category using the same matcher the census uses.

Read-only, no model call. Usage: python scripts/gap_question_grounding.py <db> [<db> ...]
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ba_agent.roles.interview import CATEGORY_QUESTION_PHRASE  # noqa: E402
from ba_agent.schemas import SessionState  # noqa: E402
from ba_agent.spec import _mentions, nfr_category_census  # noqa: E402


def main() -> int:
    titles = [
        str(e["title"])
        for e in (yaml.safe_load((ROOT / "corpus/nfr_categories.yaml").read_text(encoding="utf-8"))["categories"])
    ]
    tot = {"gap_q": 0, "verbatim": 0, "names_a_category": 0, "names_untouched_category": 0}
    for arg in sys.argv[1:]:
        db = Path(arg)
        if not db.exists():
            print(f"SKIP {db}: not a file")
            continue
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        for sid, state_json in con.execute("select id, state_json from sessions order by created_at"):
            state = SessionState.model_validate_json(state_json)
            gap_questions = [q.text for q in state.questions if (q.purpose or "") == "gap" and q.emitted and q.text]
            _touched, untouched = nfr_category_census(state, checklist=titles)
            verbatim = sum(1 for q in gap_questions if CATEGORY_QUESTION_PHRASE in q)
            names_any = sum(1 for q in gap_questions if any(_mentions(q, t.lower()) for t in titles))
            names_untouched = sum(1 for q in gap_questions if any(_mentions(q, t.lower()) for t in untouched))
            tot["gap_q"] += len(gap_questions)
            tot["verbatim"] += verbatim
            tot["names_a_category"] += names_any
            tot["names_untouched_category"] += names_untouched
            print(f"{sid}  gap_questions={len(gap_questions)}  verbatim_template={verbatim}")
            for q in gap_questions:
                hit = [t for t in titles if _mentions(q, t.lower())]
                tag = ",".join(hit) if hit else "-"
                print(f"    [{tag}] {q[:110]}")
            print(f"    categories still untouched at end of run: {untouched}")
        con.close()
    print(
        f"\nTOTAL gap questions {tot['gap_q']}: verbatim template {tot['verbatim']}, "
        f"names any checklist category {tot['names_a_category']}, "
        f"names a category the register still never covered {tot['names_untouched_category']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

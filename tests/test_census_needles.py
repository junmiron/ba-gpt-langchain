"""The category census must see EVIDENCE, not only the category title (QA-OBS-2, task 4.1).

Measured on ba-20261204-060703-4bb476: the register printed "Quality-attribute categories
still untouched: ... Legal & Regulatory" while 207 legal/regulatory/GDPR/retention/compliance
phrases sat in the ledger - the census only credited a category when its title phrase appeared
(the NFR_TOPICS needle groups never covered the 19 corpus titles). A curated evidence-needle
file now joins title and topic matching.
"""

from __future__ import annotations

from pathlib import Path

from ba_agent.schemas import LedgerItem, SessionState
from ba_agent.spec import _curated_category_needles, nfr_category_census

CORPUS_TITLES = [
    "Availability",
    "Backup",
    "Disaster Recovery",
    "Supportability",
    "Reliability",
    "Maintainability",
    "Integration",
    "Interoperability",
    "Compatibility",
    "Portability",
    "Performance",
    "Capacity",
    "Scalability",
    "Elasticity",
    "Data Management",
    "Data Integrity",
    "Security",
    "Usability",
    "Legal & Regulatory",
]


def _state_with(rows: list[tuple[str, str]]) -> SessionState:
    state = SessionState(session_id="s-census", brief="claims portal")
    for n, (title, body) in enumerate(rows, start=1):
        state.ledger.append(
            LedgerItem(id=f"CONSTRAINT-{n:03d}", kind="constraint", title=title, body=body, source_channel="human")
        )
    return state


def test_evidence_phrases_credit_the_category_the_title_phrase_alone_misses():
    state = _state_with(
        [
            ("Records retention", "Broker claim records must be retained for 7 years; GDPR erasure applies."),
            ("Audit log", "Every settlement change is written to an immutable audit log for regulators."),
        ]
    )
    text_blob = " ".join(f"{i.title} {i.body}" for i in state.ledger).lower()
    assert "legal & regulatory" not in text_blob, "the title phrase is genuinely absent"

    touched, untouched = nfr_category_census(state, checklist=CORPUS_TITLES)
    assert "Legal & Regulatory" in touched, "GDPR/regulatory/retention is Legal & Regulatory evidence"
    assert "Data Integrity" in touched, "immutable audit log is evidence"
    assert "Elasticity" in untouched and "Portability" in untouched, "no evidence may not read as coverage"

    # The pre-needle behaviour, pinned: without needles the same ledger is blind again.
    blind_touched, _ = nfr_category_census(state, checklist=CORPUS_TITLES, needles={})
    assert "Legal & Regulatory" not in blind_touched


def test_the_curated_file_covers_every_corpus_title():
    needles = _curated_category_needles()
    assert needles, "corpus/nfr_category_needles.yaml must load"
    missing = [title for title in CORPUS_TITLES if not needles.get(title)]
    assert not missing, f"corpus titles without evidence needles: {missing}"
    extras = [title for title in needles if title not in CORPUS_TITLES]
    assert not extras, f"needle entries no corpus title can ever consult: {extras}"


def test_a_missing_needle_file_falls_back_to_title_matching_not_zero(monkeypatch):
    """The file's absence may only disable NEEDLES, never the census itself (its own SHALL)."""
    import ba_agent.spec as spec

    monkeypatch.setattr(spec, "NEEDLE_FILE", Path("corpus/definitely-not-here.yaml"))
    spec._curated_category_needles.cache_clear()
    try:
        assert spec._curated_category_needles() == {}
        state = _state_with([("Records retention", "Broker records retained 7 years under legal rules.")])
        touched, _ = spec.nfr_category_census(state, checklist=CORPUS_TITLES)
        assert "Legal & Regulatory" not in touched, "needles gone: back to title-phrase matching"
        assert "Availability" not in touched
    finally:
        spec._curated_category_needles.cache_clear()


def test_open_question_rows_still_cannot_self_certify_coverage():
    # The exclusion predates needles and must survive them: a register row that NAMES a category
    # must not make that category count as covered.
    state = SessionState(session_id="s-census2", brief="claims portal")
    state.ledger.append(
        LedgerItem(
            id="OPEN-001",
            kind="open_question",
            body="Quality-attribute categories still untouched: Elasticity, Portability.",
            source_channel="engine",
        )
    )
    _touched, untouched = nfr_category_census(state, checklist=CORPUS_TITLES)
    assert "Elasticity" in untouched and "Portability" in untouched

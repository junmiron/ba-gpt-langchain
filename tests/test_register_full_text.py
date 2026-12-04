"""R7 (openspec: fix-register-cell-truncation): register tables print the record whole.

The clean leg (ba-20261204-210952-2b9ac6, docs/baseline/14 §5) shipped 302 md lines with cells
cut mid-word at the assembler's 160-char `_cell` limit - the ledger's FR-007 body is 188 chars
complete, the document printed `...or an ap…`. Register tables now pass limit=None; grid/summary
shapes keep bounded cells; the QA html check counts ellipsis-terminated cells (report-only).
"""

from __future__ import annotations

from ba_agent.artifacts.qa import audit_html
from ba_agent.schemas import LedgerItem, Priority, RequirementCategory, SessionState
from ba_agent.spec import _requirement_table, render_traceability


def _state() -> SessionState:
    state = SessionState(session_id="s-fulltext", title="Claims portal", brief="claims")
    long_body = (
        "The system shall prevent a claim from moving to claims desk triage, claims manager "
        "decision, or closure until the REST policy lookup gate is satisfied or an approved "
        "exception is recorded by the policy system owner."
    )
    assert len(long_body) > 160, "the fixture must exceed the old _cell limit"
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Policy lookup gate",
            body=long_body,
            category=RequirementCategory.FUNCTIONAL,
            priority=Priority("must"),
            acceptance=[
                "A claim with an unsatisfied lookup gate cannot reach triage; "
                "an approved exception recorded by the owner lets the same claim proceed."
            ],
        )
    )
    return state


def test_the_section_requirement_table_prints_the_full_body():
    table = _requirement_table(_state().requirements())
    assert "policy system owner. |" in table, table
    assert "…" not in table


def test_the_traceability_appendix_prints_full_text_and_acceptance():
    doc = render_traceability(_state())
    # The appendix Requirement cell is the register row's own words (title, not the whole body -
    # _register_row_text); both that and the full acceptance text must be uncut.
    assert "Policy lookup gate | functional |" in doc, doc
    assert "lets the same claim proceed. | — |" in doc, doc
    assert "…" not in doc


def test_qa_reports_ellipsis_cells_without_gating(tmp_path):
    body = "".join(f'<h2 id="s{n}">S{n}</h2><a href="#s{n}">S{n}</a>' for n in range(9))
    html = (
        '<html><head></head><body><nav class="toc">' + "".join(f'<a href="#s{n}">S{n}</a>' for n in range(9)) + "</nav>"
        f"<main><article>{body}"
        "<table><tr><td>truncated cell…</td></tr></table>"
        "</article></main></body></html>"
    )
    page = tmp_path / "deliverable.html"
    page.write_text(html, encoding="utf-8")
    report = audit_html(page)
    assert report["checks"]["ellipsis_cells"] == 1, report["checks"]
    assert report["ok"], "the counter is report-only: it must not flip ok by itself"

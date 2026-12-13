"""Unit tests for the deterministic parts: chunking, JSON repair, Mermaid validation, linter, sandbox, retrieval."""

from __future__ import annotations

import json
import re

import pytest

from ba_agent.jsonx import extract_json
from ba_agent.knowledge import KnowledgeService, chunk_text, extract_main_content
from ba_agent.mermaid_utils import (
    clean_mermaid,
    close_open_blocks,
    quote_risky_labels,
    unwrap_label,
    validate_mermaid,
)
from ba_agent.sanitize import ensure_table_separators, table_headers_without_separator
from ba_agent.schemas import LedgerItem, RequirementCategory, SessionState
from ba_agent.spec import (
    MISSING_ACCEPTANCE,
    assemble_spec,
    claim_provenance,
    deterministic_gaps,
    ensure_integration_subsections,
    ensure_kpi_subsections,
    ensure_nfr_subsections,
    ensure_role_personas,
    ensure_scope_subsections,
    integration_subsections_filled,
    kpi_subsections_filled,
    lint_spec,
    metric_row_gaps,
    near_duplicate_rows,
    number_subsections,
    own_table_ids,
    render_open_questions,
    render_process_flow,
    render_traceability,
    render_user_stories_by_role,
    resolved_section_body,
    role_personas_filled,
    spec_stats,
)
from ba_agent.tools.sandbox import Sandbox, SandboxError

# --------------------------------------------------------------------------- chunking


def test_chunk_text_respects_size_and_keeps_sentences_whole():
    text = "\n\n".join(
        [f"Paragraph {i}. " + ("Some reasonably long sentence about requirements. " * 6) for i in range(8)]
    )
    chunks = chunk_text(text, chunk_size=400, overlap=80)

    assert len(chunks) > 1
    assert all(len(chunk) <= 520 for chunk in chunks), [len(c) for c in chunks]
    assert all(chunk.strip() for chunk in chunks)


def test_chunk_text_is_idempotent_on_short_input_and_empty_input():
    assert chunk_text("", 900, 140) == []
    single = chunk_text("Just one short paragraph.", 900, 140)
    assert len(single) <= 1


def test_chunking_prefers_paragraph_boundaries():
    text = "A" * 500 + "\n\n" + "B" * 500 + "\n\n" + "C" * 200
    chunks = chunk_text(text, chunk_size=600, overlap=50)
    assert any(chunk.startswith("A") for chunk in chunks)
    assert not any(("A" in chunk and chunk.startswith("B")) for chunk in chunks)


# --------------------------------------------------------------------------- JSON repair


@pytest.mark.parametrize(
    "raw",
    [
        '{"a": 1}',
        '```json\n{"a": 1}\n```',
        'Sure! Here is the object:\n{"a": 1, "b": [1,2,],}',
        "prefix noise {'a': true} suffix",
        '{"a": True, "b": None}',
        '{"text": "line one\nline two"}',
    ],
)
def test_extract_json_handles_local_model_mess(raw):
    data = extract_json(raw)
    assert isinstance(data, dict)


def test_extract_json_returns_none_for_prose():
    assert extract_json("There is no JSON in this answer at all.") is None


# --------------------------------------------------------------------------- mermaid

VALID = 'flowchart TD\n    A["Start"] --> B{"Ok?"}\n    B -- "yes" --> C["Done"]\n'


def test_validate_accepts_clean_diagram():
    report = validate_mermaid(VALID)
    assert report.ok, report.errors


def test_validate_flags_unquoted_parentheses_and_missing_keyword():
    # `graph` with no direction, and a square label carrying unquoted parentheses — both are real
    # mermaid-cli parse errors (verified against mmdc 12.2.0).
    bad = "graph\n    A[Total (net)] --> B[Done]"
    report = validate_mermaid(bad)
    assert not report.ok
    assert any("unquoted label" in error for error in report.errors)


def test_round_labels_with_spaces_are_not_false_positives():
    """`A(Claim intake)` is valid mermaid. Flagging it used to force a needless repair round."""
    report = validate_mermaid("graph TD\n    A(Claim intake) --> B(Review)")
    assert report.ok, report.errors
    assert (
        quote_risky_labels("graph TD\n    A(Claim intake) --> B(Review)")
        == "graph TD\n    A(Claim intake) --> B(Review)"
    )


def test_validate_flags_pipe_inside_a_node_label():
    # A pipe inside an unquoted label is read as an edge-label separator and is a hard parse error.
    report = validate_mermaid("graph TD\n    A[claim | intake] --> B[Done]")
    assert not report.ok
    assert any("unquoted label" in error for error in report.errors)


def test_validate_flags_reserved_node_id_and_unbalanced_brackets():
    report = validate_mermaid('flowchart TD\n    end["x"] --> B[foo')
    assert any("reserved" in e for e in report.errors)
    assert any("unbalanced" in e for e in report.errors)


def test_auto_fix_quotes_risky_labels():
    fixed = quote_risky_labels("flowchart TD\n    A[Total (net)] --> B[claim | intake]")
    assert '"' in fixed
    assert validate_mermaid(fixed).ok, validate_mermaid(fixed).errors


def test_validate_catches_unclosed_sequence_blocks():
    # A real deliverable produced this: an `alt` whose `end` was dropped, which mermaid-cli rejects while
    # the line-by-line bracket checker happily passed it.
    diagram = (
        "sequenceDiagram\n"
        "    Broker->>Portal: Submit claim\n"
        "    alt Valid claim\n"
        "        Portal->>API: Validate\n"
        "    else Invalid\n"
        "        Portal->>Broker: Reject\n"
    )
    report = validate_mermaid(diagram)
    assert not report.ok, "an unclosed alt block must be an error, not a warning"
    assert any("no matching 'end'" in error for error in report.errors), report.errors


def test_close_open_blocks_repairs_it_without_touching_balanced_diagrams():
    balanced = "sequenceDiagram\n    A->>B: hi\n    alt yes\n        A->>B: ok\n    end\n"
    assert close_open_blocks(balanced) == clean_mermaid(balanced)

    broken = "sequenceDiagram\n    A->>B: hi\n    alt yes\n        A->>B: ok\n"
    repaired = close_open_blocks(broken)
    assert validate_mermaid(repaired).ok, validate_mermaid(repaired).errors
    assert repaired.endswith("end")


def test_close_open_blocks_leaves_stray_end_to_the_model():
    # Appending more `end`s cannot fix an extra one; guessing here would make the diagram worse.
    diagram = "sequenceDiagram\n    A->>B: hi\n    end\n"
    assert close_open_blocks(diagram).count("end") == 1


def test_clean_mermaid_strips_fences_and_comments():
    cleaned = clean_mermaid("```mermaid\n%% generated\nflowchart TD\nA[x] --> B[y]\n```")
    assert cleaned.startswith("flowchart TD") and "%%" not in cleaned


# --------------------------------------------------------------------------- linter


def test_the_markdown_carries_the_diagram_source_under_the_diagram_heading():
    state = _state_with_sections()
    state.diagrams = [
        {
            "title": "Claim submission",
            "code": 'flowchart TD\n  A["Broker submits claim"] --> B{"Valid?"}',
            "notes": "Claim submission.",
        },
        {
            "title": "Claim review",
            "code": 'flowchart TD\n  C["Broker submits claim"] --> D["Rejection notice"]',
            "notes": "Claim review.",
        },
    ]
    body = render_process_flow(state)
    assert body.count("```mermaid") == 2, body
    assert "Broker submits claim" in body, body
    assert "### 7.2 Process Diagram" in number_subsections(body, 7), number_subsections(body, 7)


def test_open_questions_are_numbered_without_repeating_a_gap():
    state = _state_with_sections()
    ask = lambda text: state.ledger.append(  # noqa: E731 - the same gap arrives from three places
        LedgerItem(id=f"Q{len(state.ledger) + 1}", kind="open_question", title=text, body=text)
    )
    ask(
        "Will the portal replace email for claim submission and tracking only, or also "
        "replace manual review and payment steps?"
    )
    ask(
        "For scope, does the portal replace email for submission/tracking only, or also "
        "replace manual review and payment execution?"
    )
    ask("What is the expected monthly claim volume?")

    rendered = render_open_questions(state)
    lines = [line for line in rendered.splitlines() if line.strip()]
    assert len(lines) == 2, rendered
    assert lines[0].startswith("1. ") and lines[1].startswith("2. "), rendered
    assert "monthly claim volume" in rendered, rendered


def test_a_stored_shortfall_row_is_recounted_against_the_ledger_that_ships():
    """Section 14 is written mid-run and printed at delivery, and the register keeps growing in between.

    A live leg shipped "We captured 22 functional requirements; the target is 25" in the same document that printed
    39 functional ids, and "1 reporting (KPI) requirements; the target is 5" beside 12 KPI rows. The floor in the
    sentence is trusted; the captured count is re-derived from the ledger the deliverable is built from.
    """
    state = _state_with_sections()
    state.ledger.append(
        LedgerItem(
            id="OPEN-001",
            kind="open_question",
            title="functional shortfall",
            body="We captured 22 functional requirements; the target is 25. Which functional requirements are still missing?",
        )
    )
    state.ledger.append(
        LedgerItem(
            id="OPEN-002",
            kind="open_question",
            title="kpi shortfall",
            body="We captured 1 reporting (KPI) requirements; the target is 5. Which reporting (KPI) requirements are still missing?",
        )
    )
    for index in range(1, 9):
        state.ledger.append(
            LedgerItem(
                id=f"FR-{index:03d}",
                kind="requirement",
                title=f"Requirement {index}",
                body="The system shall do the agreed thing.",
                category=RequirementCategory.FUNCTIONAL,
            )
        )
    for index in range(1, 7):
        state.ledger.append(
            LedgerItem(
                id=f"KPI-{index:03d}",
                kind="requirement",
                title=f"Metric {index}",
                body="The system shall report the agreed number.",
                category=RequirementCategory.REPORTING,
            )
        )

    body = render_open_questions(state)
    assert "captured 22" not in body, body
    assert "We captured 8 functional requirements; the target is 25." in body, body
    #: Six metric rows against a floor of five is not a gap the sponsor should be told about.
    assert "reporting (KPI)" not in body, body


def _state_with_sections(**sections) -> SessionState:
    state = SessionState(session_id="s-1", brief="brief text here")
    for section_id, body in sections.items():
        state.sections[section_id] = body
    return state


def test_lint_reports_missing_and_thin_sections():
    state = _state_with_sections(introduction="short", scope="x" * 500)
    findings = lint_spec(state, min_functional_requirements=1)

    codes = {finding.code for finding in findings}
    assert "missing_section" in codes
    assert any(f.section_id == "introduction" for f in findings if f.code == "thin_section")


def test_lint_requires_traceability_and_acceptance_criteria():
    state = _state_with_sections()
    item = LedgerItem(
        id="FR-001",
        kind="requirement",
        title="Submit claim",
        body="The system shall submit claims.",
        category=RequirementCategory.FUNCTIONAL,
        priority=None,
    )
    item.priority = None
    state.ledger.append(item)
    from ba_agent.schemas import Priority

    # A row the document never prints anywhere — no capability table, no quality-attribute register, no prose —
    # is what this finding is for. (A data row that names a quality attribute — "audit log", for instance — now
    # reaches the section 4 register, so it cannot be the example here.)
    state.ledger.append(
        LedgerItem(
            id="DAT-900",
            kind="requirement",
            title="Vendor price file format",
            body="The system shall ingest the vendor price file supplied each quarter.",
            category=RequirementCategory.DATA,
            priority=Priority.SHOULD,
        )
    )
    findings = lint_spec(state, min_functional_requirements=1)
    finding = next((f for f in findings if f.code == "untraceable_requirements"), None)
    assert finding is not None, [f.code for f in findings]
    assert "DAT-900" in finding.message, finding.message


def test_lint_can_measure_the_document_the_current_ledger_would_produce():
    """A review round that appends a row must not be judged against the document the draft phase assembled.

    `state.spec_markdown` is the text assembled before the review round ran, and the review step adds requirements of
    its own: on the live session that is how `NFR-034`, `NFR-036` and `DAT-035` arrived. Measuring the stored text
    reports those rows as unreferenced even though a fresh assembly of the same ledger places them in a register,
    so the review step passes the document it is about to ship.
    """
    state = _state_with_sections()
    state.ledger.append(
        LedgerItem(
            id="INT-050",
            kind="requirement",
            title="Adjuster portal single sign-on",
            body="The system shall sign adjusters into the adjuster portal with the broker's policy system identity.",
            category=RequirementCategory.INTEGRATION,
            priority=None,
        )
    )
    state.spec_markdown = "# Functional specification\n\nThe policy system integration is pending.\n"

    stale = {finding.code for finding in lint_spec(state)}
    fresh = {finding.code for finding in lint_spec(state, document=assemble_spec(state))}

    assert "untraceable_requirements" in stale, stale
    assert "untraceable_requirements" not in fresh, fresh


def test_a_drafted_table_gets_the_separator_row_it_forgot_to_write():
    """The live run ba-20261124-034407-e66bfd printed `| ID | Requirement |` at the reader as plain text.

    A header row with no `|---|` row under it is a paragraph, not a table, so nothing downstream parses it.
    The assembler owns structure and inserts the row; pipes inside a sentence or a code fence are content and
    are left alone, because a Mermaid label legitimately contains pipes.
    """
    broken = "| ID | Requirement | Target |\n| KPI-001 | First response | under 30 min |\n"

    assert table_headers_without_separator(broken) == ["| ID | Requirement | Target |"]
    repaired = ensure_table_separators(broken)
    assert "| --- | --- | --- |" in repaired
    assert table_headers_without_separator(repaired) == []

    assert ensure_table_separators("Coverage is A | B | C today.\n") == "Coverage is A | B | C today.\n"
    fenced = "```mermaid\nflowchart TD\nA --> B\n```\n"
    assert ensure_table_separators(fenced) == fenced


def test_lint_names_a_table_header_that_arrives_without_its_separator_row():
    """The same shape the assembler repairs is reportable, so a review round can see what was repaired."""
    state = _state_with_sections()
    broken_doc = assemble_spec(state) + "\n| ID | Requirement | Target |\n| KPI-009 | example | example |\n"

    broken_codes = {finding.code for finding in lint_spec(state, document=broken_doc)}
    shipped_codes = {finding.code for finding in lint_spec(state, document=assemble_spec(state))}

    assert "malformed_markdown_table" in broken_codes, broken_codes
    assert "malformed_markdown_table" not in shipped_codes, shipped_codes


def test_a_drafted_quality_subsection_still_registers_the_rows_it_omitted():
    """Section 4 keeps a written subsection's prose, but registers the rows its topic covers underneath.

    The live run wrote all five quality-attribute subsections and mentioned none of `NFR-034` (session inactivity
    timeout), `NFR-036` (broker user population capacity) or `DAT-035` (claim state change audit log); those rows
    reached the deliverable only through the acceptance summary and the appendix, while the prose looked complete.
    A drafted subsection may add to the register, not swallow a row.
    """
    state = _state_with_sections(
        quality="### Security and Compliance\n\n"
        "Sessions expire after a period of inactivity configured by the deployment team.\n",
    )
    for row_id, category, title, body in (
        ("NFR-034", "non_functional", "Session inactivity timeout", "The system shall end an inactive session."),
        (
            "NFR-036",
            "non_functional",
            "Broker user population capacity",
            "The system shall serve the broker population.",
        ),
        (
            "DAT-035",
            "data",
            "Claim state change audit log",
            "The system shall write an audit entry per claim state change.",
        ),
    ):
        state.ledger.append(
            LedgerItem(
                id=row_id,
                kind="requirement",
                title=title,
                body=body,
                category=RequirementCategory(category),
                priority=None,
            )
        )

    body = number_subsections(ensure_nfr_subsections(state.sections["quality"], state), 4)

    assert "Sessions expire after a period of inactivity" in body, body
    for row_id in ("NFR-034", "NFR-036", "DAT-035"):
        assert f"| {row_id} |" in body, (row_id, body)
    assert sum(1 for line in body.splitlines() if line.startswith("### ")) == 5, body


def test_a_row_the_assembler_prints_with_its_id_is_not_reported_untraceable():
    """The live run named eleven "uncited" rows; all eleven were printed with their ids in 10.2 and 10.3.

    Traceability was measured on `resolved_section_body`, the section as the writer left it, before the assembler
    inserts the ledger-generated registers inside that section. The check failed on a document that names the row.
    """
    from ba_agent.schemas import Priority

    state = _state_with_sections(kpis="How the product is measured.\n" + "k" * 200)
    state.ledger.append(
        LedgerItem(
            id="REP-050",
            kind="requirement",
            title="Monthly claims by status report",
            body="The system shall produce a monthly report of claims by status.",
            category=RequirementCategory.REPORTING,
            priority=Priority.SHOULD,
        )
    )

    doc = assemble_spec(state)
    assert "REP-050" in doc, doc
    finding = next(
        (f for f in lint_spec(state, min_functional_requirements=1) if f.code == "untraceable_requirements"), None
    )
    assert finding is None or "REP-050" not in finding.message, finding.message


def test_deterministic_gaps_detect_missing_structure():
    state = SessionState(session_id="s-2", brief="brief")
    gaps = deterministic_gaps(state)
    assert gaps, "an empty ledger must produce clarification questions"

    for index in range(6):
        state.ledger.append(
            LedgerItem(
                id=f"FR-{index:03d}",
                kind="requirement",
                title=f"Cap {index}",
                body="The system shall do something useful and measurable with acceptance.",
                category=RequirementCategory.FUNCTIONAL,
            )
        )
    state.ledger.append(
        LedgerItem(
            id="NFR-900",
            kind="requirement",
            title="Performance",
            body="Response time under 2 seconds at peak load.",
            category=RequirementCategory.NON_FUNCTIONAL,
        )
    )
    state.ledger.append(LedgerItem(id="D-1", kind="decision", body="We will use the existing SSO."))
    state.summary = None
    assert isinstance(deterministic_gaps(state), list)


def test_assemble_spec_owns_heading_levels():
    state = _state_with_sections(introduction="# Not allowed\n## Nor this\ntext " + "y" * 300)
    document = assemble_spec(state)

    assert "\n### 1.1 Not allowed" in document
    assert "\n### 1.2 Nor this" in document
    assert "\n# Not allowed" not in document


def test_assemble_numbers_subsections_but_leaves_entity_ids():
    state = _state_with_sections(scope="### In Scope\n" + "s" * 250 + "\n### 9. Out of Scope\n" + "o" * 250)
    document = assemble_spec(state)
    assert "### 2.1 In Scope" in document, document
    assert "### 2.2 Out of Scope" in document, document
    assert "### 9. Out of Scope" not in document, "the model's stale number must be stripped and renumbered"

    state2 = _state_with_sections(use_cases="### UC-01 Login\n" + "u" * 600)
    document2 = assemble_spec(state2)
    assert "### UC-01 Login" in document2, "use-case ids must not be renumbered"
    assert "### 8.1 UC-01" not in document2, document2


#: The section spine the deliverable must carry (AutoGen parity, items 5, 7, 8, 13, 17).
PARITY_SECTIONS = (
    "## 1. Introduction",
    "## 2. Scope",
    "## 3. Functional Requirements",
    "## 4. Non-Functional Requirements",
    "## 5. User Roles & Personas",
    "## 6. Assumptions & Constraints",
    "## 7. End-to-End Process Flow and Process Diagram",
    "## 8. Use Cases and User Stories",
    "## 9. User Stories by Role",
    "## 10. KPIs, Success Metrics, and Reporting Cadence",
    "## 11. Integrations and External Systems",
    "## 12. Acceptance Criteria Summary",
    "## 13. Glossary",
    "## 14. Open Questions & Gaps",
    "## Appendix A — Requirements Traceability",
)


def test_assembled_document_carries_the_parity_sections():
    state = _state_with_sections(
        introduction="### Background\n" + "i" * 250,
        scope="### In Scope\n" + "s" * 250 + "\n### Out of Scope\n" + "o" * 250,
        functional_requirements="### Booking\n" + "f" * 450,
        non_functional_requirements="### Performance\n" + "n" * 250,
        roles_personas="### Staff\n" + "r" * 200,
        assumptions_constraints="### Assumptions\n" + "a" * 250,
        kpis="| KPI | Definition | Target |\n|---|---|---|\n| Orders | Count | 100 |\n" + "k" * 200,
        integrations="### POS API\n" + "t" * 250,
    )
    state.sections["use_cases"] = "### UC-01 · Submit claim\n" + "u" * 600
    state.sections["glossary"] = "### Business terms\n- **Claim** — a request for reimbursement.\n" + "g" * 200

    document = assemble_spec(state)
    for heading in PARITY_SECTIONS:
        assert heading in document, f"missing {heading!r} in\n{document}"
    assert "7. Risks & Dependencies" not in document, "risks live in §6.4 now, not a section of their own"
    assert "### 2.1 In Scope" in document, document
    assert "### 2.2 Out of Scope" in document, document
    assert "### 2.4 Platforms and Systems" in document, document
    assert "### 2.5 Key Business Objectives" in document, document
    assert "### 7.1 Process Flow Narrative" in document, document
    assert "### 7.2 Process Diagram" in document, document
    assert "### 7.3 Swimlane Summary" in document, document
    assert "### 7.4 Canonical Status Model" in document, document
    for heading in (
        "### 10.1 Core KPIs",
        "### 10.2 Reporting Cadence",
        "### 10.3 Dashboard Requirements",
        "### 11.2 Integration Summary",
        "### 11.3 Integration Dependencies",
    ):
        assert heading in document, document
    assert "### UC-01 · Submit claim" in document, "use-case headings stay unnumbered"
    assert "### Business terms" in document, "glossary groups stay unnumbered"


def test_scope_gets_a_deterministic_platforms_and_systems_subsection():
    state = _state_with_sections(scope="### In Scope\n" + "s" * 250)
    state.ledger.append(
        LedgerItem(
            id="INT-001",
            kind="requirement",
            title="Stripe card payment processing",
            body="The system shall take card payments through Stripe.",
            category=RequirementCategory.INTEGRATION,
        )
    )
    document = assemble_spec(state)
    assert "### 2.4 Platforms and Systems" in document, document
    assert "Stripe card payment processing" in document, document

    # A model that already wrote the subsection must not be doubled.
    written_state = _state_with_sections(
        scope="### In Scope\n" + "s" * 250 + "\n### Platforms and Systems\niOS and Android apps.\n"
    )
    written_state.ledger = list(state.ledger)
    written_doc = assemble_spec(written_state)
    assert written_doc.count("### 2.4 Platforms and Systems") == 1, written_doc
    assert "iOS and Android apps." in written_doc


def test_user_stories_are_regrouped_into_one_table_per_role():
    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Main flow:**\n1. Broker uploads documents\n\n"
            "### User Stories\n"
            "- **US-01** As a broker, I want to upload attachments.\n"
            "    Acceptance: Given valid files, when submitting, then the claim is registered\n"
            "- **US-02** As an admin, I want a correction audit trail.\n"
        )
    )
    body = resolved_section_body(state, "user_stories")
    assert "### Broker" in body and "### Admin" in body, body
    assert (
        "| US-01 | As a broker, I want to upload attachments. | Given valid files, when submitting, then the claim is registered |"
        in body
    ), body
    #: A story with no acceptance criteria is named as a gap in words, not with an internal sentinel.
    assert f"| US-02 | As an admin, I want a correction audit trail. | {MISSING_ACCEPTANCE} |" in body, body

    document = assemble_spec(state)
    assert "### 9.1 Broker" not in document, "role headings stay plain, like the reference deliverable"


def test_acceptance_summary_lists_the_demonstrable_outcomes():
    from ba_agent.schemas import PlanResult

    state = SessionState(session_id="s-3", brief="b", title="Portal")
    state.plan = PlanResult(project_name="Claims Portal", subjects=[])
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim online",
            body="The system shall let a broker submit a claim.",
            category=RequirementCategory.FUNCTIONAL,
            acceptance=["A claim with 5 PDFs uploads in under 10 seconds"],
        )
    )
    body = resolved_section_body(state, "acceptance_summary")
    assert body.startswith("The Claims Portal build is considered complete when"), body
    assert "1. FR-001 — Submit claim online: A claim with 5 PDFs uploads in under 10 seconds" in body, body


def test_section_3_renders_one_table_per_capability_group():
    from ba_agent.schemas import Priority

    state = _state_with_sections(functional_requirements="Requirements are grouped by capability.\n" + "f" * 420)
    for index, (subject, priority) in enumerate(
        [("Booking", Priority.MUST), ("Notifications", Priority.SHOULD)], start=1
    ):
        state.ledger.append(
            LedgerItem(
                id=f"FR-00{index}",
                kind="requirement",
                title=f"Capability {index}",
                body=f"The system shall do capability number {index}.",
                category=RequirementCategory.FUNCTIONAL,
                priority=priority,
                subject=subject,
            )
        )

    document = assemble_spec(state)
    assert "### 3.1 Booking" in document and "### 3.2 Notifications" in document, document
    assert document.count("| ID | Requirement | Priority |") == 2, document
    assert "| FR-001 | The system shall do capability number 1. | Must Have |" in document, document
    assert "| FR-002 | The system shall do capability number 2. | Should Have |" in document, document


def test_a_source_artifact_subject_does_not_become_a_capability_heading():
    state = _state_with_sections(functional_requirements="Framing paragraph for the register.\n" + "f" * 420)
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim",
            body="The system shall accept claims.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Transcript",
        )
    )
    document = assemble_spec(state)
    assert "### 3.1 Requirements" in document, document
    assert "### 3.1 Transcript" not in document, document


def test_constraints_and_risk_register_render_as_tables():
    state = _state_with_sections(assumptions_constraints="These limits shape v1.\n" + "a" * 250)
    state.ledger.extend(
        [
            LedgerItem(
                id="CONSTRAINT-1",
                kind="constraint",
                body="Budget is fixed at $18,000.",
                constraint_type="Budget",
                impact="v1 must stay lightweight.",
                source_q=3,
            ),
            LedgerItem(
                id="RISK-1",
                kind="risk",
                body="POS outage affects pricing",
                impact="Incorrect or stale prices displayed",
                severity="High",
            ),
        ]
    )

    document = assemble_spec(state)
    assert "### 6.2 Constraints" in document, document
    assert "| Constraint | Type | Impact | Source |" in document, document
    assert "| Budget is fixed at $18,000. | Budget | v1 must stay lightweight. | Q3 |" in document, document
    assert "### 6.4 Risks and Mitigations" in document, document
    assert "| RISK-1 | POS outage affects pricing | Incorrect or stale prices displayed | High |" in document, document


def test_merge_triage_stores_risk_severity_and_constraint_rows():
    from ba_agent.roles.analysis import merge_triage
    from ba_agent.schemas import ConstraintDraft, RiskDraft, TriageResult

    result = TriageResult(
        risks=[
            RiskDraft.model_validate(
                {"risk": "POS outage affects pricing", "impact": "Stale prices displayed", "severity": "high"}
            )
        ],
        constraints=[ConstraintDraft(constraint="Budget is fixed at $18,000", type="budget", impact="v1 stays light")],
    )
    state = SessionState(session_id="s-r1", brief="brief")
    added = merge_triage(state, result, subject_name="Operations", q_index=4)

    risk = next(item for item in added if item.kind == "risk")
    assert (risk.severity, risk.impact) == ("High", "Stale prices displayed"), risk
    constraint = next(item for item in added if item.kind == "constraint")
    assert constraint.constraint_type == "Budget" and constraint.source_q == 4, constraint


def test_a_restated_requirement_refines_the_row_it_repeats_instead_of_joining_the_ledger():
    """A later subject that re-asks a covered requirement grows the existing row; it does not create a twin.

    The live ledger carried `Policy number validation on claim open` as INT-014 (subject: Data & Integrations) and
    `Policy number validation on claim open via REST` as INT-021 (subject: Policy-system integration failure
    handling). The bodies were rephrased around the same verb — *validate against the REST API* versus *call the
    system over REST* — so the body comparison let the pair through, and the client read the same integration rule
    twice. The restatement's title and acceptance criteria are the useful part, so they fold into the first row.
    """
    from ba_agent.roles.analysis import merge_triage
    from ba_agent.schemas import RequirementDraft, TriageResult

    state = SessionState(session_id="s-fold", brief="brief")
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Policy number validation on claim open",
                    description="The system shall validate the broker's policy number against the existing "
                    "policy system REST API when a claim is opened.",
                    category=RequirementCategory.INTEGRATION,
                    acceptance_criteria=["Opening a claim triggers a policy-system REST API validation call."],
                )
            ]
        ),
        subject_name="Data & Integrations",
        q_index=7,
    )
    added = merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Policy number validation on claim open via REST",
                    description="The system shall call the existing policy system over REST to validate the "
                    "broker's policy number when a claim is opened.",
                    category=RequirementCategory.INTEGRATION,
                    acceptance_criteria=[
                        "Opening a claim triggers a REST policy-number validation request to the existing policy "
                        "system."
                    ],
                )
            ]
        ),
        subject_name="Policy-system integration failure handling",
        q_index=14,
    )

    rows = state.requirements()
    assert len(rows) == 1, [row.as_line() for row in rows]
    assert added == [], added
    assert rows[0].title == "Policy number validation on claim open via REST", rows[0]
    assert len(rows[0].acceptance) == 2, rows[0]


def test_the_same_rule_recorded_under_two_categories_stays_two_rows():
    """The title guard is scoped to one category: a rate limit belongs in the integration and the quality register."""
    from ba_agent.roles.analysis import merge_triage
    from ba_agent.schemas import RequirementDraft, TriageResult

    state = SessionState(session_id="s-two-cats", brief="brief")
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Policy API rate limit compliance",
                    description="The system shall keep its request rate to the policy API within the published cap.",
                    category=RequirementCategory.NON_FUNCTIONAL,
                    acceptance_criteria=["Measured request rate never exceeds the published cap."],
                )
            ]
        ),
        subject_name="Non-functional targets",
        q_index=8,
    )
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Policy API rate limit compliance at 10 rps",
                    description="Requests to the policy API are throttled client-side to a sustained 10 requests "
                    "per second per client.",
                    category=RequirementCategory.INTEGRATION,
                    acceptance_criteria=["A client never sends more than 10 policy API requests per second."],
                )
            ]
        ),
        subject_name="Data & Integrations",
        q_index=9,
    )

    rows = state.requirements()
    assert len(rows) == 2, [row.as_line() for row in rows]
    assert {getattr(row.category, "value", None) for row in rows} == {"non_functional", "integration"}, rows


def test_triage_still_accepts_risks_written_as_plain_strings():
    from ba_agent.schemas import TriageResult

    result = TriageResult.model_validate({"risks": ["POS may rate-limit"], "constraints": ["$18,000 budget cap"]})
    assert result.risks[0].risk == "POS may rate-limit"
    assert result.risks[0].severity == "Medium"
    assert result.constraints[0].constraint == "$18,000 budget cap"


def test_use_cases_get_acceptance_criteria_from_the_ledger():
    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Main flow:**\n1. Broker uploads files covering FR-001\n\n"
            # No acceptance line and no requirement id: the ledger cannot fill this one.
            "### UC-03 · Cancel claim\n**Main flow:**\n1. Sponsor cancels the claim\n\n"
            "### UC-02 · Approve claim\n**Main flow:**\n1. Manager approves\n"
            "**Acceptance criteria:** Given a pending claim, when approved, then it is closed\n"
        )
    )
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim",
            body="The system shall accept claim uploads.",
            category=RequirementCategory.FUNCTIONAL,
            acceptance=["Under 10 seconds"],
        )
    )

    document = assemble_spec(state)
    assert "**Acceptance criteria:** FR-001: Under 10 seconds" in document, document
    assert document.count("**Acceptance criteria:**") == 3, document

    # The unfilled case used to print `**Acceptance criteria:** TBD — state the Given/When/Then conditions…`:
    # a label with a placeholder behind it, which the reference document forbids and a reviewer cannot act on.
    section_8 = document.split("### UC-03 · Cancel claim")[1].split("### UC-02")[0]
    assert "TBD" not in section_8, section_8
    assert "_Not captured — no ledger row this use case references states acceptance criteria" in section_8, section_8

    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=1)}
    assert "uc_acceptance" in codes, codes
    # UC-03 is filled with the absence statement, so the label exists and the old rule is silent about it.
    # This is the rule that keeps that fill honest: a named use case still owes its provable outcome.
    uc_hits = [f for f in lint_spec(state, min_functional_requirements=1) if f.code == "uc_acceptance_uncaptured"]
    assert len(uc_hits) == 1, uc_hits
    assert "UC-03" in uc_hits[0].message, uc_hits[0]
    assert uc_hits[0].kind == "user", uc_hits[0]


def test_no_heading_is_glued_to_the_line_above_it():
    """Every generated subsection keeps a blank line before it.

    The ensure_* passes join blocks with newlines, and a heading written on the line after a paragraph is
    legal Markdown but reads as a run-on in the raw file and in the sidebar's excerpt previews.
    """
    state = _state_with_sections(
        scope="Scope framing paragraph.\n" + "s" * 250,
        functional_requirements="Register framing paragraph.\n" + "f" * 450,
        non_functional_requirements="Quality framing paragraph.\n" + "n" * 250,
        assumptions_constraints="Boundary framing paragraph.\n" + "a" * 250,
    )
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim",
            body="The system shall accept claims.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Claims",
        )
    )
    document = assemble_spec(state)

    glued, in_fence = [], False
    lines = document.splitlines()
    for index, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not re.match(r"^#{2,4}\s", line):
            continue
        if index and lines[index - 1].strip():
            glued.append(f"{lines[index - 1][-40:]!r} -> {line!r}")
    assert not glued, "\n".join(glued)


def test_section_5_gets_a_persona_per_role_and_the_reference_summary_table():
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(roles_personas="Framing paragraph about who uses the portal.\n" + "r" * 200)
    state.summary = SummaryDoc(
        project_name="Claims Portal",
        stakeholders=[
            "Broker — submits claims without rekeying",
            "Case handler — triages claims and requests evidence",
        ],
    )
    state.ledger.extend(
        [
            LedgerItem(
                id="FR-001",
                kind="requirement",
                title="Submit claim",
                body="The system shall let a broker submit a claim with attachments.",
                category=RequirementCategory.FUNCTIONAL,
                subject="Broker",
            ),
            LedgerItem(
                id="DEC-001",
                kind="decision",
                title="Handler permissions",
                body="A case handler may request evidence but may not change the claim amount.",
            ),
        ]
    )

    body = ensure_role_personas(state.sections["roles_personas"], state)
    numbered = number_subsections(body, 5)
    assert "### 5.1 Broker Persona" in numbered, numbered
    assert "### 5.2 Case handler Persona" in numbered, numbered
    assert "### 5.4 Role Summary Table" in numbered, numbered
    assert "| Role | Primary Responsibility | Access Scope | Key Actions |" in numbered, numbered
    assert "**Persona:** submits claims without rekeying" in body, body
    assert "- The system shall let a broker submit a claim with attachments." in body, body
    assert "may request evidence but may not change the claim amount" in body, body
    # The case handler has no requirement of its own, so its capability gap is stated, not hidden.
    assert "no capability was captured for the Case handler role" in body, body
    # Each role keeps its own row: the handler's permission must not leak into the broker's access scope.
    broker_row = next(line for line in body.splitlines() if line.startswith("| Broker |"))
    assert "case handler" not in broker_row, broker_row

    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=1)}
    assert "role_personas" in codes, codes


def test_a_wall_of_permission_bullets_becomes_an_action_by_role_matrix():
    """22 boundaries for one role read as a wall; the matrix is the same facts as a grid a sponsor can sign."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(roles_personas="Framing paragraph about who uses the portal.\n" + "r" * 220)
    state.summary = SummaryDoc(
        project_name="Claims Portal",
        stakeholders=["Manager — runs the intake desk", "Broker — submits claims"],
    )
    state.ledger.extend(
        [
            LedgerItem(
                id=f"DEC-{index:03d}",
                kind="decision",
                title=f"Manager boundary {index}",
                body=f"A manager may perform intake task number {index} on a claim.",
            )
            for index in range(1, 23)
        ]
    )

    body = ensure_role_personas(state.sections["roles_personas"], state)
    manager_block = body.split("### Manager Persona")[1].split("### Broker Persona")[0]
    # The persona keeps a preview, not the whole wall, and says where the rest went.
    assert manager_block.count("\n- ") == 4, manager_block  # three bullets plus the pointer to the matrix
    assert "19 more permission(s) the ledger records for this role" in manager_block, manager_block

    matrix = body.split("### Permission Matrix")[1].split("### Role Summary Table")[0]
    assert matrix.count("\n| ") >= 22 + 2, matrix  # header, separator, one row per action
    assert "| Action | Manager | Broker |" in matrix, matrix
    action_rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in matrix.splitlines()
        if line.lower().startswith("| a manager")
    ]
    assert len(action_rows) == 22, matrix
    assert {row[1] for row in action_rows} == {"may"}, action_rows  # the manager may do every one it owns
    assert {row[2] for row in action_rows} == {"—"}, action_rows  # the broker's pairing is unevidenced
    # A dash is missing evidence, never a denial the agent invented on the sponsor's behalf.
    assert "missing evidence, not a prohibition" in matrix, matrix


def test_a_permission_matrix_cites_its_evidence_and_counts_its_coverage():
    """Each cell's evidence is re-openable: footnote carries register ids, and spec_stats carries the tally."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(roles_personas="Framing paragraph about the people involved.\n" + "r" * 220)
    state.summary = SummaryDoc(
        project_name="Claims Portal",
        stakeholders=["Broker — submits claims", "Manager — approves exceptions"],
    )
    state.ledger.extend(
        [
            LedgerItem(
                id="FR-004",
                kind="requirement",
                title="Intake",
                body="The broker shall submit a claim with attachments.",
                category=RequirementCategory.FUNCTIONAL,
                subject="Broker",
            ),
            LedgerItem(
                id="DEC-001",
                kind="decision",
                title="Broker boundary",
                body="Brokers may request evidence but may not change the claim amount.",
            ),
        ]
    )
    body = ensure_role_personas(state.sections["roles_personas"], state)
    matrix = body.split("### Permission Matrix")[1].split("### Role Summary Table")[0]
    # Footnote carries the register ids - no action printed without its evidence.
    assert "FR-004" in matrix, matrix
    assert "DEC-001" in matrix, matrix
    assert "*Evidence*" in matrix, matrix
    assert "Actions recorded:" in matrix, matrix
    assert "Broker" in matrix and "Manager" in matrix, matrix
    stats = spec_stats(state)
    matrix_stats = stats["permission_matrix"]
    assert matrix_stats["actions"] >= 2, matrix_stats
    assert matrix_stats["roles"]["Broker"]["covered"] >= 2, matrix_stats
    assert set(matrix_stats["uncovered_roles"]) <= {"Manager"}, matrix_stats


def test_a_compact_action_label_cuts_at_a_word_boundary():
    """The matrix never prints an action truncated mid-word."""
    from ba_agent.spec import _compact_action

    long_label = (
        "The broker shall submit a claim with supporting attachments and every required document in one pass "
        "without requiring a second re-check of the file set"
    )
    compact = _compact_action(long_label)
    assert len(compact) <= 82, compact  # 80 + ellipsis + space
    assert compact.endswith(" …") or compact.endswith("…"), compact
    # The cut happens at a word boundary: the visible base is a prefix of the original, whole words only.
    base = compact.removesuffix(" …").removesuffix("…").rstrip()
    assert long_label.startswith(base), (base, long_label)
    assert not base.endswith("…"), base
    assert _compact_action("Approve exception") == "Approve exception"


def test_a_drafted_persona_survives_under_the_canonical_heading():
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        roles_personas="Framing.\n"
        + "r" * 200
        + "\n\n### Customer\n**Frequency:** weekly. Books and tracks her own orders only.\n"
    )
    state.summary = SummaryDoc(project_name="Portal", stakeholders=["Customer — books and tracks orders"])
    body = ensure_role_personas(state.sections["roles_personas"], state)
    assert "### Customer Persona" in body, body
    assert body.count("### Customer Persona") == 1, body
    assert "**Frequency:** weekly" in body, body
    assert role_personas_filled(state) == [], role_personas_filled(state)
    assert "### Customer\n" not in body, body
    assert body.count("| Role | Primary Responsibility | Access Scope | Key Actions |") == 1, body


def test_personas_fall_back_to_the_roles_named_in_the_user_stories():
    state = _state_with_sections(
        roles_personas="Framing paragraph about the people involved.\n" + "r" * 200,
        use_cases="### UC-01 · Submit claim\n- **US-01** As a shop clerk, I want to scan a claim ID.\n",
    )
    body = ensure_role_personas(state.sections["roles_personas"], state)
    # The label is the stakeholder's own words with the first letter capitalised, not Title Cased.
    assert "### Shop clerk Persona" in body, body
    assert "### Role Summary Table" in body, body


def test_one_role_spelled_two_ways_in_the_summary_gets_one_persona():
    """`Managers` and `Manager` in the approved summary are one role, not two subsections.

    The live run's summary carried both spellings (and `Internal claims adjusters` beside `On-duty adjuster`),
    so section 5 printed a persona per spelling — two profiles for one group of people, each half-evidenced —
    and the lint finding `role_personas` fired on the pair.
    """
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(roles_personas="Framing paragraph about who uses the portal.\n" + "r" * 200)
    state.summary = SummaryDoc(
        project_name="Claims Portal",
        stakeholders=[
            "Managers — approve exceptions",
            "Manager — sign off refunds",
            "Brokers — submit claims without rekeying",
        ],
    )
    state.ledger.extend(
        [
            LedgerItem(
                id="FR-001",
                kind="requirement",
                title="Approve exception",
                body="The system shall let a manager approve a claim exception.",
                category=RequirementCategory.FUNCTIONAL,
                subject="Manager",
            ),
            LedgerItem(
                id="DEC-001",
                kind="decision",
                title="Refund limit",
                body="Managers may refund up to 500 without finance sign-off.",
            ),
        ]
    )

    body = ensure_role_personas(state.sections["roles_personas"], state)
    numbered = number_subsections(body, 5)
    headings = [line for line in numbered.splitlines() if line.startswith("### ")]
    assert headings == [
        "### 5.1 Managers Persona",
        "### 5.2 Brokers Persona",
        # The action-by-role grid the reference document expects; the bullets under a persona preview it.
        "### 5.3 Permission Matrix",
        "### 5.4 Role Summary Table",
    ], numbered
    # Evidence recorded under the other spelling still reaches the persona that survived.
    assert "- The system shall let a manager approve a claim exception." in body, body
    assert "Managers may refund up to 500 without finance sign-off" in body, body
    assert "| Managers | approve exceptions |" in body, body
    assert "Manager Persona" not in body.replace("Managers Persona", ""), body


def test_a_drafted_heading_that_differs_only_by_plural_is_adopted_not_duplicated():
    """The live run drafted a `Manager` block while the approved summary said `Managers`; section 5 shipped both.

    `_role_matches_heading` compared raw word sets, so "manager" never met "managers": the drafted block counted as
    unclaimed and was relocated as its own persona subsection next to the generated one — six headings for four
    actor groups, and the lint finding `role_personas` stayed open.
    """
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        roles_personas=(
            "Framing paragraph about who uses the portal.\n"
            + "r" * 200
            + "\n\n### Manager\n**Persona:** Internal manager monitoring claims via dashboards.\n\n"
            "**Permissions:**\n- May view only.\n"
        )
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Managers — view read-only dashboards"])

    body = ensure_role_personas(state.sections["roles_personas"], state)
    headings = [line for line in number_subsections(body, 5).splitlines() if line.startswith("### ")]
    assert headings == [
        "### 5.1 Managers Persona",
        "### 5.2 Permission Matrix",
        "### 5.3 Role Summary Table",
    ], headings
    # The drafted content is adopted under the summary's spelling, not dropped.
    assert "Internal manager monitoring claims via dashboards." in body, body
    assert "- May view only." in body, body
    assert role_personas_filled(state) == [], role_personas_filled(state)


def test_a_story_role_takes_the_summary_spelling_instead_of_a_second_table():
    """Section 9 must not undo what section 5 merged: "as a manager" belongs in the Managers table."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Approve exception\n"
            "- **US-01** As a manager, I want to approve an exception in one click.\n"
            "- **US-02** As a Manager, I want the refund amount shown before approving.\n"
        )
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Managers — approve exceptions"])

    body = render_user_stories_by_role(state)
    assert body.count("### Managers") == 1, body
    assert "### Manager\n" not in body, body
    table = body.split("### Managers", 1)[1]
    assert "US-01" in table and "US-02" in table, body


def test_section_7_reads_the_swimlane_lanes_off_its_own_diagram():
    """The swimlane summary is generated from the figure above it, not written by a model (9.1, 7.3)."""
    from ba_agent.spec import swimlane_unattributed_steps

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker submits claim"] --> B{"Claim valid?"}\n'
                '    B -- "yes" --> C["Claim registered"]\n'
                '    B -- "no" --> D["Rejection notice"]\n'
            ),
        }
    ]
    out = render_process_flow(state)
    assert "### Swimlane Summary" in out, out
    assert "| Stage | Actor | System Action | Status |" in out, out
    # The lane comes from the role named in the step, the action from the edge it leads to.
    assert "| Broker submits claim | Broker | Claim valid? (decision) |" in out, out
    # A decision is not an actor's step: it stays TBD rather than guessing whose call it is.
    assert "| Claim valid? — yes | Unattributed | Claim registered |" in out, out
    assert "2 step(s) sit in the `Unattributed` lane" in out, out
    assert swimlane_unattributed_steps(state) == 2


def test_the_pdf_lane_recognises_only_the_exact_disclosure_row():
    """The PDF renderer lifts the swimlane truncation row out of the grid by matching the emitter's shape.

    Matcher and template live in spec.py together so they cannot drift; a near-miss row (a real
    `…` row with content, or an amended note) must stay exactly where it is.
    """
    from ba_agent.spec import is_swimlane_disclosure_row, swimlane_truncation_note

    note = swimlane_truncation_note(27)
    assert note == "_truncated at 25 of 27 steps — see the diagram in section 7.2._"
    assert is_swimlane_disclosure_row(["…", "", "", note])
    # Every row the emitter actually emits is recognised, cell split included.
    emitted_cells = [cell.strip() for cell in f"| … | | | {note} |".strip().strip("|").split("|")]
    assert is_swimlane_disclosure_row(emitted_cells)
    # Near-misses are left alone.
    assert not is_swimlane_disclosure_row(["…", "", "", "_truncated at 25 steps — see the diagram in section 7.2._"])
    assert not is_swimlane_disclosure_row(["…", "Unattributed", "", note])
    assert not is_swimlane_disclosure_row(["…", "", "", note + " (and see the appendix)"])
    assert not is_swimlane_disclosure_row(["…", "", "", note, "fifth cell"])
    assert not is_swimlane_disclosure_row(["FR-001", "", "", note])


def test_a_truncated_swimlane_table_says_how_much_it_dropped():
    """A generated table that stops early owes the reader the total, or the gap is invisible.

    The live leg's section 7 printed "_truncated at 25 steps_" over a process whose steps ran past that, and the
    dropped steps are precisely the ones nobody has an owner for: a reader cannot tell two dropped steps from
    sixteen.
    """
    state = _state_with_sections()
    chain = "\n".join(
        f'    N{index}["Step {index} by the claims clerk"] --> N{index + 1}["Step {index + 1}"]'
        for index in range(1, 32)
    )
    state.diagrams = [{"id": "DIAG-1", "type": "mermaid", "title": "Long flow", "code": f"flowchart TD\n{chain}\n"}]

    out = render_process_flow(state)
    match = re.search(r"_truncated at 25 of (\d+) steps", out)
    assert match, out[:600]
    assert int(match.group(1)) > 25, out
    assert out.count("| Step ") >= 25, out


def test_a_state_diagram_fills_the_status_column_from_its_transitions():
    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Order states",
            "code": "stateDiagram-v2\n    Booked --> CheckedIn: staff checks items in\n",
        }
    ]
    out = render_process_flow(state)
    # In a state diagram the target node *is* the status, and the label on the arrow is the action.
    assert "| Booked | Unattributed | staff checks items in | CheckedIn |" in out, out


def test_a_flow_diagram_declares_the_canonical_status_set_and_excludes_its_gates():
    """Design line 109's Canonical Status Model: the lifecycle is a set of named states, and a condition
    recorded on a step stays a flag. Read off the diagram, so the table cannot disagree with the figure."""

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker submits claim"] --> B{"Claim valid?"}\n'
                '    B -- "yes" --> C["Claim registered"]\n'
                '    B -- "no" --> D["Rejection notice"]\n'
            ),
        }
    ]
    out = render_process_flow(state)
    assert "### Status Model (proposed — derived from the diagram, not yet canonical)" in out, out
    assert "no ledger row states the lifecycle" in out, out
    assert "| Status | Entered from | Exits to |" in out, out
    assert "| Claim registered | Claim valid? | — (terminal) |" in out, out
    assert "| Rejection notice | Claim valid? | — (terminal) |" in out, out
    assert "Flags kept out of the status set: 'Claim valid?'" in out, out
    # The gate may name an entry (informative) but never becomes a row in the set itself.
    from ba_agent.spec import status_model_rows

    assert [row[0] for row in status_model_rows(state)[0]] == ["Claim registered", "Rejection notice"], out


def test_a_recorded_lifecycle_is_printed_and_the_channel_decides_the_heading():
    """Task 1.2 (design D2): the section consumes the model the ledger records, never the adjacency dump.

    Measured basis: the 2026-12-02 final leg recorded its complete lifecycle in FACT-453 (9 states) and
    FACT-454 (11 transitions) on the `simulated` channel, while §7.4 printed 18 rows of diagram adjacency under
    "Canonical". The record drives the table; the channel of the rows decides the heading.
    """
    from ba_agent.schemas import LedgerItem as LI
    from ba_agent.spec import render_process_flow

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker submits claim"] --> B{"Claim valid?"}\n'
                '    B -- "yes" --> C["Claim registered"]\n'
            ),
        }
    ]
    state.ledger.extend(
        [
            LI(
                id="FACT-900",
                kind="fact",
                body="The claim lifecycle has exactly 2 states: Drafted, and Closed.",
                source_channel="human",
            ),
            LI(id="FACT-901", kind="fact", body="Allowed transitions: Drafted -> Closed.", source_channel="human"),
        ]
    )
    out = render_process_flow(state)
    assert "### Canonical Status Model" in out, out
    assert "| Drafted | — (entry point) | Closed |" in out, out
    assert "| Closed | Drafted | — (terminal) |" in out, out
    assert "FACT-900, FACT-901" in out, out
    # The figure is a comparison against the record now, not a second table.
    assert out.count("| Status | Entered from | Exits to |") == 1, out
    assert "figure states the record does not name" in out, out

    # The same rows through the simulated channel: the model is recorded but cannot be called canonical.
    for item in state.ledger:
        if item.id in ("FACT-900", "FACT-901"):
            item.source_channel = "simulated"
    out2 = render_process_flow(state)
    assert "### Status Model (recorded — awaiting human confirmation)" in out2, out2
    assert "no stakeholder has confirmed it" in out2, out2
    assert "### Canonical Status Model" not in out2, out2


def test_a_state_diagram_is_never_demoted_to_proposed():
    """A stateDiagram is the shape a human-delivered model arrives in: its table keeps the canonical heading."""
    from ba_agent.spec import render_process_flow

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim lifecycle",
            "code": "stateDiagram-v2\n    [*] --> Drafted\n    Drafted --> Closed: archive\n    Closed --> [*]\n",
        }
    ]
    out = render_process_flow(state)
    assert "### Canonical Status Model" in out, out
    assert "not yet canonical" not in out, out


def test_wrapped_diagram_labels_reach_prose_as_text_and_not_as_markup():
    """A label the diagrammer wrapped for Mermaid must not print its break inside the document.

    Measured live (`docs/baseline/17-live-oracle-leg-findings.md` §4): 96 occurrences reached readers, 94 of them
    inside table cells and 2 in the sentence that names the excluded status flags. The stripping happens at the
    one point where a diagram is read back into prose, which is what covers the sentence too — it is assembled
    without the table cell sanitizer, so hardening the cells alone would have left it standing.
    """

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker logs in via corporate<br/>SSO with the allowed portal list"] --> B{"Claim valid?"}\n'
                '    B -- "yes<br/>and complete" --> C["Claim registered"]\n'
                '    B -- "no" --> D["Rejection notice"]\n'
            ),
        }
    ]
    out = render_process_flow(state)
    # The fence is the diagram source shown to the reader: it keeps its breaks, by design. Everything outside it
    # is prose, and prose carries none.
    fence = re.search(r"```mermaid.*?```", out, re.S)
    assert fence is not None and fence.group(0).count("<br/>") == 2, out
    outside = out[: fence.start()] + out[fence.end() :]
    assert "<br" not in outside, outside
    assert "Broker logs in via corporate SSO with the allowed portal list" in outside, outside
    assert "yes and complete" in outside, outside
    assert "Flags kept out of the status set: 'Claim valid?'" in outside, outside


def test_a_stored_snapshot_loses_diagram_markup_without_touching_its_fence():
    """A session drafted before the fix must not keep shipping the markup through the snapshot path.

    `write_deliverables` ships `state.spec_markdown` when one exists, so the unwrap also runs there — but only
    outside fenced blocks, because a fence is diagram source the reader is meant to see verbatim.
    """

    from ba_agent.spec import unwrap_markup_in_prose

    md = (
        "| Step | Action |\n"
        "|---|---|\n"
        "| 1 | Broker logs in via corporate<br/>SSO with the allowed portal list |\n"
        "```mermaid\n"
        'flowchart TD\n    A["Broker logs in via corporate<br/>SSO"]\n'
        "```\n"
        "Flags kept out of the status set: 'Broker logs in via corporate<br/>SSO'.\n"
    )
    out = unwrap_markup_in_prose(md)
    assert "corporate SSO with the allowed portal list" in out, out
    assert "corporate SSO'." in out, out  # the sentence, not just the cell
    fence_body = out.split("```mermaid", 1)[1]
    assert fence_body.count("<br/>") == 1, fence_body
    assert out.count("<br/>") == 1, out  # only the fence still holds one


def test_unwrap_label_handles_the_breaks_the_wrapper_never_emits():
    """`_wrap_label` only ever writes `<br/>`, but the labels it splits may already carry other spellings."""

    assert unwrap_label("corporate<br/>SSO") == "corporate SSO"
    assert unwrap_label("corporate<br>SSO") == "corporate SSO"
    assert unwrap_label("corporate<br />SSO") == "corporate SSO"
    assert unwrap_label("a<br/><br/>b") == "a b"  # no double space left behind
    assert unwrap_label("no markup") == "no markup"


def test_diagram_sources_stay_byte_stable_under_the_fix():
    """The figure stacks labels on `<br/>`, so the diagram side must not change at all.

    Pinned counts, not vibes: the three committed diagram sources hold 16 / 35 / 0 line breaks and survive
    `clean_mermaid` byte-for-byte, which is what the renderer is handed.
    """

    from pathlib import Path

    expected = {"tall_flowchart": 16, "wrapped_label_flowchart": 35, "sequence_labels": 0}
    for name, breaks in expected.items():
        src = (Path(__file__).parent / "fixtures" / "diagrams" / f"{name}.mmd").read_text(encoding="utf-8")
        assert src.count("<br/>") == breaks, name
        assert clean_mermaid(src) == src.strip(), name


def test_line_break_markup_is_a_leak_even_when_a_text_layer_splits_the_tag():
    """The PDF text layer breaks the tag itself: 57 literal `<br/>` against 96 actual markups in one live leg."""

    from ba_agent.artifacts.qa import _text_leaks

    assert any("<br" in leak for leak in _text_leaks("Adjuster updates claim<br/>status"))
    # 39 of the 96 markups in that leg's PDF come out as an unterminated `<br/` run plus the next run's `>`,
    # so the split tag is built here without escape sequences: CR and LF straight from the character codes.
    split = "Adjuster updates claim<br/" + chr(13) + chr(10) + ">status using the 11 approved<br/>status values"
    leaks = _text_leaks(split)
    assert any(leak.endswith("x2") for leak in leaks), leaks  # one entry, carrying the count
    assert not any("<br" in leak for leak in _text_leaks("prose that wraps with a plain space"))


def test_a_flowchart_fills_the_status_column_from_its_target_node():
    """The swimlane's fourth column used to be TBD for every non-stateDiagram row, so the reference document's
    State column was empty on the diagram shape the writer actually draws."""

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": 'flowchart TD\n    A["Broker submits claim"] --> C["Claim registered"]\n',
        }
    ]
    out = render_process_flow(state)
    assert "| Broker submits claim | Broker | Claim registered | Claim registered |" in out, out


def test_a_diagram_that_cannot_be_read_says_so_rather_than_printing_an_empty_lane_table():
    state = _state_with_sections()
    state.diagrams = [{"id": "DIAG-1", "type": "mermaid", "title": "Boxes", "code": "graph TD\n"}]
    out = render_process_flow(state)
    assert "### Swimlane Summary" in out, out
    assert "could not be read as steps" in out, out


def test_an_unattributed_step_reaches_the_lint_report():
    state = _state_with_sections()
    state.diagrams = [
        {"id": "DIAG-1", "type": "mermaid", "title": "Flow", "code": "flowchart TD\n    A --> B\n    B --> C\n"}
    ]
    findings = lint_spec(state, min_functional_requirements=0)
    finding = next(f for f in findings if f.code == "swimlane_actors")
    assert "2 step(s)" in finding.message, finding.message
    assert finding.section_id == "process_flow" and finding.kind == "internal"


def test_section_10_gets_the_reference_kpi_subsections_from_the_reporting_rows():
    from ba_agent.schemas import Priority

    state = _state_with_sections(kpis="These are the numbers the sponsor agreed to be judged on.\n" + "k" * 250)
    state.ledger.extend(
        [
            LedgerItem(
                id="FR-090",
                kind="requirement",
                title="Broker dashboard",
                body="The system shall show the broker a dashboard of claim ageing by stage.",
                category=RequirementCategory.FUNCTIONAL,
                priority=Priority.SHOULD,
            ),
            LedgerItem(
                id="REP-001",
                kind="requirement",
                title="Completed orders",
                body="The system shall report orders reaching Collected or Closed status daily.",
                category=RequirementCategory.REPORTING,
                priority=Priority.MUST,
                acceptance=["Baseline captured from day 1 of go-live"],
            ),
            LedgerItem(
                id="REP-002",
                kind="requirement",
                title="On-time readiness",
                body="The admin portal must show the share of orders marked Ready within the promised turnaround.",
                category=RequirementCategory.REPORTING,
                priority=Priority.SHOULD,
                acceptance=["At least 90% weekly"],
            ),
            LedgerItem(
                id="REP-003",
                kind="requirement",
                title="Payment failures",
                body="The system shall count failed payment attempts.",
                category=RequirementCategory.REPORTING,
            ),
        ]
    )

    body = number_subsections(ensure_kpi_subsections(state.sections["kpis"], state), 10)
    for heading in ("### 10.1 Core KPIs", "### 10.2 Reporting Cadence", "### 10.3 Dashboard Requirements"):
        assert heading in body, body
    assert "| ID | Metric | Baseline | Target | How measured | Owner | Cadence | Traces to |" in body, body
    # Section 10's register is keyed by the metric id, never by the requirement ids it measures.
    # R2: the trace column is never a bare hole — a metric no ledger row evidences says so, with the
    # evidence statement, instead of printing a naked TBD the reader cannot act on.
    assert (
        "| REP-001 | Completed orders | TBD | Baseline captured from day 1 of go-live | TBD | TBD | daily | "
        "TBD — see evidence: no ledger row shares two significant words with this metric |" in body
    ), body
    # A metric with no agreed number keeps its row and shows the gap; a wish-list target would be invented.
    assert (
        "| REP-003 | Payment failures | TBD | TBD | TBD | TBD | TBD | "
        "TBD — see evidence: no ledger row shares two significant words with this metric |" in body
    ), body
    assert "**daily**\n\n- REP-001 — Completed orders" in body, body
    assert "REP-002, REP-003 have no stated review rhythm" in body, body
    #: 10.3 used to reprint a metric row that mentions a screen, under the same id 10.1 had already used.
    #: `align_register_rows` keeps the first occurrence of an id and dashes the rest, so the duplicate arrived at the
    #: sponsor as `| — | The admin portal must show ...` - an obligation with no id to look it up by. The commitment
    #: is now pointed at instead: printed once in 10.1, named here.
    # 10.3 is one register: every display obligation, from any family, as a table row whose text leads — a
    # leading KPI id would be a 10.1 repeat and get dashed, so the id is a reference column instead.
    section_103 = body.split("### 10.3 Dashboard Requirements", 1)[1]
    rows_103 = [line for line in section_103.splitlines() if line.startswith("|")]
    assert any(
        "The admin portal must show the share of orders marked Ready" in row and "REP-002" in row for row in rows_103
    ), section_103
    # A metric that only says it will report a number is a tracked number, not a screen to build: the old
    # nine-word matcher pulled every "… report …" metric into 10.3 (113 of 117 in one leg).
    assert not any("REP-001" in row for row in rows_103) and not any("REP-003" in row for row in rows_103), section_103
    #: A display commitment that is not a metric keeps its own row and its own id.
    assert any("The system shall show the broker a dashboard" in row and "FR-090" in row for row in rows_103), (
        section_103
    )

    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=0)}
    assert "kpi_subsections" in codes, codes


def test_a_section_10_with_no_metric_says_the_project_cannot_be_measured_yet():
    state = _state_with_sections(kpis="Framing paragraph about success. " + "k" * 250)
    body = ensure_kpi_subsections(state.sections["kpis"], state)
    for heading in ("### Core KPIs", "### Reporting Cadence", "### Dashboard Requirements"):
        assert heading in body, body
    assert "no success metric (KPI-) was captured" in body, body
    assert kpi_subsections_filled(state) == ["Core KPIs", "Reporting Cadence", "Dashboard Requirements"]


def test_dashboard_requirements_take_only_rows_that_say_a_screen_shows_something():
    """A leg that named most of its KPIs "monthly close report …" printed 113 of 117 metrics as one
    cross-reference sentence, and dragged MFA ("logins"), access-review ("review") and 7-year retention rows
    into the dashboard table. Only a display verb plus a screen object qualifies now.
    """
    state = _state_with_sections(kpis="k" * 250)
    state.ledger.extend(
        [
            # report-content and production rows: tracked numbers, not screens to build.
            LedgerItem(
                id="REP-101",
                kind="requirement",
                title="Monthly close completion rate KPI",
                body="The monthly close report includes blocked reconciliation count.",
                category=RequirementCategory.REPORTING,
            ),
            LedgerItem(
                id="REP-102",
                kind="requirement",
                title="Migration report",
                body="The system shall generate the migration validation report by cutover.",
                category=RequirementCategory.REPORTING,
            ),
            # substring traps of the old matcher: `log` in `logins`, `view` in `review`, `report` in retention.
            LedgerItem(
                id="NFR-101",
                kind="requirement",
                title="MFA",
                body="The system shall require MFA for 100% of logins by 31 December.",
                category=RequirementCategory.NON_FUNCTIONAL,
            ),
            LedgerItem(
                id="NFR-102",
                kind="requirement",
                title="Access reviews",
                body="The system shall perform 12 monthly access reviews by 31 December.",
                category=RequirementCategory.NON_FUNCTIONAL,
            ),
            LedgerItem(
                id="DAT-101",
                kind="requirement",
                title="Retention",
                body="The system shall retain the monthly close report for 7 years after the close date.",
                category=RequirementCategory("data"),
            ),
            # display obligations: must reach 10.3.
            LedgerItem(
                id="REP-103",
                kind="requirement",
                title="Failed restores",
                body="Show 0 failed restores in the monthly close report.",
                category=RequirementCategory.REPORTING,
            ),
            LedgerItem(
                id="FR-101",
                kind="requirement",
                title="Close approval",
                body="The system shall present the monthly close report to the owner for approval.",
                category=RequirementCategory.FUNCTIONAL,
            ),
        ]
    )
    body = ensure_kpi_subsections(state.sections["kpis"], state)
    section_103 = body.split("### Dashboard Requirements", 1)[1]
    rows = [line for line in section_103.splitlines() if line.startswith("|")]
    for row_id in ("REP-101", "REP-102", "NFR-101", "NFR-102", "DAT-101"):
        assert row_id not in section_103, section_103
    # One table, obligation text leading, ids intact - no prose cross-reference, no dashed repeats.
    assert any("Show 0 failed restores in the monthly close report." in row and "REP-103" in row for row in rows), (
        section_103
    )
    assert any(
        "The system shall present the monthly close report to the owner for approval." in row and "FR-101" in row
        for row in rows
    ), section_103


def test_section_11_writes_one_subsection_per_named_system_plus_the_summary():
    from ba_agent.schemas import Priority

    state = _state_with_sections(
        integrations="Every external system this product touches.\n"
        + "i" * 250
        + "\n\n### Stripe notes\nSyncs in near real time.\n"
    )
    state.ledger.extend(
        [
            LedgerItem(
                id="INT-001",
                kind="requirement",
                title="Stripe",
                subject="Stripe",
                body=(
                    "The system shall take card payments through Stripe. Raw card data is never stored. "
                    "If Stripe is unavailable the customer sees a retry prompt and staff see the failure reason. "
                    "Sandbox keys are used until launch."
                ),
                category=RequirementCategory.INTEGRATION,
                priority=Priority.MUST,
                acceptance=["PCI-compliant handling"],
            ),
            LedgerItem(
                id="INT-002",
                kind="requirement",
                title="POS API",
                subject="POS API",
                body="The system shall read prices from the POS API every 15 minutes.",
                category=RequirementCategory.INTEGRATION,
                priority=Priority.MUST,
            ),
        ]
    )

    body = number_subsections(ensure_integration_subsections(state.sections["integrations"], state), 11)
    for heading in (
        "### 11.1 Stripe",
        "### 11.2 POS API",
        "### 11.3 Integration Summary",
        "### 11.4 Integration Dependencies",
    ):
        assert heading in body, body
    # Each field is filled from the sentence that actually covers it — nothing is invented.
    assert "- Failure handling: If Stripe is unavailable the customer sees a retry prompt" in body, body
    assert "- Credential lifecycle: Sandbox keys are used until launch." in body, body
    assert "| Integration | Purpose | Key Behaviour | Priority | Ledger rows |" in body, body
    assert "| Stripe |" in body and "| POS API |" in body, body
    # The summary names the ledger rows behind each system, so a register line traces back to an interview answer.
    assert "| INT-001 |" in body and "| INT-002 |" in body, body
    # The second system was named but never explored: the gap names the three unanswered fields.
    assert (
        "not confirmed for POS API — how the product uses it, what happens when it is unavailable "
        "and how access is granted in test and in production" in body
    ), body
    # The writer's prose about a system lands under that system, not in a stray subsection.
    assert "Syncs in near real time." in body.split("### 11.2")[0], body
    # The register and the dependency list close the section: nothing may be added after them.
    headings = [line for line in body.splitlines() if line.startswith("### ")]
    assert headings[-2:] == ["### 11.3 Integration Summary", "### 11.4 Integration Dependencies"], body
    assert integration_subsections_filled(state) == ["POS API"], integration_subsections_filled(state)

    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=0)}
    assert "integration_subsections" in codes, codes


def _integration_row(item_id: str, title: str, subject: str, body: str) -> LedgerItem:
    from ba_agent.schemas import Priority

    return LedgerItem(
        id=item_id,
        kind="requirement",
        title=title,
        subject=subject,
        body=body,
        category=RequirementCategory.INTEGRATION,
        priority=Priority.MUST,
    )


def test_section_11_names_the_system_the_row_describes_not_the_interview_subject():
    """A heading reading "Users, Roles & Personas" tells a reader nothing about what the product touches.

    The live run's seven integration rows each took their heading from the interview subject, because
    `ensure_integration_subsections` accepted the subject before the sentence that names the system. The system
    has to come out of the row's own words.
    """
    state = _state_with_sections(integrations="Every external system this product touches.\n" + "i" * 250)
    state.ledger.extend(
        [
            _integration_row(
                "INT-010",
                "Broker policy-system sign-in",
                "Users, Roles & Personas",
                "The system shall authenticate brokers using credentials already used for the policy system.",
            ),
            _integration_row(
                "INT-014",
                "Policy number validation on claim open",
                "Data & Integrations",
                "The system shall validate the policy number against the existing policy system REST API.",
            ),
            _integration_row(
                "INT-023",
                "Policy API rate limit compliance at 10 rps",
                "Policy-system integration failure handling",
                "The system shall keep policy system REST API requests within 10 requests per second.",
            ),
        ]
    )

    body = number_subsections(ensure_integration_subsections(state.sections["integrations"], state), 11)
    headings = [line for line in body.splitlines() if line.startswith("### ")]
    assert headings == [
        "### 11.1 Policy system REST API",
        "### 11.2 Integration Summary",
        "### 11.3 Integration Dependencies",
    ], body
    assert body.count("| Policy system REST API |") == 1, body
    for title, ref in (
        ("Policy number validation on claim open", "INT-014"),
        ("Broker policy-system sign-in", "INT-010"),
    ):
        assert f"{title} ({ref})" in body, body
    assert "| INT-014, INT-010, INT-023 |" in body, body


def test_one_system_named_loosely_and_precisely_is_one_subsection_but_two_products_are_two():
    """ "policy system" and "policy system REST API" are one integration; "order database" is another."""
    state = _state_with_sections(integrations="Every external system this product touches.\n" + "i" * 250)
    state.ledger.extend(
        [
            _integration_row(
                "INT-001", "Sign in", "Access", "The system shall sign staff in against the policy system."
            ),
            _integration_row(
                "INT-002", "Validate", "Data", "The system shall call the policy system REST API when a claim opens."
            ),
            _integration_row(
                "INT-003", "Prices", "Data", "The system shall read prices from the order database every hour."
            ),
        ]
    )

    body = number_subsections(ensure_integration_subsections(state.sections["integrations"], state), 11)
    headings = [line for line in body.splitlines() if line.startswith("### ")]
    assert headings == [
        "### 11.1 Policy system REST API",
        "### 11.2 Order database",
        "### 11.3 Integration Summary",
        "### 11.4 Integration Dependencies",
    ], body


def test_a_section_11_with_no_system_named_points_at_the_hole_it_leaves():
    state = _state_with_sections(integrations="Framing paragraph about external systems. " + "i" * 250)
    body = number_subsections(ensure_integration_subsections(state.sections["integrations"], state), 11)
    assert "### 11.1 Integration Summary" in body, body
    assert "### 11.2 Integration Dependencies" in body, body
    assert "no external system was named during the interview" in body, body
    assert "section 2.3 has nothing to list" in body, body
    assert "no interface, credential or failure behaviour has been confirmed" in body, body
    # `integration_subsections_filled` counts the systems and the register; the dependency list is spine, not a system.
    assert integration_subsections_filled(state) == ["Integration Summary"]


def test_section_3_keeps_the_capabilities_the_writer_named_and_parks_a_rejected_subject():
    """A capability heading survives; an elicitation stage never becomes one (live run 3.1-3.4, 3.8)."""
    from ba_agent.spec import ensure_functional_tables

    state = _state_with_sections(
        functional_requirements=(
            "The capabilities the claim portal has to cover.\n"
            + "f" * 200
            + "\n\n### Claim Submission and Attachments\nThe broker uploads files at the desk (FR-001, FR-002).\n"
        )
    )
    for index in (1, 2, 3):
        state.ledger.append(
            LedgerItem(
                id=f"FR-00{index}",
                kind="requirement",
                title=f"Requirement {index}",
                body="The system shall do the thing.",
                category=RequirementCategory.FUNCTIONAL,
                subject="Specification Review",
            )
        )

    body = number_subsections(ensure_functional_tables(state.sections["functional_requirements"], state), 3)
    assert "### 3.1 Claim Submission and Attachments" in body, body
    # The uncited row's subject names a review stage, not a capability, so it joins the one catch-all group.
    assert body.count("### 3.2") == 1 and "### 3.2 Requirements" in body, body
    assert "Specification Review" not in body, body
    codes = [item.code for item in lint_spec(state, min_functional_requirements=0)]
    assert "capability_headings" not in codes, codes


def _persona_and_story_groups(document: str) -> tuple[set[str], set[str]]:
    """The personas section 5 defines and the role headings section 9 groups stories by, folded alike."""
    from ba_agent.spec import _role_key

    def heads(title: str) -> list[str]:
        found = re.search(rf"(?ms)^## {title}\..*?(?=^## |\Z)", document)
        if not found:
            return []
        return re.findall(r"(?m)^###\s+(?:(?:\d+\.\d+)\s+)?(.+?)\s*$", found.group(0))

    #: §5 ends with two assembler-written tables, not personas; neither folds into a role key worth comparing
    #: against section 9's story groups.
    assembler_tables = ("role summary", "permission matrix")
    personas = {
        _role_key(re.sub(r"(?i)\s+personas?$", "", heading))
        for heading in heads("5")
        if not any(table in heading.lower() for table in assembler_tables)
    }
    return personas, {_role_key(heading) for heading in heads("9")}


def test_a_section_3_heading_copied_from_another_section_never_becomes_a_capability():
    state = _state_with_sections(functional_requirements="### Assumptions and Constraints\n" + "a" * 300)

    document = assemble_spec(state)
    section3 = re.search(r"(?ms)^## 3\..*?(?=^## |\Z)", document).group(0)
    # The heading is the reviewer's complaint; the prose is still the writer's, so it stays under its own lead-in.
    assert "### Assumptions and Constraints" not in section3, section3
    assert "**Assumptions and Constraints**" in section3, section3
    assert "a" * 300 in section3, section3
    codes = [item.code for item in lint_spec(state, min_functional_requirements=0)]
    assert "capability_headings" in codes, codes


def test_a_rejected_section_3_heading_keeps_its_prose_and_loses_its_heading():
    #: Item 1 in both directions: an elicitation topic never becomes a capability subsection, and the prose the
    #: writer put under it is relocated rather than dropped.
    state = _state_with_sections(
        functional_requirements=(
            "The portal handles claim intake.\n\n"
            "### Specification Review\n"
            "Attachment uploads are retried when the connection drops.\n\n"
            "### Claim Submission and Attachments\n"
            "FR-001 covers the upload and FR-002 covers the file list.\n"
        )
    )
    for item_id, title, body in (
        ("FR-001", "Upload attachments", "The system shall accept claim attachments."),
        ("FR-002", "Show uploaded files", "The system shall list the files uploaded with a claim."),
    ):
        state.ledger.append(
            LedgerItem(
                id=item_id,
                kind="requirement",
                title=title,
                body=body,
                category=RequirementCategory.FUNCTIONAL,
                subject="Claim Submission and Attachments",
            )
        )

    section3 = assemble_spec(state).split("## 3. Functional Requirements")[1].split("## 4.")[0]
    assert "### Specification Review" not in section3, section3
    assert "Attachment uploads are retried when the connection drops." in section3, section3
    assert "Specification Review** — relocated" in section3, section3
    assert "### 3.1 Claim Submission and Attachments" in section3, section3
    assert "| FR-001 | The system shall accept claim attachments. |" in section3, section3


def test_a_story_written_only_in_the_section_9_draft_stays_in_the_register():
    #: Section 9 is the only story register, so rebuilding it cannot drop a story the writer put nowhere else.
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Actors:** Broker\n**Main flow:**\n1. The broker uploads the files\n\n"
            "- **US-01** As a broker, I want to upload attachments.\n"
        ),
        user_stories=(
            "### Claims handler\n- **US-03** As a claims handler, I want a routing runbook.\n"
            "    Acceptance: Given a queued claim, when the desk opens, then the runbook lists it\n"
        ),
        roles_personas=(
            "### Broker Persona\n**Persona:** Submits claims.\n**Capabilities:** Uploads files.\n"
            "**Permissions:** May create a claim.\n" + "p" * 300
        ),
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker"])

    section9 = assemble_spec(state).split("## 9. User Stories by Role")[1].split("## 10.")[0]
    assert "### Unassigned" in section9, section9
    assert "| US-03 | Claims handler | As a claims handler, I want a routing runbook. |" in section9, section9
    assert "Given a queued claim" in section9, section9
    assert "| US-01 | As a broker, I want to upload attachments. |" in section9, section9


def test_a_draft_heading_that_repeats_another_section_title_is_reported_as_repaired():
    state = _state_with_sections(functional_requirements="### Assumptions and Constraints\n" + "a" * 300)

    findings = [item for item in lint_spec(state, min_functional_requirements=0) if item.code == "capability_headings"]
    assert len(findings) == 1, findings
    assert "Assumptions and Constraints" in findings[0].message, findings[0].message


def test_the_duplicated_user_story_register_leaves_section_8_and_stays_in_section_9():
    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Actors:** Broker\n**Main flow:**\n1. The broker uploads the files\n\n"
            "### User Stories\n- **US-01** As a broker, I want to upload attachments.\n"
            "    Acceptance: Given valid files, when submitting, then the claim is registered\n"
        )
    )

    document = assemble_spec(state)
    section8 = re.search(r"(?ms)^## 8\..*?(?=^## |\Z)", document).group(0)
    section9 = re.search(r"(?ms)^## 9\..*?(?=^## |\Z)", document).group(0)
    assert "### User Stories" not in section8, section8
    assert "US-01" not in section8, section8
    assert "US-01" in section9, section9
    personas, groups = _persona_and_story_groups(document)
    assert groups <= personas | {"unassigned"}, (groups, personas)


def test_a_row_without_acceptance_criteria_says_so_in_words():
    """`_missing_` is an internal marker; it reached a live run's document five times.

    A reviewer signing a row off is owed the gap in the document's own voice, the way every other unconfirmed
    field is written (`TBD — …`), not a code sentinel in a table cell.
    """
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Main flow:**\n1. The broker uploads the files\n\n"
            "- **US-01** As a broker, I want to upload attachments.\n"
        )
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker"])
    state.ledger.append(
        LedgerItem(
            id="FR-041",
            kind="requirement",
            title="Email intake until cutover",
            body="The system shall accept email claims in parallel with portal submission.",
            category=RequirementCategory.FUNCTIONAL,
        )
    )

    for body in (render_user_stories_by_role(state), render_traceability(state), assemble_spec(state)):
        assert "_missing_" not in body, body[:400]
        assert MISSING_ACCEPTANCE in body, body[:400]


def test_a_story_role_outside_the_approved_personas_gets_one_unassigned_table():
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Main flow:**\n1. The broker uploads the files\n\n"
            "- **US-01** As a broker, I want to upload attachments.\n"
            "- **US-02** As an admin, I want a correction audit trail.\n"
            "- **US-03** As a system owner, I want a runbook.\n"
        )
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker", "Admin"])

    body = render_user_stories_by_role(state)
    assert "### Broker" in body and "### Admin" in body, body
    # The live run promoted its own story roles to personas; a claim about a role is not an approved persona.
    assert "### Unassigned" in body and "System owner" in body, body
    assert "### System owner" not in body and "### User" not in body, body
    #: The stories that name an approved persona must land under it, so the persona count is the story count.

    personas, groups = _persona_and_story_groups(assemble_spec(state))
    assert groups == personas | {"unassigned"}, (groups, personas)
    assert personas == {"broker", "admin"}, personas


def test_a_story_naming_a_seeded_role_without_an_article_lands_under_that_role():
    """A live leg filed five of thirteen stories under the wrong heading because the role pattern needed an article.

    `US-09`/`US-10` read "As Claims desk staff, I want ..." and printed in the `Unassigned` table, while
    `### Claims desk staff` printed "no user story has been captured" - three of that section's four gap notes were
    produced by the pattern, not by missing evidence.
    """
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Main flow:**\n1. The claims desk reviews the claim\n\n"
            "- **US-01** As Claims desk staff, I want to view portal status only.\n"
            "- **US-02** As Portal developers, I want each claim linked to a policy reference.\n"
            "- **US-03** As a broker, I want to upload attachments.\n"
        )
    )
    state.summary = SummaryDoc(
        project_name="Claims Portal", stakeholders=["Broker", "Claims desk staff", "Portal developers"]
    )

    body = render_user_stories_by_role(state)
    assert "no user story has been captured" not in body, body
    assert "### Unassigned" not in body, body
    for heading, story_id in (
        ("Claims desk staff", "US-01"),
        ("Portal developers", "US-02"),
        ("Broker", "US-03"),
    ):
        block = re.search(rf"(?ms)^### {re.escape(heading)}\s*$.*?(?=^### |\Z)", body)
        assert block and story_id in block.group(0), (heading, body[:400])


def test_a_line_that_is_not_a_story_does_not_invent_a_role():
    """ "As discussed, ..." must not become a persona. The pattern is anchored on the story form for this reason."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Main flow:**\n1. The broker uploads the files\n\n"
            "- **US-01** As discussed with the sponsor, the portal validates mandatory fields.\n"
            "- **US-02** As a broker, I want to upload attachments.\n"
        )
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker"])

    body = render_user_stories_by_role(state)
    assert "### Broker" in body, body
    assert "### Discussed with the sponsor" not in body, body
    assert "### Unassigned" in body, body


def test_section_9_cannot_group_a_story_under_a_persona_section_5_never_defined():
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Submit claim\n**Main flow:**\n1. The broker uploads the files\n\n"
            "- **US-01** As a broker, I want to upload attachments.\n"
            "- **US-02** As a system owner, I want a runbook.\n"
            "- **US-03** As a site visitor, I want to check a claim without logging in.\n"
        ),
        roles_personas=(
            "### Claims handler Persona\n**Persona:** Triage and routing.\n**Capabilities:** Routes claims.\n"
            "**Permissions:** May reassign a claim.\n" + "p" * 300
        ),
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker", "System owner"])

    document = assemble_spec(state)
    personas, groups = _persona_and_story_groups(document)
    # The live run promoted its own story roles to personas; here section 9 can only use the approved list, and a
    # story about anyone else collects in one Unassigned table instead of inventing a persona.
    assert groups <= personas | {"unassigned"}, (groups, personas)
    assert {"broker", "system owner", "unassigned"} == groups, groups
    section5 = re.search(r"(?ms)^## 5\..*?(?=^## |\Z)", document).group(0)
    assert section5.count("### Role Summary Table") == 1 or section5.count("Role Summary Table") == 1, section5


def test_a_draft_metric_row_that_cites_requirements_keeps_its_content_without_an_id():
    state = _state_with_sections(
        kpis=(
            "Core measures for the pilot.\n"
            + "k" * 200
            + "\n\n### Core KPIs\n| ID(s) | Metric | Current baseline | Target | How measured | Cadence |\n"
            "|---|---|---|---|---|---|\n"
            "| FR-001, FR-026 | Completed orders per day | No baseline exists | Reconciliation under 2 hours "
            "| Export | daily |\n"
        )
    )
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim",
            body="The system shall accept a claim with attachments.",
            category=RequirementCategory.FUNCTIONAL,
        )
    )
    state.ledger.append(
        LedgerItem(
            id=state.new_requirement_id(RequirementCategory.REPORTING),
            kind="requirement",
            title="Time to validate a claim",
            body="The system shall report the validation time of each claim.",
            category=RequirementCategory.REPORTING,
        )
    )

    body = number_subsections(ensure_kpi_subsections(state.sections.get("kpis", ""), state), 10)
    # A register keyed by the requirements a row measures is not a metrics register: the id column is metric-owned.
    assert "| ID(s) |" not in body, body
    assert "| ID | Metric | Baseline | Target | How measured | Owner | Cadence | Traces to |" in body, body
    drafted = next(line for line in body.splitlines() if "Completed orders per day" in line)
    # The drafted row keeps its own words; the ids it cited land in Traces to. It is NOT given an identifier:
    # an invented KPI id reads as a captured commitment, and it consumed sequence numbers from the register.
    assert drafted.startswith("| (drafted only) |"), drafted
    assert drafted.endswith("FR-001, FR-026 |"), drafted
    assert (
        "| Completed orders per day | No baseline exists | Reconciliation under 2 hours | Export | daily |" in body
    ), body
    assert "| KPI-001 | Time to validate a claim |" in body, body
    # M14: requirement ids may live in the Traces-to column the row measures by — the register's ID
    # column is the cell that must stay metric-owned, or a KPI row reads as a requirement re-labelled.
    for line in body.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        assert not cells or not re.fullmatch(r"(FR|NFR|DAT|INT)-\d+", cells[0]), (
            f"a requirement id owns a register row: {line}"
        )
    assert "KPI-002" not in body, body

    # The drafted row is a metric the interview never captured, and the register says so.
    findings = [item for item in lint_spec(state, min_functional_requirements=0) if item.code == "kpi_rows_uncaptured"]
    assert len(findings) == 1, findings
    assert "Completed orders per day" in findings[0].message, findings[0].message


def test_a_drafted_metric_restating_a_captured_one_merges_under_its_id():
    """The live leg's writer shortened a captured metric to its core words and the citation merge the
    R2 prompt forbids never fired: the metric printed twice — once under its register id, once as
    ``(drafted only)`` beside the row it restated.

    Word-set containment is the evidence that two rows name one metric, so the drafted row folds into
    the captured row under the register's own id. A bare word overlap without containment (two shared
    words several candidates hold) is not the same metric, and stays flagged.
    """
    state = _state_with_sections(
        kpis=(
            "Core measures. "
            + "k" * 200
            + "\n\n### Core KPIs\n| Metric | Baseline | Target | How measured | Owner | Cadence |\n"
            "|---|---|---|---|---|---|\n"
            "| Utility reconciliation | 0 app utility reconciliations today | 3 of 3 utility invoices received "
            "and allocated | Monthly close report | Owner | Monthly |\n"
            "| Monthly close completion | 0 app monthly close deadlines today | 12 owner-led closes by first-year "
            "deadline | Monthly close report | Owner | Monthly |\n"
            "| Ledger completeness | 0 app per-tenant ledger lines today | 8 active leases with ledger lines "
            "| Monthly close report | Owner | Monthly |\n"
            "| Data subject request controls | 0 tenant data-subject requests in the app | 100% requests recorded "
            "and 0 open requests older than 30 days | Monthly close report privacy section | Owner | Monthly |\n"
        )
    )
    state.ledger.extend(
        [
            LedgerItem(
                id="KPI-001",
                kind="requirement",
                title="Report utility invoice reconciliation count monthly in monthly close report",
                body="The monthly close report includes the count of utility invoices reconciled.",
                category=RequirementCategory.REPORTING,
            ),
            LedgerItem(
                id="KPI-002",
                kind="requirement",
                title="Per-tenant ledger lines",
                body="The system shall keep a ledger line for each active lease.",
                category=RequirementCategory.REPORTING,
            ),
            LedgerItem(
                id="KPI-003",
                kind="requirement",
                title="Tenant data subject request metrics",
                body="The system shall report tenant data-subject request counts monthly.",
                category=RequirementCategory.REPORTING,
            ),
            LedgerItem(
                id="KPI-004",
                kind="requirement",
                title="Monthly close completion rate KPI",
                body="The system shall report the share of monthly closes completed on time.",
                category=RequirementCategory.REPORTING,
            ),
            LedgerItem(
                id="KPI-005",
                kind="requirement",
                title="Monthly close completion deadline count",
                body="The system shall count monthly close completions against the deadline.",
                category=RequirementCategory.REPORTING,
            ),
        ]
    )

    body = number_subsections(ensure_kpi_subsections(state.sections.get("kpis", ""), state), 10)
    # Containment match: the drafted words sit wholly inside the captured title — one metric, one id.
    utility = next(line for line in body.splitlines() if line.startswith("| KPI-001 |"))
    # The captured row carried no baseline or target; the drafted row's numbers are the only ones, so
    # they fill the empty cells. Where the capture had words, its wording would have won.
    assert "0 app utility reconciliations today" in utility, body
    assert "3 of 3 utility invoices received and allocated" in utility, body
    drafted_only = [line for line in body.splitlines() if line.startswith("| (drafted only) |")]
    # A word set contained in two captured metrics is ambiguous — "monthly close completion" fits both
    # KPI-004 and KPI-005, and merging it into the first would stamp its cells on the wrong row. It
    # stays flagged like the other unmatched rows.
    assert [line.split("|")[2].strip() for line in drafted_only] == [
        "Monthly close completion",
        "Ledger completeness",
        "Data subject request controls",
    ], body
    for ambiguous in ("KPI-004", "KPI-005"):
        row = next(line for line in body.splitlines() if line.startswith(f"| {ambiguous} |"))
        assert "0 app monthly close deadlines today" not in row, body
    finding = next(
        item for item in lint_spec(state, min_functional_requirements=0) if item.code == "kpi_rows_uncaptured"
    )
    assert "Monthly close completion" in finding.message
    assert "Ledger completeness" in finding.message and "Data subject request controls" in finding.message
    assert "Utility reconciliation" not in finding.message, finding.message


def test_a_denied_cadence_does_not_group_a_metric_under_the_denied_word():
    state = _state_with_sections(kpis="Measures the pilot will be judged on.\n" + "k" * 200)
    state.ledger.append(
        LedgerItem(
            id="REP-050",
            kind="requirement",
            title="Real-time analytics",
            body="No real-time analytics in v1; the daily operations report covers it.",
            category=RequirementCategory.REPORTING,
        )
    )

    body = number_subsections(ensure_kpi_subsections(state.sections.get("kpis", ""), state), 10)
    assert "**daily**" in body, body
    assert "**real-time**" not in body, body


def test_a_metric_id_with_no_interview_requirement_behind_it_is_linted():
    state = _state_with_sections(
        kpis=(
            "Core measures.\n"
            + "k" * 200
            + "\n\n### Core KPIs\n| Metric | Target |\n|---|---|\n| Reconciliation time | Under 2 hours |\n"
            "\n### Reporting Cadence\n**monthly**\n- KPI-077 — Reconciliation time\n"
        )
    )
    state.ledger.append(
        LedgerItem(
            id="REP-050",
            kind="requirement",
            title="Time to validate a claim",
            body="The system shall report the validation time of each claim.",
            category=RequirementCategory.REPORTING,
        )
    )

    codes = [item.code for item in lint_spec(state, min_functional_requirements=0)]
    assert "kpi_rows_uncaptured" in codes, codes


def test_metrics_written_twice_in_the_draft_merge_into_one_generated_table():
    """A live run drafted its metrics twice; the second copy must not reach the reader as an id-less table.

    `ensure_kpi_subsections` kept only the first block that read as metrics, so the run's `Success metrics` block
    landed as `10.4` with eight real metrics (volume, peak, concurrency, rate limit) that had no id, no trace and
    no place in the register — a second, untraceable metrics register inside the measured section.
    """
    state = _state_with_sections(
        kpis=(
            "Measures the sponsor will judge this product on.\n"
            + "k" * 200
            + "\n\n### Core KPIs\n| Metric | Baseline | Target | How measured | Owner | Cadence |\n"
            "|---|---|---|---|---|---|\n"
            "| Reconciliation time | manual review | Under 2 hours | Export | ops | monthly |\n"
            "\n### Success metrics\n| Metric | Baseline | Target | How measured | Reported by | Cadence |\n"
            "|---|---|---|---|---|---|\n"
            "| Portal adoption | email is the channel today | 80% of claims by portal | submissions count | BA | monthly |\n"
            "| Monthly claim volume | roughly 400 claims | support 400 claims | portal count | BA | monthly |\n"
            "\n### KPI summary\n| Metric | Baseline | Target | How measured | Owner | Cadence | Traces to |\n"
            "|---|---|---|---|---|---|---|\n"
            "| Portal adoption | email is the channel today | 80% of claims by portal | submissions count | BA | monthly |"
            " FR-005 |\n"
        )
    )
    state.ledger.append(
        LedgerItem(
            id="REP-050",
            kind="requirement",
            title="Time to validate a claim",
            body="The system shall report the validation time of each claim monthly.",
            category=RequirementCategory.REPORTING,
        )
    )

    body = number_subsections(ensure_kpi_subsections(state.sections.get("kpis", ""), state), 10)
    heads = re.findall(r"(?m)^###\s+(.+?)\s*$", body)
    assert heads == ["10.1 Core KPIs", "10.2 Reporting Cadence", "10.3 Dashboard Requirements"], heads
    for metric in ("Reconciliation time", "Portal adoption", "Monthly claim volume"):
        row = next(line for line in body.splitlines() if metric in line and line.startswith("| (drafted only)"))
        assert row, body
    #: A restated metric is one register row: the copy collapses and the ids it cited merge into its Traces to.
    #: (The uncaptured note below the table names the same metric on purpose — count rows, not mentions.)
    adoption = [line for line in body.splitlines() if "Portal adoption" in line and line.startswith("|")]
    assert len(adoption) == 1, adoption
    assert adoption[0].endswith("FR-005 |"), adoption[0]
    #: Every merged row is a metric the interview never captured, and the register names them instead of
    #: inventing identifiers the sponsor would read as agreed.
    finding = next(
        item for item in lint_spec(state, min_functional_requirements=0) if item.code == "kpi_rows_uncaptured"
    )
    assert all(metric in finding.message for metric in ("Reconciliation time", "Portal adoption")), finding.message
    assert "metrics_table_without_ids" not in [item.code for item in lint_spec(state, min_functional_requirements=0)]


def test_a_metrics_table_left_without_ids_is_linted():
    """Safety net: a drafted metrics table filed under a heading that does not read as metrics."""
    state = _state_with_sections(
        kpis=(
            "Core measures.\n"
            + "k" * 200
            + "\n\n### Reporting Cadence\n| Metric | Cadence |\n|---|---|\n| Reconciliation time | monthly |\n"
        )
    )
    state.ledger.append(
        LedgerItem(
            id="REP-050",
            kind="requirement",
            title="Time to validate a claim",
            body="The system shall report the validation time of each claim.",
            category=RequirementCategory.REPORTING,
        )
    )

    codes = [item.code for item in lint_spec(state, min_functional_requirements=0)]
    assert "metrics_table_without_ids" in codes, codes


def test_a_draft_summary_and_dependency_block_are_folded_into_the_closing_subsections():
    state = _state_with_sections(
        integrations=(
            "Systems the portal touches.\n"
            + "i" * 200
            + "\n\n### Integration Summary\n| Integration | Purpose | Key Behaviour | Priority | Ledger rows |\n"
            "|---|---|---|---|---|\n"
            "| Email Notification Service | Sends claim updates | Sends on status change | Should Have | INT-009 |\n"
            "\n### Integration Dependencies\n"
            "- **Policy system** (INT-001): the REST payload fields are unconfirmed.\n"
        )
    )
    state.ledger.append(
        LedgerItem(
            id="INT-001",
            kind="requirement",
            title="Policy system REST API",
            body="The system shall validate claims through the policy system REST API.",
            category=RequirementCategory.INTEGRATION,
        )
    )

    body = number_subsections(ensure_integration_subsections(state.sections["integrations"], state), 11)
    heads = re.findall(r"(?m)^###\s+(.+?)\s*$", body)
    assert heads[-2:] == ["11.3 Integration Summary", "11.4 Integration Dependencies"], heads
    # The writer's own summary row survives as a system subsection before the closers, and only once.
    assert [h for h in heads if "Email Notification Service" in h] == ["11.2 Email Notification Service"], heads
    assert "the REST payload fields are unconfirmed" in body, body


def test_two_spellings_of_one_system_share_one_subsection():
    """A live run named one external system two ways and gave it two competing field tables.

    `Broker policy system` (from the ledger) and `Existing Policy System (REST)` (drafted) are one system: neither
    name contains the other, so the drafted block was relocated as its own subsection. Two names sharing a
    two-word phrase are one system; one shared loose word ("Order API" / "Order Database") is not.
    """
    state = _state_with_sections(
        integrations=(
            "Systems the portal touches.\n"
            + "i" * 200
            + "\n\n### Existing Policy System (REST)\n| Item | Detail |\n|---|---|\n"
            "| System | Existing policy system |\n| Mechanism/protocol | REST, 10 requests per second per client |\n"
            "\n### Order Database\nA read replica for reporting.\n"
        )
    )
    for item_id, title, body in (
        (
            "INT-001",
            "Broker policy system sign-in",
            "The system shall sign brokers in against the broker policy system.",
        ),
        ("INT-002", "Order API", "The system shall pull orders from the Order API."),
    ):
        state.ledger.append(
            LedgerItem(
                id=item_id,
                kind="requirement",
                title=title,
                body=body,
                category=RequirementCategory.INTEGRATION,
            )
        )

    body = number_subsections(ensure_integration_subsections(state.sections["integrations"], state), 11)
    heads = re.findall(r"(?m)^###\s+(.+?)\s*$", body)
    policy = [head for head in heads if "policy system" in head.lower()]
    assert len(policy) == 1, heads
    #: The drafted table was folded into the register's subsection, not left beside it as a second truth.
    assert "10 requests per second per client" in body, body
    assert any("Order Database" in head for head in heads), heads
    assert "Integration Summary" in heads[-2] and "Integration Dependencies" in heads[-1], heads


def test_a_rest_row_that_names_no_system_joins_the_system_it_reaches():
    """A second live run split the same integration again: `REST API` and `Policy-system REST`.

    The row behind `REST API` (an adjuster's policy-data review) never names a system, only the transport, so
    neither spelling contains the other and they share one word. A name made entirely of transport words is a
    restatement of the system that speaks it, not a system of its own.
    """
    state = _state_with_sections(integrations=("Systems the portal touches.\n" + "i" * 200))
    for item_id, title, body in (
        (
            "INT-015",
            "Adjuster policy-data review via REST API",
            "The system shall retrieve policy data from the existing REST API for adjuster review of a claim.",
        ),
        (
            "INT-024",
            "Policy-system REST transport",
            "The system shall call the existing policy system through its documented REST API.",
        ),
    ):
        state.ledger.append(
            LedgerItem(
                id=item_id,
                kind="requirement",
                title=title,
                body=body,
                category=RequirementCategory.INTEGRATION,
            )
        )

    body = number_subsections(ensure_integration_subsections(state.sections["integrations"], state), 11)
    heads = re.findall(r"(?m)^###\s+(.+?)\s*$", body)
    assert [head for head in heads if "rest" in head.lower()], heads
    assert len([head for head in heads if "rest" in head.lower()]) == 1, heads
    assert "INT-015" in body and "INT-024" in body, body
    assert "Integration Summary" in heads[-2] and "Integration Dependencies" in heads[-1], heads


def test_section_2_renders_the_five_reference_subsections_from_the_summary():
    from ba_agent.schemas import PlanResult, SummaryDoc

    state = _state_with_sections(scope="The boundary the stakeholder agreed in the summary gate.\n" + "s" * 250)
    state.plan = PlanResult(project_name="Claims Portal", objective="Cut claim rekeying to zero.", subjects=[])
    state.summary = SummaryDoc(
        project_name="Claims Portal",
        scope_in=["Claim submission with attachments", "Broker identity checks"],
        scope_out=["Payment execution", "Policy system rewrites"],
        objectives=["Remove manual rekeying between email and the policy system."],
    )
    state.ledger.extend(
        [
            LedgerItem(
                id="INT-001",
                kind="requirement",
                title="Policy system API",
                body="The system shall read policy details from the legacy system.",
                category=RequirementCategory.INTEGRATION,
            ),
            LedgerItem(
                id="FR-009",
                kind="requirement",
                title="Legacy PDF claim intake",
                body="Claims arrive as signed PDFs and are re-entered by hand.",
                category=RequirementCategory.FUNCTIONAL,
                priority="wont",
                acceptance=["Excluded: the sponsor declined a PDF reader for this release"],
            ),
        ]
    )

    document = assemble_spec(state)
    assert "### 2.1 In Scope" in document, document
    assert "### 2.2 Out of Scope" in document, document
    # A `wont` requirement used to vanish: §3.1's Must/Should/Could tables list what ships, so an exclusion the
    # sponsor agreed to appeared nowhere. Section 2.3 now carries it, with its ledger id.
    won_t_have = document.split("### 2.3 Won't Have")[1].split("### 2.4")[0]
    assert "Legacy PDF claim intake" in won_t_have, document
    assert "FR-009" in won_t_have, won_t_have
    assert "Excluded: the sponsor declined a PDF reader for this release" in won_t_have, won_t_have
    assert "### 2.4 Platforms and Systems" in document, document
    assert "### 2.5 Key Business Objectives" in document, document
    assert "- Claim submission with attachments" in document, document
    assert "- Payment execution" in document, document
    assert "- Remove manual rekeying between email and the policy system." in document, document
    assert "Policy system API" in document, document
    assert document.index("### 2.1 In Scope") < document.index("### 2.5 Key Business Objectives"), document

    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=0)}
    assert "scope_subsections" in codes, codes


def test_an_out_of_scope_block_is_never_misfiled_under_in_scope():
    state = _state_with_sections(
        scope="Intro.\n"
        + "s" * 250
        + "\n\n### Out of scope for v1\n- In-app payments\n- Multi-currency pricing\n\n### In scope\n- Upload\n"
    )
    body = number_subsections(ensure_scope_subsections(state.sections["scope"], state), 2)
    out_block = body[body.index("### 2.2 Out of Scope") : body.index("### 2.4 Platforms and Systems")]
    in_block = body[body.index("### 2.1 In Scope") : body.index("### 2.2 Out of Scope")]
    assert "Multi-currency pricing" in out_block, body
    assert "Multi-currency pricing" not in in_block, body
    assert "Upload" in in_block, body


def test_a_scope_section_with_no_evidence_states_the_gaps_instead_of_shrinking():
    state = _state_with_sections(scope="One paragraph of framing prose. " + "s" * 250)
    body = ensure_scope_subsections(state.sections["scope"], state)
    for heading in ("### In Scope", "### Out of Scope", "### Platforms and Systems", "### Key Business Objectives"):
        assert heading in body, body
    assert body.count("TBD") >= 3, body
    assert "nothing has been declared out of scope" in body, body


def test_user_story_tables_are_seeded_from_the_summary_stakeholders():
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(use_cases="### UC-01 · Submit claim\n**Main flow:**\n1. Broker uploads a file\n")
    state.summary = SummaryDoc(
        project_name="Claims Portal",
        stakeholders=["Customer — books and tracks orders", "Shop staff — check-in and status updates"],
    )

    state.sections["use_cases"] += (
        "\n### User Stories\n"
        "- **US-01** As a customer, I want to track my order.\n"
        "    Acceptance: Status history visible for the last 90 days\n"
    )

    body = resolved_section_body(state, "user_stories")
    assert "### Customer" in body and "### Shop staff" in body, body
    assert body.count("| ID | User story | Acceptance criteria |") == 1, body
    assert (
        "| US-01 | As a customer, I want to track my order. | Status history visible for the last 90 days |" in body
    ), body
    # A known role with no story yet is an honest gap, not an empty table.
    assert "_TBD: no user story has been captured for the Shop staff role yet._" in body, body


def test_glossary_is_a_term_definition_table_and_the_lint_counts_rows():
    from ba_agent.spec import glossary_term_count, glossary_to_table

    drafted = "### Business terms\n- **Claim** — a request for reimbursement.\n- **Policy** — the contract behind it.\n"
    table = glossary_to_table(drafted)
    assert "### Business terms" in table and "| Term | Definition |" in table, table
    assert "| Claim | a request for reimbursement. |" in table, table
    assert glossary_term_count(table) == 2, table

    populated = "### Business terms\n" + "\n".join(f"- **Term {index}** — definition {index}." for index in range(6))
    state = _state_with_sections(glossary=glossary_to_table(populated))
    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=1)}
    assert "thin_glossary" not in codes, codes
    assert glossary_term_count(state.sections["glossary"]) == 6


def test_a_swimlane_actor_says_how_it_became_known():
    """How each lane actor is known, and in what order the evidence is weighed.

    The sponsor read the `Unattributed` lane and asked why the actor was missing when it is usually derivable. It is
    derivable three ways now - a captured role or system name written in the step's own wording, the register row a
    verified node→row link ties to the step, or a leading "X submits" phrase that matches a captured name - and
    those are not equally trustworthy. The precedence and its numbers were measured before they were chosen
    (`scripts/swimlane_probe.py`, task 1.0 of machine-review-loop-and-swimlane-attribution); the table reports how
    each name was arrived at, and its numbers are the tally's own rather than a hand-written count.
    """
    from ba_agent.schemas import SummaryDoc
    from ba_agent.spec import _swimlane_rows, render_swimlane_summary

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker submits claim"] --> B{"Claim valid?"}\n'
                '    B -- "yes" --> C["Claim registered"]\n'
                '    B -- "no" --> D["Rejection notice"]\n'
            ),
        }
    ]
    _rows, _unattributed, sources = _swimlane_rows(state)
    body = render_swimlane_summary(state)
    named = sources["label"] + sources["linked_row"] + sources["linked_row_target"] + sources["lane_word"]
    assert named + sources["unnamed"] == len(_rows), sources
    # No stakeholder role is captured in this fixture, so there is no vocabulary to gate against: the one named
    # lane is the node's own wording, on the legacy path.
    assert sources == {"label": 1, "linked_row": 0, "linked_row_target": 0, "lane_word": 0, "unnamed": 2}, sources
    # Nothing was inherited from links or a matched phrase, so no evidence-strength caveat prints; the honest
    # note here is the Unattributed lane itself.
    assert "2 step(s) sit in the `Unattributed` lane" in body, body
    assert "leading phrase" not in body, body

    # A lane where every actor is a captured role needs no caveat, and printing one anyway is how notes get ignored.
    state.diagrams = [
        {
            "id": "DIAG-2",
            "type": "mermaid",
            "title": "Broker only",
            "code": 'flowchart TD\n    A["Broker submits claim"] --> B["Broker gets receipt"]\n',
        }
    ]
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker — submits claims"])
    _rows2, _un2, sources2 = _swimlane_rows(state)
    assert sources2["label"] == 1 and sources2["linked_row"] == 0, sources2
    assert "leading phrase" not in render_swimlane_summary(state), render_swimlane_summary(state)


def test_spec_stats_carries_the_swimlane_actor_sources():
    """Leg-level count: the tally is in the manifest, not only in the footer note.

    This design's point 3: the tally is a visible statistic, not only a footer note.
    """
    from ba_agent.spec import render_swimlane_summary

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker submits claim"] --> B{"Claim valid?"}\n'
                '    B -- "yes" --> C["Claim registered"]\n'
                '    B -- "no" --> D["Rejection notice"]\n'
            ),
        }
    ]
    body = render_swimlane_summary(state)
    stats = spec_stats(state)
    assert stats["swimlane_actor_sources"] == {
        "label": 1,
        "linked_row": 0,
        "linked_row_target": 0,
        "lane_word": 0,
        "unnamed": 2,
    }, stats
    total = sum(stats["swimlane_actor_sources"].values())
    assert total == 3, stats
    assert "2 step(s) sit in the `Unattributed` lane" in body  # the footer and the manifest tell the same story


def test_a_verified_step_link_is_counted_and_the_footer_says_so():
    """Point 1, P3: a step whose link verifies against the shipped code and the register is counted."""
    from ba_agent.schemas import LedgerItem as LI
    from ba_agent.spec import render_swimlane_summary

    state = _state_with_sections()
    state.ledger.append(LI(id="FR-004", kind="requirement", title="Claim intake", body="Brokers shall submit claims."))
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker submits claim"] --> B{"Claim valid?"}\n'
                '    B -- "yes" --> C["Claim registered"]\n'
            ),
            "links": [{"step_ref": "A", "row_id": "FR-004"}],
        }
    ]
    body = render_swimlane_summary(state)
    stats = spec_stats(state)["swimlane_link_sources"]
    assert stats["verified"] == 1, stats
    assert stats["unverified"] == 0, stats
    assert stats["rows_cited"] == ["FR-004"], stats
    assert "1 step carries a verified ledger link" in body, body
    assert "FR-004" not in body  # the id is not re-printed in the footer; it is in the manifest


def test_lane_actor_precedence_link_fills_blanks_never_overwrites_and_gates_invention():
    """Task 1.1, the three §7.3 defects of the 2026-12-02 final leg in one fixture.

    The shipped table produced an actor literally named `Duplicate`, left 15 lanes unattributed while its own
    verified links named the doer, and the probe showed a link-FIRST order would demote correctly-named rows. The
    measured precedence (script `scripts/swimlane_probe.py`, task 1.0): own wording first, then the linked row at
    either endpoint, then a leading phrase only when it matches a captured name.
    """
    from ba_agent.schemas import LedgerItem as LI
    from ba_agent.schemas import SummaryDoc
    from ba_agent.spec import _swimlane_rows

    state = _state_with_sections()
    state.summary = SummaryDoc(
        project_name="Claims Portal",
        stakeholders=["Broker — submits claims", "Claims Desk Officer — triages claims"],
    )
    state.ledger.extend(
        [
            LI(
                id="INT-010",
                kind="requirement",
                title="Duplicate control",
                body="The Claims Desk Officer shall resolve duplicate candidates.",
            ),
            LI(id="FR-101", kind="requirement", title="Triage", body="The Claims Desk Officer reviews each claim."),
        ]
    )
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": (
                "flowchart TD\n"
                '    A["Broker submits claim"] --> D["Duplicate check result"]\n'
                '    D -- "exact duplicate" --> X["Claim blocked"]\n'
                '    D -- "clean" --> G["Pre-storage virus scan"]\n'
                '    G --> F["Claim decided"]\n'
                '    E["Claims Desk Officer triages claim"] --> F\n'
            ),
            "links": [
                {"step_ref": "D", "row_id": "INT-010"},
                {"step_ref": "E", "row_id": "FR-101"},
            ],
        }
    ]
    rows, unattributed, sources = _swimlane_rows(state)
    actors = {stage: actor for stage, actor, _action, _status in rows}
    # The lane the shipped table called actor "Duplicate" now inherits the doer named by its verified link.
    assert actors["Duplicate check result — exact duplicate"] == "Claims Desk Officer", rows
    # A step whose own wording names the doer keeps it: the verified link at E names the same actor, but a
    # linked row never overwrites a named one — the order the probe measured.
    assert actors["Claims Desk Officer triages claim"] == "Claims Desk Officer", rows
    # G's linked row names no captured role/system and its wording matches nothing: the gap stays reported,
    # and the regex is not allowed to invent "Pre-storage virus" as an actor.
    assert actors["Pre-storage virus scan"] == "Unattributed", rows
    assert sources["linked_row"] >= 1 and sources["lane_word"] == 0 and unattributed == 1, sources


def test_a_link_covering_a_dedup_dropped_row_is_dropped_never_mapped_twice():
    """Design line 107/244: dedupe on (stage, action) means a link covering only the dropped edge is dropped."""
    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            # Two source nodes carrying the same label and the same target: the second edge is dedup-dropped.
            "code": ('flowchart TD\n    A["Claim received"] --> B["Claim filed"]\n    C["Claim received"] --> B\n'),
            "links": [
                {"step_ref": "A", "row_id": "FR-101"},
                {"step_ref": "C", "row_id": "FR-102"},
            ],
        }
    ]
    state.ledger.append(
        LedgerItem(id="FR-101", kind="requirement", title="Intake", body="Brokers shall submit claims.")
    )
    state.ledger.append(LedgerItem(id="FR-102", kind="requirement", title="Filing", body="Brokers shall file claims."))
    stats = spec_stats(state)["swimlane_link_sources"]
    assert stats["verified"] == 1, stats
    assert stats["unverified"] == 1, stats
    assert stats["rows_cited"] == ["FR-101"], stats
    dropped = stats["dropped"][0]
    assert dropped["step_ref"] == "C" and dropped["row_id"] == "FR-102", dropped


def test_links_survive_the_state_json_round_trip_byte_for_byte():
    """Design NFR (determinism/replay): the claim stored on the diagram record survives a save/load."""
    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": 'flowchart TD\n    A["Broker submits claim"] --> B["Claim registered"]\n',
            "links": [{"step_ref": "A", "row_id": "FR-101"}],
        }
    ]
    state.ledger.append(
        LedgerItem(id="FR-101", kind="requirement", title="Intake", body="Brokers shall submit claims.")
    )
    payload = state.model_dump_json()
    reloaded = SessionState.model_validate_json(payload)
    assert reloaded.diagrams[0]["links"] == [{"step_ref": "A", "row_id": "FR-101"}]
    assert reloaded.diagrams[0]["code"] == state.diagrams[0]["code"]
    # The verdict is re-derived from the reloaded state — same counts, no re-mint, no rewrite.
    stats = spec_stats(reloaded)["swimlane_link_sources"]
    assert stats["verified"] == 1, stats
    assert stats["rows_cited"] == ["FR-101"], stats


def test_the_schema_declares_step_links_so_none_are_silently_dropped():
    """Design §Technical Plan (item 1): an undeclared `links` key would be dropped by _Strict with no warning."""
    from ba_agent.schemas import DiagramDraft, StepLink

    draft = DiagramDraft(
        title="t",
        diagram_type="flowchart",
        code='flowchart TD\n    A["x"] --> B["y"]\n',
        notes="",
        links=[StepLink(step_ref="A", row_id="FR-101")],
    )
    assert isinstance(draft.links[0], StepLink), draft.links
    assert draft.links[0].step_ref == "A" and draft.links[0].row_id == "FR-101"


def test_an_unverifiable_step_link_is_dropped_named_and_never_verified():
    """Point 1, P3: a link whose node is not in the shipped code, or whose row id is not in the register,
    is dropped, counted and named — never rendered as evidence."""
    from ba_agent.spec import render_swimlane_summary

    state = _state_with_sections()
    state.ledger.append(
        LedgerItem(id="FR-005", kind="requirement", title="Claim intake", body="Brokers shall submit claims.")
    )
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": 'flowchart TD\n    A["Broker submits claim"] --> B["Claim registered"]\n',
            "links": [
                {"step_ref": "ZZ", "row_id": "FR-005"},  # step not in the shipped code
                {"step_ref": "A", "row_id": "FR-999"},  # row id not in the ledger
            ],
        }
    ]
    body = render_swimlane_summary(state)
    stats = spec_stats(state)["swimlane_link_sources"]
    assert stats["verified"] == 0, stats
    assert stats["unverified"] == 2, stats
    assert sorted(v["row_id"] for v in stats["dropped"]) == ["FR-005", "FR-999"], stats
    assert "dropped (FR-005, FR-999)" in body, body
    findings = {f.code: f for f in lint_spec(state)}
    assert "swimlane_link_coverage" in findings, findings
    assert "0 of 2" in findings["swimlane_link_coverage"].message, findings["swimlane_link_coverage"].message


def test_a_legacy_diagram_without_links_keeps_the_footer_and_is_silent():
    """Legacy legs carry no links: the footer prints no claim line, the stats say zero, lint stays quiet."""
    from ba_agent.spec import render_swimlane_summary

    state = _state_with_sections()
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": 'flowchart TD\n    A["Broker submits claim"] --> B["Claim registered"]\n',
        }
    ]
    body = render_swimlane_summary(state)
    stats = spec_stats(state)["swimlane_link_sources"]
    assert stats["verified"] == 0 and stats["unverified"] == 0, stats
    assert stats["unlinked"] == 1, stats  # one row, no link covering it
    assert "verified ledger link" not in body, body
    assert "swimlane_link_coverage" not in {f.code for f in lint_spec(state)}


def test_a_generated_story_is_marked_cited_and_never_minted_twice():
    """Point 4, P3: an FR the writer provably did not cover mints a US id, marked and cited in the same table."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases="### UC-01 · Approve exception\n- **US-01** As a broker, I want to submit claims.\n"
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker — submit claims"])
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Claim submission",
            body="The broker shall submit a claim with attachments within the same session.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Broker",
        )
    )
    body = render_user_stories_by_role(state)
    assert "### Broker" in body, body
    # The FR shares words with the captured story, so nothing is generated for it — captured wins.
    first_render = state.generated_stories
    assert first_render == [], first_render
    second_render = render_user_stories_by_role(state)
    assert second_render == body, (first_render, second_render, body)


def test_a_missing_story_is_generated_marked_and_then_stable():
    """Point 4, P3: an FR with no captured story and a role evidence mints a derived story, stored on state."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases="### UC-01 · Approve exception\n- **US-01** As a broker, I want to view the dashboard.\n"
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker — view the dashboard"])
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Claim attachment",
            body="The broker shall attach supporting files to every claim before submission.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Broker",
        )
    )
    body = render_user_stories_by_role(state)
    generated = state.generated_stories
    assert [g.id for g in generated] == ["US-001"], generated
    assert generated[0].source_fr == "FR-001", generated
    assert generated[0].role == "Broker", generated
    assert generated[0].provenance == "standard", generated
    assert "derived — not sponsor-captured" in body, body
    assert "FR-001" in body, body
    # A second render never re-mints: the ids stay byte-stable.
    again = render_user_stories_by_role(state)
    assert again == body, (generated, again)
    assert [g.id for g in state.generated_stories] == ["US-001"], state.generated_stories


def test_an_unresolvable_fr_is_listed_in_section_14_and_not_invented():
    """Point 4, P3: an FR with no role evidence prints 'no story captured for' — never an invented story."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases="### UC-01 · Approve exception\n- **US-01** As a broker, I want to view the dashboard.\n"
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker — view the dashboard"])
    state.ledger.append(
        LedgerItem(
            id="FR-009",
            kind="requirement",
            title="Retention",
            body="The system shall retain submitted claims for the configured retention period.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Systems",
        )
    )
    body = render_user_stories_by_role(state)
    assert state.generated_stories == [], state.generated_stories
    assert "FR-009" not in body, body  # never printed as a story row
    section14 = render_open_questions(state)
    assert "### No story captured for" in section14, section14
    assert "FR-009" in section14, section14


def test_section_14_counts_generated_stories_separately_from_gaps():
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases="### UC-01 · Approve exception\n- **US-01** As a broker, I want to view the dashboard.\n"
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker — view the dashboard"])
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Claim attachment",
            body="The broker shall attach supporting files to every claim before submission.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Broker",
        )
    )
    render_user_stories_by_role(state)
    section14 = render_open_questions(state)
    assert "### Generated stories (derived — not sponsor-captured)" in section14, section14
    assert "US-001" in section14, section14
    assert "FR-001" in section14, section14


def test_one_state_flows_through_the_link_actor_and_story_surfaces_consistently():
    """One state drives all three new surfaces end to end: footer counts, section 9 marks, section 14 gap."""
    from ba_agent.schemas import SummaryDoc
    from ba_agent.spec import render_swimlane_summary

    state = _state_with_sections(
        use_cases="### UC-01 · Submit claim\n- **US-01** As a broker, I want to submit claims, so I can get them registered.\n"
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker — submit claims"])
    state.ledger.append(
        LedgerItem(
            id="FR-101",
            kind="requirement",
            title="Claim submission",
            body="Brokers shall submit claims to the claims office.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Broker",
        )
    )
    state.ledger.append(
        LedgerItem(
            id="FR-102",
            kind="requirement",
            title="Claim reminder",
            body="Brokers shall receive a reminder when a claim is due.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Broker",
        )
    )
    state.diagrams = [
        {
            "id": "DIAG-1",
            "type": "mermaid",
            "title": "Claim flow",
            "code": ('flowchart TD\n    A["Broker submits claim"] --> B["Claim registered"]\n'),
            "links": [
                {"step_ref": "A", "row_id": "FR-101"},
                {"step_ref": "B", "row_id": "FR-999"},
            ],
        }
    ]
    body = render_swimlane_summary(state)
    assert "1 step carries a verified ledger link" in body, body
    assert "1 link dropped" in body, body
    assert "FR-101" not in body  # ids ride the manifest, not the footer

    stats = spec_stats(state)
    assert stats["swimlane_link_sources"]["verified"] == 1, stats["swimlane_link_sources"]
    assert stats["swimlane_link_sources"]["rows_cited"] == ["FR-101"], stats
    assert (
        sum(stats["swimlane_actor_sources"].values()) == 1
    )  # one step, named by the role in its own wording (this fixture carries the Broker persona)
    assert stats["permission_matrix"]["actions"] >= 2  # both FRs surface in the matrix evidence

    stories = render_user_stories_by_role(state)
    generated = state.generated_stories
    assert [g.source_fr for g in generated] == ["FR-102"], generated
    assert "derived — not sponsor-captured" in stories, stories
    assert "FR-102" in stories, stories

    section14 = render_open_questions(state)
    assert "### Generated stories (derived — not sponsor-captured)" in section14, section14
    assert "FR-102" in section14, section14


def test_the_tbd_count_says_which_kind_of_placeholder_it_is():
    """A bare "127 TBD" was quoted four different ways in one review; the finding now says what it counted.

    The assembler prints `_TBD: …_` notes where the ledger could not fill a section - that is the report of a gap, and
    blanking it would hide it. A `TBD` the writer leaves in prose is a drafting failure. Both are counted, one number
    is never presented as if it meant one thing.
    """
    state = _state_with_sections(
        scope="We will not build a mobile app. _TBD: the retention period is not stated._",
        risks_and_assumptions="- _TBD: no assumption captured for broker adoption._",
    )
    document = assemble_spec(state)
    state.spec_markdown = document  # what the shipped bundle carries, so the counts are the shipped ones
    stats = spec_stats(state)
    total = stats["tbd_placeholders"]
    drafted = stats["tbd_placeholders_in_drafted_prose"]
    assert total >= 2 and drafted <= total, stats

    finding = next(f for f in lint_spec(state, document=document) if f.code == "too_many_tbd")
    assert "drafted prose" in finding.message and "gap notes" in finding.message, finding.message
    assert f"{drafted} left in drafted prose" in finding.message, finding.message


def test_the_glossary_defines_the_words_that_decide_whether_a_row_is_a_commitment():
    """The delivered glossaries defined `FR` and left `may`, `should` and the matrix `—` undefined.

    A sponsor signing a document that says the system `may` log a claim is signing a different obligation than one that
    says it `must`, and neither leg said which. The notation block is generated from the id families the ledger actually
    uses - a legend for a family this project never used is noise - and skips terms the writer already defined, which is
    what the delivered Acronyms tables do for FR/NFR/DAT/INT/KPI.
    """
    from ba_agent.spec import ensure_notation_rows

    state = SessionState(session_id="s-notation", brief="Claims portal")
    state.ledger.extend(
        [
            LedgerItem(id="FR-001", kind="requirement", title="Intake form", body="The system shall accept claims."),
            LedgerItem(id="RISK-001", kind="risk", title="Broker adoption", body="Brokers may not adopt the portal."),
        ]
    )
    drafted = "### Acronyms\n\n| Term | Definition |\n| --- | --- |\n| FR | Functional requirement |\n"

    body = ensure_notation_rows(drafted, state)
    for term in ("| may |", "| should |", "| must |", "| — |", "| RISK-### |"):
        assert term in body, body
    assert "| FR-### |" not in body and body.count("| FR |") == 1, body  # the writer defined it already
    assert "| INT-### |" not in body and "| KPI-### |" not in body, body  # families this ledger never used
    assert ensure_notation_rows(body, state) == body  # a second pass adds nothing


def test_nfr_topics_detect_usability_and_maintainability():
    from ba_agent.spec import nfr_topics_mentioned

    topics = nfr_topics_mentioned(
        "The portal must meet WCAG 2.2 AA accessibility on staff screens, and every release must ship through a "
        "testable CI build with a documented deployment and rollback plan."
    )
    assert {"usability", "maintainability"} <= topics, topics


def test_section_4_is_rebuilt_on_the_five_reference_subsections():
    state = _state_with_sections(
        non_functional_requirements="### Security\nAll traffic is encrypted in transit.\n" + "s" * 300
    )
    for ledger_id, title, body, acceptance in (
        (
            "NFR-001",
            "Portal uptime",
            "The system shall hold 99.5% monthly uptime.",
            ["99.5% availability, measured monthly"],
        ),
        (
            "NFR-002",
            "Claim list speed",
            "The system shall render the claim list with a response time under 2 seconds.",
            ["under 2 seconds with 50 claims"],
        ),
        (
            "NFR-003",
            "Accessible staff screens",
            "The system shall meet WCAG 2.2 AA on staff screens.",
            ["keyboard navigable, audited each release"],
        ),
        (
            "NFR-004",
            "Rollback plan",
            "The system shall keep a documented deployment and rollback plan.",
            ["staging deploy and rollback rehearsed per release"],
        ),
    ):
        state.ledger.append(
            LedgerItem(
                id=ledger_id,
                kind="requirement",
                title=title,
                body=body,
                category=RequirementCategory.NON_FUNCTIONAL,
                acceptance=acceptance,
            )
        )

    document = assemble_spec(state)
    expected = [
        "### 4.1 Availability and Reliability",
        "### 4.2 Security and Compliance",
        "### 4.3 Performance and Capacity",
        "### 4.4 Usability",
        "### 4.5 Maintainability and Integration Lifecycle",
    ]
    positions = [document.index(heading) for heading in expected]
    assert positions == sorted(positions), document

    # Ledger rows land in their subsection as `| ID | Requirement | Target |`, threshold in the Target column.
    assert (
        "| NFR-001 | The system shall hold 99.5% monthly uptime. | 99.5% availability, measured monthly |" in document
    ), document
    # Written prose survives under the canonical heading; the model's ad-hoc heading is replaced, not duplicated.
    assert "### 4.2 Security and Compliance\n\nAll traffic is encrypted in transit." in document, document
    assert "### Security\n" not in document, document

    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=1)}
    assert "nfr_subsections" in codes, codes


def test_a_placeholder_in_drafted_prose_is_a_blocker_and_the_assembler_note_is_not():
    """Zero-TBD-in-body policy: the rule forbids the *writer's* placeholder, not the gap report."""
    from ba_agent.spec import assemble_spec, lint_spec, spec_stats

    state = _state_with_sections(introduction="_TBD: name the sponsor._ " + "i" * 400)
    assemble_spec(state)
    assert spec_stats(state)["tbd_placeholders"] >= 1
    assert spec_stats(state)["tbd_placeholders_in_drafted_prose"] == 1, spec_stats(state)

    hits = [f for f in lint_spec(state, min_functional_requirements=0) if f.code == "tbd_placeholder_in_prose"]
    assert len(hits) == 1, hits
    assert hits[0].severity == "blocker", hits[0]
    # The section id is the point: `dirty_sections` consumes it, so the next round re-drafts only this section.
    assert hits[0].section_id == "introduction", hits[0]

    # The assembler's own note (`_TBD: no risks have been recorded — …_`) reports a gap the ledger could not
    # fill. It is still counted as a placeholder, but making it a blocker would push the loop to re-draft a
    # section whose emptiness is the truth, so it must not fire.
    quiet = _state_with_sections(introduction="i" * 400, scope="s" * 400)
    document = assemble_spec(quiet)
    assert "_TBD: no risks have been recorded" in document, document
    assert not [f for f in lint_spec(quiet, min_functional_requirements=0) if f.code == "tbd_placeholder_in_prose"], (
        document
    )


def test_a_generated_gap_note_is_not_drafted_placeholder():
    """`drafted_tbd_gaps` reads `state.sections` only — generated bodies cannot trip the policy."""
    from ba_agent.schemas import LedgerItem, Phase, QuestionState, SessionState
    from ba_agent.spec import assemble_spec, drafted_tbd_gaps

    state = SessionState(session_id="s-1", project="Claims Portal", phase=Phase.DRAFT)
    state.questions = [QuestionState(id=1, text="What does the product do?", subject="Product Overview")]
    state.ledger = [
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Broker claim submission",
            body="Brokers submit claims and check their status.",
            category="functional",
            priority="must",
            acceptance=["A submitted claim is retrievable by id"],
            subject="Product Overview",
            source_q=1,
        )
    ]
    document = assemble_spec(state)
    assert "_TBD:" in document, document[:600]
    assert drafted_tbd_gaps(state) == []


def test_lint_flags_metric_and_integration_gaps_and_clears_when_ledger_has_them():
    state = _state_with_sections(
        introduction="### Background\n" + "i" * 250,
        scope="### In Scope\n" + "s" * 250,
        functional_requirements="### Booking\n" + "f" * 450,
        non_functional_requirements="### Performance\n" + "n" * 250,
        roles_personas="### Staff\n" + "r" * 200,
        assumptions_constraints="### Assumptions\n" + "a" * 250,
        kpis="| KPI | Definition | Target |\n|---|---|---|\n| Orders | Count | 100 |\n" + "k" * 200,
        integrations="### POS API\n" + "t" * 250,
    )
    state.sections["use_cases"] = "### UC-01 · Submit claim\n" + "u" * 600
    state.sections["glossary"] = "### Business terms\n- **Claim** — a request.\n" + "g" * 200
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim online",
            body="The system shall submit claims; FR-001 is referenced here.",
            category=RequirementCategory.FUNCTIONAL,
            acceptance=["Under 10 seconds"],
        )
    )

    codes = {finding.code for finding in lint_spec(state, min_functional_requirements=1)}
    assert {"no_success_metrics", "no_integrations"} <= codes, codes

    for ledger_id, category in (
        ("REP-001", RequirementCategory.REPORTING),
        ("INT-001", RequirementCategory.INTEGRATION),
    ):
        state.ledger.append(
            LedgerItem(
                id=ledger_id,
                kind="requirement",
                title="Orders by status daily",
                body="The system shall report order counts daily.",
                category=category,
            )
        )
    codes_after = {finding.code for finding in lint_spec(state, min_functional_requirements=1)}
    assert not ({"no_success_metrics", "no_integrations"} & codes_after), codes_after


# --------------------------------------------------------------------------- sandbox


def test_sandbox_blocks_path_escape(tmp_path):
    writable = tmp_path / "outputs"
    writable.mkdir()
    sandbox = Sandbox(writable_roots=[writable])

    sandbox.write_text("ok.md", "hello")
    assert (writable / "ok.md").read_text(encoding="utf-8") == "hello"

    with pytest.raises(SandboxError):
        sandbox.resolve("../../Windows/system32/evil.txt", write=True)
    with pytest.raises(SandboxError):
        sandbox.resolve(str(tmp_path / "outside.txt"), write=False)


# --------------------------------------------------------------------------- knowledge


@pytest.mark.asyncio
async def test_knowledge_search_finds_relevant_chunk_without_embeddings(services):
    service: KnowledgeService = services.knowledge
    (services.config.root / "data").mkdir(exist_ok=True)
    (services.config.root / "data" / "ba-guide.md").write_text(
        "# Interview guide\n\nAsk about non-functional requirements such as latency, availability and GDPR "
        "compliance. Repeat for every stakeholder group.\n\n" + "Unrelated filler text. " * 40,
        encoding="utf-8",
    )

    result = await service.index_directory()
    assert result["indexed"] == 1

    hits = await service.search("GDPR latency availability", k=3)
    assert hits and "non-functional" in hits[0].text.lower()


@pytest.mark.asyncio
async def test_reindexing_the_same_file_does_not_duplicate_chunks(services):
    service: KnowledgeService = services.knowledge
    data_dir = services.config.root / "data"
    data_dir.mkdir(exist_ok=True)
    (data_dir / "same.md").write_text("Content about scope in and out of the project. " * 30, encoding="utf-8")

    await service.index_directory()
    second = await service.index_directory()

    assert second["skipped"] == 1 and second["indexed"] == 0
    assert service.status()["chunks"] > 0


def test_extract_main_content_prefers_article():
    html = """<html><head><title>Page</title></head><body>
      <nav>" + "navigation junk " * 50 + "</nav>
      <article><h1>Requirements elicitation</h1><p>{}</p></article>
      <footer>{}</footer></body></html>""".format("Real content about interviews. " * 40, "footer noise " * 60)

    title, text = extract_main_content(html, "https://example.com/post")
    assert title == "Requirements elicitation"
    assert "Real content" in text


def test_web_extraction_keeps_block_structure_so_the_page_chunkes():
    """A page whose HTML has no blank lines used to clean to a single space-filled line.

    Measured on the reference corpus: `requiment.com/the-most-asked-questions-about-requirements-gathering/`
    cleaned to 21,512 characters with **zero** newlines, so heading-aware chunking returned one 900-character
    chunk and dropped 96 % of the page before a retriever could see it.
    """
    paragraphs = "".join(
        f"<h2>Question {i}</h2><p>{'What does the process look like today and where does it break? ' * 6}</p>"
        for i in range(12)
    )
    html = (
        f"<html><head><title>Asked</title></head><body><article><h1>Most asked</h1>{paragraphs}</article></body></html>"
    )

    _title, text = extract_main_content(html, "https://example.com/asked")
    assert "\n\n" in text, "blocks must survive cleaning or the chunker sees one flat line"
    assert "## Question 1" in text, "headings become markdown so section splitting has something to split on"

    chunks = chunk_text(text, 900, 140)
    assert len(chunks) > 1
    covered = sum(len(c) for c in chunks)
    assert covered >= 0.9 * len(text), f"only {covered}/{len(text)} characters made it into the index"
    assert all(len(c) <= 900 for c in chunks)


def test_a_long_single_line_document_is_not_indexed_as_one_truncated_chunk():
    text = " ".join(f"Requirement number {i} states that the portal must behave predictably." for i in range(120))
    assert "\n" not in text
    chunks = chunk_text(text, 900, 140)
    assert len(chunks) > 1
    assert sum(len(c) for c in chunks) >= 0.9 * len(text)


def test_the_pinned_corpus_manifest_carries_every_listed_source():
    """The corpus is a shipped artifact: its manifest must exist, hash it, and refuse a truncated source."""
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    manifest = root / "corpus" / "manifest.json"
    if not manifest.exists():  # pragma: no cover - the manifest is committed
        pytest.skip("corpus/manifest.json is not present")

    import importlib.util

    spec = importlib.util.spec_from_file_location("corpus_manifest", root / "scripts" / "corpus_manifest.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.main(["check"]) == 0, "corpus drift, a missing source or a one-chunk truncation"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["totals"]["documents"] >= 20
    assert data["totals"]["chunks"] >= 400
    for source in data["sources"]:
        if source.get("status") == "unavailable":
            assert source["reason"], f"{source['source_url']} is unavailable without a recorded reason"
            continue
        assert source["sha256"] and source["chunks"] > 0
        assert not (source["chunks"] == 1 and source["text_chars"] > 3 * data["chunk_size"])


# --------------------------------------------------------------------------- store


def test_event_log_replay_is_ordered_and_cursorable(services):
    state = services.store.create_session(brief="cursor test")
    first = services.store.log_event(state.session_id, "step_start", {"phase": "intake"})
    second = services.store.log_event(state.session_id, "question", {"id": 1})

    all_events = services.store.get_events(state.session_id)
    assert [event["id"] for event in all_events] == sorted(event["id"] for event in all_events)
    assert [first, second] == [all_events[0]["id"], all_events[-1]["id"]]

    tail = services.store.get_events(state.session_id, after_id=first)
    assert len(tail) == 1 and tail[0]["type"] == "question"


def test_session_state_roundtrips_through_sqlite(services):
    state = services.store.create_session(brief="roundtrip")
    state.ledger.append(
        LedgerItem(id="FR-001", kind="requirement", title="T", body="B", category=RequirementCategory.FUNCTIONAL)
    )
    services.store.save_state(state)

    loaded = services.store.load_state(state.session_id)
    assert loaded is not None and loaded.requirements()[0].id == "FR-001"


# --------------------------------------------------------------------------- model routing


def test_session_model_prefers_the_role_override_then_the_default():
    from ba_agent.services import session_model

    state = SessionState(session_id="s", brief="b")
    assert session_model(state, "writer") is None

    state.model_overrides = {"default": "session-model"}
    assert session_model(state, "writer") == "session-model"

    state.model_overrides["writer"] = "big-writer"
    assert session_model(state, "writer") == "big-writer"
    assert session_model(state, "critic") == "session-model"

    state.model_overrides = {"default": "   "}
    assert session_model(state, "writer") is None


def test_sandbox_resolves_relative_reads_against_every_root(tmp_path):
    outputs = tmp_path / "outputs"
    data = tmp_path / "data"
    outputs.mkdir()
    data.mkdir()
    (data / "guide.md").write_text("kb", encoding="utf-8")

    sandbox = Sandbox(writable_roots=[outputs, data])

    assert sandbox.resolve("guide.md").parent == data.resolve()  # found in the second root
    assert sandbox.resolve("new.md", write=True).parent == outputs.resolve()  # writes use the primary root


# --------------------------------------------------------------------------- cli console encoding


def test_cli_reports_survive_a_legacy_windows_console(monkeypatch):
    """A cp1252 console used to raise UnicodeEncodeError while printing the doctor report and the
    serve banner (both contain →). The CLI must reconfigure its streams before printing."""
    import io
    import sys

    from ba_agent import cli

    legacy = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict", newline="")
    monkeypatch.setattr(sys, "stdout", legacy)
    monkeypatch.setattr(sys, "stderr", legacy)

    cli.configure_console()

    report = cli._format_doctor(
        {
            "backend": {
                "provider": "lmstudio",
                "base_url": "http://127.0.0.1:1234/v1",
                "reachable": True,
                "chat_models": 3,
                "loaded": ["qwen3.8-flash-next"],
                "tool_capable": [],
                "default_model": None,
            },
            "embeddings": {"model": "nomic", "available": False, "vector_search_enabled": False},
            "knowledge": {"documents": 0, "chunks": 0, "bm25": False},
            "paths": {"project_root": ".", "db": "state/ba_agent.db", "outputs": "outputs"},
        }
    )
    print(report)  # would raise UnicodeEncodeError before the fix
    legacy.flush()
    assert "→" in report
    assert sys.stdout.encoding.lower().replace("-", "") == "utf8"


# --------------------------------------------------------------------------- thinking-model output starvation


async def test_stream_text_retries_uncapped_when_the_budget_is_spent_on_reasoning(config, monkeypatch):
    """A thinking model (e.g. Qwen3 via LM Studio) can spend its entire max_tokens budget on internal
    reasoning and end the stream with zero visible content and no error. The gateway must retry once
    without a cap instead of handing the caller an empty section."""
    from types import SimpleNamespace

    from ba_agent.events import EventType
    from ba_agent.models import ModelGateway

    config.provider = "lmstudio"  # keep resolve_model offline (the shipped default is strata now)
    config.lmstudio.default_model = "fake-model"  # keep resolve_model offline
    gateway = ModelGateway(config)
    caps_seen: list[int | None] = []

    class _FakeRun:
        def __init__(self, cap):
            self.cap = cap

        async def astream(self, messages):
            caps_seen.append(self.cap)
            if self.cap is not None:
                return  # budget spent on invisible reasoning → empty stream, no error
            yield SimpleNamespace(content="The system shall let brokers submit claims online.", additional_kwargs={})

    monkeypatch.setattr(
        gateway,
        "chat",
        lambda model, temperature=None, max_output_tokens=None, streaming=False: _FakeRun(max_output_tokens),
    )

    warnings: list[dict] = []

    async def emit(event_type, payload):
        if event_type == EventType.WARNING:
            warnings.append(payload)

    result = await gateway.stream_text(system_prompt="s", user_prompt="u", max_output_tokens=2048, emit=emit)

    assert caps_seen == [2048, None]  # capped attempt first, then the uncapped retry
    assert "submit claims" in result.text
    assert result.error is None
    assert any("internal reasoning" in w.get("message", "") for w in warnings)


async def test_stream_text_does_not_retry_when_output_arrives(config, monkeypatch):
    from types import SimpleNamespace

    from ba_agent.models import ModelGateway

    config.provider = "lmstudio"  # keep resolve_model offline (the shipped default is strata now)
    config.lmstudio.default_model = "fake-model"
    gateway = ModelGateway(config)
    caps_seen: list[int | None] = []

    class _FakeRun:
        def __init__(self, cap):
            self.cap = cap

        async def astream(self, messages):
            caps_seen.append(self.cap)
            yield SimpleNamespace(content="A perfectly good section body.", additional_kwargs={})

    monkeypatch.setattr(
        gateway,
        "chat",
        lambda model, temperature=None, max_output_tokens=None, streaming=False: _FakeRun(max_output_tokens),
    )

    result = await gateway.stream_text(system_prompt="s", user_prompt="u", max_output_tokens=2048)

    assert caps_seen == [2048]  # no retry when the first attempt produced text
    assert "section body" in result.text


# --------------------------------------------------------------------------- markdown cleanup / JSON envelope


def test_clean_markdown_unwraps_a_json_envelope():
    """Some models wrap a plain-Markdown answer in {section_id, markdown} despite instructions."""
    import json as _json

    from ba_agent.schemas import clean_markdown

    payload = _json.dumps(
        {"section_id": "introduction", "markdown": "### Purpose\nThe system shall do things properly."}
    )
    assert clean_markdown(payload) == "### Purpose\nThe system shall do things properly."


def test_clean_markdown_leaves_json_without_a_content_key_alone():
    import json as _json

    from ba_agent.schemas import clean_markdown

    text = _json.dumps({"status": "ok", "note": "not a section wrapper"}) + "\n\nMore prose follows."
    assert clean_markdown(text) == text.strip()


def test_clean_markdown_leaves_plain_prose_alone():
    from ba_agent.schemas import clean_markdown

    text = "### Purpose\nThe system shall do things properly, with tables and lists."
    assert clean_markdown(text) == text


def test_session_state_rejects_binary_diagram_payloads():
    """The state is persisted as JSON, so a raw image in a diagram dict must fail at construction — not
    silently at save time, where the traceback points at the wrong layer."""
    from ba_agent.schemas import SessionState

    SessionState(session_id="ok", brief="b", diagrams=[{"title": "t", "png_path": "d.png"}])
    with pytest.raises(ValueError, match="raw bytes"):
        SessionState(session_id="bad", brief="b", diagrams=[{"title": "t", "png": b"\x89PNG\r\n\x1a\n"}])


# --- identifier ownership (OpenSpec change fix-deterministic-spine-and-telemetry) -----------------------


def test_identifiers_are_minted_from_a_counter_per_kind():
    """Run #9 shipped FR-017 beside KPI-032 because one sequence served every kind."""
    state = SessionState(session_id="ids", brief="b")
    facts = [state.mint_id("fact") for _ in range(3)]
    functional = [state.new_requirement_id(RequirementCategory.FUNCTIONAL) for _ in range(2)]
    reporting = state.new_requirement_id(RequirementCategory.REPORTING)
    decisions = [state.mint_id("decision") for _ in range(2)]

    assert facts == ["FACT-001", "FACT-002", "FACT-003"]
    assert functional == ["FR-001", "FR-002"]
    assert reporting == "KPI-001"
    assert decisions == ["DECISION-001", "DECISION-002"]
    assert state.id_seq == {"FACT": 3, "FR": 2, "KPI": 1, "DECISION": 2}


def test_a_loaded_state_mints_past_the_identifiers_it_already_carries():
    """States written before per-kind counters carry numbers like FACT-61; the next mint must not collide."""
    state = SessionState(session_id="legacy", brief="b")
    state.ledger.append(LedgerItem(id="FACT-61", kind="fact", body="an old fact"))
    state.ledger.append(LedgerItem(id="FR-017", kind="requirement", body="an old requirement"))

    assert state.mint_id("fact") == "FACT-062"
    assert state.new_requirement_id(RequirementCategory.FUNCTIONAL) == "FR-018"


def test_drafting_an_identifier_the_ledger_does_not_own_is_a_blocker():
    state = _state_with_sections(functional_requirements="FR-001 Submit claims.\nFR-077 A row the model invented.\n")
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim",
            body="The system shall accept a claim.",
            category=RequirementCategory.FUNCTIONAL,
        )
    )
    codes = {item.code: item for item in lint_spec(state, min_functional_requirements=0)}
    assert "drafted_identifiers_invented" in codes, codes
    assert codes["drafted_identifiers_invented"].severity == "blocker"
    assert "FR-077" in codes["drafted_identifiers_invented"].message


def test_a_hole_inside_a_register_is_reported_as_a_second_minting_site():
    state = _state_with_sections()
    for number in (1, 2, 5):
        state.ledger.append(
            LedgerItem(
                id=f"FR-{number:03d}",
                kind="requirement",
                body=f"requirement {number}",
                category=RequirementCategory.FUNCTIONAL,
            )
        )
    codes = {item.code for item in lint_spec(state, min_functional_requirements=0)}
    assert "register_identifiers_gapped" in codes, codes


def test_a_section_left_empty_is_labelled_as_generated():
    """Run #9 drafted nothing for `user_stories` and the shipped document carried 15 generated story rows with
    no label — the reader could not tell authored content from ledger output."""
    state = _state_with_sections(user_stories="")
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit claim",
            body="As a Broker, I want to submit a claim, so that it is processed.",
            category=RequirementCategory.FUNCTIONAL,
        )
    )
    findings = [
        item for item in lint_spec(state, min_functional_requirements=0) if item.code == "auto_filled_subsections"
    ]
    flagged = {item.section_id for item in findings}
    assert "user_stories" in flagged, flagged
    assert findings[0].severity == "warning", findings
    #: A section that ships with nothing at all is a different failure — `missing_section` already covers it.
    assert "functional_requirements" not in flagged, flagged


def test_a_row_filed_in_the_wrong_register_is_a_blocker():
    """`docs/baseline/03` counted 8 of run #9's 16 section-4 rows carrying `FR-`/`INT-`/`DAT-` ids by hand.
    Those ids are owned by real ledger rows, so the invented-id check cannot see them: the row is fine, the
    filing is wrong. This check reproduces that count mechanically."""
    state = _state_with_sections(
        non_functional_requirements=(
            "| ID | Requirement | Target |\n|---|---|---|\n"
            "| NFR-001 | Portal is available 99.5% of business hours. | 99.5% |\n"
            "| FR-009 | The portal must display a search result. | TBD |\n"
            "| DAT-005 | Claim attachment records exist. | TBD |\n"
        )
    )
    state.ledger.append(
        LedgerItem(id="NFR-001", kind="requirement", body="row NFR-001", category=RequirementCategory.NON_FUNCTIONAL)
    )
    state.ledger.append(
        LedgerItem(id="FR-009", kind="requirement", body="row FR-009", category=RequirementCategory.FUNCTIONAL)
    )
    state.ledger.append(
        LedgerItem(id="DAT-005", kind="requirement", body="row DAT-005", category=RequirementCategory.DATA)
    )
    findings = {item.code: item for item in lint_spec(state, min_functional_requirements=0)}
    finding = findings["identifier_section_mismatch"]
    assert finding.severity == "blocker", finding
    assert "FR-009 (non_functional_requirements)" in finding.message, finding.message
    # A `DAT-` row in section 4 is NOT a misfiling: `_nfr_rows_for_topic` fills that section from the non-functional
    # AND the data registers on purpose (an audit trail or a retention rule is a quality commitment, and no
    # other register prints data rows), so section 4 is where the data register lives. The baseline counted
    # DAT ids among run #9's hand-filed rows because that run wrote them without owning them; the check cannot
    # tell those two apart from the id alone, and blocking the assembler's own table is the worse error.
    assert "DAT-005" not in finding.message, finding.message
    assert "NFR-001" not in finding.message, finding.message


def test_an_unsourced_claim_is_named_and_counted():
    """A constraint nobody stated is a commitment nobody agreed to — Run #9 shipped Source cells reading TBD."""
    state = _state_with_sections()
    state.ledger.append(LedgerItem(id="CONSTRAINT-001", kind="constraint", body="No cloud hosting"))
    state.ledger.append(
        LedgerItem(id="CONSTRAINT-002", kind="constraint", body="SAML only", constraint_type="Technical", source_q=4)
    )
    state.ledger.append(LedgerItem(id="DECISION-001", kind="decision", body="Ship read-only first"))
    # A note the summary-approval gate wrote is accounted for by its own stamp, not by a question number.
    # A human-channel label grounds it; a model/simulated self-label does not (A2: grounding rule).
    state.ledger.append(
        LedgerItem(
            id="DECISION-002",
            kind="decision",
            body="The rejected summary dropped the refund path.",
            subject="summary review",
            provenance="standard",
            source_channel="human",
        )
    )

    finding = next(item for item in lint_spec(state, min_functional_requirements=0) if item.code == "ungrounded_claims")
    assert "CONSTRAINT-001" in finding.message and "DECISION-001" in finding.message, finding.message
    assert "CONSTRAINT-002" not in finding.message, finding.message
    assert "DECISION-002" not in finding.message, finding.message

    census = claim_provenance(state)
    # The census and the finding must agree: DECISION-002 carries a human-channel label, so it is grounded.
    assert census["claims_total"] == 4, census
    assert census["claims_grounded"] == 2, census
    assert census["claims_ungrounded"] == 2, census
    assert census["claims_by_provenance"]["standard"] == 1, census
    assert census["claims_ungrounded"] == 2 and census["claims_by_provenance"]["said"] == 3, census
    assert census["registers"] == {"CONSTRAINT": 2, "DECISION": 2}, census

    document = assemble_spec(state)
    assert "| Constraint | Type | Impact | Source |" in document, document
    assert "| TBD |" in document, document


def test_a_standard_practice_claim_is_labelled_as_not_stakeholder_stated():
    state = _state_with_sections()
    state.ledger.append(
        LedgerItem(id="CONSTRAINT-001", kind="constraint", body="Log retention 7 years", provenance="standard")
    )
    document = assemble_spec(state)
    assert "standard practice, not stakeholder-stated" in document, document


def test_an_untouched_ledger_kind_is_reported_rather_than_silent():
    state = _state_with_sections()
    state.ledger.append(LedgerItem(id="RISK-001", kind="risk", body="vendor lock-in"))
    codes = [item for item in lint_spec(state, min_functional_requirements=0) if item.code == "register_empty_kind"]
    named = {item.message for item in codes}
    assert any("decision" in message for message in named), named
    assert not any("risk row was captured" in message for message in named), named


async def test_streaming_calls_report_their_prompt_size(config, monkeypatch):
    """stream_text used to add nothing to usage except a call count, so prompt-cost claims were guesses."""
    from types import SimpleNamespace

    from ba_agent.events import EventType
    from ba_agent.models import ModelGateway

    config.provider = "lmstudio"  # keep resolve_model offline (the shipped default is strata now)
    config.lmstudio.default_model = "fake-model"
    gateway = ModelGateway(config)

    class _FakeRun:
        async def astream(self, messages):
            yield SimpleNamespace(content="The system shall let brokers submit claims online.", additional_kwargs={})

    monkeypatch.setattr(gateway, "chat", lambda model, **kwargs: _FakeRun())

    logged: list[dict] = []

    async def emit(event_type, payload):
        if event_type == EventType.LOG and payload.get("category") == "model_call":
            logged.append(payload)

    system_prompt = "s" * 400
    await gateway.stream_text(system_prompt=system_prompt, user_prompt="u" * 60, emit=emit)

    assert gateway.usage["prompt_chars"] >= len(system_prompt) + 60, gateway.usage
    assert logged and logged[-1]["method"] == "stream_text", logged
    assert logged[-1]["prompt_chars"] >= len(system_prompt) + 60


def test_evidence_documents_cite_paths_that_exist():
    """The measurements in `docs/` are the argument for this project's design; a citation to a file that no longer
    exists — or to a line past the end of a moved file — is how a stale number keeps looking authoritative.
    `scripts/doc_link_check.py` turns the citation list into a gate, and this test keeps the gate honest.

    The gate resolves baseline citations against the AutoGen reference project beside this repository, so it is only
    meaningful where that checkout exists."""
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    baseline = root.parent / "TFM_BA_GPT"
    if not baseline.exists():  # pragma: no cover - the reference checkout is optional here
        pytest.skip("the AutoGen reference project is not beside this repository")

    spec = importlib.util.spec_from_file_location("doc_link_check", root / "scripts" / "doc_link_check.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    problems = module.main([str(root / "docs"), "--baseline-root", str(baseline)])
    assert problems == 0, "broken citations in docs/ — see the printed list"


def test_a_stored_writer_snapshot_gets_its_register_rows_owned():
    """A dash where an id belongs reads to a sponsor as a commitment nobody owns.

    Both Phase-4 legs shipped such rows - 15 and 28 of them, in sections 4.2 to 4.5 and in a register table that
    landed under 10.3 - and the assembler's subsection rules never saw them because the stored snapshot is the
    path that runs, with `assemble_spec` only the fallback.
    """
    state = SessionState(session_id="s-own", brief="brief")
    snapshot = (
        "## 4. Non-Functional Requirements\n\n"
        "### 4.2 Security and Compliance\n\n"
        "| ID | Requirement | Target |\n|---|---|---|\n"
        "| — | The system shall create daily backups for claims and attachments. | Restore verified in staging |\n"
        "| — | — | — |\n"
        "| NFR-009 | Existing row keeps its id | Already owned |\n"
        "\n### 10.3 Dashboard Requirements\n\n"
        "| ID | Requirement | Priority |\n|---|---|---|\n"
        "| — | Portal view follows the claim status. | Should Have |\n"
    )
    owned, minted, filled, dropped = own_table_ids(state, snapshot)
    assert not [line for line in owned.splitlines() if line.startswith("| —")], owned
    assert len(minted) == 2 and filled == 2 and dropped == 1
    assert "| NFR-009 | Existing row keeps its id | Already owned |" in owned
    rows = {item.id: item for item in state.requirements()}
    assert rows[minted[0]].acceptance == ["Restore verified in staging"]
    assert rows[minted[1]].priority is not None and rows[minted[1]].priority.value == "should"


def test_a_row_that_quotes_an_existing_id_binds_to_it_instead_of_minting():
    """The writer restates register rows with their id inside the text; that is a quote, not a new obligation.

    A live leg printed 39 rows shaped `NFR-007: Maintain winter peak availability` in the Requirement column. Both
    lookups in the ownership pass are defeated by the leading id, so every one of them minted a twin - 18 distinct
    new ledger rows - and the document ended up citing one commitment under two ids.
    """
    state = SessionState(session_id="s-cite", brief="brief")
    state.ledger.append(
        LedgerItem(
            id="NFR-007",
            kind="requirement",
            title="Maintain winter peak availability",
            body="The system shall maintain availability through the winter peak.",
            category=RequirementCategory.NON_FUNCTIONAL,
        )
    )
    snapshot = (
        "## 4. Non-Functional Requirements\n\n"
        "### 4.3 Availability\n\n"
        "| ID | Requirement | Target |\n|---|---|---|\n"
        "| — | NFR-007: Maintain winter peak availability | 99.5% during peak |\n"
    )

    owned, minted, filled, _dropped = own_table_ids(state, snapshot)
    assert minted == [], owned
    assert filled == 1
    assert "| NFR-007 | Maintain winter peak availability | 99.5% during peak |" in owned, owned
    assert "NFR-007: Maintain" not in owned, "the register prints the id once, in the ID column"


def test_a_row_that_cites_an_id_but_says_something_else_gets_its_own_row():
    """Six of those 39 rows cite an id while stating different content; binding them would be worse than duplicating.

    The measured pair: a row citing `NFR-006` (retention after 12 months) that prints a 90-day rule. The conflict is
    real and belongs in the register as two rows the sponsor can compare, not as one row silently re-attributed.
    """
    state = SessionState(session_id="s-clash", brief="brief")
    state.ledger.append(
        LedgerItem(
            id="NFR-006",
            kind="requirement",
            title="Retain claim records for audit and recovery",
            body="Archive portal claim records after 12 months.",
            category=RequirementCategory.NON_FUNCTIONAL,
        )
    )
    snapshot = (
        "## 4. Non-Functional Requirements\n\n"
        "### 4.2 Security and Compliance\n\n"
        "| ID | Requirement | Target |\n|---|---|---|\n"
        "| — | NFR-006: Retain claim records for 90 days in the portal | 90 days |\n"
    )

    owned, minted, _filled, _dropped = own_table_ids(state, snapshot)
    assert len(minted) == 1 and minted[0] != "NFR-006", owned
    assert "| Retain claim records for 90 days in the portal |" in owned, owned
    row = next(item for item in state.requirements() if item.id == minted[0])
    #: A row born in the drafted table is the agent's, not the stakeholder's; `said` was the old stamp and it lied.
    assert row.provenance == "standard", row
    assert not row.title.startswith("NFR-"), row.title


def test_a_metric_keeps_the_baseline_owner_and_cadence_the_answer_named():
    """Section 10's three unstated columns used to be constants, and the stakeholder had answered them.

    Leg C asked the question in its second gap round and captured "baseline 0 portal submissions ...; owner:
    claims-desk manager; cadence: daily portal intake" - and shipped `TBD` in all three columns on all 24 metric rows,
    with `metric_row_incomplete` firing once per row. The renderer could not read a value because nothing in the
    schema could store one.
    """
    from ba_agent.roles.analysis import merge_triage
    from ba_agent.schemas import RequirementDraft, TriageResult

    state = SessionState(session_id="s-kpi-fields", brief="Portal")
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Portal submissions per week",
                    description="The system shall report portal submissions per week against the winter peak target.",
                    category=RequirementCategory.REPORTING,
                    acceptance_criteria=["30 submissions per week by 1 March", "counted from the intake log"],
                    baseline="0 portal submissions today",
                    owner="claims-desk manager",
                    cadence="daily portal intake report",
                )
            ]
        ),
        subject_name="Operations",
        q_index=3,
    )
    row = next(item for item in state.requirements() if item.category and item.category.value == "reporting")
    assert row.baseline == "0 portal submissions today"
    assert row.owner == "claims-desk manager"
    assert row.cadence == "daily portal intake report"

    document = assemble_spec(state)
    for cell in ("| 0 portal submissions today |", "| claims-desk manager |", "| daily portal intake report |"):
        assert cell in document, document
    #: The gate that fired 24 times on leg C and 12 on leg D has nothing to name here.
    assert [row for row, _missing in metric_row_gaps(document)] == [], metric_row_gaps(document)


def test_a_later_restatement_fills_the_metric_column_the_first_answer_left_empty():
    """The metric is usually agreed before its numbers and its owner surface at a later subject.

    Folding is one-way: an empty column is filled, a stated one is never overwritten, so a restatement cannot quietly
    change a number somebody already signed. A row that stays empty keeps printing `TBD` and keeps firing the gate.
    """
    from ba_agent.roles.analysis import merge_triage
    from ba_agent.schemas import RequirementDraft, TriageResult

    state = SessionState(session_id="s-kpi-absorb", brief="Portal")
    description = "The system shall report portal submissions per week against the winter peak target."
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Portal submissions per week",
                    description=description,
                    category=RequirementCategory.REPORTING,
                    acceptance_criteria=["30 submissions per week by 1 March"],
                )
            ]
        ),
        subject_name="Operations",
        q_index=1,
    )
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Portal submissions per week",
                    description=description,
                    category=RequirementCategory.REPORTING,
                    baseline="0 portal submissions today",
                    owner="claims-desk manager",
                    cadence="weekly",
                )
            ]
        ),
        subject_name="Finance",
        q_index=6,
    )
    reporting = [item for item in state.requirements() if item.category and item.category.value == "reporting"]
    assert len(reporting) == 1, reporting
    row = reporting[0]
    assert (row.baseline, row.owner, row.cadence) == ("0 portal submissions today", "claims-desk manager", "weekly")

    row.absorb(title=row.title, baseline="40 submissions a week by other channels")
    assert row.baseline == "0 portal submissions today", "a stated value is never silently replaced"

    #: The gate still has work: a second metric that only ever got a target must come back named, with the three
    #: unstated columns listed. Filling one row must not blind the check on the others.
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(
                    title="Claim rework rate",
                    description="The system shall report how often a claim is reopened after first decision.",
                    category=RequirementCategory.REPORTING,
                    acceptance_criteria=["under 5% of claims reopened by 1 March"],
                )
            ]
        ),
        subject_name="Quality",
        q_index=9,
    )
    document = assemble_spec(state)
    gaps = dict(metric_row_gaps(document))
    rework_id = next(item.id for item in state.requirements() if (item.title or "") == "Claim rework rate")
    #: The gate's field names, as `_METRIC_ROW_FIELDS` spells them: the target was stated, the other three were not.
    assert gaps.get(rework_id) == ["baseline", "owner", "cadence"], gaps
    assert row.id not in gaps, gaps


def test_a_metric_that_cannot_be_checked_becomes_a_question_not_only_a_finding():
    """`metric_row_incomplete` fired 24 times on leg C and 12 on leg D and the interview never asked.

    The gate found a gap the interview was still able to close. A gate that reports without asking leaves the
    deliverable printing `TBD` three columns wide; the question names the metric and the three missing values, so one
    answer closes all three cells.
    """
    from ba_agent.roles.interview import gap_candidate_questions, metric_field_questions

    state = SessionState(session_id="s-metric-ask", brief="Portal")
    state.ledger.extend(
        [
            LedgerItem(
                id="KPI-001",
                kind="requirement",
                title="Portal submissions per week",
                body="The system shall report portal submissions per week.",
                category=RequirementCategory.REPORTING,
                acceptance=["30 per week by 1 March"],
            ),
            LedgerItem(
                id="KPI-002",
                kind="requirement",
                title="Claim rework rate",
                body="The system shall report how often a claim reopens.",
                category=RequirementCategory.REPORTING,
                baseline="4 of 100 claims reopen",
                owner="claims-desk manager",
                cadence="weekly",
            ),
        ]
    )

    asks = metric_field_questions(state)
    assert len(asks) == 1, asks
    assert "KPI-001" in asks[0] and "starting value" in asks[0] and "how often is it reported" in asks[0], asks[0]
    assert "KPI-002" not in "".join(asks), asks
    assert "KPI-001" in gap_candidate_questions(state)[0], gap_candidate_questions(state)


def test_one_commitment_written_twice_is_reported_not_merged():
    """Two ids for one obligation survive into a signed register unless something counts them.

    The basis ships with the finding because a pair count means nothing without it: content words only, overlap
    measured against the shorter row, both rows at least 8 content words. At 0.80 that is 56 pairs in leg C's 239 rows
    and 24 in leg D's 141, and the top of each list is visibly one commitment written twice (FR-026 ~ FR-045 in C,
    KPI-007 ~ KPI-010 in D, both at 1.00).
    """
    same = "The portal shall export the monthly claims register with attachments, receipts and the broker ledger to the finance system each month"
    rows = [
        LedgerItem(id="FR-001", kind="requirement", title=same, body=same, category=RequirementCategory.FUNCTIONAL),
        LedgerItem(
            id="INT-001",
            kind="requirement",
            title="Monthly export of the claims register with attachments, receipts and the broker ledger to finance",
            body="The claims register is exported monthly to the finance system through the portal with attachments and receipts.",
            category=RequirementCategory.INTEGRATION,
        ),
        LedgerItem(
            id="NFR-001",
            kind="requirement",
            title="Backups run nightly and restores are drilled every quarter",
            body="Nightly backups with restore drills every quarter, verified against staging.",
            category=RequirementCategory.NON_FUNCTIONAL,
        ),
        LedgerItem(
            id="NFR-002",
            kind="requirement",
            title="Retain records",
            body="Retain records.",
            category=RequirementCategory.NON_FUNCTIONAL,
        ),
    ]

    pairs = near_duplicate_rows(rows)
    assert [(first, second) for first, second, _ in pairs] == [("FR-001", "INT-001")], pairs
    #: A row too short to carry a claim about duplication must not pair with anything.
    assert all("NFR-002" not in (first, second) for first, second, _ in pairs), pairs
    state = SessionState(session_id="s-dup", brief="brief", ledger=rows)
    codes = [finding.code for finding in lint_spec(state, document="x")]
    assert "near_duplicate_register_rows" in codes


def test_a_row_that_cites_no_register_id_is_a_blocker():
    """The gate and the repair have to agree, or the shipped document can regress silently.

    The finding counts table rows that open with a dash - an obligation printed with nobody's id - and the
    ownership pass is what removes them, so the pair is asserted as a round trip rather than in isolation.
    """
    state = SessionState(session_id="s-orphan", brief="brief")
    document = (
        "## 4. Non-Functional Requirements\n\n"
        "### 4.2 Security and Compliance\n\n"
        "| ID | Requirement | Target |\n|---|---|---|\n"
        "| — | The system shall create daily backups. | Daily |\n"
    )
    codes = [finding.code for finding in lint_spec(state, document=document)]
    assert "unowned_table_rows" in codes
    owned, minted, _filled, _dropped = own_table_ids(state, document)
    assert "unowned_table_rows" not in [finding.code for finding in lint_spec(state, document=owned)]
    assert len(minted) == 1


def test_delivery_re_owns_ids_before_it_writes_the_document(services):
    """The fix has to be on the shipping path, not only in the assembler: `write_deliverables` re-owns the
    snapshot it is about to print, so an id-less table cannot reach the sponsor."""
    from ba_agent import export

    state = SessionState(session_id="s-ship", title="Portal")
    state.spec_markdown = (
        "## 4. Non-Functional Requirements\n\n"
        "### 4.2 Security and Compliance\n\n"
        "| Requirement | Target |\n|---|---|\n"
        "| The system shall support 30-day point-in-time recovery. | Backups verified in staging |\n"
    )
    export.write_deliverables(services, state)
    directory = services.config.out_dir("s-ship")
    document = (directory / "functional_specification.md").read_text(encoding="utf-8")
    assert not [line for line in document.splitlines() if line.startswith("| —")]
    assert re.search(r"^\| NFR-\d+ \| The system shall support 30-day", document, re.M)
    assert len(state.requirements()) == 1


def test_the_manifest_describes_the_document_that_ships(services):
    """A bundle must not quote a blocker about rows its own Markdown no longer contains.

    Measured on the delivered Phase-4 legs: leg D's `metadata.json` carries `qa.ok: true` next to a
    `lint_report` whose blocker says "5 table row(s) cite no register id" (leg C: 3 rows), while the
    `functional_specification.md` in the same bundle has no such row - the review loop linted the document
    before `write_deliverables` re-owned the ids. Both views stay in the manifest, named.
    """
    from ba_agent import export
    from ba_agent.spec import lint_spec

    snapshot = (
        "## 4. Non-Functional Requirements\n\n"
        "### 4.2 Security and Compliance\n\n"
        "| ID | Requirement | Target |\n|---|---|---|\n"
        "| — | The system shall create daily backups. | Daily |\n"
    )
    state = SessionState(session_id="s-manifest", title="Portal")
    state.spec_markdown = snapshot
    #: what the review loop records (`workflow._step_review`), against the document before delivery repairs it
    state.lint_report = [finding.line() for finding in lint_spec(state, document=snapshot)]
    assert any("unowned_table_rows" in line for line in state.lint_report), state.lint_report

    export.write_deliverables(services, state)
    metadata = json.loads((services.config.out_dir("s-manifest") / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["lint_report_at_review"] == state.lint_report, metadata["lint_report_at_review"]
    assert not [line for line in metadata["lint_report"] if "unowned_table_rows" in line], metadata["lint_report"]
    repair = metadata["register_id_repair"]
    assert repair["rows_minted"] == 1 and repair["minted_ids"], repair
    assert repair["minted_ids"][0].startswith("NFR-"), repair
    assert repair["duplicate_rows_dropped"] == 0, repair
    row = next(item for item in state.ledger if item.id == repair["minted_ids"][0])
    assert row.provenance == "standard" and row.source_channel == "engine", row


def test_a_bold_story_line_without_a_bullet_is_still_a_story():
    """`prompts/use_cases.md.j2:20` asks the writer for `**US-01** As a <role>, I want <capability>`.

    An earlier parser required a leading bullet, so exactly that format fell through: section 8 carried the
    stories and section 9 printed one TBD per role, which is what the live legs' deliverables looked like.
    """
    state = _state_with_sections(
        use_cases=(
            "### UC-01 · Intake a claim\n"
            "**US-01** As a broker, I want intake to return a claim within two seconds. Acceptance: NFR-001\n"
            "**US-02** As the claim team, I want the audit trail visible before review.\n"
        )
    )
    body = render_user_stories_by_role(state)
    assert "US-01" in body and "US-02" in body, body
    assert "no user story has been captured" not in body, body


# --------------------------------------------------------------------------- post-leg fixes
# docs/designs/2026-11-30-post-leg-defect-fixes.md: the recorded leg shipped duplicate separator rows
# (4.1-4.5), an all-TBD KPI Traces-to column and derived story rows with a hardcoded acceptance cell.
# These tests pin each fix against the delivered-document shape, not the code path.


def test_a_duplicate_separator_row_is_a_placeholder_table_blocker():
    """R1/R3(a): the exact shape the recorded leg shipped - a second separator that renders as a dash row."""
    state = _state_with_sections()
    doc = (
        assemble_spec(state) + "\n| ID | Requirement | Target |\n"
        "|---|---|---|\n"
        "|---|---|---|\n"
        "| NFR-001 | Sessions shall expire | 15 min |\n"
    )
    findings = lint_spec(state, document=doc)
    rows = [f for f in findings if f.code == "placeholder_table_row"]
    assert rows and rows[0].severity == "blocker", [f.code for f in findings]
    assert "separator row" in rows[0].message, rows


def test_an_all_dash_body_row_is_a_placeholder_table_blocker():
    """R3(a): a well-formed row that asserts nothing - every cell a placeholder."""
    state = _state_with_sections()
    doc = (
        assemble_spec(state) + "\n| ID | Requirement | Target |\n"
        "|---|---|---|\n"
        "| NFR-001 | Sessions shall expire | 15 min |\n"
        "| — | — | — |\n"
    )
    findings = lint_spec(state, document=doc)
    rows = [f for f in findings if f.code == "placeholder_table_row"]
    assert rows and rows[0].severity == "blocker", [f.code for f in findings]
    assert "placeholder text" in rows[0].message, rows


def test_a_bare_tbd_kpi_trace_is_a_blocker_and_an_evidence_tbd_is_not():
    """R2/R3(b): the recorded leg's 14 bare-TBD cells are the blocker; the honest 'TBD - see evidence' is not."""

    def kpi_doc(trace_cell: str) -> str:
        return (
            assemble_spec(_state_with_sections())
            + "\n| ID | Metric | Baseline | Target | How measured | Owner | Cadence | Traces to |\n"
            "|---|---|---|---|---|---|---|---|\n"
            f"| KPI-001 | Late rent rate | 25% | 12.5% | weekly report | ops | weekly | {trace_cell} |\n"
        )

    state = _state_with_sections()
    blocked = [f for f in lint_spec(state, document=kpi_doc("TBD")) if f.code == "kpi_trace_missing"]
    assert blocked and blocked[0].severity == "blocker", [f.code for f in lint_spec(state, document=kpi_doc("TBD"))]
    evidence = "TBD — see evidence: no ledger row shares two significant words with this metric"
    clean = [f for f in lint_spec(state, document=kpi_doc(evidence)) if f.code == "kpi_trace_missing"]
    assert clean == [], clean


def test_metric_trace_for_resolves_unique_matches_ties_and_abstains_with_evidence():
    """R2's confidence gate: a unique 2+-word match resolves; a tie abstains and names the tied rows."""
    from ba_agent.spec import _metric_trace_for

    state = _state_with_sections()
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Weekly late rent report",
            body="The system shall report late rent weekly.",
            category=RequirementCategory.FUNCTIONAL,
            priority=None,
        )
    )
    state.ledger.append(
        LedgerItem(
            id="FR-002",
            kind="requirement",
            title="Monthly rent collection report",
            body="The system shall report rent collection monthly.",
            category=RequirementCategory.FUNCTIONAL,
            priority=None,
        )
    )
    assert _metric_trace_for(state, "Weekly late rent report") == "FR-001"
    tied = _metric_trace_for(state, "Rent report")
    assert tied.startswith("TBD — see evidence: ambiguous"), tied
    assert "FR-001" in tied and "FR-002" in tied, tied
    absent = _metric_trace_for(state, "Office coffee consumption")
    assert absent.startswith("TBD — see evidence"), absent


def test_a_confirmed_story_row_quotes_the_register_and_a_discarded_one_is_a_named_gap():
    """R4 (quote-or-ask): at the gate a derived row either quotes the source FR's acceptance verbatim or
    becomes section 14's named gap - never the hardcoded acceptance cell."""
    from ba_agent.schemas import SummaryDoc

    state = _state_with_sections(
        use_cases="### UC-01 · View dashboard\n- **US-01** As a broker, I want to view the dashboard.\n"
    )
    state.summary = SummaryDoc(project_name="Claims Portal", stakeholders=["Broker — view the dashboard"])
    state.ledger.append(
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Claim attachment",
            body="The broker shall attach supporting files to every claim before submission.",
            category=RequirementCategory.FUNCTIONAL,
            subject="Broker",
        )
    )
    render_user_stories_by_role(state)
    assert [s.id for s in state.generated_stories] == ["US-001"]
    # Before the gate runs: the historical derived rendering, hardcoded cell included.
    assert "derived — no acceptance criteria captured" in render_user_stories_by_role(state)

    source = next(i for i in state.ledger if i.id == "FR-001")
    source.acceptance = ["An attachment uploads without error"]

    state.story_decisions = {"US-001": "confirmed"}
    confirmed = render_user_stories_by_role(state)
    assert "derived — no acceptance criteria captured" not in confirmed, confirmed
    assert "US-001" in confirmed and "_(source: FR-001)_" in confirmed, confirmed
    assert "An attachment uploads without error" in confirmed, confirmed

    state.story_decisions = {"US-001": "discarded"}
    discarded = render_user_stories_by_role(state)
    assert "US-001" not in discarded, discarded
    gap = render_open_questions(state)
    assert "US-001" in gap and "discarded by sponsor" in gap, gap

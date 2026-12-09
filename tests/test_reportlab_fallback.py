"""ReportLab fallback: the paths that only fire when Typst is absent.

The fallback engine is what a user gets on a machine without the vendored binary, so a fenced code
block and an unparseable SVG have to produce something readable rather than a blank page or a crash.
Reader-text parity with the Typst/HTML lanes — underscore emphasis, dropped Mermaid fences — and the
QA gate naming its own verdict cause are group 6 of fix-ci-portability.
"""

from __future__ import annotations

from pathlib import Path

from ba_agent.artifacts.qa import _extract_text, audit_pdf
from ba_agent.artifacts.reportlab_pdf import render_pdf


def test_fenced_code_reaches_the_pdf_as_text(tmp_path: Path):
    spec = (
        "# Claims Portal\n\n## Interface\n\n"
        'The intake endpoint is:\n\n```json\n{"claim": "C-1", "status": "open"}\n```\n\n'
        "Follow-up paragraph after the block.\n"
    )
    pdf = tmp_path / "spec.pdf"
    result = render_pdf(spec, pdf, title="Claims Portal", working_dir=tmp_path)

    assert result["ok"], result
    text = _extract_text(pdf)
    assert '"claim"' in text, "the code block was dropped from the document"
    assert "Follow-up paragraph" in text, "content after a code fence must still be laid out"


def test_an_unparseable_svg_degrades_to_a_note_not_a_missing_page(tmp_path: Path):
    diagram = {
        "title": "Intake flow",
        # A well-formed envelope with no drawable content: svglib returns a zero-size Drawing, which
        # is neither a crash nor a picture, so the reader must be told the figure is missing.
        "svg": '<svg xmlns="http://www.w3.org/2000/svg"><notAnElement/></svg>',
    }
    result = render_pdf(
        "# Claims Portal\n\n## Process\n\nThe flow below is diagrammed in section 2.\n",
        tmp_path / "spec.pdf",
        title="Claims Portal",
        diagrams=[diagram],
        working_dir=tmp_path,
    )
    assert result["ok"], result
    text = _extract_text(tmp_path / "spec.pdf")
    assert "Intake flow" in text, "the figure's title must survive even when the drawing fails"
    assert "could not be drawn" in text.lower(), "a failed diagram needs an explicit note for the reader"


def test_render_pdf_refuses_to_write_band_svg_into_an_unnamed_directory(tmp_path: Path):
    diagram = {
        "title": "Intake",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40"/></svg>',
    }
    try:
        render_pdf("# Spec\n\n## Process\n", tmp_path / "spec.pdf", title="Spec", diagrams=[diagram])
    except ValueError as exc:
        assert "working_dir" in str(exc)
    else:
        raise AssertionError("render_pdf must not write band SVGs into the caller's cwd")


def test_underscore_emphasis_typesets_and_identifiers_stay_literal(tmp_path: Path):
    """6.1: `_TBD: ..._` reaches the reader as italics, never as underscores.

    The fallback lane printed emphasis markers verbatim while the HTML and Typst lanes converted them
    (CR-06), so every fallback deliverable carried `_..._` strings the QA gate then scored as
    unrendered-emphasis leaks. The word-boundary guards keep register identifiers literal.
    """
    spec = (
        "# Claims Portal\n\n## Register\n\n"
        "The identifier FR_001 stays literal, and snake_case names too.\n\n"
        "_TBD: no external systems were confirmed._\n"
    )
    pdf = tmp_path / "spec.pdf"
    result = render_pdf(spec, pdf, title="Claims Portal", working_dir=tmp_path)
    assert result["ok"], result
    text = _extract_text(pdf)
    assert "TBD: no external systems were confirmed." in text, text
    assert "_TBD" not in text, "the emphasis marker reached the reader as underscores"
    assert "FR_001" in text and "snake_case" in text, "single-underscore identifiers must stay literal"
    report = audit_pdf(pdf, spec, [], engine="reportlab")
    assert report["checks"]["markdown_leaks"] == [], report["checks"]["markdown_leaks"]


def test_a_mermaid_fence_is_dropped_while_other_fences_render(tmp_path: Path):
    """6.2: the section-7 disclosure fence travels as a diagram, not as reader text.

    spec.py prints `_Mermaid source — ..._` plus a fenced Mermaid block; the Typst lane drops fenced
    Mermaid (the figure renders elsewhere) and the fallback must do the same, or the fence markers
    and the `flowchart TD` line leak into the text layer as hard failures.
    """
    spec = (
        "# Claims Portal\n\n## Process\n\n"
        "_Mermaid source — Claim submission._\n\n"
        "```mermaid\nflowchart TD\n    A[Start] --> B[End]\n```\n\n"
        '```json\n{"claim": "C-1"}\n```\n\n'
        "Follow-up paragraph after the blocks.\n"
    )
    pdf = tmp_path / "spec.pdf"
    result = render_pdf(spec, pdf, title="Claims Portal", working_dir=tmp_path)
    assert result["ok"], result
    text = _extract_text(pdf)
    assert "flowchart" not in text, "the Mermaid source must not appear as text in the PDF"
    assert "```" not in text, "fence markers must not reach the reader"
    assert '"claim"' in text, "a fence of another language still renders as readable text"
    assert "Follow-up paragraph" in text
    assert "Mermaid source — Claim submission." in text, "the caption is typeset, not dropped"
    assert "_Mermaid" not in text


def test_a_failed_verdict_names_its_cause_in_the_warnings(tmp_path: Path):
    """6.3: `markdown_leaks` and `requirements_missing` decide the verdict — the warnings must say so.

    They used to fail silently: the WSL verification run's assertion blamed an unrelated object
    warning while the leak scan was the actual adjudicator (fix-ci-portability D6).
    """
    spec = (
        "# Claims Portal\n\n## Data\n\n"
        "The draft table shipped as text:\n\n"
        "```text\n| ID | Value |\n| --- | --- |\n```\n"
    )
    pdf = tmp_path / "spec.pdf"
    result = render_pdf(spec, pdf, title="Claims Portal", working_dir=tmp_path)
    assert result["ok"], result
    report = audit_pdf(pdf, spec, [], engine="reportlab")
    assert report["ok"] is False, "a leaked pipe row is a hard failure"
    assert report["checks"]["markdown_leaks"], report["checks"]
    assert any("unrendered markup" in w for w in report["warnings"]), report["warnings"]

    clean = tmp_path / "clean.pdf"
    render_pdf("# Claims Portal\n\n## Data\n\nPlain text only.\n", clean, title="Claims Portal", working_dir=tmp_path)
    report2 = audit_pdf(clean, "# Claims Portal\n\nFR-001 must appear.\n", [], engine="reportlab")
    assert report2["checks"]["requirements_missing"] == ["FR-001"], report2["checks"]
    assert any("FR-001" in w for w in report2["warnings"]), report2["warnings"]


def test_the_audit_names_undrawn_bands_and_stays_quiet_when_they_draw(tmp_path: Path):
    """6.4: figure-presence on the fallback lane is the renderer's own marker.

    svglib draws inline vector paths and never creates image/form XObjects, so the old object-count
    check warned "no image or vector object" on every fallback run with diagrams — drawn or not.
    The replacement reads the renderer's undrawn-band note: it fires on a real failure and stays
    silent on a drawn figure.
    """
    spec = "# Claims Portal\n\n## Process\n\nThe flow below is diagrammed.\n"
    undrawn = {
        "title": "Intake flow",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg"><notAnElement/></svg>',
    }
    pdf = tmp_path / "spec.pdf"
    result = render_pdf(spec, pdf, title="Claims Portal", diagrams=[undrawn], working_dir=tmp_path)
    assert result["ok"], result
    report = audit_pdf(pdf, spec, [undrawn], engine="reportlab")
    assert any("could not be drawn by the fallback engine" in w for w in report["warnings"]), report["warnings"]
    assert not any("embeds no image" in w for w in report["warnings"]), report["warnings"]

    drawn = {
        "title": "Intake flow",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40"/></svg>',
    }
    pdf2 = tmp_path / "drawn.pdf"
    result2 = render_pdf(spec, pdf2, title="Claims Portal", diagrams=[drawn], working_dir=tmp_path)
    assert result2["ok"], result2
    report2 = audit_pdf(pdf2, spec, [drawn], engine="reportlab")
    assert not any("fallback engine" in w or "embeds no image" in w for w in report2["warnings"]), report2["warnings"]

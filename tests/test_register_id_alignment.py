"""Register-id alignment, the mermaid empty-output retry, and the diagram-aware E2E gate.

All three close measured arm D defects (docs/baseline/11-confirmation-loop-benchmark.md):
13 KPI ids appearing twice with different texts in the body tables (10.1 title vs 10.3 body),
two `mermaid-cli produced no SVG` entries shipped under an `E2E RESULT: PASS`, and the writer
prompt that mandated inline `TBD —` prose.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ba_agent.mermaid_utils import render_svg_local
from ba_agent.schemas import LedgerItem, RequirementCategory, SessionState
from ba_agent.spec import align_register_rows, lint_spec


@pytest.fixture(autouse=True)
def _renderer_reports_available(monkeypatch):
    """CI runs without mermaid-cli: the host's tooling must not decide these tests.

    `render_svg_local` short-circuits with "mmdc not installed" before it ever reaches the
    `subprocess.run` fakes below, so on a runner without mmdc the retry assertions would count
    zero calls. Patch the availability seam the way `test_mermaid_render.py` does.
    """
    monkeypatch.setattr("ba_agent.mermaid_utils.mermaid_cli", lambda: "mmdc")


KPI_TITLE = "Claims Operations daily exception dashboard"
KPI_BODY = "The system shall provide Claims Operations a daily exception dashboard by 09:00 CET."

DOC = f"""# Spec

## 3. Functional requirements

### 3.1 Intake

| FR-001 | {KPI_TITLE} | must |
| --- | --- | --- |

## 10. Measuring success

### 10.1 Core KPIs

| KPI-001 | {KPI_TITLE} | daily |
| --- | --- | --- |

### 10.3 Dashboard requirements

| KPI-001 | {KPI_BODY} | daily |
| --- | --- | --- |

## 12. Acceptance criteria

| KPI-001 | {KPI_TITLE} | daily |
| --- | --- | --- |
| KPI-001 | {KPI_TITLE} again | daily |
| --- | --- | --- |
"""


def _state() -> SessionState:
    return SessionState(
        session_id="s-align",
        brief="brief",
        ledger=[
            LedgerItem(
                id="KPI-001", kind="requirement", category=RequirementCategory.REPORTING, title=KPI_TITLE, body=KPI_BODY
            ),
            LedgerItem(
                id="KPI-002",
                kind="requirement",
                category=RequirementCategory.REPORTING,
                title="Broker firm adoption",
                body="Adoption per month.",
            ),
            LedgerItem(
                id="FR-001",
                kind="requirement",
                category=RequirementCategory.FUNCTIONAL,
                title=KPI_TITLE,
                body=KPI_BODY,
            ),
        ],
    )


def test_a_restated_id_keeps_the_first_row_and_moves_the_repeat_out_of_the_table() -> None:
    """The sentence stays; the ID column stops showing a dash the sponsor cannot look anything up by.

    This test used to pin `| — |` in the table, from the arm-D decision that deleting content is worse than an
    unlabelled row. Both halves of that decision survive - nothing is deleted, and the register table now carries only
    real ids - but the unlabelled row was the defect the sponsor reported, so the restatement moved below the table.
    """
    aligned, stripped, folded = align_register_rows(DOC, _state())
    section_10 = aligned.split("\n## 10.")[1].split("\n## 12.")[0]
    assert section_10.count("| KPI-001 |") == 1  # exactly one table row owns the id
    assert "| — |" not in section_10  # no obligation printed without an id to find it by
    assert KPI_BODY in aligned  # nothing is deleted
    assert "- " + KPI_BODY + " (stated under KPI-001 above)" in section_10
    assert stripped == 0 and folded == 1


def test_sections_outside_the_register_tables_are_untouched() -> None:
    aligned, stripped, folded = align_register_rows(DOC, _state())
    section_12 = aligned.split("\n## 12.")[1]
    assert section_12.count("KPI-001") == 2  # cross-references stay legal
    assert stripped == 0 and folded == 1  # the only fold is the section-10 restatement


def test_a_misstated_id_is_rewritten_to_the_entry_its_text_matches() -> None:
    doc = "## 10. Measuring success\n\n| KPI-002 | " + KPI_TITLE + " | daily |\n| --- | --- | --- |\n"
    aligned, stripped, _folded = align_register_rows(doc, _state())
    assert "| KPI-001 |" in aligned and "KPI-002" not in aligned
    assert stripped == 0


def test_an_id_with_no_ledger_entry_is_stripped() -> None:
    doc = "## 10. Measuring success\n\n| KPI-042 | Invented metric entirely | daily |\n| --- | --- | --- |\n"
    aligned, stripped, _folded = align_register_rows(doc, _state())
    assert "KPI-042" not in aligned and "| — |" in aligned and stripped == 1


def test_the_linter_reports_collisions_when_alignment_is_bypassed() -> None:
    codes = {finding.code for finding in lint_spec(_state(), document=DOC)}
    assert "duplicate_register_ids" in codes


def test_the_aligned_document_lints_clean_of_collisions() -> None:
    aligned, _stripped, _folded = align_register_rows(DOC, _state())
    codes = {finding.code for finding in lint_spec(_state(), document=aligned)}
    assert "duplicate_register_ids" not in codes


def _fake_run_factory(succeed_on_attempt: int):
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        if len(calls) == succeed_on_attempt:
            # A label-bearing stub: a source with `A[Start]` owes the reader words, and a stub without
            # them would now be a failed render (the blank-box PDF class), not a success to assert on.
            Path(cmd[cmd.index("-o") + 1]).write_text("<svg>x<text>Start</text></svg>", encoding="utf-8")

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        return Result()

    fake_run.calls = calls  # type: ignore[attr-defined]
    return fake_run


def test_mermaid_renders_retry_the_observed_empty_svg_flake(tmp_path: Path, monkeypatch) -> None:
    fake = _fake_run_factory(succeed_on_attempt=2)
    monkeypatch.setattr("subprocess.run", fake)
    svg, _png, error = render_svg_local("graph TD\n  A[Start] --> B[End]", tmp_path)
    assert len(fake.calls) == 2  # type: ignore[arg-type]
    assert svg == "<svg>x<text>Start</text></svg>" and not error


def test_mermaid_renders_give_up_after_the_retry(tmp_path: Path, monkeypatch) -> None:
    fake = _fake_run_factory(succeed_on_attempt=99)
    monkeypatch.setattr("subprocess.run", fake)
    svg, _png, error = render_svg_local("graph TD\n  A[Start] --> B[End]", tmp_path)
    assert len(fake.calls) == 2  # type: ignore[arg-type]
    assert svg is None and error is not None and "produced no SVG" in error


def test_a_label_less_svg_retries_the_same_source(tmp_path: Path, monkeypatch) -> None:
    """mmdc's second flake shape: boxes drawn, words dropped — the blank-box PDF, so retry it, don't ship it."""
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        out = Path(cmd[cmd.index("-o") + 1])
        if len(calls) == 1:
            out.write_text("<svg><rect width='9' height='9'/></svg>", encoding="utf-8")
        else:
            out.write_text("<svg><text>Start</text></svg>", encoding="utf-8")

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        return Result()

    monkeypatch.setattr("subprocess.run", fake_run)
    svg, _png, error = render_svg_local("graph TD\n  A[Start] --> B[End]", tmp_path)
    assert len(calls) == 2, calls
    assert error is None and "<text" in (svg or ""), (svg, error)


def test_the_writer_prompt_no_longer_mandates_inline_tbd() -> None:
    template = Path("prompts/section.md.j2").read_text(encoding="utf-8")
    assert "Never write placeholder text" in template
    assert "rather than guessing" not in template

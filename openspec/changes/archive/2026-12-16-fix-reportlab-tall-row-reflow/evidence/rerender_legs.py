"""Tasks 2.1/2.2 (fix-reportlab-tall-row-reflow): re-render the two legs' shipped
specs through the FIXED reportlab fallback lane — offline, no model calls.

2.1: the old leg's spec (leg_es_confirm_20261215) — the document whose 53-row x
     8-col KPI register (tallest row 756.0pt in a 693.8pt frame) used to raise
     LayoutError and take the whole deliverable down with it ("no PDF engine
     produced a file").
2.2: the new leg's stored session spec (leg_es_reconfirm_20261216) — cheap-tier
     re-render of the current shipped document through the fallback lane.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(r"D:/Code/Ba_gpt/Ba_langchain")
sys.path.insert(0, str(REPO / "src"))

from pypdf import PdfReader  # noqa: E402

from ba_agent.artifacts.qa import _extract_text  # noqa: E402
from ba_agent.artifacts.reportlab_pdf import render_pdf  # noqa: E402

OUT = REPO / ".scratch/reports/test/reportlab_rerender"
OUT.mkdir(parents=True, exist_ok=True)

LEGS = {
    "old_leg_20261215": REPO
    / ".scratch/reports/e2e/leg_es_confirm_20261215/outputs/"
    "ba-20261215-220833-cc1429/functional_specification.md",
    "new_leg_20261216": REPO
    / ".scratch/reports/e2e/leg_es_reconfirm_20261216/outputs/"
    "ba-20261215-230231-ab9737/functional_specification.md",
}


def kpi_row_longest_cell(md: str, row_id: str) -> str | None:
    for line in md.splitlines():
        if line.strip().startswith("|") and row_id in line:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            return max(cells, key=len) if cells else None
    return None


for name, spec_path in LEGS.items():
    md = spec_path.read_text(encoding="utf-8")
    pdf = OUT / f"{name}_functional_specification.pdf"
    result = render_pdf(md, pdf, title="Portal de Siniestros para Corredores", working_dir=OUT, language="es")
    print(f"== {name}: ok={result.get('ok')} engine={result.get('engine')} error={result.get('error')}")
    if not result.get("ok"):
        continue
    pages = len(PdfReader(str(pdf)).pages)
    text = _extract_text(pdf)
    print(f"   pages={pages} bytes={pdf.stat().st_size} chars={len(text)}")
    for row_id in ("KPI-010", "KPI-011"):
        print(f"   {row_id} count={text.count(row_id)}")
    cell = kpi_row_longest_cell(md, "KPI-010")
    if cell:
        words = {w for w in re.split(r"\s+", cell) if len(w) >= 8}
        missing = [w for w in sorted(words) if w not in text]
        print(f"   KPI-010 longest cell: {len(cell)} chars, {len(words)} distinct long words, missing={len(missing)}")
        if missing:
            print(f"   MISSING sample: {missing[:8]}")
    else:
        print("   no KPI-010 row found in this spec")
"""Offline reproduction of the leg_es_confirm_20261215 PDF failure.

Runs render_spec_pdf exactly like export.write_pdf did, against the shipped
spec markdown from the leg outputs, and prints the FULL result dict (including
the "error" payload write_pdf discards). Two passes: without diagrams
(isolate content vs diagrams), then with the shipped SVGs reconstructed.

Run from anywhere with the main checkout's .venv python:
    .venv/Scripts/python .scratch/tmp/pdf_repro_probe.py
Main-checkout src is identical to the launched tree cb70bdc (git diff
cb70bdc..39e090b touches no src/ file; verified at diagnosis time).
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # .scratch/tmp/<this>.py -> repo root
sys.path.insert(0, str(REPO / "src"))

OUT = REPO / ".scratch/reports/e2e/leg_es_confirm_20261215/outputs/ba-20261215-220833-cc1429"
TMP = REPO / ".scratch/tmp"
spec_md = (OUT / "functional_specification.md").read_text(encoding="utf-8")
meta = json.loads((OUT / "metadata.json").read_text(encoding="utf-8"))
title = meta.get("project_name") or meta.get("title") or "Portal"

from ba_agent.artifacts import pdf_engine, render_spec_pdf
from ba_agent.artifacts.typst import find_typst

print("REPO:", REPO)
print("pdf_engine():", pdf_engine())
print("find_typst():", find_typst())
print("spec chars:", len(spec_md), "| title:", title)

common = dict(title=title, version="1.0", date="2026-12-15", status="Draft",
              working_dir=TMP, cover=None, language="es")

r1 = render_spec_pdf(spec_md, TMP / "repro_nodiag.pdf", diagrams=None, **common)
print("PASS1 (no diagrams):", json.dumps(r1, ensure_ascii=False, default=str))

diagrams = []
for n in (1, 2):
    svg_path = OUT / f"process_diagram_{n}.svg"
    if svg_path.exists():
        diagrams.append({"svg": svg_path.read_text(encoding="utf-8"),
                         "title": f"Diagrama de proceso {n}", "diagram_type": "flowchart"})
r2 = render_spec_pdf(spec_md, TMP / "repro_diag.pdf", diagrams=diagrams or None, **common)
print("PASS2 (shipped SVGs, n=%d):" % len(diagrams), json.dumps(r2, ensure_ascii=False, default=str))

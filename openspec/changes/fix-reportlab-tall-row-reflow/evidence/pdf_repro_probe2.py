"""Probe 2: force the ReportLab fallback path (what the leg actually used).

The leg ran from the worktree where vendor/typst is gitignored-absent, so
find_typst() -> None -> reportlab fallback, which FAILED in the leg while the
previous leg's reportlab run produced 350 pages (its launch_record:151-152
documents pdf_engine=reportlab for the same environmental reason).

This probe calls reportlab_pdf.render_pdf directly with the shipped spec +
reconstructed diagrams, under two cwds (main checkout vs the pinned worktree)
to separate content from cwd. Prints the full result incl. any error payload.
"""
import json
import os
import sys
import traceback
from pathlib import Path

MAIN = Path("D:/Code/Ba_gpt/Ba_langchain")
OUT = MAIN / ".scratch/reports/e2e/leg_es_confirm_20261215/outputs/ba-20261215-220833-cc1429"
WT = Path("D:/Code/Tools/scratch/Ba_langchain/e2e/cb70bdc")
TMP = MAIN / ".scratch/tmp"

spec_md = (OUT / "functional_specification.md").read_text(encoding="utf-8")
meta = json.loads((OUT / "metadata.json").read_text(encoding="utf-8"))
title = meta.get("project_name") or "Portal"

sys.path.insert(0, str(MAIN / "src"))
from ba_agent.artifacts.reportlab_pdf import render_pdf as rl_render

diagrams = []
for n in (1, 2):
    p = OUT / f"process_diagram_{n}.svg"
    if p.exists():
        diagrams.append({"svg": p.read_text(encoding="utf-8"),
                         "title": f"Diagrama de proceso {n}", "diagram_type": "flowchart"})
print("spec chars:", len(spec_md), "| diagrams reconstructed:", len(diagrams))


def run(tag, diagrams_arg, cwd):
    old = os.getcwd()
    os.chdir(cwd)
    try:
        r = rl_render(spec_md, TMP / f"repro_rl_{tag}.pdf", title=title, version="1.0",
                      date="2026-12-15", status="Draft", diagrams=diagrams_arg,
                      working_dir=TMP, cover=None, language="es")
        print(f"PASS {tag} (cwd={cwd}):", json.dumps(r, ensure_ascii=False, default=str)[:800])
    except Exception as exc:
        print(f"PASS {tag} (cwd={cwd}): RAISED {type(exc).__name__}: {exc}")
        traceback.print_exc(limit=8)
    finally:
        os.chdir(old)


run("A_nodiag_main", None, MAIN)
run("B_diag_main", diagrams or None, MAIN)
run("C_nodiag_wt", None, WT)

"""Committed QA probe: acceptance of the text-flow cut rule (goldfish #28 round).

Adversarial fixtures (gitignored scratch: scratch/goldfish/28_adversarial/) + old shipped renders
+ the five control renders. Cited by docs/baseline/11-table-pagination.md. Run from the repo root:
    .venv/Scripts/python scripts/qa/pagination_flow_acceptance.py
"""

import re
from pathlib import Path

import ba_agent.artifacts.qa as qa

CELL_RE = re.compile(r'"([^"]{15,})"')


def streams_from_typ(typ_path: Path) -> str:
    cells = CELL_RE.findall(typ_path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join("| " + c + " |" for c in cells)


def show(tag: str, a: dict) -> None:
    print(
        tag,
        "orphans",
        len(a["orphans"]),
        "tails",
        len(a["tails"]),
        "unverified",
        len(a["unverified"]),
        "overflow",
        len(a["row_overflow"]),
    )
    for t in a["tails"][:8]:
        print("   tail:", t.split(",")[0])
    for u in a["unverified"][:4]:
        print("   unverified:", u[:120])


ADV = Path("scratch/goldfish/28_adversarial")
for name in ("e3_m26", "i_ablated_m30", "i_ablated_m31", "i_ablated_m32"):
    pdf = ADV / f"{name}.pdf"
    typ = ADV / f"{name}.typ"
    md = streams_from_typ(typ) if typ.exists() else None
    show(f"[fixture no-md] {name}", qa._table_pagination_audit(pdf))
    if md:
        show(f"[fixture +typ-cells] {name}", qa._table_pagination_audit(pdf, md))

STORES = {
    "frozen": "final_oracle_review_20261202",
    "rearm": "rearm_20261202",
    "rearm2": "rearm2_20261202",
    "rearm3": "rearm3_20261202",
    "rearm4": "rearm4_20261202",
}
LEG = Path("scratch_e2e/final_oracle_review_20261202/outputs/ba-20261203-013347-1471dc/functional_specification.pdf")
OLD = {
    tag: Path(f"scratch_e2e/{sub}/outputs/ba-20261202-151233-5693eb/functional_specification")
    for tag, sub in STORES.items()
}
if LEG.exists():
    OLD["leg3"] = Path(
        "scratch_e2e/final_oracle_review_20261202/outputs/ba-20261203-013347-1471dc/functional_specification"
    )
for tag, stem in OLD.items():
    pdf, md = stem.with_suffix(".pdf"), stem.with_suffix(".md")
    if not pdf.exists() or not md.exists():
        print(tag, "MISSING", pdf)
        continue
    show(f"[OLD render] {tag}", qa._table_pagination_audit(pdf, md.read_text(encoding="utf-8")))

CTRL = Path("scratch_e2e/pagination_control_20261203")
for tag, _sub in STORES.items():
    pdf = CTRL / tag / "functional_specification.pdf"
    md = OLD[tag].with_suffix(".md")
    if not pdf.exists():
        print("control", tag, "MISSING")
        continue
    show(f"[CONTROL render] {tag}", qa._table_pagination_audit(pdf, md.read_text(encoding="utf-8")))

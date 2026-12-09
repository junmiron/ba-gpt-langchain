"""Committed QA probe: re-derive the pagination baseline's measured numbers (goldfish #29).

Proven-band range, the low-band proofs, flow-declined notes, p14-18 rule/word counts, the p15
floor-rule value, and the wordless-page census. Cited by docs/baseline/11-table-pagination.md.
Run from the repo root:  .venv/Scripts/python scripts/qa/pagination_confirm_numbers.py
"""

import re
from pathlib import Path

import pypdf

import ba_agent.artifacts.qa as qa

pdf = Path("scratch_e2e/final_oracle_review_20261202/outputs/ba-20261202-151233-5693eb/functional_specification.pdf")
md = pdf.with_suffix(".md").read_text(encoding="utf-8")
a = qa._table_pagination_audit(pdf, md)
bands = [float(re.search(r"\((\d+)pt unruled", t).group(1)) for t in a["tails"]]
print("frozen proven bands:", sorted(bands), "min", min(bands), "max", max(bands))
low = [t for t in a["tails"] if int(re.search(r"\((\d+)pt", t).group(1)) <= 40]
print("low-band proofs:", low)
declined = [u for u in a["unverified"] if "does not continue" in u]
print("flow-declined notes:", len(declined))

reader = pypdf.PdfReader(str(pdf))
for pno in (14, 15, 16, 17, 18):
    segs = qa._stroke_segments(reader.pages[pno - 1].get_contents().get_data(), 841.89)
    hl = [s for s in qa._stroke_hlines(segs) if abs(s[0] - 62) < 4 and s[2] > 500]
    ys = sorted({round(s[1], 1) for s in hl})
    words = qa._page_words(pdf)
    inl = [w for w in words[pno - 1] if 62 <= w[0] <= 533]
    print(f"p{pno} full-width rules: {len(ys)} ys={ys[:9]} words-in-span {len(inl)}")
pw = qa._page_words(pdf)
wl = [i + 1 for i, p in enumerate(pw) if not p]
print("wordless pages:", wl[:10], "count", len(wl))

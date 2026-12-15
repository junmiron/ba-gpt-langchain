"""Locate the ~53x8 table that crashed the ReportLab lane (LayoutError, tallest row 756pt)."""
import re
from pathlib import Path

OUT = Path("D:/Code/Ba_gpt/Ba_langchain/.scratch/reports/e2e/leg_es_confirm_20261215/outputs/ba-20261215-220833-cc1429")
lines = (OUT / "functional_specification.md").read_text(encoding="utf-8").splitlines()

blocks = []
cur = []
for i, line in enumerate(lines):
    if re.match(r"^\s*\|.*\|\s*$", line):
        cur.append((i, line))
    else:
        if cur:
            blocks.append(cur)
            cur = []
if cur:
    blocks.append(cur)
print("table blocks:", len(blocks))


def ncols(row0: str) -> int:
    stripped = row0.strip()
    return len(re.split(r"(?<!\\)\|", stripped.strip("|")))


for b in blocks:
    n = ncols(b[0][1])
    if n >= 7:
        print(f"lines {b[0][0]+1}-{b[-1][0]+1}: rows={len(b)} cols={n} header={b[0][1][:110]}")
        if len(b) >= 40:
            sized = []
            for ln_no, ln in b:
                cells = [c.strip() for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
                sized.append((max((len(c) for c in cells), default=0), sum(len(c) for c in cells), ln_no, ln))
            sized.sort(reverse=True)
            print("  tallest rows (max-cell chars, total chars, line):")
            for mx, tot, ln_no, ln in sized[:3]:
                print(f"   max={mx} total={tot} @ line {ln_no+1}: {ln[:200]}")

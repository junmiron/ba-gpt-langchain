"""es forensics on the shipped artifacts of leg_es_confirm_20261215.

Named question: does a full live es run ship ZERO fixed-English H3 headings /
chrome literals and exactly ONE Spanish section-2 heading set?
Added observable (IC3+D6): the number of headings outside the es set.
Runs on functional_specification.md + deliverable.html; the PDF layer is not
covered (the leg shipped no PDF — ReportLab LayoutError, see probe 2).
"""
import re
import sys
from pathlib import Path

REPO = Path("D:/Code/Ba_gpt/Ba_langchain")
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))
OUT = REPO / ".scratch/reports/e2e/leg_es_confirm_20261215/outputs/ba-20261215-220833-cc1429"
md = (OUT / "functional_specification.md").read_text(encoding="utf-8")
html = (OUT / "deliverable.html").read_text(encoding="utf-8")

# 1) the pinned census inventory (68 fixed-English chrome literals)
try:
    from tests.test_es_chrome_census import CHROME_LITERALS

    hits_md = [lit for lit in CHROME_LITERALS if lit in md]
    hits_html = [lit for lit in CHROME_LITERALS if lit in html]
    print("CHROME_LITERALS inventory:", len(CHROME_LITERALS))
    print("literal hits in md:", len(hits_md), "|", hits_md[:12])
    print("literal hits in html:", len(hits_html), "|", hits_html[:12])
except Exception as exc:  # noqa: BLE001
    print("census import failed:", type(exc).__name__, exc)

# 2) headings
head_re = re.compile(r"^(#{1,6})\s+(.*)$", re.M)
md_headings = [(len(m.group(1)), m.group(2).strip()) for m in head_re.finditer(md)]
html_headings = re.findall(r"<h[1-6][^>]*>(.*?)</h[1-6]>", html, re.S)
print("md headings total:", len(md_headings), "| html headings total:", len(html_headings))

h3_md = [t for lvl, t in md_headings if lvl == 3]
h3_html = [re.sub(r"<[^>]+>", "", t).strip() for t in html_headings]
print("md H3:", len(h3_md))

EN_WORDS = re.compile(
    r"\b(the|and|for|with|from|into|your|you|our|system|user|users|role|roles|permission|"
    r"permissions|requirement|requirements|section|summary|overview|purpose|scope|glossary|"
    r"appendix|register|matrix|note|notes|diagram|figure|table|page|about|how|why|when|where|"
    r"which|who|what|should|must|will|would|could|this|that|these|those|their|there|them|"
    r"then|than|also|being|have|has|had|does|days|day|week|months|month|year|years)\b", re.I)
ES_FALSE_FRIENDS = {"the", "a", "o", "in", "is", "it", "on", "or", "to", "of", "as", "at", "by", "no", "not", "all", "any", "each", "per", "via", "be", "are", "can"}

en_looking_md = []
for t in h3_md:
    body = re.sub(r"^\d+(\.\d+)*\.?\s*", "", t)
    strong = [w for w in EN_WORDS.findall(body) if w.lower() not in ES_FALSE_FRIENDS]
    if strong:
        en_looking_md.append((t, sorted(set(w.lower() for w in strong))[:6]))
print("md H3 English-looking (heuristic):", len(en_looking_md))
for t, w in en_looking_md[:25]:
    print("   ", t[:95], "|", w)

# 3) section-2 heading sets (the fold observable)
s2_md = [t for lvl, t in md_headings if re.match(r"^2(\.|\s|$)", t)]
print("md headings starting with '2':", len(s2_md))
for t in s2_md[:30]:
    print("   ", t[:95])

# 4) every heading, for the outside-the-es-set count (manual review aid)
print("\nALL md H1/H2 headings:")
for lvl, t in md_headings:
    if lvl <= 2:
        print(f"  {'#' * lvl} {t[:95]}")

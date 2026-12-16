"""Probe 2: word-pool widths + prose-fixture allocation for the tall-row reflow.

The tok-token es fixture is physically impossible: 'tok3_120áéíóúñ' needs 70pt of
text width and 8 columns cannot share 458.55pt at that size. The fixture must use
prose-like words (mirroring the leg's real 448-char prose cells) whose widest
word still fits the narrowest column the allocator can hand out.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from ba_agent.artifacts.typst import bundled_font_dir  # noqa: E402

from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402

font_dir = bundled_font_dir()
face = "Helvetica"
if font_dir is not None:
    for name, fn in (("Inter", "Inter-Regular.ttf"), ("Inter-Bold", "Inter-Bold.ttf")):
        p = Path(font_dir) / fn
        if p.is_file():
            pdfmetrics.registerFont(TTFont(name, str(p)))
    face = "Inter" if (Path(font_dir) / "Inter-Regular.ttf").is_file() else "Helvetica"
print("face:", face)

# Candidate prose pool: max ~9 chars, target widest <= 44pt at 9.5.
POOL = [
    "reclamos", "gestión", "portal", "cuenta", "ticket", "informe", "registro",
    "auditoría", "siniestro", "corredor", "solicitud", "notifica", "detalle",
    "archivo", "reporte", "usuario", "sistema", "sesión", "página", "número",
    "revisión", "decisión", "métrica", "política", "garantía", "Corta",
]
print("--- pool widths @ 9.5 ---")
widest = 0.0
for w in POOL:
    width = pdfmetrics.stringWidth(w, face, 9.5)
    widest = max(widest, width)
    print(f"  {w!r}: {width:.1f}pt")
print(f"POOL widest: {widest:.1f}pt")

FRAME_W = 458.5511811023622
PAD = 12.0


def col_widths_pt(rows, total_w, measure):
    columns = list(zip(*rows, strict=False))
    minimums, weights = [], []
    for column in columns:
        words = [w for cell in column for w in cell.split()]
        longest = max((measure(w) for w in words), default=4.0 * 9.5 * 0.6)
        minimums.append(longest + PAD)
        weights.append(sum(len(cell) for cell in column) or 1)
    total_min = sum(minimums)
    if total_min >= total_w:
        fractions = [m / total_min * 100 for m in minimums]
    else:
        spare = total_w - total_min
        total_weight = sum(weights) or 1
        fractions = [
            (m + spare * w / total_weight) / total_w * 100
            for m, w in zip(minimums, weights, strict=False)
        ]
    widths = [max(6.0, min(70.0, f)) for f in fractions]
    widest_i = widths.index(max(widths))
    widths[widest_i] += 100 - sum(widths)
    return [w / 100 * total_w for w in widths]


def prose_fixture(n_words: int = 60, diacritics: bool = False) -> list[list[str]]:
    """Mirror the leg's defect shape: 8-col register, prose-like cells ~450 chars."""
    pool = POOL if diacritics else [w for w in POOL if w.isascii()] or POOL
    if not diacritics:
        pool = ["reclamos", "portal", "cuenta", "ticket", "informe", "registro",
                "siniestro", "corredor", "solicitud", "notifica", "detalle",
                "archivo", "reporte", "usuario", "sistema", "Corta"]
    cells = []
    for j in range(7):
        words = [pool[(i * 3 + j) % len(pool)] for i in range(n_words)]
        cells.append(" ".join(words))
    header = ["ID"] + [f"Col{j}" for j in range(7)]
    tall = ["KPI-010"] + cells
    short = ["KPI-011"] + ["Corta"] * 7
    return [header, tall, short]


for label, diacritics, n in (("en", False, 60), ("es", True, 60), ("en-250", False, 250)):
    rows = prose_fixture(n, diacritics)
    widths = col_widths_pt(rows, FRAME_W, lambda w: pdfmetrics.stringWidth(w, face, 9.5))
    print(f"--- {label} allocation (n_words={n}) ---")
    all_fit = True
    for i, w in enumerate(widths):
        text_w = w - PAD
        col_words = [word for row in rows for word in row[i].split()]
        need = max(pdfmetrics.stringWidth(word, face, 9.5) for word in col_words)
        fits = need <= text_w
        all_fit = all_fit and fits
        print(f"  col{i}: width={w:.1f} text={text_w:.1f} need={need:.1f} fits={fits}")
    print(f"  sum={sum(widths):.1f} ALL_FIT={all_fit}")
    # Rough row height estimate: lines per cell = ceil(cell_text_width / col_text_w)
    for r_i, row in enumerate(rows):
        if r_i == 0:
            continue
        h = 0.0
        for i, cell in enumerate(row):
            tw = widths[i] - PAD
            lines = max(1, int(sum(len(word) + 1 for word in cell.split()) * 4.9 / max(tw, 1)) + 1)
            h = max(h, lines * 12.5 * 1.05 + 6)
        print(f"  row{r_i} est height: {h:.0f}pt")
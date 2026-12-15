# Design: fix-reportlab-tall-row-reflow

## Context

Defect record: leg `leg_es_confirm_20261215` (FAIL, pdf lane). Probe evidence in
`evidence/`: `pdf_repro_probe2.py` forces the ReportLab lane on the shipped
369,090-char spec from two cwds -> identical failure 3/3:
`LayoutError: Flowable <Table ... 53 rows x 8 cols (tallest row 756.0)> ... too large on
page 103 in frame 'normal' (458.55 x 693.82) of template 'Later'`. `find_big_table.py`
locates the culprit: §10 KPI register (md lines 1217-1279), row KPI-010 (line 1228),
max cell 448 chars. `pdf_repro_probe.py` renders the same spec through the default
chain (Typst, main checkout): ok, 187 pages with diagrams — the content is renderable;
the es fix is not causal (artifacts lane byte-identical since `61c16fd`).

Current fallback behavior (`reportlab_pdf.py:246-268`): each markdown table becomes
`Table(data, repeatRows=1, hAlign="LEFT")` with auto column widths; cells are
`Paragraph`s. ReportLab splits tables between rows only — a single row taller than the
frame raises `LayoutError`, which `render_pdf` catches and returns as
`{"ok": False, "error": ...}` -> the deliverable gate reports "no PDF engine produced
a file".

## Decisions

### D1 — Proactive wrap-measured reflow (port of typst.py `_reflow_tall_rows`)

Before building each `Table`, estimate laid-out row heights with ReportLab's own
`Paragraph.wrap(col_width, big_h)` and split any row whose height exceeds the usable
frame (`CONTENT_HEIGHT_PT` from `typst.py` — the same constant the fallback already
imports for band clamping):

1. Give the table explicit `colWidths` proportional to per-column content (the Typst
   lane's `_column_widths` analogue), scaled to the frame width — auto widths cannot
   be measured against before layout.
2. For each row, compute cell heights at its column width; a row taller than the frame
   splits into `k = ceil(max_cell_height / frame_height)` consecutive pieces
   (word-boundary splits mirroring `_split_cell`; the leading id column repeats on
   every piece; short cells pad — identical semantics to `typst.py:463-497`).
3. Guard: if a piece still exceeds the frame (e.g., one unbreakable token), split
   further; never emit a row the layout rejects. A residual failure keeps today's
   honest `{"ok": False}` path.

### D2 — Measure, don't estimate, where ReportLab allows it

The Typst lane estimates lines from character counts (`_cell_lines`) because Typst has
no pre-layout hook. ReportLab does (`Paragraph.wrap`), so heights are measured at the
assigned column width. The estimate only chooses `k`; the pieces are re-checked after
the wrap.

## Alternatives considered

- `splitByRow`/`splitInRow` tuning: splits between rows only; cannot fix a single
  over-tall row (the observed failure).
- Reactive retry (catch `LayoutError`, rebuild the offending table smaller): the
  exception carries no reliable row identity; rebuilding risks silent content loss.
- Font/leading shrink for tall rows only: changes reader typography per row; the Typst
  lane keeps a constant size and splits instead — parity argues for splitting.

## Open Questions

None blocking. Sequencing (owner decision 2026-12-15): the task-1 test lands with the
implementation, after the es bundle — a committed RED test would break the suite gate
in the meantime.
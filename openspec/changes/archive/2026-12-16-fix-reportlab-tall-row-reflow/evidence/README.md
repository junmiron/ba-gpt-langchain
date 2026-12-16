# Evidence — fix-reportlab-tall-row-reflow

Provenance: session `local-fda8e62a…` (Hermes), diagnosis of the leg
`leg_es_confirm_20261215` pdf-lane failure (2026-12-15). All files copied from
`.scratch/tmp/` on owner instruction (2026-12-15: "copy the probes and repros from
.scratch/tmp/ into the change folder"); nothing here is authoritative (§10).

- `pdf_repro_probe.py` — renders the leg's shipped spec (369,090 chars, 16 sections)
  through the default engine chain (Typst when discoverable): `repro_nodiag.pdf` /
  `repro_diag.pdf` — ok, 187 pages with diagrams. Proves the content is renderable.
- `pdf_repro_probe2.py` — forces the ReportLab lane on the same spec from two cwds
  (main checkout, worktree conditions): identical failure 3/3 — `LayoutError`,
  53-row x 8-col fragment, tallest row 756.0 pt vs the 693.8 pt frame. Content-driven,
  cwd-independent.
- `find_big_table.py` — locates the culprit: §10 KPI register (md lines 1217-1279),
  row KPI-010 (line 1228), max cell 448 chars in a narrow column.
- `es_forensics.py` — the leg's es forensics scanner (census 68-literal inventory,
  §2 heading set, headings-outside-the-es-set observable). Kept here because the same
  scan gates this change's verification (task 2.1); its es-side findings live in
  `fix-es-spec-coverage-gaps` (the IC3+D6 live-evidence note) and the leg's
  `launch_record.txt` RESULT.
- `functional_specification.typ` + `process_diagram_*_band_*.svg` — byproducts of the
  probe renders (Typst source + the band SVGs the probes wrote to their working dir).
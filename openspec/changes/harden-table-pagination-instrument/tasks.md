# Tasks — harden the table-pagination instrument

## 1. Prove continuations before counting them

- [x] 1.1 Header-band text identity in `qa.py` (visitor_text word coordinates, whitespace-folded
  band comparison; `unverified-continuation` when text is unreadable).
  *Verify: confirmed false candidates (frozen p12/p15/p25 class) drop; the §7.3 frozen p40 / re-arm
  p41 hits and the p80/p81 vision-photographed strands remain.*
- [x] 1.2 Split `table_orphan_rows` (row-boundary strand) from `table_split_row_tails` (mid-cell
  split tail); update the checks block, driver census line and baseline consumers in lockstep.
- [x] 1.3 `table_geometry_pages` per-page record (measured / no_rules / lane_error).

## 2. The long-cell class (prototype first, adopt on measurement only)

- [ ] 2.1 Emitter-side reflow prototype: rows estimated taller than `CONTENT_HEIGHT_PT` become
  consecutive rows (id-bearing leading cell repeated, word-boundary cell split), typst lane only.
- [ ] 2.2 Control on the five shipped pre-fix PDFs: mid-cell census to zero, requirement sweep
  295/295, md/html hashes byte-identical; record adopt/reject with numbers in the baseline.

## 3. Landing

- [ ] 3.1 Offline gates on each commit: `ruff check`, `ruff format --check`, `mypy src`, full
  offline `pytest -q`, `scripts/doc_link_check.py`, `openspec validate --all --strict`.
- [ ] 3.2 Goldfish review of the landed instrument; findings triaged before archiving.

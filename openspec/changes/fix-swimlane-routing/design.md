# Design

## Routing approach

Graphviz `splines=ortho` ignores compass ports and draws edges into node
interiors. The patch adds `src/ba_agent/swimlane_router.py`: obstacle-aware
orthogonal routing on a sparse grid around every node box, with a bend
penalty (grid-search approach following tt-a1i/archify, Apache-2.0, per the
module docstring). Constants: `CLEARANCE = 6.0`, `STUB = 10.0`,
`TRACKS = (8.0, 17.0, 26.0)`, `BEND_COST = 24.0`, `CROSS_COST = 30.0`,
`MIN_GAP = 4.0`. Coordinates are points, origin bottom-left, as in DOT
`pos`. `neato -n2` then draws the supplied routes exactly, and
`place_labels` puts edge labels on the same grid instead of leaving
placement to Graphviz defaults.

## Geometry constants

`ROW_GAP` 36 → 46 pt, pinned `HEADER_H = 30.0`, and `ARROW_PT = 7.0`
(arrowhead length at `arrowsize=0.7`) make the row gap, header height and
arrowhead length explicit instead of implicit. Effect on the real es
screen-flow map: 753×618 pt → 703×698 pt (narrower despite taller rows; the
old width exceeded the 737 pt natural-width constant, the new one fits).

## Actor-id accent folding

`_to_actor_id` in `prototype_authoring.py` now folds diacritics before
slugifying: `fold_accents(raw.strip().lower(), mode="before")` (the existing
mode-aware `i18n` helper — no new locale logic), then the unchanged
non-id-character substitution and shape rules. `Dirección de Siniestros`
→ `direccion_de_siniestros` instead of `direcci_n_de_siniestros`. Lane
headers derive from ids (`Lane.name = id.replace("_", " ").title()[:40]`),
so the placeholder underscore no longer fragments displayed words. Ids stay
lowercase ASCII and within the declared shape; only the derivation input
changes. This is why the commit is MEDIUM: it changes ids the model sees.

## Golden byte-hash provenance (owner-gated update)

The golden digest in `tests/test_bpmn_c4_kinds.py`
(`PINNED_PROCESS_SVG_SHA256`) pins the process-kind SVG bytes on
Windows + validated Graphviz allowlist (16.1.0, 16.1.3). Verified
2026-12-15 on Windows + Graphviz 16.1.3:

- pre-patch code (patch stashed) reproduces the pinned digest
  `6b621b5d7a4238322ec2301cf5387b4abf6c3ac6cf5919340778e1a100c38afa`
  exactly — the pin is environment-stable on this machine;
- patched tree renders `3f8537597f0dd12fb2b03797d796df295b0f602fc5c29c7ad1ee3a3619df22be`
  (fixture canvas 542×576 → 542×646 pt).

The patch is therefore the sole cause of the digest change. Updating the
constant is gated on owner approval per the task instruction (show old and
new SVGs, wait for OK). Visual evidence (old/new pairs under
`.scratch/tmp/`, scratch only): the old golden render draws the "missing"
loop through the X gateway plus a connector-inside-box artifact; the new
render has no lines through boxes and no label collisions. On the real es
screen-flow map the old render ran lines through seven node boxes with
struck-through labels; the new render has none (some long cross-lane
labels float away from their arrows — cosmetic, reported to owner).

## Requirement-header identifier

The MODIFIED delta keeps the original requirement header text
("Graphviz neato -n swimlane renderer for process kind") verbatim so the
archive sync matches it by name; the requirement body now specifies
`neato -n2 -Tsvg`. A header rename would be a separate RENAMED operation
and is not part of this change.

## Commit split (risk classes per AGENTS.md section 13)

- LOW: `graphviz_swimlane.py`, `swimlane_router.py` (new),
  `tests/test_swimlane_router.py` (new), and the golden digest update (the
  geometry change is what moves the digest, so the pin update rides with
  the renderer commit).
- MEDIUM: `prototype_authoring.py` actor-id accent folding — it changes ids
  the model sees.

## Out of scope

No prompt or persona changes; no config changes; Graphviz allowlist
unchanged (16.1.3 already validated by `7674a32`). Live confirmation is
tracked in `docs/e2e_pending.md`, not in this change's tasks.
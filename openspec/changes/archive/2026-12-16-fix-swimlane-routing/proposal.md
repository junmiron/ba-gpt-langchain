# Proposal

## Why

Rendered swimlane diagrams show the defect class the patch fixes: Graphviz
`splines=ortho` ignores compass ports and draws sequence-flow edges into node
interiors (the live es leg's screen-flow map ran lines through seven node
boxes; labels collided with lines), and actor-id slugification turns
diacritics into placeholder underscores (`direcci_n_comercial_…`), so lane
headers derived from the ids read "Direcci N Comercial …". The owner supplied
a tested routing patch; this change records it as spec-level behavior.

## What Changes

- Add an obstacle-aware orthogonal edge router (`swimlane_router.py`): every
  edge is routed on a sparse grid around the node boxes (skip and back edges
  stay clear of node interiors, self-loops stay visible) and edge labels are
  placed on that grid; `neato -n2` then draws the supplied routes exactly.
- Renderer geometry: wider row gap (36 → 46 pt), pinned header height and
  arrowhead-length constants; the es screen-flow map narrows 753 → 703 pt.
- Actor-id derivation folds diacritics to ASCII before slugifying
  (`Dirección Comercial …` → `direccion_comercial_…`, no placeholder
  underscore); lane headers derived from ids read as whole words.
- The process-kind golden byte-hash digest changes (542×576 → 542×646 pt);
  `PINNED_PROCESS_SVG_SHA256` updates only with owner approval (task rule).
- Commits split by risk class: LOW router/renderer + tests, MEDIUM actor-id
  folding (it changes ids the model sees).

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `deliverable-rendering`: the process-kind Graphviz renderer requirement
  changes (`neato -n2` invocation) and gains a guarantee that edges route
  around node boxes with labels clear of nodes and lines.
- `prototype-authoring`: gains a requirement that actor ids fold diacritics
  before slugifying, so accented role names yield readable ids.

## Impact

- Code: `src/ba_agent/graphviz_swimlane.py`, `src/ba_agent/swimlane_router.py`
  (new), `src/ba_agent/prototype_authoring.py`.
- Tests: `tests/test_swimlane_router.py` (new); `tests/test_bpmn_c4_kinds.py`
  golden digest (owner-gated update).
- Consumers: deliverable process diagrams (HTML/PDF) and the prototype
  `#_overview` screen-flow map, both via `render_process_svg`.
- Environment: Graphviz pinned 16.1.x (allowlist unchanged); no prompt or
  persona changes; no config changes.
- Provenance: the patch file moved to
  `.scratch/changes/fix-swimlane-routing/swimlane-routing.patch`; the router's
  grid search follows tt-a1i/archify (Apache-2.0), per its module docstring. At
  archive (2026-12-16) the patch is preserved in `evidence/swimlane-routing.patch`
  (copy date 2026-12-16; `.scratch/` is pruned).
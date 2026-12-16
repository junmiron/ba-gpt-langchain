# Evidence — fix-swimlane-routing

- `swimlane-routing.patch` — the owner-supplied, tested routing patch that
  landed as `6c50e2c` (LOW, router/renderer) and `5f4602c` (MEDIUM, authoring
  accent fold); 4 files: `graphviz_swimlane.py`, `swimlane_router.py` (new),
  `prototype_authoring.py`, `tests/test_swimlane_router.py` (new). Copied
  verbatim from `.scratch/changes/fix-swimlane-routing/swimlane-routing.patch`
  on 2026-12-16 at archive time (`.scratch/` is pruned). Cited by
  `proposal.md` (Provenance). The router's grid search follows tt-a1i/archify
  (Apache-2.0), per the `swimlane_router.py` module docstring.
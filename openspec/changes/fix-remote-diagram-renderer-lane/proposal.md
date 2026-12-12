## Why

The explore session `2026-12-02-explore-kroki-bpmn-c4-vs-mmdc` (rev 2) found that the optional remote diagram lane
(`BA_KROKI_URL` / `diagram.validator_url` → `mermaid_utils.render_svg`, called from `roles/diagram.py:render_diagram`) is
wired in as a shortcut, not as a proper renderer. Three concrete flaws follow from that:

1. **An invalid remote SVG wins.** The local `mmdc` path (`if not svg and cfg.local_renderer:`) runs only when the remote
   produced *nothing*. A remote that is up but returns an SVG with `<foreignObject>` labels, or without usable geometry, is
   accepted and then hard-fails `artifacts/qa.py:audit_pdf`, so "containers down never fails a run" is true only for *down*,
   not for *misbehaving*.
2. **Normalisation is producer-specific.** Root-geometry normalisation (`mermaid_utils.normalize_svg_root`) and root-id
   handling (`-I` / `VECTOR_MERMAID_CONFIG` / `--no-font-embed`) are tuned to `mmdc`'s output. A remote SVG skips them, so
   geometry and element ids differ from the local path.
3. **No renderer provenance.** QA (`audit_pdf`) and the bundle manifest (`export.py:write_deliverables` → `metadata.json`)
   cannot say which producer made a figure, which version, or which candidates were rejected, which makes any future
   renderer (BPMN, C4, Graphviz) hard to audit.

This change fixes the lane without adopting Kroki and without adding any new diagram kind. It is also the prerequisite for
`add-process-diagram-ir` and `add-bpmn-c4-diagram-kinds`, which both need "several producers, one acceptance contract".

## What Changes

- Introduce a **renderer interface** (`DiagramRenderer` in `src/ba_agent/diagram_renderers.py`) keyed by diagram kind
  (`name`, `version()`, supported `kinds`, `render(...)`), with the existing `mmdc` path (`MmdcRenderer`) and the existing
  remote path (`RemoteRenderer`) as its two implementations.
- Select producers from an **ordered chain per kind**. Default for `mermaid` stays `[mmdc]`; the remote renderer stays
  opt-in (default off) and, when configured (`BA_KROKI_URL` / `diagram.validator_url`), is tried before `mmdc` as today.
- Run **acceptance checks on every producer's SVG** (`src/ba_agent/artifacts/svg_checks.py:accept_svg`) before it can win
  (well-formed XML; usable geometry; no `<foreignObject>`; labels present as native `<text>` when expected; no external
  references or scripts). A rejected SVG is treated like "no result" and the next producer in the chain is tried.
- Make **normalisation producer-independent** (`svg_checks.normalise_svg`): every accepted SVG passes through the same
  root-geometry and id-namespacing step before it is embedded, including SVGs from producers that cannot take `-I`, while
  remaining idempotent on `mmdc` SVGs that already carry the diagram's root id.
- Record **renderer provenance** per figure in the QA report (`audit_pdf()["checks"]["diagram_provenance"]`) and bundle
  manifest (`metadata["diagram_provenance"]`): producer name and version, plus every rejected/empty/errored attempt with its
  reason.
- Reuse the existing QA predicates for acceptance (`artifacts/svg_checks.py`, imported by `artifacts/qa.py`,
  `artifacts/html.py`, `mermaid_utils.py`, and `diagram_renderers.py`) instead of duplicating them.

Not in scope: adopting Kroki by default, a Kroki "cross-validator" mode, the diagram IR, Graphviz or any new diagram kind.

## Impact

- **Affected specs:** `deliverable-rendering` (renderer selection, fall-through, producer-independent normalisation),
  `deliverable-qa` (acceptance checks, provenance reporting). See `specs/` deltas in this change.
- **Affected code:**
  - `src/ba_agent/artifacts/svg_checks.py` (new: shared acceptance predicates and producer-independent `normalise_svg`)
  - `src/ba_agent/diagram_renderers.py` (new: `DiagramRenderer`, `MmdcRenderer`, `RemoteRenderer`, `render_with_chain`)
  - `src/ba_agent/mermaid_utils.py` (`VECTOR_MERMAID_CONFIG`, `render_svg`, `render_svg_local`, `normalize_svg_root`, `mermaid_cli`)
  - `src/ba_agent/roles/diagram.py` (`render_diagram` delegates to the chain and attaches `provenance`)
  - `src/ba_agent/artifacts/qa.py` (`audit_pdf` imports shared predicates and populates `checks["diagram_provenance"]`)
  - `src/ba_agent/artifacts/html.py` (imports `EXECUTABLE_SVG_RE` from `svg_checks`)
  - `src/ba_agent/export.py` (`write_deliverables` records `metadata["diagram_provenance"]`)
  - `src/ba_agent/config.py` (`DiagramConfig.validator_url` and `BA_KROKI_URL` preserved unchanged)
- **Compatibility:** with no remote configured, output stays byte-identical to today for the existing fixtures. The config
  surface (`BA_KROKI_URL`, `diagram.validator_url`) keeps working and maps onto the new chain.
- **Risk:** a refactor of the local `mmdc` path. Mitigated by a golden-SVG comparison on existing fixtures before and after.
- **Follow-ups unlocked:** `add-process-diagram-ir`, `add-bpmn-c4-diagram-kinds`.

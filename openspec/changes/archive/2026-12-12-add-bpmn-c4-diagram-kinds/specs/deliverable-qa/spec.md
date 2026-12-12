## ADDED Requirements

### Requirement: Swimlane geometry sanity gate with adversarial partner
The QA suite SHALL include `verify_svg_geometry(svg, ir, slug=...)` checking that every node sits inside its declared lane band, no two node bounding boxes overlap, and no edge path crosses an unrelated node interior, accompanied by adversarial tests proving each violation fails.

#### Scenario: Adversarial node-outside-lane or edge-crossing fails geometry check
- **WHEN** a node bounding box is shifted outside its lane or an edge segment passes through a non-endpoint node box
- **THEN** `verify_svg_geometry` returns `ok=False` naming the violating node or edge

### Requirement: Per-kind banding fixtures and C4 leak detection
Deliverable QA SHALL recognize canonical `C4Diagram` JSON (`c4_context`, `c4_container`, `c4_component`) both for canonical `c4_sha256` hash verification and for prose leak rejection outside `<details class="diagram-src ir-src">`, and the test suite SHALL include reviewed `cuts.json` banding fixtures for both `process` and `c4_container` SVGs.

#### Scenario: Unenclosed C4 JSON in prose fails leak check
- **WHEN** canonical `C4Diagram` JSON appears in deliverable text outside `.diagram-src`
- **THEN** `_text_leaks` reports a source leak

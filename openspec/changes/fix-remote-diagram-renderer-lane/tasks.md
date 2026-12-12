## 1. Ground truth

- [x] 1.1 Re-verify against the tree: `render_svg`, the `cfg.local_renderer` fallback branch in `roles/diagram.py`, `VECTOR_MERMAID_CONFIG`, `validator_url` and the `BA_KROKI_URL` mapping, and the QA predicates in `artifacts/qa.py`. Update `design.md` names if they differ.
- [x] 1.2 Capture golden SVGs for every existing diagram fixture with the default configuration (mmdc only), including the tall-flowchart banding fixture, before touching code.
- [x] 1.3 List which of the five acceptance checks (D3) already exist as reusable functions in QA and which need extracting.

## 2. Renderer interface

- [ ] 2.1 Add `DiagramRenderer` protocol, `RenderResult`, `Attempt`, `Outcome` types in `src/ba_agent/diagram_renderers.py`.
- [ ] 2.2 Wrap the existing mmdc invocation as the `MmdcRenderer` (`name = "mmdc"`), including version detection (`unknown` on failure, cached per executable).
- [ ] 2.3 Wrap the existing remote call as the `RemoteRenderer` (`name = "remote"`), with version detection from response headers or `/health` (`unknown` on failure, cached per endpoint).
- [ ] 2.4 Build the per-kind chain from config: `[mmdc]` by default, `[remote, mmdc]` when a remote is configured.
- [ ] 2.5 Keep `mermaid_utils.render_svg` compatible for existing callers and wire `roles/diagram.py:render_diagram` through `render_with_chain`.

## 3. Acceptance checks

- [ ] 3.1 Extract the shared predicates (well-formed XML, usable root geometry, no `foreignObject`, native `<text>` labels, no external references or scripts) into `src/ba_agent/artifacts/svg_checks.py`.
- [ ] 3.2 Switch `artifacts/qa.py` and `artifacts/html.py` to import them, with no change in QA results on existing fixtures.
- [ ] 3.3 Call acceptance on each producer's SVG inside the chain; a rejection records an `Attempt` and falls through.
- [ ] 3.4 Ensure exceptions from a renderer are caught at the chain boundary and recorded, never raised as a run failure.

## 4. Producer-independent normalisation

- [ ] 4.1 Move geometry normalisation and per-diagram id prefixing into `normalise_svg` applied to the accepted SVG regardless of producer.
- [ ] 4.2 Prove idempotence: running `normalise_svg` on an mmdc SVG that already passed it leaves bytes unchanged.
- [ ] 4.3 Keep passing `-I` and `--no-font-embed` to mmdc where used today.

## 5. Provenance

- [ ] 5.1 Record `{renderer, renderer_version, attempts}` per figure in the QA report (`checks["diagram_provenance"]`).
- [ ] 5.2 Add the same record to the manifest (`metadata["diagram_provenance"]`); keep it optional for readers of older bundles.
- [ ] 5.3 Leave `code_sha256` as a hash of the source only.

## 6. Tests

- [ ] 6.1 Golden test: default configuration produces byte-identical SVGs to task 1.2.
- [ ] 6.2 Chain test: a fake remote that returns an SVG with `<foreignObject>` is rejected and mmdc wins; the attempt is recorded with a reason.
- [ ] 6.3 Chain test: a fake remote returning `None`, timing out, or raising falls through to mmdc and the run does not fail.
- [ ] 6.4 Chain test: when every producer fails or is rejected, the outcome matches today's "no SVG" failure path.
- [ ] 6.5 Normalisation test: a remote-produced SVG with colliding ids (`node1`) gets prefixed so two inlined diagrams do not collide, and normalisation is idempotent.
- [ ] 6.6 Provenance test: renderer name, version and rejected attempts appear in the QA report and manifest, and older bundles without provenance remain valid.
- [ ] 6.7 Config compatibility: `BA_KROKI_URL` and `validator_url` still select the remote renderer.
- [ ] 6.8 Adversarial predicate tests: every predicate in `svg_checks.py` has failing adversarial inputs and passing positive inputs.

## 7. Spec and docs

- [ ] 7.1 Apply the `deliverable-rendering` and `deliverable-qa` deltas; reconcile requirement names with the existing specs.
- [ ] 7.2 Update `src/ba_agent/artifacts/README.md` and `docs/DESIGN.md` for the chain and provenance.
- [ ] 7.3 Run the full test suite, lint/type/config/workspace checks, and strict OpenSpec validation.

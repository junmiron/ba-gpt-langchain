# Explore: is Kroki a good replacement for `mmdc`, and what would BPMN/C4 cost?

Scheduled explore session (`openspec-explore` stance: read-only, nothing implemented, no change scaffolded),
2026-12-02. The owner's question: *"I want to support bpmn and C4 diagrams in the future, would
[yuzutech/kroki](https://github.com/yuzutech/kroki) be a good replacement for mmc [mermaid-cli]?"*

## Elephant verification of this brief (done after the explore run)

Three citation corrections, applied inline below:

- There is **no `src/ba_agent/artifacts/diagram_split.py`** in this tree. The tasking that launched the session was
  wrong about that; the explore run caught it. The banding pipeline lives entirely in
  `src/ba_agent/artifacts/typst.py` — re-confirmed by `ls src/ba_agent/artifacts/`
  (`__init__.py`, `html.py`, `qa.py`, `reportlab_pdf.py`, `typst.py`, `README.md`).
- `render_svg` is at `src/ba_agent/mermaid_utils.py:463` (previously line 499 before SVG checks moved to `src/ba_agent/svg_checks.py`) and the local path is gated by
  `if not svg and cfg.local_renderer:` in `src/ba_agent/roles/diagram.py` — both confirmed.
- `diagram.validator_url` at `src/ba_agent/config.py:272` and the `BA_KROKI_URL` mapping at
  `src/ba_agent/config.py:448` — confirmed. `VECTOR_MERMAID_CONFIG` with `"htmlLabels": False` at
  `src/ba_agent/mermaid_utils.py:109-111`, with the CR-01 blank-box rationale at :103-106 — confirmed.

## 1. What exists today (verified against the tree)

**The Kroki lane already exists, ships disabled, and has a latent flaw.**

- `src/ba_agent/config.py:272` — `diagram.validator_url: str | None = None`, with the comment above it naming kroki
  explicitly and stating the privacy reason. `config.py:448` maps `BA_KROKI_URL` to it; `config.py:275`
  `local_renderer: True`, :276 timeout 120 s, :279 `emit_png: False`, :283 `semantic_review: False`.
- `src/ba_agent/mermaid_utils.py:463-490` — `render_svg()` POSTs to `{endpoint}/mermaid/svg`, exactly the Kroki
  contract. `src/ba_agent/roles/diagram.py:51` calls it first; the local `mmdc` path only runs **if the remote
  produced nothing**. So setting `BA_KROKI_URL` today makes Kroki the *SVG producer*, not a cross-check.
- **The flaw:** the remote path returns the body verbatim — it never runs the root-geometry normalisation
  (`mermaid_utils.py:363`, the helper that gives an mmdc SVG explicit `width`/`height` and drops `max-width`), and it
  cannot pass the three CR-01 flags the local path uses: `-c VECTOR_MERMAID_CONFIG` (`htmlLabels:false` → native
  `<text>` instead of `<foreignObject>`, documented at `mermaid_utils.py:103-106`), `-I` per-diagram root id, and
  `--no-font-embed`. Kroki's mermaid companion renders with Mermaid defaults (`htmlLabels: true`), so its SVG would
  hit the exact blank-box failure CR-01 fixed. The QA gate (`src/ba_agent/artifacts/qa.py:13`, restated at :462)
  hard-fails `<foreignObject>`-labelled diagrams, so this fails loudly rather than shipping a blank PDF — but enabling
  `BA_KROKI_URL` for Mermaid today breaks the PDF lane by construction.
- `docs/DESIGN.md:104` — disabled because sending a customer specification to a third party should be an explicit
  choice. **Self-hosting dissolves that objection** (localhost, data stays on the box); it replaces the privacy cost
  with an ops cost.
- Tests: `tests/test_mermaid_render.py` exercises the remote path with a stubbed httpx only — no live Kroki coverage
  anywhere.

**The renderer is hardened, not fragile-by-neglect.** `mermaid_utils.py:327-359` resolves the Windows npm `.cmd` shim
plus four fallback npm-global locations; :449-478 retries the observed mmdc flake and treats "SVG with no text labels"
as a failed render. On this machine mmdc 12.2.0, Docker, Node and a Java path are all installed — the Kroki stack
could run here today.

**The banding pipeline is generic SVG in shape, Mermaid in tuning.** It lives in `src/ba_agent/artifacts/typst.py`:
constants at :35-44 (`CONTENT_WIDTH_PT 469`, `CONTENT_HEIGHT_PT 706`, `DIAGRAM_CAP_PT 42`, `MAX_DIAGRAM_HEIGHT_PT 664`,
`ANNOTATION_PT 28`, `SPLIT_FIGURE_CAP_PT 636`), `element_boxes`, `_ink_profile`, `_pack_bands`, and the figure
scale decision. `element_boxes` is generic SVG (transform stack, `<text>`/`<tspan>`, per-element transforms) but is
deliberately regex-scanned rather than XML-parsed — "Mermaid output is well-formed enough for this, and it keeps
untrusted model output out of a full parser" — and its comments are full of Mermaid-specific accommodations (arrow
markers in `<defs>`, decision-node `polygon translate`, sequence-label `dy="1em"` + `dominant-baseline`). The banding
requirements in the promoted `deliverable-rendering` spec are written in generic SVG terms, so **the spec survives new
diagram kinds; the tuning does not.** The truth is fixture-shaped: `tests/fixtures/diagrams/cuts.json` plus
`tests/test_pdf_export.py` ("the manifest is the reviewed truth; the scan is graded against it, never against itself").
New kinds need their own committed SVG fixtures and cut manifests, per kind.

**QA is where non-Mermaid SVG gets stress-tested.** `qa.py` gates diagram presence, native `<text>` vs
`<foreignObject>`, the `code_sha256` hash match stamped at `roles/diagram.py`, and the band-cut ink check; it records
`<use>`-referenced labels as a named blind spot; it reads the PDF text layer per page; and it owns the `<br/>`-leak
class (`LINE_BREAK_LEAK_RE`), which depends on the PDF text layer *and* on the deliberate diagram-source exclusion
tied to the HTML `details.mermaid-src` disclosure (`artifacts/html.py`). `functional-specification-document` pins two
label-markup requirements and `deliverable-qa` pins three leak-audit requirements — all of them assume the excluded
source is Mermaid-flavoured fenced code.

**Who authors the diagrams — the real answer to the renderer-vs-kind question.**

- `src/ba_agent/schemas.py:1006` — `DiagramDraft.diagram_type: Literal["flowchart", "sequenceDiagram",
  "stateDiagram", "classDiagram"]`. There is no BPMN or C4 in the contract.
- `prompts/diagram.md.j2` is a Mermaid syntax contract end to end (type keywords, node-id rules, quoting, `<br/>`),
  and kind selection is hard-coded — always one `flowchart TD`, plus `sequenceDiagram` only if 3+ systems.
- `roles/diagram.py` runs `validate_mermaid` (a pure-Python Mermaid lint) plus deterministic Mermaid repairs
  (`quote_risky_labels`, `close_open_blocks`); `prompts/mermaid_review.md.j2` is a "Mermaid expert" critic contract;
  `primary_diagram` prefers a `flowchart|graph` for the `process_diagram.mmd` bundle artifact.
- Traceability: `spec.py:_step_link_verdicts` verifies `step_ref` against nodes parsed by `_mermaid_graph(code)` and
  *derives the process-step rows themselves* from Mermaid edges. For a BPMN pool, element ids live in XML DI; for
  C4-PlantUML, "nodes" are macro calls and there are no business-process edges at all. Both the link verifier and the
  derived-rows machinery are per-Mermaid-grammar.

```
 THE TWO QUESTIONS HIDING IN ONE
 ============================================

  "Replace mmdc with Kroki?"        "Support BPMN and C4?"
        |                                 |
   renderer swap                     new diagram KINDS
   (same .mmd in,                    (schema, prompt, validator,
    same pipeline)                    critic, link verifier, QA,
                                      banding fixtures, HTML
                                      preview)   <-- an order of
   touches 1 module                  magnitude more work
```

## 2. Options

| | A. Keep mmdc only | B. Self-hosted Kroki for Mermaid only | C. Kroki stack + new BPMN/C4 kinds | D. Typst-side native diagramming |
|---|---|---|---|---|
| **Cost** | Zero now; mmdc pain already absorbed | 2 containers (core :8000 + kroki-mermaid :8002; Java+Node+Chromium) — still needs Node/Chromium anyway, so a lateral move, not a removal | Kroki stack plus the whole modeling change above | Rewrite authoring to a new DSL per type; no mermaid_reviewer equivalent; the HTML lane loses its artifact |
| **Privacy** | best (nothing leaves the box) | good (localhost only; the DESIGN.md objection dissolves) | good (same) | best |
| **Fidelity vs the QA gates** | proven: `htmlLabels:false`, per-root id, no font-embed, root normalisation all in hand | **regresses unless Kroki's `options` request map can set the mermaid config** — the default companion emits `<foreignObject>` labels the QA gate hard-fails | PlantUML/C4 and bpmn-js text handling unverified; `<use>`-labelled text becomes the normal case rather than a named blind spot; banding cuts have no committed truth | n/a — bypasses SVG banding entirely and breaks the banding requirements plus the HTML iframe lane |
| **QA / banding impact** | none | unaffected only if the SVG geometry normalises; today the remote path skips normalisation, which must be fixed first | per-kind fixtures and `cuts.json` entries; leak-exclusion must cover `.bpmn`/`.puml` source disclosure; per-kind `<text>` gate expectations | the QA premise (SVG → PDF text layer) dies; the diagram checks in `pdf_qa` must be replaced |
| **e2e / CI determinism** | offline, no daemon | soft dependency by design (remote fail → local fallback), which is good; but CI needs containers up to exercise the lane at all | same, times n kinds; fixture-level tests stay deterministic | deterministic but a huge surface |

## 3. Recommendation

**Kroki is not a good *replacement* for mmdc; it is a good *enabler* for BPMN/C4 — and those are two separate changes.**

1. **For Mermaid, keep mmdc as the SVG producer.** Every PDF-lane fix (CR-01 vector labels, CR-02 geometry, CR-04
   root ids, font bloat) is expressed in mmdc flags plus root normalisation. Kroki's Mermaid companion puts the same
   Chromium/puppeteer underneath, defaults to the exact label format Typst drops, and adds a daemon. Self-hosting
   Kroki *instead of* mmdc is a lateral move with a regression risk. If the itch is mmdc's Windows quirks, they are
   already handled in code and mmdc 12.2.0 works on this box.
2. **If Kroki is adopted at all, adopt it as an optional syntax cross-validator** — which is what `validator_url` was
   designed for — and first fix the current conflation: the hook must not let an unnormalised remote SVG win. A
   validator-only mode (remote verdict used, local SVG kept) is the honest reading of the original design.
3. **BPMN/C4 belong in a separate change that treats them as diagram kinds**, and the hard decision is traceability
   semantics, not rendering: `_step_link_verdicts` and the derived process-step rows do not port to C4 (static
   architecture, no edges-as-actions) and need an element-id verifier for BPMN. Decide whether non-flowchart kinds
   ship *unverified links, counted* — per the existing "an honest empty map beats a fabricated tie" doctrine — before
   designing per-kind verifiers.
4. Order: fix the remote-lane conflation (small) → spike BPMN/C4 renderability → only then the modeling change.

## 4. Risks, falsifiability, and the cheap spikes

- **Risk 1 — Kroki Mermaid SVG fails the QA gate** (`foreignObject` labels). *Spike, ~30 min:* `docker run -p
  8000:8000 yuzutech/kroki` plus `kroki-mermaid`, POST `tests/fixtures/diagrams/tall_flowchart.mmd` to
  `localhost:8000/mermaid/svg`, then ask: does the payload contain `<foreignObject>`? can Kroki's `options` map set
  `htmlLabels:false`? does root normalisation fix its geometry? feed it through `element_boxes` / `prepare_diagrams`
  and look at the cuts.
- **Risk 2 — banding survives non-Mermaid SVG in theory, not in truth.** *Spike, ~30 min:* hand-write one C4-PlantUML
  and one small BPMN definition, render via Kroki core and `kroki-bpmn`, run `element_boxes` plus the `qa.py`
  `<use>`/`<text>` checks, render one through Typst and confirm `qa`'s text extraction finds the labels in the PDF text
  layer. PlantUML's SVG font handling and bpmn-js's label markup are the two unknowns; if either renders labels as
  `<use>` glyphs or font subsets, the blind spot becomes the norm and banding pricing degrades.
- **Risk 3 — the modeling change is underestimated.** The `diagram_type` Literal, both prompt templates,
  `validate_mermaid`'s repair ladder, `primary_diagram`, the `.mmd` bundle contract, `details.mermaid-src` and the leak
  exclusions all say "Mermaid". If spike 2 passes, rendering is the cheap part; the per-kind validator, critic and
  link-verifier work is the change's bulk.
- **Risk 4 — ops creep on a single-concurrency dev box.** The pipeline degrades gracefully (remote fail → local
  fallback), so containers being down never fails a run — but e2e coverage of the Kroki lane then goes silently dark
  unless CI runs compose.

## 5. Questions only the owner can answer

1. **Which itch is real?** mmdc's Windows fragility (already defused in code, and mmdc 12.2.0 runs here), or appetite
   for BPMN/C4 in the FSD? The first argues against Kroki-for-Mermaid; the second argues for it in a later phase.
2. **Do BPMN and C4 replace or supplement the current trio?** `max_diagrams: 3` and the prompt's hard-coded "always one
   `flowchart TD`" mean kind *selection* becomes an interview/planning decision: who decides a spec needs a C4 context
   diagram — the model, the brief, or the user?
3. **Traceability semantics:** must a BPMN task or C4 container link to FR/INT rows through the same code-verified
   verdict pipeline, or may non-flowchart kinds ship with unverified/absent links (counted, not fabricated)? This single
   answer sizes the schema and `spec.py` delta.
4. **Ops stance:** is an always-on Docker stack acceptable as the e2e prerequisite on this Windows box, or must diagram
   rendering keep working with zero containers, leaving mmdc as the permanent fallback rather than the primary?

## 6. Proposed captures (not created — explore writes nothing)

Two changes, not one:

- **`fix-remote-diagram-renderer-lane`** — make `validator_url` a validator (or a normalising renderer) instead of an
  unnormalised SVG winner. Deltas: `deliverable-rendering` (figure geometry must be normalised for any SVG producer),
  `deliverable-qa` (renderer provenance reporting).
- **`add-bpmn-c4-diagram-kinds`** — the modeling change, touching four capabilities:
  `functional-specification-document` (process-diagram subsection and the label-markup requirements generalised per
  kind), `deliverable-rendering` (banding and figure-page requirements re-scoped to any generated SVG; kind-aware
  source disclosure), `deliverable-qa` (the `<text>`/`foreignObject` gate, leak exclusions, `<use>` blind spot per
  kind), and — a capability the tasking missed — **`spec-traceability`** (`_step_link_verdicts` must be kind-aware, and
  the identifier-shape requirements must recognise BPMN element ids and PlantUML aliases).

## 7. Overlap with the sibling explorations

- **Versioning with git:** diagrams are already content-addressed twice (`code_sha256` on the rendered SVG; artifact
  sha256s in the manifest). A versioning scheme must cover the (source, SVG) pair — and with BPMN/C4 that is three
  source dialects plus the band intermediates `prepare_diagrams` writes. If versioning lands first, this change adopts
  its lineage naming; if second, it inherits per-kind sources as an afterthought.
- **Post-update consistency review:** the CR-03 invariant (re-render after revision; the shipped SVG's hash must match
  the shipped code; link verdicts re-derived every render) is exactly the invariant such a review would re-check. New
  diagram kinds multiply the surfaces to re-derive, so that design should treat `diagram_type` as a variable dimension
  from day one rather than hard-coding Mermaid grammars.

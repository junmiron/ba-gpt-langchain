# Tasks

Group 1 is the defect and ships on its own; group 2 is the guard and needs group 3's passing fixture written first.
Ids in brackets are `design.md` decisions.

## 1. Unwrap where labels leave the diagram (D1, D2, D3)

- [x] 1.1 Add `_unwrap_label` beside `_wrap_label` (`src/ba_agent/mermaid_utils.py:145-167`), using the wrapper's own
      pattern `<br\s*/?>`, joining segments with a single space and collapsing whitespace runs. Proof: unit tests over
      `<br/>`, `<br>`, `<br />`, a label with no markup (returned unchanged) and `<br/><br/>` (no double space).
- [x] 1.2 Call it in `_mermaid_graph` on the node label read (`src/ba_agent/spec.py:1056`) and the connector branch
      text (`:1062`). Proof: no other call site changes; `_cell` (`spec.py:482-486`) untouched.
- [x] 1.3 Prose surfaces, all three builders, one test. Proof: over each committed diagram fixture the swimlane rows
      (`_swimlane_rows` `:1101`/`:1117`), the narrative (`:1167`), the status-model rows (`:1304`/`:1322`) and the
      flags sentence assembled outside the cell sanitizer (`:1370-1376`) contain zero line-break markup.
- [x] 1.4 Diagrams provably unchanged. Proof: byte-identity of the rendered `.mmd` and `.svg` against
      `tests/fixtures/diagrams/`, and the fenced source counts hold at 16 / 35 / 0 for
      `tall_flowchart` / `wrapped_label_flowchart` / `sequence_labels`.

## 2. The audits learn the rule (D4, D5)

- [x] 2.1 Write the passing control first: `audit_html` stays `ok: true` on a deliverable whose only line-break markup
      sits inside the source disclosure (`details.mermaid-src` / `<pre>` / `<code>`), because the region is removed
      **before** `html.unescape` (`src/ba_agent/artifacts/qa.py:217-219`). Proof: the new fixture passes before the
      marker exists and still passes after it.
- [x] 2.2 Add the reader-visible marker (`<br/>`) to the leak patterns (`qa.py:41`, `_text_leaks` `:182-191`). Proof: the
      leak fixture from 3.1 now reports the leak and `ok: false` at `qa.py:243`.
- [x] 2.3 PDF lane matches the split-aware form. Proof: a text-layer fixture where the tag is broken across runs is
      counted once, and the live-bundle instrument split is documented (literal 57 vs 96 by tag opening).
- [x] 2.4 False-positive sweep, measured over the whole stored catalogue: `audit_html` over all **84**
      `deliverable.html` files under `outputs/` and `e2e_outputs/` flags exactly **one** —
      `outputs/ba-20261124-051342-4b9832/deliverable.html`, `['<br/> x7']`, the pre-`_wrap_label` case §4 names. The
      other 83 pass, so the rule hunts the defect and not the diagram source.

## 3. Committed evidence (D6)

- [x] 3.1 `tests/fixtures/deliverables/label_markup_leaky.html` — reader-visible markup in a swimlane cell and in a
      sentence; must fail the audit.
- [x] 3.2 `tests/fixtures/deliverables/label_markup_source_only.html` — markup only inside the disclosure and a fenced
      block; must pass.
- [x] 3.3 A PDF text-layer control for 2.3, inline in `tests/test_units.py` (built from character codes, not escape
      sequences, because the split is CR + LF inside one tag), so no browser or Temp bundle proves the rule.

## 4. Offline gates

- [x] 4.1 Full suite: **884 passed, 1 deselected** (was 877 before the change; +7 new tests). No existing expectation
      was changed — none of them had ever asserted the markup, which is how the defect survived its own QA gate.
- [x] 4.2 `ruff` clean, `ruff format --check` clean (120 files), `mypy src` clean (41 files),
      `scripts/doc_link_check.py` 0 broken, evidence-document subset 8 passed.

## 5. Live verification (no fixtures)

- [ ] 5.0 **Done instead, offline:** the live leg's own session was re-assembled and re-rendered from its store
      (`scratch_e2e/diagram_split/rerender_live_state.py`, no model calls). Reader-visible markups: markdown
      112 -> 16 (all 16 inside the fence), Typst source 94 -> 0, HTML 96 -> 0, PDF text layer 96 -> 0 across the same
      102 sheets; the three band SVGs and `process_diagram_2.svg` came back byte-identical; `audit_html` and
      `audit_pdf` both `ok: true`, and over the *shipped* bundle `audit_html` now reports `['<br/> x96']`.
      Found and fixed on the way: the writer **snapshot** path (`export.py:70`) carried the same 112, so
      `unwrap_markup_in_prose` now runs on the way out, fence-aware (snapshot re-render: 112 -> 16).
- [~] 5.1 **Waived by the owner on 2026-12-01 — stop at the offline proof.** A fresh oracle leg was started
      (`ba-20261201-224010-df1f1e`, 8 minutes in) and killed on instruction. Accepted in its place: 5.0, which
      re-assembles and re-renders a real live session's own state, so every surface named in 5.2 and 5.3 is measured
      against genuine content rather than a fixture. What the offline proof does **not** cover, and what the next
      leg should spot-check if one runs anyway: that writer-drafted prose (not only deterministic sections) arrives
      markup-free, and that the audit's new rule does not fire on real draft text for some reason the fixtures miss.
- [x] 5.2 Counted on the re-rendered session: `functional_specification.md` 16 (all inside the fenced source, from
      112), `.typ` 0 (from 94), `deliverable.html` 0 (from 96, tag-opening instrument; the disclosure's 16 excluded),
      PDF text layer 0 across the same 102 sheets (from 96). Instruments named in
      `scratch_e2e/diagram_split/rerender_live_state.py`'s readout.
- [x] 5.3 `audit_html` and `audit_pdf` both `ok: true` with no leaks on the fixed bundle, and `audit_html` reports
      `['<br/> x96']` / `ok: false` over the *shipped* one — the guard is load-bearing, not silent.
      The false-positive sweep (2.4) covers 84 real stored deliverables, which is what a fresh leg's audit risk was.

## 6. Records

- [x] 6.1 `docs/baseline/17-live-oracle-leg-findings.md` §4 and the plan table point at this change; §3 stays marked
      not-a-defect under the declared route.
- [x] 6.2 `docs/designs/2026-12-01-print-parity-and-label-markup.md` carries the withdrawn-scope banner; the new change
      is the surviving half, so its `## 11` sequencing note points here.
- [ ] 6.3 Archive `fix-diagram-band-cuts-and-page-assembly` and this change together (both carry `deliverable-qa`
      deltas; the promoted capability must gain both rule sets).

# Tasks

Group 1 is the defect and ships on its own; group 2 is the guard and needs group 3's passing fixture written first.
Ids in brackets are `design.md` decisions.

## 1. Unwrap where labels leave the diagram (D1, D2, D3)

- [ ] 1.1 Add `_unwrap_label` beside `_wrap_label` (`src/ba_agent/mermaid_utils.py:145-167`), using the wrapper's own
      pattern `<br\s*/?>`, joining segments with a single space and collapsing whitespace runs. Proof: unit tests over
      `<br/>`, `<br>`, `<br />`, a label with no markup (returned unchanged) and `<br/><br/>` (no double space).
- [ ] 1.2 Call it in `_mermaid_graph` on the node label read (`src/ba_agent/spec.py:1056`) and the connector branch
      text (`:1062`). Proof: no other call site changes; `_cell` (`spec.py:482-486`) untouched.
- [ ] 1.3 Prose surfaces, all three builders, one test. Proof: over each committed diagram fixture the swimlane rows
      (`_swimlane_rows` `:1101`/`:1117`), the narrative (`:1167`), the status-model rows (`:1304`/`:1322`) and the
      flags sentence assembled outside the cell sanitizer (`:1370-1376`) contain zero line-break markup.
- [ ] 1.4 Diagrams provably unchanged. Proof: byte-identity of the rendered `.mmd` and `.svg` against
      `tests/fixtures/diagrams/`, and the fenced source counts hold at 16 / 35 / 0 for
      `tall_flowchart` / `wrapped_label_flowchart` / `sequence_labels`.

## 2. The audits learn the rule (D4, D5)

- [ ] 2.1 Write the passing control first: `audit_html` stays `ok: true` on a deliverable whose only line-break markup
      sits inside the source disclosure (`details.mermaid-src` / `<pre>` / `<code>`), because the region is removed
      **before** `html.unescape` (`src/ba_agent/artifacts/qa.py:217-219`). Proof: the new fixture passes before the
      marker exists and still passes after it.
- [ ] 2.2 Add the reader-visible marker (`<br/>`) to the leak patterns (`qa.py:41`, `_text_leaks` `:182-191`). Proof: the
      leak fixture from 3.1 now reports the leak and `ok: false` at `qa.py:243`.
- [ ] 2.3 PDF lane matches the split-aware form. Proof: a text-layer fixture where the tag is broken across runs is
      counted once, and the live-bundle instrument split is documented (literal 57 vs 96 by tag opening).
- [ ] 2.4 False-positive sweep. Proof: `audit_html`/`audit_pdf` over every committed deliverable fixture report no leak
      of this kind except the intended one.

## 3. Committed evidence (D6)

- [ ] 3.1 `tests/fixtures/deliverables/label_markup_leaky.html` — reader-visible markup in a swimlane cell and in a
      sentence; must fail the audit.
- [ ] 3.2 `tests/fixtures/deliverables/label_markup_source_only.html` — markup only inside the disclosure and a fenced
      block; must pass.
- [ ] 3.3 A PDF text-layer fixture (or inline text) for 2.3, so no browser or Temp bundle is needed to prove the rule.

## 4. Offline gates

- [ ] 4.1 Full suite (the project's `pytest` addopts already exclude `live`): no new failures; any changed expectation in
      `tests/` is justified against the prose wording, not bulk-updated.
- [ ] 4.2 `ruff`, `ruff format --check`, `.venv/Scripts/python -m mypy src`, `scripts/doc_link_check.py`, and the
      evidence-document citation test.

## 5. Live verification (no fixtures)

- [ ] 5.1 One oracle leg on the LM Studio lane (`scripts/e2e_lmstudio.py --persona oracle --simulate-all` with a scratch
      `BA_CONFIG` root whose `paths.*` are absolute and whose `prompts/` directory does **not** pre-exist).
- [ ] 5.2 In that bundle, count reader-visible line-break markup in `functional_specification.md`, `.typ`,
      `deliverable.html` and the PDF text layer: zero in all four, with each count's instrument named; and the fenced
      source still carries its markups.
- [ ] 5.3 `audit_html` and `audit_pdf` both `ok: true` on the fixed bundle — the guard is now load-bearing, not silent.

## 6. Records

- [ ] 6.1 `docs/baseline/17-live-oracle-leg-findings.md` §4 and the plan table point at this change; §3 stays marked
      not-a-defect under the declared route.
- [ ] 6.2 `docs/designs/2026-12-01-print-parity-and-label-markup.md` carries the withdrawn-scope banner; the new change
      is the surviving half, so its `## 11` sequencing note points here.
- [ ] 6.3 Archive `fix-diagram-band-cuts-and-page-assembly` and this change together (both carry `deliverable-qa`
      deltas; the promoted capability must gain both rule sets).

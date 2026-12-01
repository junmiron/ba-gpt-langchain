# Design

## Context

Two facts decide the shape of this change.

**Where the markup comes from.** `_wrap_label` (`src/ba_agent/mermaid_utils.py:145-167`) splits a long label at word
boundaries and rejoins the segments with `<br/>` (line 166), because Mermaid stacks a label on that tag — the diagram is
correct and stays untouched. The split pattern is `re.split(r"<br\s*/?>", label)` (`mermaid_utils.py:152`), so the
inverse helper must accept `<br>`, `<br />` and `<br/>`, not just the literal the wrapper emits.

**Where it reaches a reader.** `_mermaid_graph` (`src/ba_agent/spec.py:1041-1070`) is the only place a wrapped label is
read back out of the diagram code: node labels into `labels` (line 1056), connector branch text into `edges`
(line 1062). Its three callers are all prose builders — `_swimlane_rows` (def `:1101`, call `:1117`), the process-flow
narrative (`:1167`) and `status_model_rows` (def `:1304`, call `:1322`). Everything reader-visible flows through those
three, including the one **sentence** (not cell) that carried the tag: `_canonical_status_block` builds "Flags kept out
of the status set: …" with `', '.join(repr(flag) for flag in flags)` (`spec.py:1370-1376`) and never calls `_cell`.

That is why the fix is one unwrap at `_mermaid_graph` and not hardening in `_cell`: the earlier draft of this work
claimed `_cell` covered the prose occurrences, and the findings document (`docs/baseline/17-live-oracle-leg-findings.md`
§4) records the opposite. Unwrapping at the read point covers the sentence and every cell in the same move, and it
cannot be dodged by a future surface that forgets to call `_cell`.

**Why the audit change is not optional.** The defect is measured, and the shipped gate is blind to it: `audit_html`
returns `text_leaks: []` / `ok: true` on a deliverable with 96 reader-visible occurrences, and `_text_leaks`
(`src/ba_agent/artifacts/qa.py:182-191`, markers at `:41`) has no line-break pattern in any form. The class also
predates the wrapper (`outputs/ba-20261124-051342-4b9832/deliverable.html`: 9 occurrences, 7 inside swimlane cells), so
a guard is worth more than a one-off cleanup.

## Decisions

**D1 — Unwrap at the diagram-to-prose read, not in the cell sanitizer.** `_mermaid_graph` calls the new helper on each
label (`:1056`) and edge branch text (`:1062`). `_cell` (`spec.py:482-486`) keeps its current job (whitespace, pipes,
length) and is not where markup is decided. Consequence: the flags sentence at `:1370-1376` is fixed without being
touched.

**D2 — One inverse helper, symmetric with the wrapper.** `_unwrap_label(text)` sits beside `_wrap_label`, uses the same
`<br\s*/?>` pattern, joins segments with a single space, and collapses any whitespace run the join creates. A label with
no markup returns unchanged, so the helper is safe on model-authored code that used `<br>` by hand.

**D3 — Nothing about the diagram changes.** The `.mmd` source, the rendered SVG and the fenced source the deliverable
shows keep their `<br/>`. Pinned fixture counts make this checkable: `tests/fixtures/diagrams/tall_flowchart.mmd` 16,
`wrapped_label_flowchart.mmd` 35, `sequence_labels.mmd` 0. This is the owner's constraint: HTML diagrams read on a
screen are correct as they are.

**D4 — The audits learn one rule, with deliberate source excluded before unescaping.** `audit_html` builds its scanned
text as `re.sub(r"<[^>]+>", " ", body)` and then `html.unescape(...)` (`qa.py:217-219`), so the marker is the raw form a
reader sees (`<br/>`), never `&lt;br/&gt;` — the escaped form can never match. And because the figure emits the Mermaid
source escaped inside `<pre>` inside `<details class="mermaid-src">` (`src/ba_agent/artifacts/html.py:381-382`), that
region — plus any `<pre>`/`<code>` block — is removed **before** unescaping, or the rule would fail every wrapped-label
deliverable on its own source disclosure (16 legitimate occurrences in the live bundle).

**D5 — The PDF lane counts what the text layer splits.** A literal-string scan of a PDF text layer undercounts: the live
bundle reads 57 as a literal `<br/>` and 96 by tag opening (`<br`) or whitespace-normalised text, because 39 markups
break across text-layer runs. The leak rule for `audit_pdf` therefore matches the tag opening, and every count this
change asserts names which of the three instruments produced it.

**D6 — Acceptance evidence is committed, not a Temp path.** The live bundle and the probes under `scratch_e2e/` are
gitignored. The change ships the two controls it needs: a small HTML with reader-visible markup (audit must fail it)
and a small HTML whose only markup sits in the source disclosure (audit must pass it), plus the pinned fixture counts
and a byte-identity assertion over the committed diagram `.mmd`/`.svg`.

## Risks

- **False positives on legitimate markup.** Any deliverable that shows Mermaid source becomes a QA failure unless D4's
  carve-out lands first. Mitigation: the disclosure-only fixture must pass, and it is written before the marker is
  added (test-first, since `leaks` drive `ok: false` at `qa.py:243`).
- **Word-boundary joins read oddly.** `corporate<br/>SSO` → `corporate SSO`; a label wrapped mid-phrase could join into
  an awkward sentence. Accepted: prose re-flow is the lanes' job, and truncating or re-wrapping cell text would change
  `_cell`'s length arithmetic (`spec.py:482-486` decides cell height at 160 characters).
- **Space runs from existing double breaks.** The helper collapses runs, so `<br/><br/>` cannot leave a double space
  that then trips `_cell`'s whitespace normalisation differently than today.
- **Existing tests read exact prose.** Swimlane/status strings appear in expectations across `tests/`; a wording shift in
  those cells is expected and each failing assertion is checked against the intent, not bulk-updated.
- **Two unarchived deltas on `deliverable-qa`.** Archiving must take this change and
  `fix-diagram-band-cuts-and-page-assembly` together, in that order, or the promoted capability loses rules.

## Sequencing

Group 1 (D1-D3, generator side) is independent and can ship alone: it removes the defect from every future deliverable.
Group 2 (D4-D5, audit side) then adds the guard, with the passing-disclosure fixture written before the marker.

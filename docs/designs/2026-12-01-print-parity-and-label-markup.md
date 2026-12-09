# Print parity: one figure plan for both lanes, and label markup that stops leaking

> **Scope ruling, 2026-12-01 — the print-parity half of this document is withdrawn.** The owner defined the lanes: HTML
> is for easy reading on a PC or mobile device and its diagrams are right as they are; the PDF is for sharing, printing
> and signing, and the band splitting `fix-diagram-band-cuts-and-page-assembly` shipped there is approved. Printing
> `deliverable.html` is not a supported route, so "nothing is to change" for the HTML figure lane, including print CSS
> and page furniture. **D1-D4 and the print-lane QA rules (D6's print half) are dead as proposals**; they stay in this
> file with their four-lens review trail because the code analysis (parent-SVG ownership, the `figures=None` call sites,
> `audit_html`'s strip-then-unescape order) is reusable if a print route is ever declared.
> **D5 — label markup never reaching reader text — survives**, and is what
> `openspec/changes/archive/2026-12-02-fix-diagram-label-markup-in-reader-text` implements. `docs/baseline/17-live-oracle-leg-findings.md`
> §3 now marks the print-route findings *not a defect (unsupported route)* and records the lesson: classify a defect
> against the declared route before designing a fix.

Date: 2026-12-01. **v2** — rewritten after a four-lens EGM review of v1 (`codebase_details`,
`implementation_readiness`, `design_critic`, `zoom_out`; reports in
`scratch/goldfish/18-print-parity-stage_*.md`). v1 carried three claims the code contradicts; each is listed with its
fix in `## 12. Review trail`. Every line number below was read in this session.

Evidence base: `docs/baseline/17-live-oracle-leg-findings.md` (v4, commit `555862c`) — one live no-fixtures oracle
leg (`ba-20261201-170611-f4d40c`, bundle at `%LOCALAPPDATA%\Temp\ba_leg_1805\outputs\`) plus the probes under
`scratch_e2e/diagram_split/`. Predecessor: `openspec/changes/archive/2026-12-02-fix-diagram-band-cuts-and-page-assembly` (applied,
archived 2026-12-02, which is what promoted `deliverable-qa`), whose `tasks.md` and `docs/baseline/16-diagram-pagination-goldfish-review.md:187` left "HTML
diagram pagination (Q2)" open. **This change closes Q2.** It is a proposal for one OpenSpec change, not that change.

## 1. What is wrong

**The PDF lane got the band plan; the HTML lane never sees it.** `prepare_diagrams`
(`src/ba_agent/artifacts/typst.py:1249`) slices a tall diagram into band SVGs, and the Typst renderer calls it at
`typst.py:1487` — inside the render step, after `build_html` already ran (`src/ba_agent/export.py:99` vs
`export.py:101`). So `deliverable.html` emits one print image per figure pointing at the parent (`html.py:379`)
while the same bundle holds `process_diagram_1_band_1..3.svg`; the bundle's reference count is `.typ` 3, `.html` 0.
On paper: the tall flowchart prints as a 146 x 452.7 pt drawing (29 % of the print column, labels "not legible at
print size" under vision), and the sequence diagram — which nothing caps horizontally — prints 481.3 pt wide, cut
0.8 pt past the column edge, losing two right-edge labels.

**Print media carries screen furniture.** The figcaption is the pan/zoom hint (`html.py:380`) and
`<details class="mermaid-src">` (`html.py:381`) prints as a control that does nothing on paper. The Chromium print of
that deliverable ends on a sheet with no text and no ink (67 of 67).

**Nothing in the product would notice.** `audit_html` (`src/ba_agent/artifacts/qa.py:194`) returned `ok: true` on that
bundle (90 TOC links, 90 headings, no unresolved links, no duplicate SVG ids, `text_leaks: []`) — it has no print rule
at all.

**Diagram label markup reaches readers.** `_wrap_label` (`src/ba_agent/mermaid_utils.py:145-167`) splits long labels
and rejoins them with `<br/>` (line 166) because Mermaid turns that into stacked tspans; its split pattern is
`re.split(r"<br\s*/?>", label)` at line 152. The wrapped code is then re-parsed for prose: `_mermaid_graph`
(`spec.py:1041-1070`) reads node labels into `labels` (line 1056) and edge text into `edges` (line 1062), and its
**only three callers are prose builders** — `_swimlane_rows` (`spec.py:1101`, call at 1117), the process-flow
narrative (call at 1167) and `status_model_rows` (`spec.py:1304`, call at 1322). The `_cell` sanitizer
(`spec.py:482-486`) collapses whitespace and escapes pipes but leaves the tag. Measured in one leg: md 112 (96
reader-visible, 16 inside the fenced Mermaid source), typ 94, HTML 112 escaped (96 outside the source disclosure),
live Typst PDF text layer 96 on 4 sheets (`<br` tokens; a literal-string count returns 57 because 39 markups break
across text-layer line boundaries), Chromium print of the same HTML 96 on 3 sheets. Across stored deliverables the
63 under `e2e_outputs/` carry none, but `outputs/ba-20261124-051342-4b9832/deliverable.html` (2026-11-24) carries 9,
7 of them in swimlane cells — so the mechanism is new (`_wrap_label` first in `c03f48e`, 2026-11-28) and the defect
class is not. Either way this bundle's readers see the tag in both lanes.

## 2. D1 — one figure plan, computed in export; and who writes which file

`DiagramFigure` (`typst.py:1158-1178`) already is the plan — `title`, `files`, `widths`, `captions`, `cuts`,
`source_svg`, `mode`, `diagram_index`, `band_boxes` — and keeps that shape.

`write_deliverables` calls `figures = prepare_diagrams(diagrams, directory)` once, at the head of the artifact loop
(`export.py:84`), and threads the result through the real call chain:

| Function | New signature | Call sites that must pass the plan |
|---|---|---|
| `export.build_html` wrapper (`export.py:225-234`) | `(state, spec_markdown, diagrams, figures)` | `export.py:99` |
| `artifacts.html.build_html` (`html.py:430-483`) | `(..., figures: list[DiagramFigure] \| None = None)` | the wrapper |
| `artifacts.render_spec_pdf` / `_render_spec_pdf` (`artifacts/__init__.py:31`, `:56`; temp dir at `:52`) | `(..., figures=None)` — the dispatcher routes to Typst or ReportLab | `export.py:257` |
| `typst.render_pdf` (`typst.py:1466`, its own plan call at `:1487`) | `(..., figures=None)` | the dispatcher |
| `reportlab_pdf._diagram_block` (`reportlab_pdf.py:235`, reached from `render_pdf` at `:215`; guard `:249-250`, plan call `:251`) | `(..., figures=None)` — the plan call lives here, not in `render_pdf` (`:39`) | the dispatcher |
| `qa.audit_pdf` (`qa.py:364-366`) | `(..., figures=None)`, **keeping its own re-derivation when absent** | `export.py:275`, `scripts/e2e_offline.py:177/294`, `scripts/baseline_sample.py:193` |
| `qa.audit_html` (`qa.py:194`) | `(html_path, *, figures: list[DiagramFigure] \| None = None)` | `export.py:286`, `scripts/e2e_offline.py:199` |

Three consequences, stated instead of left to the implementer:

- **File ownership moves to `prepare_diagrams`, which must gain a parent write in the band path.** Today
  `process_diagram_{position}.svg` is written only on the two non-banded paths (`typst.py:1269` unparseable size,
  `typst.py:1289` fits one page, where the *grown* viewBox is written via `_grow_to_drawn_extent`, `typst.py:1104`);
  the band path writes only band files (`typst.py:1321-1327`). A banded bundle has a parent today solely because
  `export.py:91` writes it. So deleting that line happens **in the same commit** as a parent write in the band branch
  (grown viewBox, matching 1289), and export registers the plan's files in the `WrittenArtifact` manifest the way it
  registers the PNG (`export.py:95-97`). The stale-band unlink is `typst.py:1266-1267`.
- **Failure ordering changes, and the fallback must not lose the HTML.** Moving the plan call above the HTML write
  means a throw inside banding would now cost `deliverable.html`, which `export.py` currently never does for a PDF
  failure. So the call is wrapped: on failure export records `figure_plan_error` in `metadata.json` and continues with
  `figures=None`, i.e. today's behaviour in every lane. The library-shaped `figures=None` fallback stays in the
  renderers and `audit_pdf`; **the one-plan guarantee is scoped to `write_deliverables`**, and `audit_html` with no
  plan reports its plan-dependent checks as skipped instead of passing silently (it has no directory to recompute in).
- **QA keeps its independence.** v1's "exactly one `prepare_diagrams` call per export" would have let QA grade the
  plan against itself: the per-cut straddler list (`qa.py:384-394`) and per-page box (`qa.py:395-413`) exist to check
  the renderer's work. So `audit_pdf` re-derives when handed no plan, and when handed one it compares its own banding
  with the plan and records a `figure_plan_mismatch` warning naming figure and band. Acceptance 1 is a parity
  assertion, not a call count. (Counted for the record: the healthy Typst path runs the bander twice today,
  `typst.py:1487` + `qa.py:366`; three times only when Typst fails into the ReportLab fallback.)

Rejected: *an on-disk `band_plan.json`* (a schema to version and a file to sync, with no second process reading it);
*guessing band file names in HTML* (the band count comes out of the packer, so guessing means re-running it in a
second lane — the duplication that made the lanes disagree).

## 3. D2 — HTML print emits one block per band

`_diagram_figure` (`html.py:363-384`) gets the plan entry for its position — matched by
`{f.diagram_index: f for f in figures}`, never by title, because `typst.py:1166-1168` says titles can collide — and
emits one block per band inside the existing figure:

```html
<figure class="diagram" id="diagram-1">
  <div class="diagram-frame"><iframe …></iframe></div>   <!-- screen only; print-hidden by html.py:87 -->
  <div class="diagram-band">
    <img class="diagram-print" src="process_diagram_1_band_1.svg" alt="…" data-plan-w-pt="247.2">
    <figcaption>Figure 1 — <title> — page 1 of 3</figcaption>
    <p class="figure-continue">part 1 of 3</p>
  </div>
  <div class="diagram-band"> … band 2 … </div>
  <figcaption class="screen-only">… — fitted to the frame; drag to pan, +/− to zoom</figcaption>
  <details class="mermaid-src"> … </details>
</figure>
```

- Caption strings come from `DiagramFigure.captions` (`_band_caption` at `typst.py:1239`), the same list Typst
  renders, so wording cannot drift between lanes. QA compares `html.unescape(caption)` against the plan string — the
  title is escaped on the way in (`html.py:365`).
- `data-plan-w-pt` carries the plan's fit, `widths[i] / 100 * CONTENT_WIDTH_PT`. Wording parity without size parity
  is not parity: the same band draws 247.2 pt wide in the PDF and would otherwise be sized by the browser against a
  240 mm cap.
- **Single-mode figures** (one file, caption from `_single_caption`, `typst.py:1234`, no "page k of n") emit one
  `.diagram-band` and no continuation line — same code path, the band list is the contract.
- **The suppressed-SVG branch** (`_EXECUTABLE_SVG_RE`, `html.py:366-372`) keeps its single `<img>` with no
  `diagram-print` class and its own figcaption; D4's count rule names it as an exemption and size parity skips it
  (it carries no plan fit). The screen frame/iframe is `html.py:375-378`.

## 4. D3 — continuation wording, then the print CSS

**HTML prints figure-local wording and no page cites.** Typst resolves "From Page 30" from layout-time anchors
(`counter(page).at(<diagram-i-page-k>)` in the template around `typst.py:1370-1383`); HTML has no document page
counter, and the lanes already paginate differently (102 Typst sheets vs 67 Chromium sheets on the same content). The
predecessor change rejected figure-relative numbers *for Typst* precisely because absolute pages were available
there. For HTML the honest choice is the one the fallback made: "a *Page 7* line that pointed at nothing would be a
worse lie" (`reportlab_pdf.py:253-258`), so HTML prints `part k of n` wording, and QA's continuation check
(`qa.py:247-278`) stays Typst-only. Revisit this only if HTML gains real page numbering.

Print CSS, replacing `html.py:88`:

```css
@page { size: A4; margin: 14mm 16mm }
figure.diagram .diagram-print { display:block; max-width:100%; max-height:240mm; width:auto }
figure.diagram .diagram-band:not(:last-of-type) { break-after: page }
figure.diagram .screen-only, figure.diagram details.mermaid-src { display:none }
```

- The break is on the **block**, not on the `<img>`: `break-after: page` on images alone puts every caption on the
  following sheet.
- `@page` is new on purpose. Without it the printed column is whatever the browser's margins give, which is why the
  probes' 505.2 pt, Typst's 469 pt (`CONTENT_WIDTH_PT`, `typst.py:35`) and a Chromium default are three different
  numbers. Pinning 16 mm / 14 mm makes the HTML column 178 mm = 504.6 pt and makes the print-lane assertions
  reproducible.
- Three heights coexist and are reconciled here: the CSS caps an image at 240 mm (680 pt), a banded plan fits to
  636 pt (`SPLIT_FIGURE_CAP_PT`, `typst.py:44`), a single plan figure to 664 pt (`MAX_DIAGRAM_HEIGHT_PT`,
  `typst.py:38`, applied at `typst.py:1286`). The CSS value stays 240 mm — it bounds the browser's sheet — while
  `data-plan-w-pt` plus the existing screen rule (`html.py:80` hides `.diagram-print` on screen) pins the printed size
  to the plan. D4 checks the cap's **value**, not its presence.
- Rejected: *`break-before: page` on bands 2..n* — a forced break before an element already at the top of a page is
  the classic blank-sheet producer. Whether it caused the current blank sheet 67 is **unprobed** (§7); the guarantee
  is the zero-ink assertion, not the choice of property.

## 5. D4 — the shipped HTML audit grows print rules that can actually fail

`audit_html` (leak scan at `qa.py:215-219`, `ok: false` path at `qa.py:243`) gains, per figure, all browser-free:

| Rule | Fails when | Why it is not vacuous |
|---|---|---|
| print-image count | `<img class="diagram-print">` count != `len(figure.files)` (suppressed-SVG branch exempt) | the live bundle emits 1 print image where the plan has 3 |
| image targets | a print image's `src` names the parent while `figure.mode == "band"` | that is Q2's signature |
| cap value | no `max-width`, or `max-height` not exactly the shipped literal, or no `@page` | today's rule would pass a presence-only check |
| size parity | `data-plan-w-pt` missing, or not equal to `widths[i]/100*CONTENT_WIDTH_PT` within 1 pt | today nothing declares a printed size |
| caption parity | `figcaption` text != the plan's `captions[i]` after `html.unescape` | wording drift is what the plan exists to stop |
| continuation parity | a banded figure whose `.figure-continue` is not `part k of n`, or a single figure emitting one | D3's wording rule, with a check attached |
| screen furniture | a `figcaption` outside `.screen-only` holding the interaction hint, or `details.mermaid-src` not print-hidden | the live deliverable fails today; keying on the **class** means rewording the hint cannot vacate the rule |

Zero-ink sheets and printed sheet counts are **not** `audit_html` rules — they need a renderer; they live in the
browser lane (§8), and the table says so rather than burying the split.

v1's plan-arithmetic row ("a plan band exceeds the 469 pt column or the 636 pt cap") is **dropped**:
`widths.append(max(20.0, min(fitted_pct, untrimmed_pct / MIN_PAGE_SHRINK)))` with
`fitted_pct = min(100, SPLIT_FIGURE_CAP_PT / drawn_at_full * 100)` (`typst.py:1332-1336`) makes a plan fit by
construction, so that check grades the plan against itself — the self-consistency the predecessor design rejected.

## 6. D5 — labels stop carrying markup into prose, at one choke point

The markup enters prose through one function: `_mermaid_graph` (`spec.py:1041-1070`) extracts node labels
(`labels.setdefault(node, label.strip())`, line 1056) and edge text (line 1062) from the **already-wrapped** diagram
code, and all three of its callers are prose builders. Therefore:

- New `unwrap_label(text)` in `mermaid_utils.py`, the inverse of `_wrap_label` using **its** pattern —
  `re.sub(r"<br\s*/?>", " ", text)` then collapse space runs (matching `mermaid_utils.py:152`, so a model-authored
  `<br>` cannot slip past a literal-`<br/>` replacement). `spec.py` imports it beside `wrap_labels`.
- Applied at both extraction points in `_mermaid_graph` (1056, 1062). One change covers the swimlane table, the
  process-flow narrative, the status rows **and** the flags paragraph at `spec.py:1370-1376`, which is built with
  `', '.join(repr(flag) for flag in flags)` and **never passes through `_cell`** — that paragraph is where the two
  prose occurrences at md line 659 come from, and v1's claim that `_cell` covered them was wrong.
- `_cell` (`spec.py:482-486`) keeps a defence-in-depth unwrap before whitespace collapse and pipe escaping, so a label
  arriving by another path cannot print markup.
- Leak scan: `_text_leaks` (`qa.py:182-191`, markers at `qa.py:41`) gains a `<br/>` marker in **one** form, matched on
  post-unescape text: `audit_html` builds its scanned text as `re.sub(r"<[^>]+>", " ", body)` followed by
  `html.unescape(...)` (`qa.py:217-219`), so an escaped-form marker can never match, and the raw form is exactly what
  the scan sees. Which means the Mermaid source disclosure (`html.py:381-382`, `escape(code)` inside `<pre>`) would
  otherwise fail every wrapped-label deliverable on its own source: `details.mermaid-src`, `<pre>` and `<code>`
  contents are removed from the scanned region **before** unescaping. The Typst/PDF lane needs no carve-out — its
  fenced Mermaid never reaches the PDF text layer (96 label markups on 4 sheets of the live PDF, none of them fence text).
- Table surfacing: a space, not a line break. Both lanes wrap cell text themselves, and `_cell`'s 160-character limit
  decides cell height, not the tag.

Rejected: *line-segment labels at the source* — cleaner data shape, but it changes diagrammer output plus the
committed SVG fixtures; it belongs with Change B, where label geometry is re-plumbed anyway.

## 7. Risks

- **The blank trailing sheet's mechanism is unproven.** The as-shipped HTML carried no page-break rule at all, so
  "the last band's break caused it" is a hypothesis. The zero-ink assertion is what proves or kills it; if the blank
  sheet survives the fix, that is a new finding, not a passed gate.
- **Caption vs sheet drift in HTML.** `page k of n` comes from the plan, sheet position from Chromium; if a band plus
  its caption overflows one printed sheet the caption lies. Mitigation: pinned `@page`, one band block per sheet, and
  the browser lane asserting one band per sheet by caption text.
- **Moving the plan call earlier** puts banding failures above the HTML write — handled by the wrap-and-record
  fallback, which is itself an acceptance case (a malformed SVG must still ship HTML).
- **Bundle contents change for the no-engine case**: with the plan computed in export, a machine with neither Typst
  nor ReportLab ships parent + band SVGs where today it ships parents only. Stated as intended and pinned by
  acceptance 1's file-set assertion.
- **Three height numbers in three units** (§4). The cap-value rule and the size-parity rule are what notice a drift.

## 8. The browser lane: dependency, marker, assertions

`scripts/check_print_lane.py` renders a committed fixture deliverable through Chromium print and asserts, per figure:
sheets whose text carries that figure's caption == `len(figure.files)`; each such sheet carries exactly one band
image; no sheet has neither text nor ink; and the printed image width matches `data-plan-w-pt` within 2 pt. It
asserts **no** legibility floor — no product constant names a minimum printed label size (`MIN_PAGE_SHRINK = 0.65`,
`typst.py:69`, is a shrink floor), and the findings doc records 8 pt as a probe's choice.

Wiring decided, not deferred:

- Playwright and pypdfium2 join a new extra, `[project.optional-dependencies] print-lane = ["playwright",
  "pypdfium2"]`; `pyproject.toml` currently names neither.
- A `print_lane` marker joins `markers` (`pyproject.toml:62-64`); `addopts` stays `-m 'not live'`; the browser test is
  additionally guarded by `pytest.importorskip("playwright.sync_api")`, the repo's skip idiom, so CI — `pytest -q`
  (`.github/workflows/ci.yml:53`) and `python scripts/e2e_offline.py` (`:58`) — is unaffected either way.
- Run explicitly (`pytest -m print_lane -q`) as a documented step of the live-leg verification pass, which is where
  the loop's Playwright + vision review plugs in.

## 9. Acceptance, per requirement — falsifiable, each with a named fixture

1. **One plan, ownership moved.** Through `write_deliverables` with a banded fixture and a single fixture: parent SVG
   present in both cases, band count equals the plan, no stale `*_band_*`, every plan file registered in the
   manifest. Parity: QA's re-derived banding equals the plan, and a deliberately mismatched plan yields
   `figure_plan_mismatch`. Degradation: an SVG that makes banding raise still ships `deliverable.html` and records
   `figure_plan_error`.
2. **Print parity in the markup.** Same fixtures through the HTML lane: print-image count == band count; every image
   names a band file when `mode == "band"`; `figcaption` equals the plan caption after unescape; `.figure-continue`
   matches `part k of n`; the suppressed-SVG branch stays exempt.
3. **Print geometry.** `audit_html` fails the committed negative control (§9.1) on the cap-value, image-target and
   furniture rules and passes the fixed fixture; the size-parity rule fails when `data-plan-w-pt` is removed.
4. **The leak rule does not eat the source.** A fixture whose only `<br/>`s sit inside
   `<details class="mermaid-src">` stays `ok: true`; the as-shipped pattern fails with the reader-visible count.
5. **No label markup in prose.** `unwrap_label` unit tests for both spellings; each `_mermaid_graph` consumer
   asserted `<br/>`-free end to end (swimlane, narrative, status rows, **and** the flags paragraph); `_cell` defence
   test; one full-document test asserting reader-visible occurrences == 0 while the fenced/disclosure counts equal
   **that fixture's own** measured counts (`tall_flowchart.mmd` 16, `wrapped_label_flowchart.mmd` 35,
   `sequence_labels.mmd` 0) — not the live leg's 16. The full-document input is assembled by
   `render_process_flow`/`_canonical_status_block` on a scripted `SessionState`, so the fence exists in the document.
6. **Browser lane green.** `pytest -m print_lane` on the committed fixture deliverable under the pinned `@page`, with
   the four assertions of §8.

### 9.1 Evidence that must be committed

Acceptance bars may not point at gitignored scratch or at `%LOCALAPPDATA%`:

- `tests/fixtures/deliverables/pre_fix_diagram_print.html` — committed negative control holding the as-shipped
  pattern: one parent `<img class="diagram-print">`, the hint in a visible figcaption, the disclosure not
  print-hidden, no `max-width`, no `@page`. It is what D4's rules are proven to fail on.
- The fixed fixture deliverable is produced by the product's own HTML lane inside the test (no second committed copy);
  the browser lane prints its sheet/ink record on failure.
- Live-leg numbers stay in `docs/baseline/17-live-oracle-leg-findings.md`, which already marks which probes are
  gitignored.

## 10. D6 — out of scope, named not forgotten

| Deferred | Why | Tracked at |
|---|---|---|
| Rung-hang cost (24-26 of a 140-min leg in 120 s hangs; `_learned_rung` at `models.py:191-194` is not penalised by hangs) | Provider-failure policy, not a deliverable surface; needs its own recording rules | findings §1.1 + plan item 4 |
| Phase budgets / the 120 s constant calibrated to measured latency | Makes interview depth machine-dependent, so deliverables stop being comparable | findings "Alternatives considered" |
| Per-band re-layout to fill the column (band 1 at 52.7 % of the column: a 389 x 1000.8 aspect meeting the 636 pt cap) | Changes what QA matches cuts against (cuts are computed on the source SVG) | findings §2; Change B (`add-source-level-diagram-splitting`) |
| Printed-label legibility floor | No product constant names one; shipping a number without a rule is worse than none | findings §3.5 (4 of 68 parents with every font under 8 pt); Q1 / Change B |
| Sequence-diagram paging (D8 of the predecessor design) | Independent geometry work | `openspec/changes/archive/2026-12-02-fix-diagram-band-cuts-and-page-assembly/tasks.md` |
| Reader-facing open-issues appendix (the review warning promises a blocker list the deliverable does not carry; 4 blockers live in `metadata.json.open_issues`) | Reader-trust fix in document content, not print geometry. Ordering argument: same bundle, same QA record, so it is the **next** change rather than a dropped item — and §6 here is independent enough to land ahead of the plan plumbing if review drags | findings §5 + plan item 5 |

## 11. Sequencing inside the change

1. Plan plumbing (§2): the call moves, `prepare_diagrams` gains the band-path parent write, the table's consumers
   accept `figures`, manifest registration follows the plan, acceptance 1's file-set and parity tests.
2. HTML print emission + CSS (§3, §4) with acceptance 2's tests.
3. `audit_html` rules (§5) — lands with 2, since it is 2's bar; the negative control is committed the same commit.
4. Label unwrap + leak scan (§6, acceptance 4-5) — independent of 1-3, can land first.
5. Browser lane (§8, acceptance 6), then offline suite → live oracle leg → vision + Playwright pass on the new bundle.

## 12. Review trail

Four lenses reviewed v1: `scratch/goldfish/18-print-parity-stage_{codebase_details,implementation_readiness,
design_critic,zoom_out}.md`. Resolution — each item re-checked against the code before being accepted.

| v1 claim | Verdict | v2 handling |
|---|---|---|
| "`prepare_diagrams` already writes the parent; `export.py:91` is a double write" | **Wrong** — the parent is written only at `typst.py:1269`/`:1289`; the band path writes none, so deleting `export.py:91` would remove the parent from every banded bundle and from the manifest | §2: `prepare_diagrams` owns all figure files (band-path parent write added) and export registers the plan; acceptance 1 pins bundle contents. Flagged independently by all four lenses |
| "`_cell` covers the two prose occurrences at md 659" | **Wrong** — `spec.py:1370-1376` builds that paragraph with a `repr()` join and never calls `_cell`; v1 contradicted its own evidence base | §6: the fix moves to the real choke point (`_mermaid_graph` 1056/1062); `_cell` becomes defence in depth |
| "add the tag to the leak scan in both forms; the fence is excluded by tag stripping" | **Wrong and self-defeating** — `qa.py:217-219` strips tags then *unescapes*, so the escaped marker can never fire and the raw marker fails every deliverable on its own source disclosure | §6: one marker on post-unescape text, with `details.mermaid-src`/`pre`/`code` removed before scanning; acceptance 4 proves both directions |
| "the `figures=None` fallback keeps every call site valid" | **Unimplementable for `audit_html` and `build_html`** — neither has a directory to compute a plan in, so four checks would have no inputs at the CI and test call sites | §2's table states each consumer's no-plan behaviour; `audit_html` reports skipped checks instead of passing silently |
| "a plan band exceeds the 469 pt column or the 636 pt cap" as a QA rule | **Vacuous** — `typst.py:1332-1336` computes the fit to stay inside them, and the live overflow came from the un-banded HTML route | Rule dropped; replaced by the size-parity rule plus the browser lane; the three height numbers named and reconciled (§4) |
| D2's markup (N images + one caption, break on images) | **Would put every caption on the next sheet** | §3: per-band `.diagram-band` blocks; the break is on the block |
| D2's `From Page …` with elided numbers | **Undecided decision** — HTML has no page counter and the lanes' sheet counts differ | §4 decides figure-local `part k of n`, no absolute cites, following `reportlab_pdf.py:253-258`; QA's continuation check stays Typst-only |
| "exactly one bander call per export (today three)" | **Counterproductive** — it lets QA grade the plan against itself, and the healthy path runs it twice, not three times | §2: plan-vs-QA parity with `figure_plan_mismatch`; independence preserved |
| Playwright lane "committed, opt-in" | **Under-wired** — no dependency, no marker, no page setup; the keystone gate would run in neither lane | §8: `print-lane` extra, `print_lane` marker, `importorskip`, pinned `@page`, run command |
| acceptance 6's "sheet count == band count + prose pages" | **Not computable**, and contradicted by the evidence base (sheets 29-31 carry both) | §8 replaces it with caption-located per-figure assertions |
| the legibility floor | **Circular** — no product constant; 8 pt is a probe's choice | Removed from this change; deferred in §10 |
| acceptance 3/4 pinned to TEMP and gitignored scratch | **Unrunnable by a fresh implementer** | §9.1 commits a negative control; the fixed fixture is generated in-test |
| miscitations and off-by ranges (`swimlane_rows`, `html.py:366-371` as the iframe, `typst.py:1266-1270`, `qa.py:215`, `reportlab_pdf.py:251`, `export.py:85-95`, acceptance 3's band heights, acceptance 5's "16") | **Correct** — each re-checked here | Fixed throughout; fixture `<br/>` counts measured per file |
| scope: plan plumbing + print CSS + QA rules + label fix in one change | **Coherent** — one bundle and one leg verify it, and §5/§6 share the `qa.py` scan touchpoint | Kept; §6 may land first |

## 13. Capabilities for the OpenSpec change

- `deliverable-rendering` — **promoted** (`openspec/specs/deliverable-rendering/spec.md`: navigable sidebar, list
  grouping, heading numbers, cover fields, reading column, wide tables, "Printed and PDF output keeps its own
  measure"). This change's requirements are **ADDED**: none of those existing requirements states the behaviour being
  changed, and the print-parity rules do not restate it.
- `deliverable-qa` — at the time of writing it existed **only as the applied-but-unarchived predecessor's delta**
  (`openspec/changes/archive/2026-12-02-fix-diagram-band-cuts-and-page-assembly/specs/deliverable-qa/spec.md`) and absent from
  `openspec/specs/`, so nothing could be MODIFIED against it: the rules were ADDED with an interaction note in the
  proposal. That resolved as planned on 2026-12-02 — both changes archived, and
  `openspec/specs/deliverable-qa/spec.md` then carried six requirements (as of the 2026-12-02 resolution): the predecessor's three on cut findings,
  figure-page counting and scan disclosure, plus the three the label change promoted (line-break markup in reader
  text, the shown-source exemption, and the split-tag count in the PDF text layer).

One behaviour per requirement, each with its own `#### Scenario:` WHEN/THEN pairs; the §10 deferrals go into
`design.md` Non-Goals and a `## Workflow follow-up` block at the end of `tasks.md`.

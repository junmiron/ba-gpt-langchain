# deliverable-qa Specification

## Purpose
This capability is what the PDF audit is allowed to claim about a rendered deliverable. It exists because the
diagram checks today report one aggregate number per document — a worst-cut weight with no figure, page or
element attached, warning only past a threshold that the measured corpus never reaches — so a diagram cut
through a label can ship with `"ok": true`. The capability owns the finding records, the thresholds, and the
coverage the audit must disclose; it does not own how diagrams are cut, which is `deliverable-rendering`.

Two additions widened what the capability claims, and the purpose now says so. The audits own the reader-visible
text surface as well as the geometry: a line-break tag printed inside a table cell or a sentence is a finding, while
diagram source the deliverable shows on purpose is exempt (promoted 2026-12-02 by
`2026-12-02-fix-diagram-label-markup-in-reader-text`). And "the audit" means both lanes: the PDF audit and the HTML
audit, whose leak scan sees unescaped text and therefore needs the source exemption applied first.

## Requirements

### Requirement: A diagram cut through ink names the figure, page and elements
The audit SHALL flag a band cut that passes through an element of weight three or more on the shipped weight
scale (a node box or a label), and SHALL record for each banded figure page the cut row and the elements it
straddles, each identified by its SVG identity (an `id` attribute, else class and position, else the tag name)
with its weight. The ink merely *near* a cut SHALL NOT trigger the warning: it is the ranking number for
candidate rows, not a defect.

#### Scenario: A cut that scores the threshold warns
- **WHEN** a deliverable has a band cut passing through a label or node box, as the repaired scan scores it
- **THEN** the audit reports a bad-cut warning naming that figure and page, where the previous threshold of
  "above six" reported nothing

#### Scenario: A clean cut near a label stays quiet
- **WHEN** a cut lands in a gap but within two scan rows of a wrapped label
- **THEN** no bad-cut warning is emitted, because nothing the reader can see is sliced: measured over the 38
  stored sources, 13 diagrams score three or more on nearby ink while only 1 has a cut through an element

#### Scenario: The finding is attributable
- **WHEN** `pdf_qa.json` is read back for a diagram with a cut through a label
- **THEN** the record states which diagram, which figure page, which cut row, and which label or stroke the cut
  crosses, rather than one number for the whole document

#### Scenario: A clean diagram still warns nobody
- **WHEN** every cut in a banded diagram lands in a clean window
- **THEN** no bad-cut warning is emitted and the per-cut records still list the cut rows examined

### Requirement: Figure pages are counted and page references are verified
The audit SHALL compare the document's page count against the figure pages the diagram pass emitted, SHALL
extract text per page, and SHALL verify on each captioned figure page that its "From Page" line cites that
page's own number minus one and its "Continue on Page" line its own number plus one. The page numbers the
document footer prints SHALL NOT be counted as figure markers.

#### Scenario: A figure page that silently doubles is caught
- **WHEN** one document sheet ends up carrying two captioned figure pages of the same figure
- **THEN** the audit names the sheet and both figure pages as a fault, because each page's "page k of n"
  caption and its From/Continue references only read correctly when a figure page owns its sheet

#### Scenario: Bands and pages are not conflated
- **WHEN** a deliverable reports more document pages than diagram bands
- **THEN** the audit records each figure's own figure-page count alongside the document page count, rather
  than treating the band total as the page count as the stored records do, and the renderer keeps one figure
  page per sheet so the two counts stay comparable per figure

### Requirement: The audit discloses what the diagram scan could not see
The audit SHALL report the label coverage of the diagram scan — label rows read against label rows present —
and per figure page the mode (band or single), the applied scale and the figure box in points. Ink the scan has
no branch for SHALL be recorded as a named blind spot rather than reported as clean.

#### Scenario: Labels the renderer cannot see are not counted as checked
- **WHEN** a stored diagram carries its labels as embedded HTML boxes that the typesetter draws as empty
  rectangles
- **THEN** the coverage line reports zero scanned label rows against the rows present, instead of a clean pass

#### Scenario: The page geometry a reader sees is recorded
- **WHEN** a banded diagram is audited
- **THEN** each figure page records its scale and its box extents, so a band drawn far below the page's usable
  height is visible in the record rather than inferred from a screenshot

### Requirement: The audits flag line-break markup in reader text
The HTML audit and the PDF audit SHALL treat a diagram line-break tag in reader-visible text as a text leak, and SHALL
fail the audit verdict when one is found.

#### Scenario: a deliverable whose tables carry the markup
- **WHEN** the HTML audit scans a deliverable in which 96 occurrences of the markup are visible to a reader
- **THEN** the leak is reported with its count and the verdict is `ok: false`

#### Scenario: a deliverable with none
- **WHEN** the audits scan a deliverable whose prose and tables carry no line-break markup
- **THEN** no leak of this kind is reported, and unrelated leak kinds still are

### Requirement: Diagram source shown to the reader is exempt
The audits SHALL exclude deliberately shown diagram source — fenced blocks, the diagram-source disclosure element, and
preformatted or code regions — from the text they scan for this leak, removing it before the scan unescapes the page.

#### Scenario: the only markup sits in the disclosure
- **WHEN** a deliverable's only line-break markup is inside the diagram-source disclosure shown to the reader
- **THEN** the audit reports no leak, because shown source is not a defect

#### Scenario: the escaped form
- **WHEN** the audit strips HTML tags and then unescapes the remaining text before scanning
- **THEN** the leak is matched in the form a reader actually sees, and the escaped spelling is never the marker

### Requirement: The PDF text-layer scan counts markup the layer splits
The PDF audit SHALL detect a line-break tag in the text layer even when the renderer split the tag's characters across
text runs, and SHALL report one occurrence per tag rather than per spelling.

#### Scenario: the tag is split across runs
- **WHEN** the text layer holds 96 tags of which 39 are broken across run boundaries
- **THEN** the audit reports 96, not 57, because the count is taken from the tag's opening rather than a literal string

#### Scenario: the tag is intact
- **WHEN** every occurrence survives the text layer whole
- **THEN** the count is the same as the split-aware count, so the two instruments cannot disagree silently

### Requirement: Human review loops finish before machine-only remediation

Every stakeholder-facing question and approval budget SHALL be exercised to completion before any machine-only
remediation loop runs, and the machine loop SHALL never set the session waiting on a human.

#### Scenario: Machine loop after the last human gate

- **WHEN** remediation runs after the final human gate has completed
- **THEN** it applies only fixes the record evidences, and a newly discovered question only a person can answer is
  added to the listed open findings instead of asked

#### Scenario: No-progress stop

- **WHEN** a remediation round applies zero fixes, even below the configured machine-round cap
- **THEN** the loop ends and the remaining findings ship as listed

#### Scenario: Machine-resolvable findings are resolved before delivery

- **WHEN** a finding's missing field is empty in the register and evidenced by sibling register rows, a verified
  diagram link, or the pinned corpus
- **THEN** the field is filled with its citation before the document ships, instead of shipping as an open blocker

#### Scenario: A recorded value is never machine-overwritten

- **WHEN** a proposed fill targets a register field that already holds a value
- **THEN** no write happens, the clash (recorded value, proposed value, evidence) is listed for sign-off, and the
  listing consumes no further machine round

#### Scenario: Exhaustion names its cause

- **WHEN** the machine loop ends with findings still open
- **THEN** the run's §14 and metadata state which cause ended it (cap, no-progress, or missing lane), and that line
  is never phrased as the stakeholder having stopped answering

#### Scenario: Human-resolvable findings are listed, not looped

- **WHEN** a finding records a position nobody has taken (scope, legal regime, declaration authority)
- **THEN** it stays listed for sign-off and consumes no machine round

### Requirement: Machine remediation writes stay inside what its sources evidence

Machine remediation SHALL change only register fields its sources already evidence, SHALL keep the citation with
each applied fix, and SHALL never write a human attestation or a stakeholder-confirmed label.

#### Scenario: Every machine fix names its evidence

- **WHEN** a remediation round applies a field fill
- **THEN** the fill is one of the fields the final gate already permits, and its payload carries the sibling-row,
  verified-link or corpus citation it came from

#### Scenario: Machines never speak for humans

- **WHEN** any remediation write lands in the ledger
- **THEN** it is stamped on the engine channel, and no machine path sets a stakeholder-confirmed provenance or a
  human source channel

### Requirement: Long-table pagination is measured, not photographed

The PDF quality audit SHALL report, per document, `table_orphan_rows` (continuation fragments under a repeated
header holding at most one data row) and `table_split_row_tails` (mid-cell split rows) — report-only, never
warnings — SHALL prove pairs by repeated header-band text, not x-extent, SHALL prove a cut only by source-cell
text continuity across the break, and SHALL record the lane state per page (measured / no rules / errored).

#### Scenario: A fresh table is not a continuation

- **WHEN** a different full-width table legitimately starts at a page top below an unrelated fragment
- **THEN** the pair reports no orphan and no split tail, because the header bands do not match

#### Scenario: The orphan is caught before the human eye

- **WHEN** a continuation fragment matches its parent's header band and carries at most one data row
- **THEN** `pdf_qa.json` records that page in `table_orphan_rows` while leaving `ok` true

#### Scenario: A floor band alone is not a cut

- **WHEN** a page ends in a floor-clipped rule under a repeated header but the source cell text does
  not continue under the child page's header
- **THEN** the pair is booked in `table_row_boundary_splits` (row-boundary continuation) and never in
  `table_split_row_tails`, while a real cut with a 64pt band is proven by the same text-flow rule

#### Scenario: Geometry absence is honest

- **WHEN** a page's content stream yields no table rules or fails to parse
- **THEN** that page is listed under the geometry page record (`no_rules` or `lane_error`) and no row
  counts are invented

### Requirement: A truncated table's disclosure travels with the table

In the PDF lane, a truncated table's disclosure note SHALL render bound to the table's start (its caption slot),
never as an unbound line that can strand alone, and the note SHALL repeat the markdown deliverable's disclosure
sentence verbatim; the markdown and HTML deliverables SHALL stay byte-identical.

#### Scenario: Caption with the table, never after the page

- **WHEN** a long table breaks across pages and its final disclosure row is recognised by the emitter's exact
  template
- **THEN** the disclosure sentence renders above the grid on the page where the table starts, the row itself is
  not emitted, its width is still counted in column sizing, and no register identifier is ever dropped

### Requirement: Over-tall table rows travel whole or the class stays reported

In the typst lane, every over-tall table row SHALL either travel whole — reflowed into consecutive
whole rows instead of splitting mid-cell — or stay reported: a row whose rendered text lands below
the content box SHALL yield a report-only `table_row_overflow` finding, never silence. Markdown and
HTML deliverable content SHALL stay byte-identical either way.

#### Scenario: The §11 tail ships readable

- **WHEN** a register table holds a row taller than a page
- **THEN** the rendered PDF shows whole rows carrying the row's id on each page — unless the id cell
  is itself the over-tall one, in which case every column splits instead of duplicating — and the
  geometry lane reports no mid-cell split tails for that table

#### Scenario: An escaped row is still reported

- **WHEN** a row escapes the reflow estimate (markup-heavy or wordless content) and its text is drawn
  below the content box
- **THEN** `pdf_qa.json` records the page in `table_row_overflow` while leaving `ok` true

### Requirement: A leg records the config it actually loaded

Every live-leg run SHALL log its actually-loaded config (path + sha256[:16]), the resolved
provider and CLI override, and the `deadline_minutes` in force. ANY named config file —
`BA_CONFIG` or an explicit `load_config(path)` argument — that does not exist, is not a
readable UTF-8 file, or is not valid YAML SHALL fail loudly naming the file (POSIX-shell
callers get the `cygpath -w` hint); only the implicit *default* file may be absent.

#### Scenario: MSYS path handed to native python

- **WHEN** `BA_CONFIG` is set to a POSIX path such as `/d/Code/.../config.yaml` that does not
  resolve as a Windows path
- **THEN** `load_config` raises `FileNotFoundError` naming `BA_CONFIG` and the `cygpath` fix,
  and no leg starts on silently-selected defaults

#### Scenario: A probe's typo'd explicit path

- **WHEN** a script calls `load_config("configs/typo.yaml")` and that file does not exist
- **THEN** the call raises naming the file, and no measurement is taken against defaults

#### Scenario: Directory or malformed config

- **WHEN** the named config is a directory, not UTF-8, or not valid YAML
- **THEN** the raise names the file and says which of those it is, not a bare OS/YAML error

#### Scenario: Launch record survives the leg

- **WHEN** an e2e leg starts
- **THEN** its log contains `config source: <path> sha256=<16-hex>; deadline_minutes=<n>;
  provider=<p>` before the first model call

#### Scenario: The durability record does not depend on redirection

- **WHEN** the e2e driver starts
- **THEN** it opens a per-run driver log file in the scratch root and mirrors every durability
  line into it, so a crash before any shell `>` redirection, or a launch that forgot one, still
  leaves the record; an unopenable log file never fails the leg

### Requirement: Instrument-owned fields on model verdicts

Fields that describe the INSTRUMENT, not the content, SHALL be owned by code and never taken
from model output: `CriticVerdict.degraded` is set only at the deterministic-fallback site
(a model-authored `degraded=true` SHALL be reset), and every parsed critic issue's `source`
SHALL be re-stamped server-side — an out-of-vocabulary value SHALL be coerced, never
rejected.

#### Scenario: A self-declared degraded critic

- **WHEN** the critic's structured verdict parses and carries `degraded=true`
- **THEN** the returned verdict has `degraded` False, its issues survive, no fallback warning
  is emitted, and the final gate books no critic-failure marker

#### Scenario: A model relabels its own finding as lint

- **WHEN** a parsed critic issue carries `source="lint"` (or any out-of-vocabulary value such
  as `"ai"`, which used to fail validation of the whole verdict)
- **THEN** the returned issue's `source` is `critic`, its description survives unchanged, and
  the lint-authoritative protections (`source` gates ask/no-ask routing at `askable_text()`
  in `_step_review`, and the lint-blocker cap immunity at `review.py:215`) stay reserved to
  real lint

#### Scenario: The forgery surface is removed, not just patched

- **WHEN** the verdict schema is embedded in the critic's system prompt
- **THEN** that schema offers no `degraded` property at all — the key is not advertised to the
  model — while code paths still set and reset the Python field as before

### Requirement: A final pass that never ran holds the gate

When `final_pass.enabled` is true and the final-pass call fails to produce a parsed verdict,
the gate SHALL proceed with lint findings and story decisions BUT SHALL book the gate item
"final: pass not run — the gate proceeds with lint findings and story decisions" (deduped),
which holds delivery until resolved or explicitly acknowledged. When the pass is disabled, no
marker is booked — the pass was never promised.

#### Scenario: Dead final-pass lane

- **WHEN** `_step_final` runs with `final_pass.enabled` true and the final-pass gateway call
  returns no parsed verdict
- **THEN** `state.gate_items` contains the final-pass marker exactly once and the phase still
  parks at the gate

#### Scenario: Final pass disabled

- **WHEN** `final_pass.enabled` is false
- **THEN** no final-pass call is attempted and no final-pass marker is booked

### Requirement: A dead remediation lane is disclosed in the document

When machine remediation stops because its lane produced no verdict, section 14 SHALL carry a
line naming that cause, regardless of whether any other finding stayed unresolved.

#### Scenario: Lane dies on a lint-green document

- **WHEN** the remediation loop's `run_final_pass` call returns no parsed verdict
  (`stop="no_model_lane"`, goldfish #32 F32-4)
- **THEN** the open-question register books "the remediation lane produced no verdict" and
  section 14 renders it

### Requirement: The open-questions register is re-checked at render time

An open-question line generated by a deterministic check SHALL be re-evaluated by that same
check when section 14 renders: a line whose predicate is now green renders as closed, a
still-true line SHALL print its re-counted numbers, and a line the current state still
reports SHALL be rendered unchanged.

#### Scenario: A gap booked before the approval closes once the approval lands

- **WHEN** clarify books "the boundary ... still undefined" and the summary is approved later
  with scope populated (ba-20261204-060703: Q24 answered, OPEN-002 shipped anyway)
- **THEN** section 14 does not print the boundary line, and every still-open line keeps its
  (re-counted) text

### Requirement: The quality-attribute census counts evidence, not just titles

A checklist category SHALL count as touched when its title phrase OR any curated evidence
needle for that category appears in the ledger (excluding open-question rows); a missing
needle file SHALL fall back to the previous title+topic matching rather than report zero
evidence.

#### Scenario: The universe a run measured is recorded

- **WHEN** a run reaches the corpus gate
- **THEN** `metrics["corpus"]["nfr_checklist"]` names the checklist file, its entry count,
  sha256[:16] and generation stamp, so a later count dispute is settled from the bundle

#### Scenario: Legal & Regulatory credited without the title phrase

- **WHEN** the ledger holds GDPR/retention/regulatory/audit-log constraints and no row says
  "Legal & Regulatory" (ba-20261204-060703: 344 evidence hits, census still printed it
  untouched among 14)
- **THEN** the census touches Legal & Regulatory (replay: 7 -> 17 of 19; only genuinely absent
  categories remain untouched)

### Requirement: Per-provider request timeouts are env-overridable

A strata-profile request timeout SHALL be settable from the environment
(`STRATA_REQUEST_TIMEOUT_S`), at parity with the lmstudio `BA_REQUEST_TIMEOUT_S` knob, so a
lane's per-chunk read timeout can be raised for measurement without editing YAML.

#### Scenario: Raising the strata read timeout

- **WHEN** `STRATA_REQUEST_TIMEOUT_S=300` is set and config loads
- **THEN** the strata profile's `request_timeout_s` is 300.0

### Requirement: Mangled writer tables render with content preserved and are named

A Markdown table block that opens with the separator row (no header written) SHALL render as a
headerless table in every export lane, never as raw pipe paragraphs, and no header text SHALL
be invented. A block whose header row begins with a register id (`NFR-020 | Target | …`) SHALL
be reported by a lint finding, because that row was a data row consumed as the header.

#### Scenario: Separator-first block from the leg

- **WHEN** section 4 contains `| --- | --- | --- |` followed by NFR rows and no header
  (ba-20261204-181552-1ee5a4, four such blocks, 11 leaked paragraphs in HTML)
- **THEN** HTML and Typst both render a table with the data rows and no `<th>`/header line,
  the QA "unrendered markup" list stays empty, and `table_without_header` names the block

#### Scenario: Register-id header row

- **WHEN** a table header is `| NFR-020 | Target | Traces to |`
- **THEN** the lint reports `register_id_header_row` naming the row (content repair is not
  invented; Appendix A keeps the row)

### Requirement: Front-matter fields are fillable from evidence

A final-pass fix SHALL be accepted for the front-matter fields (`sponsor`, `related_area`, `project_name`)
when the value is quoted from the record (`item_id="PLAN"`). The machine loop fills such a field
only while it is empty and lists a conflict otherwise; only a gate-approved fix may replace a
recorded value.

#### Scenario: Sponsor TBD while the interview named the sponsor

- **WHEN** the header prints `Sponsor: TBD` and the record names "Dana Whitfield"
  (ba-20261204-181552-1ee5a4: three observations booked, no writable path existed)
- **THEN** the remediation loop writes the plan field and the published document's front matter
  shows the name

### Requirement: Band audit records name the physical PDF page

Every `diagram_cuts` and `diagram_pages` entry SHALL carry the physical PDF page that displays
that band (resolved from the band caption in the page text), beside the existing figure-local
band number. A band whose caption line cannot be resolved reports `pdf_page: 0` rather than a
guessed page.

#### Scenario: The clean leg's Figure 1

- **WHEN** `pdf_qa.json` of ba-20261204-210952-2b9ac6 records the Figure-1 bands with
  figure-local `page: 1` and `page: 2`
- **THEN** the same entries carry `pdf_page: 41` and `pdf_page: 42` (the pages whose text reads
  `Continue on Page 42` / `From Page 41`)

### Requirement: The leak scan sees wrapped pipe rows

The markdown-leak scan SHALL detect a pipe-delimited row (two or more cells) even when the
extracted text layer wraps it inside a longer line, so a raw-markup row absorbed into flowing
PDF text is reported. Prose carrying isolated pipes stays legal.

#### Scenario: Leg 13's wrapped rows

- **WHEN** the shipped leg-13 PDF text layer carries `| NFR-040 | Role-permission tests …`
  wrapped mid-line (44 `|` characters, `markdown_leaks: []` at the time)
- **THEN** the same text through the current scan yields a non-empty `markdown_leaks` list

### Requirement: Row-boundary continuations are not suspects

A continuation pair whose shape suggests a break but whose source text ENDS at the break (no
mid-cell junction), and a pair whose header bands neither match each other nor resolve to any
known source table header (a headerless table), SHALL be booked in the report-only
`table_row_boundary_splits` rather than among the unverified suspects. No geometry class is
promoted into a warning or into `ok`.

#### Scenario: Headerless tables are not header mismatches

- **WHEN** a continuation pair's topmost bands neither match each other nor appear among the source
  markdown's table headers (an R1 separator-first table)
- **THEN** the pair is booked in `table_row_boundary_splits`, not in `table_unverified_continuations`

#### Scenario: Known-but-different headers stay suspects

- **WHEN** both bands of a shape pair resolve to known source table headers and those headers differ
- **THEN** the pair remains in `table_unverified_continuations` — headerless is not assumed

### Requirement: Single-page figures are recorded too

A figure rendered on one page — which prints no `page k of m` caption and emits no band cuts —
SHALL still get exactly one `diagram_pages` entry, its `pdf_page` resolved from the printed
`Figure N — <title>` caption, and `pdf_page: 0` stated when the caption cannot be resolved.

#### Scenario: A single-page figure is not invisible

- **WHEN** a figure emits no band cuts (mode `single`)
- **THEN** `diagram_pages` carries one entry for it naming the physical page whose text prints its
  caption, and never zero entries for that figure

### Requirement: A failed verdict names its cause in the warnings

When the PDF audit verdict fails on markdown leaks or on requirement identifiers missing from the
text, the `warnings` list SHALL name the cause — the leak count with its first occurrences, and the
missing identifiers — so a verdict can never fail on one check while `qa_warnings`, metadata and test
output show only warnings from unrelated checks.

#### Scenario: A leak decides the verdict and the warning says so

- **WHEN** a rendered PDF carries unrendered emphasis and the audit fails on `markdown_leaks`
- **THEN** `ok` is false and a warning line names the leak count and its first occurrences

#### Scenario: Missing identifiers are named

- **WHEN** requirement identifiers the PDF text should carry are absent
- **THEN** the warnings name them instead of the verdict failing silently

### Requirement: The fallback's figure-presence signal is the renderer's own

The audit SHALL NOT claim a fallback-rendered PDF is missing its diagrams merely because the pages
hold no image or form XObjects: svglib draws inline vector paths, so object counts carry no signal on
that lane. The presence claim SHALL ride on the renderer's own failure marker instead — a band the
fallback could not draw leaves its named note in the text, and the audit SHALL warn on those notes.

#### Scenario: An undrawn band is named

- **WHEN** the fallback cannot parse a band's SVG and prints its "could not be drawn" note
- **THEN** the audit warns that the figure is missing from the document, naming the marker it found

#### Scenario: A drawn figure is not falsely accused

- **WHEN** svglib draws a figure inline and the pages hold zero image and zero form XObjects
- **THEN** no "embeds no image or vector object" warning is emitted, and the verdict rests on the
  real checks

### Requirement: Acceptance checks on every renderer output

The system SHALL apply acceptance checks to the SVG returned by each renderer before that SVG can be selected. The checks
SHALL include: the SVG is well-formed XML; its root geometry is resolvable and non-degenerate; it contains no
`<foreignObject>`; its text labels are present as native `<text>` elements; and it contains no external references or
scripts. The acceptance checks SHALL use the same predicate implementations as final-deliverable QA.

#### Scenario: SVG with foreignObject labels

- **WHEN** a renderer returns an SVG whose labels are inside `<foreignObject>`
- **THEN** the SVG fails acceptance
- **AND** the failure reason names the violated check

#### Scenario: SVG with external reference

- **WHEN** a renderer returns an SVG containing a script or a non-fragment external reference
- **THEN** the SVG fails acceptance

#### Scenario: Shared predicates

- **WHEN** a predicate is changed for final-deliverable QA
- **THEN** the same change applies to renderer acceptance without a separate edit

### Requirement: Renderer provenance reporting

The system SHALL record, for each rendered figure, the name and version of the renderer that produced the selected SVG and
every attempt that was rejected or produced no result, with the reason. This record SHALL appear in the QA report and in the
bundle manifest. A renderer version that cannot be determined SHALL be reported as `unknown`.

#### Scenario: Selected renderer recorded

- **WHEN** a figure is rendered by `mmdc`
- **THEN** the QA report and manifest name `mmdc` and its version for that figure

#### Scenario: Rejected attempts recorded

- **WHEN** a remote renderer's SVG is rejected and `mmdc` produces the selected SVG
- **THEN** the record lists the remote attempt as rejected with its reason, and `mmdc` as the selected renderer

#### Scenario: Older bundles without provenance

- **WHEN** a consumer reads a manifest that has no renderer provenance
- **THEN** the manifest is still accepted as valid

### Requirement: Canonical IR hash checked by deliverable QA
For IR-authored diagrams, `render_diagram` SHALL stamp `code_sha256` over canonical IR JSON, and `audit_pdf` SHALL verify `code_sha256` against canonical IR JSON when `ir` is present and against Mermaid source otherwise.

#### Scenario: Matching and stale canonical IR hashes
- **WHEN** a diagram carries `ir` and `code_sha256`
- **THEN** `audit_pdf` passes when `code_sha256` matches `ir_sha256(ir)` and flags `stale_svgs` when the IR was mutated after rendering

### Requirement: Leak audit recognizes IR JSON and DOT source disclosure
Deliverable HTML MAY disclose IR JSON and DOT source inside dedicated `<details class="diagram-src ...">` blocks alongside `<details class="mermaid-src">`, and leak scanning SHALL exempt those disclosure blocks while flagging raw IR JSON or DOT leaked into prose.

#### Scenario: Disclosed IR JSON passes while leaked IR JSON fails
- **WHEN** canonical `ProcessDiagram` JSON appears only inside `<details class="diagram-src ir-src">`
- **THEN** `audit_html` passes with zero leaks
- **AND** raw `ProcessDiagram` JSON or DOT graph definitions appearing in document prose fail leak detection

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

### Requirement: Locale-aware PDF and HTML QA verification
The PDF and HTML QA gates SHALL recognize both English and Spanish figure captions, page continuation citations (`From Page`/`Continue on Page` and `De página`/`Continúa en página`), single-figure captions, and ReportLab fallback undrawn notices while preserving English QA behavior unchanged.

#### Scenario: PDF QA verifies Spanish figure captions, continuations, and outline
- **WHEN** `audit_pdf` inspects a Spanish Typst PDF containing banded figures (`Figura N — ... — página X de Y`, `De página`, `Continúa en página`) and localized headings
- **THEN** band page mapping, continuation page verification, and linked outline heading matching pass without false-positive mismatches

#### Scenario: PDF QA detects Spanish ReportLab fallback undrawn notice
- **WHEN** `audit_pdf` inspects a Spanish ReportLab PDF carrying the localized undrawn fallback notice
- **THEN** the QA report counts the undrawn band and sets the fallback check accurately instead of silently skipping it

#### Scenario: English deliverable QA output and regexes remain unchanged
- **WHEN** `audit_pdf` and `audit_html` run on English deliverables
- **THEN** all English caption/continuation assertions, findings, and outputs match prior behavior identically

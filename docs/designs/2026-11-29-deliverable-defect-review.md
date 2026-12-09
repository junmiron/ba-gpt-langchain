# Deliverable defect review: six findings from the Phase-4 artifacts

**Date:** 2026-11-29
**Status:** review record — the draft's "no decisions taken yet" is superseded: P1 shipped 2026-11-29 (`79ba77b` binds a quoted register id to its row instead of minting a twin; `65e1a0f` gives an unevidenced swimlane step a named lane); P3 points 1-4 became the four approved 2026-11-30 designs (implemented in `bababe4`, 2026-12-01); the F6 diagram-band lineage fed `fix-diagram-band-cuts-and-page-assembly` and `fix-diagram-label-markup-in-reader-text` (both archived 2026-12-02) and `fix-pdf-table-orphan-rows` (archived 2026-12-03). Per-finding closure was not re-audited in the 2026-12-09 drift pass.
**Evidence:** two delivered legs under `…/cache/scratch/phase4/outputs/`, labelled **C** = `ba-20261129-011059-79e3ea` (96 pages, 23 questions, 69 calls, 2,584 s wall, `too_many_tbd: 127`) and **D** = `ba-20261129-020543-e3169f` (63 pages, 18 questions, 62 calls, 1,840 s wall, `too_many_tbd: 79`). Line anchors below are re-measured against the tree **after** the fixes listed in the review log, because the fixes themselves moved `spec.py`; the reviewers read the pre-fix copies. Cross-leg numbers are never mixed below: separating them changed the sign of three claims in the first draft of this document. Both legs shipped with `pdf_qa.ok=true` **and** at least one `[blocker]` finding in `metadata.json:lint_report` - see F7.
**Reporter:** the sponsor, reading the delivered PDF. Every finding is reproduced in code before proposing anything.

---

## Feature specification

### F1 — Requirement cells carry another register row's id

The section-4 tables print rows like:

```
| NFR-023 | NFR-007: Maintain winter peak availability | Portal remains usable through winter peak; … |
```

so the ID column says one thing and the requirement text names another. In **D** the `NFR-###:` spelling appears in 39
rows - 21 in section 4 and 18 in Appendix A (section 13 is the Glossary) - from 18 distinct minted rows, and all 18
cited ids exist in the ledger and print in the same section, so the duplication is real. **C** carries the same defect in
a different style, `NFR-001 — Peak claim volume handling`, in 16 further rows that the quoted pattern never matches. No
leg's `lint_report` contains `duplicate_register_ids`, because delivery never runs the register-alignment pass that
emits it (F7).

Root cause, in `spec._attribute_nfr_rows` (`spec.py:1696-1726`): an authored row whose ID cell is a dash is matched to
the ledger by normalized title, then by substring. A cell written `NFR-007: Maintain winter peak availability` is the
register's **own** row, re-labelled - but the leading id defeats both matches, so the pass mints a fresh row
(`NFR-023`) and leaves the id inside the prose. The repair that removes dash ids therefore manufactures duplicates
whenever the writer restates an existing requirement with its id in the text.

Three harms the first draft missed. The register is what a sponsor signs and it now lists one commitment under two ids,
and Appendix A's traceability plus the section-12 acceptance summary inherit that. The mint branch hard-codes
`category=NON_FUNCTIONAL`, `subject="brief"`, `provenance="said"` (`spec.py:1761-1772`), so in **C** it re-filed
`DAT-009` and `INT-018` as non-functional rows. And the QA `requirements_expected` count cannot see any of this: it is a
set of distinct ids (`artifacts/qa.py:233-242`), so the gate is silent on duplication by construction.

### F1b — Where the dashed ID cells actually come from

The first draft guessed the section 5 permission matrix. Measured, they do not. Assembled from the stored sessions,
**C** had 10 dashed-ID rows and **D** 8, and all but one sat in section 4 and section 10 register tables. The mechanism
is `align_register_rows`: it keeps the first occurrence of an id inside a section and dashes every later row that repeats
it, and section 4 repeats itself by design - the writer drafts a table under 4.3, the code-rendered topic filler prints
the same ledger row again under its own subsection. Section 10 did the same thing worse: 10.3 reprinted metric rows just
because their text mentioned a screen, under an id 10.1 had already used, and `align_register_rows` dashed the second
copy - an obligation in the signed document with no ID to look it up by.

Two numbers for one session are not a contradiction and both are here. `unowned_table_rows` counted the export-time
document (**C** 3, **D** 5); the 10 and 8 above are what a fresh assembly produces, because assembly re-runs the
subsection fillers over a document that already contains their output.

Two fixes. 10.3 now cross-references the metric (`**REP-002** — On-time readiness`) and keeps only genuinely
display-shaped commitments as rows, with their own ids. And a repeat that restates the row above it leaves the table and
reappears beneath it as a note, `- <sentence> (stated under NFR-004 above)`: the earlier decision that deleting content
is worse than an unlabelled row survives, but the ID column stops showing a dash nobody can look up. Measured on the same
assemblies: **C** 10 → 1, **D** 8 → 0. The survivor is `| Broker | — (entry point) | Broker portal login |` under 7.4,
where the dash means "no id, this is the entry point" - which is also why `unowned_table_rows` exempts an explicit dash
rather than treating every one as a defect.

### F2 — The document's control vocabulary is undefined in the glossary

The first draft claimed the Acronyms table was missing `NFR` and `DAT`. That claim is false: **D** defines
`REST, KPI, FR, INT, NFR, DAT` and **C** defines `FR, INT, NFR, DAT, KPI`. The sponsor's observation survives in a
narrower, still useful form: the tokens that carry the document's own rules are defined nowhere - `TBD`, `OPEN-###`, and
the permission-matrix values `may` and `—` (the matrix is section 5.6 in **D** and 5.7 in **C**, not 5.3). A reader sees
`may` in a grid and `—` in the same grid with no sentence anywhere saying which means "allowed" and which means "no
evidence".

A worse symptom of the same missing ownership, which the first draft did not notice: the matrix's own column headers are
truncated by the code that renders them (`Agency manager or broke…`), so the role a permission belongs to can be
unreadable in the signed artifact.

The prompt is not the gap: `prompts/glossary.md.j2` already asks for acronyms and forbids generic words. The gap is that
the **model** writes that table while the **code** owns the notation. Identifiers and matrix markers are generated by
the assembler, so their meaning belongs to the assembler too.

### F3 — Placeholder census, and what each cluster actually means

Counted in **D** with the pattern `_TBD|\| TBD \|`: section 7 = 23, section 10 = 19, section 11 = 8, section 9 = 4,
section 5 = 3, cover block = 1. That pattern finds 58 of the placeholders the code itself counts
(`spec_stats.tbd_placeholders`: 101 in **D**, 141 in **C**), and section 7's table ships truncated, so its 23 describe a
partial table. Use `spec_stats` for any future count claim - and note that four different TBD counters are live in these
artifacts (101 / 79 / 86 / 57 depending on the pattern), which is its own defect - resolved in P7 item 3: one code-owned
count, and the finding that a person reads now names which class it counted.

* **Swimlane actors.** A step with no role named in its node label printed `_TBD_`; `65e1a0f` replaced that with a named
  `Unattributed` lane. Measured on the stored legs: **26 of 28 steps in D** and 15 in C name no actor. The sponsor's point
  stands - the actor is often derivable - but the sources named in the first draft are not all available: the matrix is a
  role-by-requirement grid keyed by id and a swimlane row carries no ledger key to join on (`_swimlane_rows`,
  `spec.py:956`), so using it means putting the producing row's id on the swimlane row first.
* **User stories.** This was presented as a missing generator. It is mostly a regex. `spec.py:1168` read
  `\bas\s+(?:a|an|the)\s+([^,;]+)`, which needs an article, so "As **Claims desk staff**, I want …" matched nothing and
  the story was filed under `### Unassigned` - while the heading `### Claims desk staff` printed "_TBD: no user story has
  been captured…_". In **D** that moved 5 of 13 stories and manufactured 3 of section 9's 4 gap notes; the same stories
  were already in the document, under the wrong heading. Fixed by anchoring the pattern on the story form
  (`, I want`) with the article optional; replayed against **D**'s stored state, the gap notes go 4 → 1 (the remaining one
  is a genuinely unevidenced role) and the `Unassigned` table empties.
* What is **not** fixed by that: generating stories the stakeholder never dictated would put agent-invented intent into a
  table a sponsor signs, and stories are not register rows - there is no `US` id family in `ID_PREFIX_BY_KIND`
  (`schemas.py:427-434`) and `render_user_stories_by_role` dedupes by id, so a generated story cannot carry
  `provenance="standard"` today. The cheapest honest option the first draft never weighed: print "no story captured for
  FR-0xx" and do not generate.

### F4 — KPI baseline, owner and cadence have no place to be stored

The lint counts 24 incomplete metric rows in **C** and 12 in **D** (`metric_row_incomplete`). The section-10 TBD *line*
count in **D** is 19, which is the figure the first draft reported against the wrong metric.

That draft's cause - "the interview never asks for a baseline, an owner or a cadence" - is false for **C**. Leg C asked
exactly that in its second gap round and captured an answer ("baseline 0 portal submissions…; owner: claims-desk
manager; cadence: daily portal intake…"), and **all 24 rows still printed `TBD`**. The cause is in the renderer and the
schema (`spec.py:2375-2385`):

* `Baseline` and `Owner` have **no source field at all** - nothing on `LedgerItem` holds them.
* `Cadence` is not stored either; it is regex-guessed from the row's title and body (`_cadences_mentioned`), so it
  prints only when that sentence happens to contain a cadence word.
* `Target` comes from `acceptance[0]` and `How measured` from `acceptance[1:]`, while the dedicated `target` field is
  empty on all 24 rows in **C**.

An answer can arrive, be triaged into the ledger, and still be unprintable, because the register has no column for it.
That is schema and extraction work, not a missing interview lane and not a formatter.

### F5 — The simulated stakeholder: what it is and is not allowed to say

The sponsor's model of the harness is a senior stakeholder who can answer everything, so that a finished run proves
which gaps are real. The shipped persona is narrower. `prompts/human.md.j2:12-17`:

> Answer from the project brief and the facts already captured … When the brief genuinely does not say, give the
> practice you would expect from a business like this … An answer you genuinely do not have is fine
> ("we have never decided that") …

Budget has to be stated per lane, because the first draft's blanket "budget is not the limiter" was half wrong. Caps
(`config.yaml:74-82`): 3 questions per subject, 2 gap rounds, 40 questions in total. Measured:

| leg | agenda lane | gap lane | total | ceiling |
|---|---|---|---|---|
| C | 14 agenda asks | `gap_rounds: 2`, 9 asks | 23 | 40 |
| D | 9 agenda asks over 10 subjects (18 follow-up slots unused) | `gap_rounds: 2`, 9 asks, round 2 full at 5/5 | 18 | 40 |

The total ceiling was never reached and **D** left follow-up slots unused, but the **gap lane was at its cap in both
legs**. A gap the gap lane never reached, because round 2 was already full, is a budget artifact.

The sharper problem is provenance accounting, not quantity, and the first draft's cause list was wrong about refusals.
Measured across both legs' stored `qa_pairs`: **23 answers in C, 18 in D, zero refusals** (median answer length 1074 and
1124 characters). Nothing was withheld, so "the persona declined" explains none of the placeholders.

What the artifact does instead is make invented practice indistinguishable from dictated fact. `human.md.j2:12-14` tells
the persona to give "the practice you would expect from a business like this", and those rows are stamped
provenance="said": **C** 884 of 887 ledger rows, **D** 570 of 572. The channel records the truth - `source_channel` reads
`simulated` on 842 and 532 rows - but no printed table shows it. And the `confirmed`/`standard` buckets that would make
the difference visible are capped, not merely unused: `_propose_confirm` returned `None` as soon as **any** confirm
question existed in the session, so a whole run could ask about proposed defaults once - which is exactly why **D** has 2
`confirmed` rows out of 572. Fixed in this pass: the cap is now one confirm **per subject** (`workflow.py:934`), bounded
by the per-subject question budget rather than by the calendar of the run.

### F6 — PDF diagram bands cut through boxes, not between them

The HTML viewer is fine; in the PDF the band boundaries land inside node boxes and across edges. Mechanism
(`artifacts/typst.py:763-805`): a diagram taller than the page box is split into `ceil(height/page)` equal-height
bands, and each nominal cut is moved to the quietest scan row inside a window half a band wide on each side, clamped
inside the band. Ink weight comes from SVG geometry (`_ink_profile`, `_shape_bboxes`); QA reports the **maximum** weight
over interior cuts (`artifacts/qa.py:292`) and warns only above 6 (`qa.py:352`).

Recomputed on both legs' own SVGs with the repo's `_ink_profile`: for most cuts there is **no zero-ink row inside the
window at all**.

| leg | diagram | profile rows | zero-ink rows | cuts whose window had no zero row | quietest weight chosen |
|---|---|---|---|---|---|
| C | process_diagram_1 | 1200 | 29 | 4 of 5 | 1, 0, 2, 2, 2 |
| C | process_diagram_2 | 951 | 40 | 1 of 1 | 8 |
| D | process_diagram_1 | 1200 | 74 | 1 of 3 | 0, 0, 1 |
| D | process_diagram_2 | 969 | 40 | 1 of 1 | 4 |

The band positions come from equal-height slices (`typst.py:792-793`), so widening the snap window cannot help: the
boundary is wrong before the snap runs. The controllable variable is the **decomposition** - choose boundaries at the
diagram's own gaps - and both diagrams have enough zero-ink rows globally for unequal bands.

The gate understates the problem: one maximum over cuts means in **C** three bad cuts of four report as a single 4,
under a threshold that only warns above 6. "QA ok" and "the cut is in the wrong place" are both true at once.

---

### F7 — A `[blocker]` lint finding does not stop delivery

Both legs finished with `phase: done` and `pdf_qa.ok=true` while their own `metadata.json:lint_report` carried
blockers: `unowned_table_rows` fired **once in each leg**, and its own message counted the rows - 3 in **C**, 5
in **D** (one message reads
`NFR-006: Retain claim records for audit and recovery …` - F1's defect, caught by the gate), and **D** also reports
`drafted_identifiers_invented` for `DAT-027`. Re-checked against the ledger: leg D's highest `DAT` row is `DAT-022`,
so `DAT-027` is an id the writer invented and the shipped Markdown really does carry it - the finding is true, not
an artefact of the id-ownership order (leg C's largest is `DAT-023` and its file has no `DAT-027`). Nothing in the
delivery path reads those severities. This is the strongest
form of the F6 complaint: the run already knows the document asserts rows no register row owns, and the manifest next
to the PDF still says everything passed. Fixing F1 without F7 leaves the same class of defect one prompt from shipping
again.

Two of the codes a re-lint of these legs prints - `swimlane_actors` (26 unattributed steps in D, 15 in C) and
`near_duplicate_register_rows` (24 pairs in D, 56 in C) - are `warning`s, and their counts match the lane and duplicate
censuses printed elsewhere in this document, so they are not new blockers the shipped runs missed.

### F7b — The manifest's lint report describes a document that is not in the bundle

The review loop writes `state.lint_report` from the findings it saw (`workflow._step_review`), and
`export.write_deliverables` re-owns the register ids **after** that, on its way out. The manifest then prints the older
list next to the repaired Markdown: leg **D**'s bundle carries `qa.ok: true`, a `lint_report` blocker reading
`5 table row(s) cite no register id`, and a `functional_specification.md` with no such row; leg **C** the same with 3.
Two numbers about the same bundle disagree, and the reader cannot tell which one describes the file they are signing.
The same seam carries a quieter stamping error: a row the code mints to own a table row was written with
`source_channel="brief"`, which claims the project description contained an obligation only the writer's table did
(channel census on the delivered legs: `brief 40 / simulated 842 / engine 5` in C, `34 / 532 / 6` in D).

**Implemented** (`write_deliverables`): the manifest now reports `lint_report` recomputed against the document that
ships, keeps the loop's view as `lint_report_at_review`, and prints what the repair did as `register_id_repair`
(`rows_minted`, `minted_ids`, `rows_given_an_existing_id`, `duplicate_rows_dropped`). Minted rows are stamped
`source_channel="engine"`, and `provenance="standard"` has been their stamp since `79ba77b` - the delivered legs' 18
polluted `NFR-###` rows predate that and read `said`. Pinned by
`tests/test_units.py::test_the_manifest_describes_the_document_that_ships`: the review view must contain
`unowned_table_rows`, the shipped view must not, and the minted row's stamp is checked field by field.
What stays open: the review loop still acts on the pre-repair findings, so a blocker the repair clears is never re-asked.

### F8 — Tables hide how much they drop, and nothing deduplicates the register

* Section 7's swimlane table in **D** printed `_truncated at 25 steps_` over a **28**-step process. Small here, but the
  reader cannot tell 3 dropped steps from 30, and the dropped steps are exactly the ones with no owner. Fixed: the row now
  reads `_truncated at 25 of 28 steps_`.
* Permission-matrix column headers are truncated by the renderer at 60 characters (`spec.py:803`), so the role a
  permission belongs to can be unreadable in the signed artifact.
* The dash means two different things in the same document: "no permission for that pairing" in section 5's matrix
  (explained in place, `spec.py:806-809`) and "no id / no content" in the register tables, which
  `align_register_rows` writes at `spec.py:2163`.
* Near-duplicate requirement rows are counted nowhere. Token containment finds 432 candidate pairs in **C** and 92 in
  **D**; a stricter Jaccard measure finds 40 and 18. Either way the register prints the same obligation under several ids
  and no finding reports it.

### F9 — The gap report contradicts the register in the same document

Section 14 of **D** told the sponsor "We captured 22 functional requirements; the target is 25" and "1 reporting (KPI)
requirements; the target is 5". The ledger that document is built from holds **39** functional and **12** reporting rows;
section 10 prints 12 KPI rows. In **C** the same shortfall row claims 22 against a ledger of 79. The rows are written by
the review loop mid-run (`workflow.py:1851` → `coverage_gap_lines`) and re-emitted verbatim by `render_open_questions` at
delivery, so a signed document asserts shortfalls it no longer has - and the sponsor is asked to supply requirements that
are already in front of them. Fixed by re-deriving the count at render time from the same helper the linter uses, keeping
the floor that the row itself carries: replayed on both stored legs the two false shortfall rows disappear and the
category-census row keeps its names with a refreshed count.

Related, unfixed: `spec_stats.open_gaps` is empty while section 14 lists 12 items, and the numbering of the stored
`OPEN-###` rows skips values, so the gap register cannot be counted from either source.

### F10 — Section 4 has a home for a third of the quality commitments

`_nfr_rows_for_topic` (`spec.py:1362`) assigns a non-functional or data row to section 4 only when its wording matches one
of the quality-attribute needles (`performance, security, availability, scalability, usability, maintainability`). Measured
on the stored legs: **20 of 63** NFR/DAT rows in **D**, 37 of 114 in **C**, land in a section-4 topic; the rest print only
in Appendix A. The misses are not exotic - `NFR-001 Broker views own claims only` and `NFR-005 Apply least-privilege claim
visibility` are least-privilege commitments that the needles do not catch. A sponsor reading section 4 as "the quality
register" is seeing a third of it, and no finding says so.

---

## Detailed Implementation Plan


### P1 — Resolve cited ids instead of minting (F1)

1. Before the mint branch, strip a leading `(FR|NFR|DAT|INT|KPI)-\d+` from the requirement cell and look the rest up in
   the ledger. Reuse the row **only when the normalized text also matches**; a bare id claim must not bind a printed
   sentence to an id whose text differs (the reviewers found 8 of 39 rows where the cited row's text is unrelated,
   including two rows whose titles are themselves lists of ids).
2. If the cited kind does not match the section, mint the claimed kind in that section's register. Guard-rails to
   respect: `identifier_section_mismatch` (`spec.py:4036`) rejects `INT`/`KPI` ids inside section 4, and
   `align_register_rows` (`spec.py:2116-2169`) resolves a reused id by dashing it, which `unowned_table_rows` then
   blocks - so the mint for a claimed id has to bypass that alignment.
3. De-pollute the ledger, not just the table: 18 minted rows carry titles like `NFR-007: Maintain winter peak
   availability` (`subject=brief`, `source_channel=brief`, `provenance=said`, `source_q=None` - the fingerprint of
   `spec.py:1758-1772`), and `render_traceability` (`spec.py:436-456`) prints those titles. That is where 18 of the 39
   rows appear - in a code-rendered table, which is why a prompt fix cannot address it. Strip the id prefix on the row,
   not at render time.
4. Regression: replay the stored snapshots. The phase-4 store (`scratch/phase4/state/ba_agent.db`, table `sessions`,
   column `state_json`) is a valid replay input and `scratch/own_probe.py` already performs that replay for legs A/B.
   Measured outcome: dash-id rows after the ownership pass are 0 on all four legs (from 13 in **A**, 18 in **B**, 3 in
   **C**, 5 in **D**), and **C** and **D** keep `unowned_table_rows` absent from their lint reports.
   Assert zero rows that print a register id outside the ID column, and no new `duplicate_register_ids`.

Tests that move: `test_units.py:2921` (`minted == 2` in `test_a_stored_writer_snapshot_gets_its_register_rows_owned`),
   `test_units.py:2949`, `test_units.py:2969`,
`test_register_id_alignment.py:76-113`.

### P2 — Code-render the notation table (F2)

There is no injection point today: `glossary` is absent from `STATIC_RENDERERS` (`spec.py:1324`) and `assemble_spec`
has no glossary branch, so this adds a renderer plus its registration rather than inserting rows into an existing table.
Two consequences the first draft missed:

1. The model already emits `REST, KPI, FR, INT, NFR, DAT` in these legs, so the renderer must **dedupe by term** - no
   such helper exists - or section 13 defines `NFR` twice.
2. Added rows inflate `glossary_term_count`, which today lets `thin_glossary` (`spec.py:3948`) pass on an empty
   glossary; pin the new count. Section 13's subsections stay unnumbered (`test_units.py:506`).

**Implemented.** `ensure_notation_rows(body, state)` runs in the glossary writer (`roles/writing.py:149`) **and** in
`assemble_spec`, and it is idempotent, so the two sites cannot print the legend twice - which is also how the stored legs
get it on re-assembly, the writer output there being already stored. Consequence 1 is handled by matching every candidate
case-insensitively against the terms already in the section, with the id suffix stripped on both sides: the delivered
Acronyms rows for `FR`, `NFR`, `DAT`, `INT` and `KPI` are not reprinted. Consequence 2 is measured rather than tuned:
**C** 30 → 40 terms, **D** 29 → 39, zero duplicate terms in either, second pass a no-op. `thin_glossary`'s floor is
untouched - raising the count makes that check easier to pass, so the definitions stay substantive instead of the bar
moving. Families are listed only when the ledger actually uses them: **C** and **D** carry `FR, NFR, DAT, INT, KPI,
ASSUMPTION, CONSTRAINT, DECISION, FACT, OPEN, RISK` and **no `REP`, `UC` or `US` ids exist in either ledger**, so the
renderer invents none. What lands is the six register families the glossaries never defined plus `must`, `should`, `may`
and the role matrix's `—` - the words that decide whether a sentence is a commitment at all.

### P3 — Put swimlane actors on a real footing (F3)

**Done in this change, and it was a bug not a feature:** the story-role pattern required an article
(`spec.py:1168`), so five of thirteen stories in **D** were filed under `Unassigned` while their own role heading claimed
no story existed. Anchoring on the story form (`, I want`) with the article optional removed 3 of section 9's 4 gap notes
in replay; a second test pins that "As discussed, …" does not invent a persona.

What is left, in order:

1. **A node-to-row link.** Diagram records store `code`, `svg`, `title`, `sha` only (`roles/diagram.py:74-77`, `:141-149`);
   there is no node-to-ledger mapping and the Mermaid text carries no requirement ids. "The ledger row that produced the
   step" needs that mapping designed and stored before it can be used.
2. **A readable matrix.** Matrix actions are whole requirement sentences, casefolded (`spec.py:789`), labels truncated to
   60 chars (`:803`), `per_role` is never persisted, and `_role_capabilities` matches functional rows by a role substring -
   the same test `_lane_actor` already applies, so it adds no information. (Section 5.6 in **D**, not 5.3.)
3. `swimlane_actor_sources` has nowhere to be counted: `_swimlane_rows` returns 2-tuples and neither `spec_stats` nor
   `metadata.json` has the key. (The truncation total from P8 is already in place.)
4. Only then consider generating stories. Prerequisites: a `US` id family in `ID_PREFIX_BY_KIND` (`schemas.py:427-434`),
   because `render_user_stories_by_role` dedupes by id (`spec.py:1236`) and a colliding id silently deletes a story;
   `write_use_cases`' cap of `min(8, max(3, len(requirements)))` (`roles/writing.py:120`) raised against 39 functional
   requirements; a role source, since requirements carry no role field and `_STORY_ROLE_RE` already files
   `As Portal developers` under `Unassigned` (US-13). Every generated story must carry `provenance="standard"`, print in
   the same table, and be counted separately in section 14 - and the alternative of printing "no story captured for FR-0xx"
   stays on the table, because `claims_grounded 228 / ungrounded 0` shows that a story generated from a ledger row is
   trivially grounded while still inventing intent.

Tests that move: `test_units.py:1135` (swimlane lanes), `:1230` (status column), `:1664` (story grouping).

### P4 — Give the KPI fields somewhere to live, then ask for them (F4)

Four edit sites, none named by the first draft, plus a stored-state check: `RequirementDraft` (`schemas.py:684-693`) and
`LedgerItem` (`:993-1031`) have no `baseline`/`owner`/`cadence`; the KPI extract prompt has to produce them; `_kpi_fills`
hard-codes `Baseline: TBD` and `Owner: TBD` (`spec.py:2379`, `:2382`) and derives cadence only by regex; and
`LedgerItem.absorb` has to merge restatements of the new fields. `test_state_load_compat.py` pins old state loading.

Three hazards the first draft did not see:

1. **The confirm loop cannot carry a value.** An accepted confirm answer discards its text
   (`usable_for_triage = ""`, `workflow.py:446`) and only flips provenance, so the question can accept or defer a
   proposal but cannot fill a field. (Its one-per-run cap - `workflow.py:934` now allows one per subject - was fixed in
   this pass, with `test_interview_latency.py:160` pinning two subjects, two questions.) Offering
   `cadence: monthly` through that question would answer nothing: either extend confirm answers to land values, or ask
   the KPI fields as ordinary gap questions.
2. **`**Not stated**` blinds the checkers.** `metric_row_gaps` counts a cell as missing only when it is empty or exactly
   `TBD` (`spec.py:3478`), so renaming the marker silences both `metric_row_incomplete` and `too_many_tbd`
   (`spec.py:3954`). The checker changes in the same commit as the marker.
3. **There is no "blocker" severity to keep.** `target_severity` (`spec.py:3742-3744`) yields warning unless
   `coverage.enforce_targets` is on (`config.yaml:107`, false), and switching it on also promotes every coverage
   shortfall. Decide the severity explicitly instead of assuming a blocker state exists.

Tests that move: `test_units.py:1230-1233`, `:1664-1811`, `test_coverage_floors.py:224-234`,
`test_interview_latency.py:110-157`.

**Implemented, and the hazard calls were worth the round.** `baseline`/`owner`/`cadence` exist on `RequirementDraft` and
`LedgerItem`, and `absorb` **fills an empty column and never replaces a stated value** - a later restatement that invents
a baseline must not overwrite the one the sponsor gave. The triage and `turn` prompts name all three and say to leave them
empty rather than guess, because an invented baseline turns an unagreed metric into a commitment the sponsor signs without
noticing. `_kpi_fills` reads them from the row instead of printing `TBD` (`**C**`'s section 10 carries 16 hard `TBD` cells
today, all three per row, while its interview log shows the answer in prose). Hazard 1 was settled by the second option:
the fields are asked as ordinary gap questions, and `metric_field_questions` produces **24 questions on C and 12 on D -
the same numbers as `metric_row_incomplete`**, which is the check-and-ask pairing the finding was missing. Hazard 2 did not
arise: no replacement marker was introduced, so `metric_row_gaps` and `too_many_tbd` still fire on `TBD` unchanged. Hazard
3 was left alone deliberately - severity is still warning, now paired with a question rather than a promotion.
`test_a_metric_keeps_the_baseline_owner_and_cadence_the_answer_named`,
`test_a_later_restatement_fills_the_metric_column_the_first_answer_left_empty` and
`test_a_metric_that_cannot_be_checked_becomes_a_question_not_only_a_finding` pin the three behaviours. **The two delivered
legs are not repaired by this**: their stored rows have no values to read, so their section 10 still prints `TBD`; the
change applies to the next run.

### P5 — Add an oracle persona for happy-path E2E (F5)

1. There is no `simulator` section in `config.yaml` and no matching `AppConfig` field, so a new key fails the config audit
   (`test_config_audit_rules.py:51`, `:61`, `:89`); a settable field also needs `SessionManager.SETTABLE` and a UI label
   (`test_settings_ui_parity.py:29-45`).
2. Record which persona ran. `build_metadata` carries `model_overrides` only, so two runs with different personas are
   indistinguishable afterwards - that is a `SessionState` field, not a CLI flag.
3. "Zero `_TBD_` in the deliverable" is not an oracle-only target. Most of the 101 (leg D) / 141 (leg C) placeholders
   counted by `spec_stats.tbd_placeholders` are code-rendered notes (KPI cells, `_source_label`, section 5/7 notes) that no
   answer can fill, so acceptance depends on P3 and P4 - and P4's `Not stated` marker could satisfy the count simply by
   renaming the placeholder. The gate must count markers, not the word.
4. The honesty claim is currently unverifiable in the artifact: 226 of 228 ledger rows in leg D are `provenance="said"`,
   section 15 prints only `_provenance_suffix` (empty for `said`), and `source_channel: simulated` never reaches a signed
   table.

### P6 — Choose band boundaries from the diagram's gaps (F6)

Data check first: the geometry the plan needs **is** in the SVGs (`<g class="node default" transform="translate(184,
40.2)">` with a child `<rect>`; 26 node groups in the leg-D diagram, plus base64 `data-points` on every edge). But
`_shape_bboxes` keeps only `(ymin, ymax, weight)` - `test_svg_geometry.py:90` unpacks exactly three fields - so keeping
x-extents is a change of its own, and "cluster by y-extent" must not mean Mermaid subgraph boxes: a cluster rectangle
spans several ranks and would erase every gap.

The decisive measurement, on leg D's 2965.6 px diagram: rows whose window has literally zero ink form **four** intervals,
three of them usable (px 203-252, 702-746, 1065-1110), while the page box allows 1172 px per band. The best candidate
split still leaves an 1878 px band at k=2, 3 and 4, because every rank gap is crossed by its own edge
(`M184,68.4L184,104.4`), which scores weight 1 - exactly the `band_cut_weight: 1` leg D reports (leg C: 4). Strict zero
ink therefore fires the fallback on every real diagram.

The decision the plan must make before coding: a cut must clear **node boxes and labels** and may cross a connecting
edge, because a slice through a line is recoverable to a reader and a slice through a box is not. So: score candidates by
shape and label ink only, discount edge ink, prefer the widest zero-shape interval that keeps every band inside the page
box, and only then fall back to fewer bands or a reduced-scale page.

Also required: `cuts_on_zero_ink` needs a field on `DiagramFigure` (`typst.py:710-721`); re-rendering at larger
`rankSpacing` is not an available fallback here (`render_svg_local` returns "mmdc not installed" as the normal case, and
`code_sha256` at `qa.py:311-315` fingerprints the code, not the render config); and making the gate hard flips
`ok=false` on leg-C-class bundles, moving `test_pdf_export.py:154`, `:205-214`, `:217-243`, `:292-302`, `:322-333`,
`:368-372`, `:510-515`, `:614`, `:671`. Pin leg D (63 pages, 4 bands, weight 1) as the regression baseline first.

### P7 — Make the delivery path honour its own blockers (F7)

1. `export.write_deliverables` already computes findings; surface the blocker count in `metadata.json:qa` and in the
   HTML banner, and either refuse `phase: done` while one is outstanding or record
   `delivered_with_blockers: [...]`, so a manifest never says "ok" about a document that says otherwise.
2. Run the register alignment pass (`align_register_rows`, `spec.py:2116`) on the stored writer snapshot at delivery
   instead of shipping `own_table_ids`'s minted rows unchecked - that is where `duplicate_register_ids` gets its teeth.

**Implemented / open.** The second half shipped first and differently: `own_table_ids` already runs at
`export.write_deliverables` on whatever document arrives (measured: 39 rows re-owned, 0 minted twins on the replay of
legs A-D), and step 2's premise that the pass does not run on the stored snapshot is false - the snapshot *is* the path
that runs. The first half is now closed for the manifest (F7b): the bundle reports the findings for the document it
ships, the older view under its own key, and the repair counters. `phase: done` still does not gate on a blocker, which
is a product decision about what makes a document signable, not a code gap: today the cover prints
`Sponsor | TBD` and `Status | Approved - drafting` on a leg with an open blocker, and a reader who wants a gate has to
say what the gate refuses to do (stop the run, or withhold the PDF).

### P8 — Report what the tables drop, and count near-duplicates (F8)

1. Print the total step count wherever the swimlane truncates (`_truncated at 25 of 41 steps`).
2. Stop truncating permission-matrix headers: wrap them, or shorten the action column instead of the role column.
3. Add a `near_duplicate_register_rows` finding with the measure written down - token containment is too loose, it
   flags `FR-001` against `DAT-001` - requiring the same category and a Jaccard threshold, and reporting the pairs.

### P9 — Count the register where it is read (F9, F10)

1. **Done:** `render_open_questions` re-derives a stored coverage shortfall from the ledger it is about to print
   (`_recount_gap_line`), keeping the floor the row carries and dropping the row when the gap has closed. Replayed on both
   stored legs, the two false "we captured 22 / 1 KPI" rows disappear; the category-census row keeps the run's names and
   updates its count, because the checklist it was measured against is not stored on the session.
2. Section 4 needs a residual subsection (appended, not inserted - the reference pins 4.1-4.5) for NFR/DAT rows that match
   no quality needle, so a signed quality register cannot silently hold 20 of 63 rows. Pair it with a finding that reports
   `section4_unfiled_register_rows: n` - a count the sponsor can act on, not a re-labelled placeholder.
3. **Done, differently.** `spec_stats.tbd_placeholders` was already the only count the code owns, and it reaches every
   bundle through `metadata.json` - so the QA report was never a fifth source: `qa.py` carries no TBD count at all (the
   plan's premise). The four numbers in circulation (101 / 79 / 86 / 57) came from four *patterns*, three of them
   hand-written greps in this document. The fix is therefore at the point where a number is read by a person:
   `too_many_tbd` now states its split - `N left in drafted prose (re-draftable)` and `M gap notes the assembler printed
   because the ledger could not fill the section (answerable by interview)` - and
   `test_the_tbd_count_says_which_kind_of_placeholder_it_is` pins it. Any future count claim cites `spec_stats`; this
   document's own per-code census in F7 is the only place its greps are still quoted, labelled as such.

**Two decisions the plan left implicit, taken here because the reviews showed the code cannot answer them.**

1. **P6's cut rule is "no box or label in the window", not "no ink".** Strict zero ink is unsatisfiable on the artifact
   that motivated the item: every rank gap in leg D's diagram is crossed by its own connector (`M184,68.4L184,104.4`),
   so a window with literally no ink exists only where the layout has already failed - and the fallback that scores
   `band_cut_weight: 1` is that case, measured on the shipped 63-page bundle. Cutting between node boxes while an edge
   crosses the gap is not a defect; a cut through a box or a label is. So the check must be shape-based (node groups,
   label text) and the QA gate should fail a cut that lands inside a shape, not one that crosses a line. The alternative -
   re-rendering at a larger `rankSpacing` to manufacture gaps - was rejected: `render_svg_local` reports "mmdc not
   installed" as the normal case here, `prepare_diagrams` re-runs inside each QA check, and `code_sha256` fingerprints
   code rather than render configuration, so a re-render cannot be pinned to the bundle that ships.
2. **P3's actor inference stays inference, and prints as such.** The data a real answer needs - a node→ledger link - does
   not exist: diagram records carry `code`, `svg`, `title` and hashes only. Rather than invent a mapping, the lane label
   carries its derivation (role match, phrase-before-the-verb, or unnamed) and the table says how many rows came from
   each, which is the part a sponsor can act on. Generating user stories is **declined** for now: it needs a `US` id
   family and a role source that do not exist, and a story written from a ledger row is trivially `claims_grounded`
   (228/0) while still inventing intent - the honest alternative already shipped, naming the requirement that has no
   story.

### Open questions, answered where the reviews settled them

1. **Is "cited id wins" safe when the writer cites the wrong id?** No - reuse a cited id only when the normalized
   requirement text matches the cited row, otherwise keep the mint. 8 of 39 rows fail that test.
2. **Does the sponsor want a `Control vocabulary` subsection or an extended Acronyms table?** Settled in code as a
   third shape: `ensure_notation_rows` appends its own `### Notation` subsection after the writer's three, leaving
   the Acronyms table's project-specific definitions untouched (measured on the stored legs: 43 content rows in D
   and 44 in C across four subsection tables, with no term defined twice - the repeated `| Term | Definition |`
   line is each subsection's own header, not a duplicate). A sponsor who wants the terms inside Acronyms is asking
   for the model's definitions to be replaced by boilerplate, which the review flagged and this shape avoids.
3. **May the run offer standard KPI defaults, or must every KPI be stakeholder-sourced?** Unresolved, with a mechanical
   constraint attached: today's confirm question cannot carry a value.
4. **May the oracle invent facts, and if so must the row be `confirmed` rather than `said`?** Unresolved; no run currently
   distinguishes the two personas in the artifact.

## The altitude the first draft missed

Findings F1, F2, F9 and F10 are one problem stated four times: **the writer still authors register content and the code
scrapes it back.** The approved brief locked that decision (D5A: typed sub-schemas such as `MetricSpec`, code renders every
register table, the table-scraping layer goes away - `2026-11-28-deliverables-latency-and-agents-redesign.md:213-215`) and
its own status table records D5A's consumer as delivered without recording the producer as open. Measured: no `MetricSpec`,
`IntegrationSpec` or `RoleSpec` exists in `src/`, `spec.py` is 4,241 lines and grew across the last five commits, and three
id passes now coexist - `_attribute_nfr_rows` (`:1633`), `own_table_ids` (`:1734`, run at deliverable-write time from
`export.py:69`) and `align_register_rows` (`:2066`). Every finding in this document is a patch at that seam. Where the line
actually falls, which the reviews settled: code owns what code generates (ids, notation, layout, band geometry - F1, F2, F6
are right), and must not generate assertions about the client's business (who performs a step, story intent, KPI baselines,
named owners - P3.2, P4's invented `owner: claims desk lead` and P5's oracle are on the wrong side of it).

## Build order the reviews changed

The section order above is not the build order. P6's QA change invalidates the pass/fail baseline the other items measure
against, P5's acceptance depends on P3 and P4, and P4's severity claim needs a decision before it can be tested. Suggested
sequence: **P1 → P9 → P4 → P2 → P3 (after the node-to-row structure is designed) → P5 → P6**, with P7 (delivery honours
its blockers) landed early because it makes every other fix visible in the manifest, and P8 folded into P3. P9's first item
and P3's regex fix have already been taken.

## What has shipped, and what is still a decision

Measured against the stored legs and the suite (`839 passed, 1 deselected` in 239 s at `13a7291`, collection agrees at 839/840; `ruff`, `ruff format --check`, `mypy src`,
`node --check app.js` clean). A row says what was built, the number that shows it, and what stays open - it is not a
completion claim for the item as a whole.

| Item | Shipped | Measured | Still open |
|---|---|---|---|
| P1 cited ids | `79ba77b`: a cited id binds to its row across families; text must agree to bind; `_register_row_text` unwraps polluted titles at print time | minted twins 3 (A) / 14 (B) → **0**; dash-id rows after the ownership pass **0 on all four legs** | the 18 polluted titles in stored sessions stay stored (print-time repair only) |
| P4 KPI fields | fields on `RequirementDraft` + `LedgerItem`, `absorb` fills-empty-never-overwrites, prompts ask, `_kpi_fills` reads, `metric_field_questions` asks | `metric_row_gaps` empty for a fully answered metric; **24 / 12** questions available on C / D, matching `metric_row_incomplete` | the delivered legs' section 10 still prints `TBD` - their rows carry no values |
| P1b/F1b dashed rows | 10.3 cross-references metrics instead of reprinting rows; a restatement leaves the table for a note under it | dashed rows **C 10 → 1, D 8 → 0**; survivor is 7.4's `— (entry point)` | - |
| P8 duplicates | `near_duplicate_rows` (0.8 overlap, ≥8 content words, stop+domain words dropped), reported never merged | **56 pairs of 239** rows (C), **24 of 141** (D); distribution published with the basis | merging duplicates is a sponsor decision |
| P2 notation | `ensure_notation_rows` in the glossary writer **and** the assembler, deduped, idempotent, families only if used | C 30 → 40 terms, D 29 → 39, zero duplicates, second pass a no-op | - |
| P5 harness | `prompts/personas/human_oracle.md.j2`, `--persona` shorthand, `metadata.json.simulator_persona` (path + hash) | first oracle leg read offline: 24 questions, **0 refusals**, answers 821-2,200 chars, `metric_row_incomplete` **5** (D 12, C 24) | no completed oracle bundle yet, so `simulator_persona` in a manifest and the page/QA counters are unmeasured |
| P7 count | `too_many_tbd` names its two classes in its own text | pinned by a test | the four hand-written greps in this document are labelled, not deleted |
| F7b manifest | `lint_report` recomputed on the shipped document, `lint_report_at_review`, `register_id_repair` counters; minted rows stamped `source_channel="engine"` | delivered legs quoted a blocker for **5** (D) / **3** (C) unowned rows their own Markdown did not contain; test pins both views | the review loop still sees the pre-repair findings |
| P3 | - | - | node→ledger data does not exist; a `US` id family and a role source do not exist; the matrix is prose. Design work, not a patch |
| P6 | - | - | the cut rule needs deciding: strict zero ink is unsatisfiable (leg D's fallback scores **1**, ~39% scale), and making it a hard QA check breaks nine named `test_pdf_export.py` ranges |

### What the oracle leg measured, and the four `TBD` counters

The first oracle leg (`ba-20261129-140748-c30ab6`, 90-minute deadline) was cut inside review, so it produced a
Markdown file and no manifest, PDF or `pdf_qa.json`. Read offline from its state database: 24 questions, 21 answered,
**zero refusals**, answer lengths 821-2,200 characters (leg D's persona answered in 577-887), 847 ledger rows stamped
`said 835 / confirmed 4 / standard 8` and `brief 16 / simulated 828 / engine 3`. Its `metric_row_incomplete` count fell
to **5** with 5 metric questions available - against 12 (D) and 24 (C) - so the schema-plus-question half of P4 is what
did that, and the oracle is what let it be asked.

It did **not** empty the document. Assembled from that leg's state: 130 `TBD` occurrences, 110 of them `| TBD |` table
cells, 20 `_TBD:` assembler gap notes, 0 in drafted prose. Against that, the counters this document has quoted in four
places are these, per leg, with the class each one counted:

| Leg | assembled `TBD` | of which `\| TBD \|` cells | `_TBD:` notes | drafted prose | `spec_stats.tbd_placeholders` | shipped file |
|---|---|---|---|---|---|---|
| E2 oracle, cut in review | 130 | 110 | 20 | 0 | 128 | none (no bundle) |
| D, delivered | 74 | 46 | 10 | 0 | 101 | 101 |
| C, delivered | 125 | 82 | 13 | 0 | 141 | 141 |

Two things follow. A re-assembly of a delivered leg prints fewer placeholders than the file that shipped (74 vs 101 for
D) because the assembler has changed since - the section 14 recount, the 10.3 cross-references and the notation rows all
remove text - so any comparison has to say whether it is the shipped artifact or today's code over stored state. And the
placeholders that survive on an all-knowing stakeholder are assembler notes about ledger rows that were never created,
not prose the writer left blank; a persona cannot fix that class, only an ask can.

## Review log

* Design-critic review of findings F1-F6 (`scratch/egm/critic_report.md`): F2's central claim false, F4's cause false for
  leg C, F1's counts loose, F6 understated. Applied; the corrections are in the findings above.
* Implementation-readiness review of P1-P6 (`scratch/egm/implementation_readiness_report.md`): P3 not codeable as written,
  P4/P5/P6 each hide a schema/config/QA decision, two evidence claims wrong for the leg cited. Applied; the missing edit
  sites, hazards and moving tests are listed under each item.
* One correction to that review: the stored-snapshot replay in P1 step 4 **is** available - the phase-4 store holds four
  sessions with full `state_json`, which is what `scratch/own_probe.py` already replays.

* Zoom-out review of the whole document (`scratch/egm/zoom_out_report.md`): the six findings are the right symptoms at the
  wrong altitude - the plan patches the table-scraping layer that Decision 5 (D5A) in the approved brief decided to remove,
  and no `MetricSpec`/`IntegrationSpec`/`RoleSpec` exists in `src/`. It also found two findings resting on facts that do not
  reproduce, one plan item (P5) whose acceptance criterion is already met on the measured leg (0 occurrences of `_TBD_`, 86
  `| TBD |` cells), and the biggest omission: section 14 contradicting the register in the same document.
* Measured after that review, on both stored legs: the simulated stakeholder **never refused** (0 refusal phrases in 23
  answers in C and 18 in D), so "the persona declined" explains no placeholders; provenance is `said` on 884/887 rows in C
  and 570/572 in D while `source_channel` says `simulated` on 842 and 532; and section 14's shortfall rows claim 22
  functional / 1 KPI against ledgers of 79/24 (C) and 39/12 (D).
* Fixes taken in this pass, each measured against the stored legs: the story-role article bug (section 9's gap notes 4 -> 1
  in D, the `Unassigned` table emptied), the section 14 recount (two false shortfall rows disappear from both legs), the
  swimlane truncation total (`25 of 28 steps` in D), and the confirm question cap moved from one per run to one per subject
  (`confirmed` was unreachable for every subject but one).
* Re-measured the zoom-out report's claim that export-time minting forges provenance. Half true: the mint branch in
  `_attribute_nfr_rows` stamps `provenance="standard"` since `79ba77b`, so no current code writes `said` for a row it
  invented - but it stamped `source_channel="brief"`, and that is now `engine` (F7b). Its claim that a leg ships with
  open blockers is confirmed from the bundles themselves: leg D's `metadata.json` carries 2 `[blocker/…]` lines, leg C 1,
  both with `qa.ok: true`. Its claim that `spec_stats.open_gaps` is a dead counter is not a defect: `subject_open_gaps`
  counts agenda subjects left unanswered (a producer exists at `workflow._after_agenda_answer`, a test pins it), which is
  a different thing from the printed open-question list. The two requirement totals a reader finds - `requirements_total`
  141 in `spec_stats`, `requirements_expected` 149 in `pdf_qa.json` - do differ, because the QA check counts distinct ids
  scraped out of the Markdown and the register counts rows.

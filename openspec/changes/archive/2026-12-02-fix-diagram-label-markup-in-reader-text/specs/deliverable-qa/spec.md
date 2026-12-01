# deliverable-qa — delta spec

## Purpose

The audits decide whether a deliverable ships with a warning. Today neither audit can see diagram line-break markup in
reader text, so a deliverable whose tables and sentences print the markup passes with `text_leaks: []` and `ok: true`.
This capability makes the audits able to say that, without turning the diagram source the deliverable deliberately
shows into a false positive.

Interaction note: `deliverable-qa` is promoted nowhere yet — its only requirements live in the applied but **unarchived**
delta of `fix-diagram-band-cuts-and-page-assembly` (three requirements about diagram cuts, figure-page counting and
scan disclosure). Everything below is therefore **ADDED**, not MODIFIED, and does not restate or contradict those three:
the cut rules describe geometry inside the band, this delta describes markup in the reader's text. The two deltas must be
archived together for the capability to promote whole.

## ADDED Requirements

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

## ADDED Requirements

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

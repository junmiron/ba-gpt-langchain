# Verification record — `align-fsd-output-with-autogen`

Gate command (run from the repo root, 2026-11-23):

```
python -m ruff check src tests            # All checks passed!
python -m pytest -q                       # 617 passed, 1 deselected, 1 warning in 161.87s
python scripts/e2e_offline.py --keep      # exit 0
```

Bundle inspected: `e2e_outputs/outputs/ba-20261123-181155-23ab9f/`
(`metadata.json → pdf_engine: typst`, `pdf_qa.json → ok: true, warnings: []`).

The comparison is shape-first: instance headings (`UC-07: …`, `Stripe`, `Customer Persona`) are content
the two sessions produced independently, so they are counted, not demanded. Canonical subsections are
compared by title.

## Section spine — ours vs the reference

| Our section | Ref `###` | Ours `###` | Canonical subsections the reference has and we do not |
|---|---|---|---|
| 1. Introduction | 0 | 0 | — |
| 2. Scope | 4 | 4 | — (closed 2026-11-23: In Scope · Out of Scope · Platforms and Systems · Key Business Objectives) |
| 3. Functional Requirements | 5 | 1 | capability grouping is data-driven: 1 group from 1 requirement in this fixture |
| 4. Non-Functional Requirements | 5 | 5 | — (five reference subsections, all present) |
| 5. User Roles & Personas | 4 | 2 | — (closed 2026-11-23: one `### <Role> Persona` subsection per approved role, plus the `Role Summary Table`; the reference splits staff into more personas than this fixture has roles) |
| 6. Assumptions & Constraints | 4 | 4 | — (Assumptions, Constraints, Dependencies, Risks and Mitigations) |
| 7. End-to-End Process Flow and Process Diagram | 4 | 3 | — (closed 2026-11-23: 7.2 holds the figure **and** the Mermaid source; 7.3 Swimlane Summary is read off that source; the reference splits its diagram into two) |
| 8. Use Cases and User Stories | 18 | 2 | — (`UC-NN` shape matches; count follows the interview) |
| 9. User Stories by Role | 4 | 1 | — (role table shape matches; count follows the approved summary) |
| 10. KPIs, Success Metrics, and Reporting Cadence | 3 | 3 | — (closed 2026-11-23: Core KPIs `| KPI | Definition | v1 Target |`, Reporting Cadence, Dashboard Requirements; content follows the REP- rows the interview captured, and this fixture captured none) |
| 11. Integrations and External Systems | 5 | 1 | — (closed 2026-11-23: one `### <System>` subsection per integration row carrying the reference's Purpose / Behaviour / Failure handling / Credential lifecycle fields, plus `Integration Summary`; the reference's four systems come from its longer interview) |
| 12. Acceptance Criteria Summary | 0 | 0 | — |
| 13. Glossary | 0 | 3 | — (ours groups terms; the reference keeps one flat table) |
| 14. Open Questions & Gaps | — | 0 | ref calls this "Open Items Requiring Confirmation" |

Table shapes now shared with the reference: `| ID | Requirement | Priority |`,
`| ID | Requirement | Target |`, `| ID | User story | Acceptance criteria |`, `| Term | Definition |`,
`| Stage | Actor | System Action | Status |`, `| KPI | Definition | v1 Target |`,
`| Integration | Purpose | Key Behaviour | Priority |`,
plus two ours-only shapes the reference writes as prose: `| Constraint | Type | Impact | Source |` and
`| ID | Risk | Impact | Severity |`.

Figure placement: the reference puts a Mermaid fence under `7.3 Process Diagram (Mermaid)`. Ours now emits
the Mermaid fence under `### 7.2 Process Diagram` in the Markdown, an inline `<figure>` in HTML with the
source folded into a collapsed `<details>` below it, and `#figure(image("process_diagram_1.svg", …))`
immediately after the same heading in Typst. Before this check the Markdown had no diagram at all — only a
sentence pointing at the bundle.

## Remaining gaps (not part of this change)

1. **Reference sections 15–24** (Document Information, Reconciliation of Contradictions, RBAC Matrix,
   Revision 1.1 gap-closure addenda) — deferred by the user on 2026-11-23 ("Agree lets park it for later").
2. **Content volume** — 18 use cases and four role tables in the reference against 1–2 in the offline
   fixture. The fixture is a short scripted interview; shape parity does not imply volume parity, and a
   live run needs the `--live` gate to measure it.
3. **Writer boilerplate in section intros** — with the subsection spines now owned by code, the one paragraph
   the writer still supplies above §3/§10/§11 repeats verbatim ("The system shall provide the capability
   described in the approved summary…"). Replacing that filler is a prompt/writer-quality task, not a
   structural one, and is the next thing the parity check flags.

# Goldfish Review Report

**Target:** `evaluation_brief.md` (Post-Leg Evaluation Brief — Five Recommendations and Three Hypotheses) (`C:/Users/junmi/AppData/Local/hermes/profiles/dev-lean/cache/scratch/egm_eval/evaluation_brief.md`)

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| zoom-out (Skeptical Architect) | completed |
| inventive-catalyst (TRIZ) | completed |
| critic-design (Hostile Design Critic) | completed |
| critic-style (Style Goldfish) | completed |
| comprehension (Comprehension Goldfish) | completed |
| structural (Structural) | completed (initial + re-audit) |
| style (Style/Citation) | completed (initial + re-verify + final verify) |

All ten raw reports were read and consolidated. No reviewer timed out or failed.

## Prioritized Findings (Blockers -> Major -> Nits)

### Blockers

None open. Three blockers raised in earlier passes (R5↔H3 contract incoherence; R4/H2 gate-timing contradiction; R4 rejecting H2 while the crosswalk maps H2 onto P2) are resolved in the corrected brief, as are the scope-contradiction blocker and the citation/calibration majors (12 of 13 resolved per the final verify pass). The remaining items are Major/Nit.

### Major

#### M1 — H3 as framed is not implementable on the current pipeline - Severity: Major
* **Reviewer Lens:** critic-design, zoom-out, inventive-catalyst, comprehension, style
* **Affected Scope:** H3, R5, P4
* **Discrepancy Description**: H3 assumes a vision-capable, RAG-using final reviewer that fixes deliverables, but the repo has no image-input path or vision model under `src/ba_agent` (verified by grep), the retrieval stack (`KnowledgeService`/`KnowledgeRetriever`) is a document-internal citation query over a pinned corpus rather than a whole-artifact defect query, and the review phase's 0/3 failure was infrastructural (model under load) rather than a missing reviewer. A final pass would add a second LLM rung to an already-unreliable phase and risks PDF/markdown divergence if it mutates artifacts.
* **Rationale & Recommendation**: Keep H3 as the stress-test hypothesis it is; ship only the narrower R5 (read-only fix register over assembled markdown, no vision/RAG/mutation) or drop it, and address P4 by improving review robustness and the deterministic lint rather than by adding another review phase.

#### M2 — H2 "fully created stories" contradicts the recorded design non-goal - Severity: Major
* **Reviewer Lens:** zoom-out, critic-design, inventive-catalyst
* **Affected Scope:** H2, R4, P2, `docs/designs/2026-11-30-story-generation.md`
* **Discrepancy Description**: The design doc's Non-Goals explicitly exclude acceptance-criteria generation ("a generated story carries none; the FR's own criteria live in the register"). H2's "fully created, zero open stories" can only be honest if criteria are quoted from the register or left as gaps — never invented. The hardcoded acceptance cell (spec.py:1559/1579) is the principle leaking into the document.
* **Rationale & Recommendation**: Recast H2/R4 around quote-or-ask: quote the source FR's register acceptance (or leave a visible gap in section 14), with sponsor confirm/discard at a new post-assembly gate; treat "fully created" as rejected, not as the proposal.

#### M3 — H1 evidence has wrong FR↔KPI pairings and overstates recoverability - Severity: Major
* **Reviewer Lens:** critic-design, style, zoom-out
* **Affected Scope:** H1, R2, P3
* **Discrepancy Description**: "Sign-off email documents ↔ FR-004" is wrong (FR-015); "Late rent rate reduction ↔ FR-002" is loose (FR-003). "ledger" appears in one FR plus three non-FR rows (FR-001, DAT-005, NFR-003, NFR-014), not four FRs. A semantic match is a genuinely new assembler stage with real false-positive risk on a 53-page document; the interview does not name the metric row.
* **Rationale & Recommendation**: Fix the id pairs, re-verify every mapping, and adopt a confidence-gated "TBD — see evidence" marker (citing the closest match and reason) instead of bare TBD or silent auto-fill; reuse `_significant_words`/`_story_covers` rather than a bespoke topic map.

#### M4 — P1 root-cause citations are imprecise - Severity: Major
* **Reviewer Lens:** zoom-out, inventive-catalyst, critic-design, style
* **Affected Scope:** P1, R1
* **Discrepancy Description**: `_table_to_typst` and `_SEP_ROW_RE` live in `src/ba_agent/artifacts/typst.py` (not spec.py); `_metric_traces` is at spec.py:2968 (not 3075–3082). The all-placeholder guard (spec.py:2253–2256) drops mid-body separators and keeps only a separator directly under the re-added header (`seen_content_row` still False) — the dash row is the duplicate under-header separator, not a body row kept behind authored rows. The "KPI writer is told not to write requirement ids" claim is an inference not verified against the writer prompt.
* **Rationale & Recommendation**: Correct the file:line cites and the root-cause wording so R1 targets the structural duplicate (single header + separator; reconsider the second-table append in `ensure_nfr_subsections`), not the misidentified separator.

#### M5 — Pipeline phase/gate ordering makes several proposals homeless - Severity: Major
* **Reviewer Lens:** critic-design, comprehension, style
* **Affected Scope:** §3, R4, R5, P4
* **Discrepancy Description**: The only approval gate is pre-drafting (stories are minted inside assembly at draft time); review runs before the diagram phase, so swimlane attribution cannot be linted at review time. R4's confirm/discard flow and R5's post-assembly fix register therefore require an explicit new post-assembly gate — a larger contract change than the brief's "no workflow redesign" non-goal admits (now partially re-scoped, but the gate's owner and timing remain unspecified).
* **Rationale & Recommendation**: State explicitly that R4/R5 add one new post-assembly gate (not a reuse of the pre-draft approver gate), name its owner, and either drop "no workflow redesign" or keep it scoped to that single gate.

#### M6 — Lint is advisory only; deterministic findings never hold the gate - Severity: Major
* **Reviewer Lens:** inventive-catalyst, zoom-out
* **Affected Scope:** R3, P4
* **Discrepancy Description**: All 10 lint findings are `[warning/...]` with 0 blockers, and the four observed problems survived lint + QA. R3 adds two findings of the same advisory kind and status — it polishes the list, not the gate. A finding's severity determines what the sponsor does next.
* **Rationale & Recommendation**: Make the deterministic table-shape/trace-cell findings blocking (or require explicit sponsor acknowledgement) so they hold the gate; acknowledge the over-blocking risk and false-positive cost.

#### M7 — Structural non-compliance: no Proposed Architecture section - Severity: Major
* **Reviewer Lens:** structural (rerun + reverify)
* **Affected Scope:** whole document
* **Discrepancy Description**: The standard requires Problem Statement, Goals & Non-Goals, Scope, Alternatives, Risks & Unknowns, and Traceability as legible peer sections. The rerun found them missing/demoted/bundled; the re-audit confirms the corrected structure now has all eight required sections, but **Proposed Architecture** is still absent by name (§3 describes the existing pipeline as baseline, not a proposed layout/data flow for the fixes), and heading case still drifts from the standard's names.
* **Rationale & Recommendation**: Add a short "Proposed Architecture" section (or explicitly waive it) and align heading names to the standard ("Problem Statement", "Goals & Non-Goals", "Risks & Unknowns").

#### M8 — Citation/calibration errors (mostly corrected, residuals remain) - Severity: Major
* **Reviewer Lens:** style (rerun/reverify/finalverify), comprehension
* **Affected Scope:** §1, §3, P2, P4, H3
* **Discrepancy Description**: Earlier passes found false "unverified" claims (the interview/gap split and the category split are documented in the artifacts), a wrong swimlane count ("20 of 33" vs 20 of 23), an unverifiable "timed out under load" mechanism, a 7-vs-14 open-question count, a backwards review-phase ordering sentence, and a backwards H2(d) gate-timing statement. The corrected brief resolves 12 of 13; residuals: the "Honest scope:" filler in R4, and the `answer_source: simulated` term (the field is `source_channel: simulated` on requirements, 57 of 62).
* **Rationale & Recommendation**: Apply the one remaining nit and re-anchor "answers are simulated" to `source_channel: simulated` (57 of 62 requirements) or drop the field name.

#### M9 — R3's placeholder rule does not literally match the P1 defect - Severity: Major
* **Reviewer Lens:** comprehension, critic-design
* **Affected Scope:** R3, P1
* **Discrepancy Description**: R3(a) defines the rule as cells that are all `-`, `--`, or empty, but P1's dash row is a markdown separator `|---|---|` (cell text `---`), which is not in the list; the brief asserts R3 "would catch P1" without stating the `---`-as-placeholder interpretation. R3 also must be scoped to what `malformed_markdown_table`/`table_headers_without_separator` already miss.
* **Rationale & Recommendation**: Rewrite R3(a) to include separator rows (`---` and variants) and any all-placeholder body row, and state the scoping boundary explicitly.

#### M10 — Undefined terms and unanchored claims - Severity: Major
* **Reviewer Lens:** comprehension, style
* **Affected Scope:** §1, §3, H3, R5, P2, P4
* **Discrepancy Description**: "Rungs" (the critic's invocation units), "sponsor-captured" provenance (explicitly unprovable from the artifacts), "the other agents (story/KPI/NFR/assembly)", "Phase-4 legs", "story register", "PASS-leg", and "review_rounds" are used without definition. P4's "Verdict 'complete'" is asserted but no artifact carries such a verdict (md says "Draft — awaiting approval"; PDF cover "Draft for review"; metadata `status: done`). "FR-021 was swallowed by an unverifiable fuzzy match or is silently missing" is an unverified causal claim; only absence is evidenced.
* **Rationale & Recommendation**: Define each term on first use (or link to the terminology map), drop "Verdict 'complete'" or cite the exact completion signal, and calibrate the FR-021 claim to "unverifiable from the artifacts."

#### M11 — Cost, risk, and alternative-rejection gaps (standard compliance) - Severity: Major
* **Reviewer Lens:** critic-design
* **Affected Scope:** §8, §9, R1–R5
* **Discrepancy Description**: The brief identifies risks within H2/H3 but gives no LLM token/wall-time budget for R2–R5 (R5 is a new LLM call of ~18k chars against a phase where every rung timed out), does not state R3's failure mode (placeholder lint colliding with `malformed_markdown_table`; intentional placeholder rows such as the 7.4 entry-point row), and does not reject alternatives for R1/R3/R4/R5 with concrete reasons (R4's safe alternative — fix the hardcode and keep the honest derived cell — is only implicitly rejected).
* **Rationale & Recommendation**: Add cost estimates and explicit failure modes per recommendation, and a one-line rejection rationale for each alternative considered.

#### M12 — 40-question budget cap and review error handling are unexamined - Severity: Major
* **Reviewer Lens:** inventive-catalyst
* **Affected Scope:** §1, §3, H2, R5, P4
* **Discrepancy Description**: The 2-round/40-question cap turns a data-quality decision into a time/effort decision and silently drops unanswerable questions; the review phase has a passive failure mode that collapses to the lint and still ships with `status: done`. Both are accepted as facts rather than structural defects.
* **Rationale & Recommendation**: Propose an adaptive/quality-gated budget ("no unresolved question with materiality: delivery") and a degraded-by-design review state that hard-blocks or records an explicit gate item when all critic rungs fail.

#### M13 — Story-proposal coupling and unverified "sponsor-captured" provenance - Severity: Major
* **Reviewer Lens:** inventive-catalyst, comprehension
* **Affected Scope:** P2, R4, H2
* **Discrepancy Description**: `generate_missing_stories` is embedded in the assembly phase, so any story change is an assembly change. The 9 "sponsor-captured" rows' provenance (interview vs generator) is not provable from the artifacts, yet the derived/captured split that P2, H2, and R4 depend on is asserted as sponsor-origin. R4's "no story captured for FR-021" example is load-bearing on nothing but is used as evidence.
* **Rationale & Recommendation**: Either extract the story-proposal stage as a decoupled pre-assembly pass with an approved register, or stop asserting sponsor provenance and relabel the rows "non-derived"; verify FR-021 against the interview/ledger before quoting it.

#### M14 — KPI writer guidance tension and RAG/vision overclaims - Severity: Major
* **Reviewer Lens:** critic-design, zoom-out, inventive-catalyst
* **Affected Scope:** P3, H3, R5
* **Discrepancy Description**: The metric-table writer is told not to write requirement ids (spec.py:150–152) while the shared section-writer prompt (prompts/section.md.j2:7) says "Reuse requirement ids exactly" — a tension the brief notes but does not resolve. H3/R5's "RAG is ready" overclaims: the retrieval stack indexes content, not whole-document defect queries.
* **Rationale & Recommendation**: Resolve or note the prompt tension as an open question; scope the RAG claim to "a new document-level query type would be needed."

### Nits

#### N1 — Citation line-range approximations and mis-cites - Severity: Nit
* **Reviewer Lens:** style, zoom-out, critic-design
* **Affected Scope:** §1, §3, P1, P2, R1, R3, §5
* **Discrepancy Description**: Residual approximations: config.py:215 (not 210–211) for the 40-question ceiling; story-design Non-Goals at ~32–37 (not 4–48); typst padding at 348 (not 350); `_story_covers` at 1684–1694; `_no_story_requirements` at 1755–1768; workflow.py:15 is a docstring cite; `_SEP_ROW_RE`/`_table_to_typst` are in typst.py; deliverable-defect-review has "six findings" in its title but F1–F10 in its body.
* **Rationale & Recommendation**: Normalize all cites to exact ranges with the "approx." convention where needed.

#### N2 — Terminology and count phrasing - Severity: Nit
* **Reviewer Lens:** style, comprehension
* **Affected Scope:** §1, §3, terminology map, H1, H2, H3
* **Discrepancy Description**: "Live oracle-persona leg" (simulated run); "16 sections" (15 per spec_stats); "20 of 33 steps" (20 of 23); "53-section document" (53 pages, 15 sections); section 8 vs section 9 (Use Cases vs User Stories by Role); "reporting" vs "KPI" category; "images ~40" entangled with the 3 diagrams; "Honest scope:" filler remains in R4.
* **Rationale & Recommendation**: Apply the counting rule consistently and trim the remaining "honest" filler.

#### N3 — Subjective quality judgments and hedging - Severity: Nit
* **Reviewer Lens:** style (reverify/finalverify)
* **Affected Scope:** P2, R4, H3
* **Discrepancy Description**: Most subjective phrases ("unhelpful by construction", "meaningless string", "could plausibly spot") were removed; "Honest scope:" in R4 remains, and H2's "best-practice"/"zero open stories" are still unmeasurable.
* **Rationale & Recommendation**: Replace with measurable criteria ("every FR has a story row carrying its acceptance criteria, marked and traceable") or drop the qualifier.

#### N4 — Standard-compliance nits - Severity: Nit
* **Reviewer Lens:** structural
* **Affected Scope:** whole document
* **Discrepancy Description**: Heading case drift from the standard; section ordering adds Hypotheses/Recommendations/Stress-test/Guardrails beyond the standard flow; H1/H2/H3 hypothesis headings run 200+ characters; the traceability table uses padded separators.
* **Rationale & Recommendation**: Cosmetic; address alongside M7 if the brief is restructured.

## Verdict

Major revision still needed: the brief's core mechanics (P1–P4 root causes, counts, lint state, review-phase failure, structural checks) are verified, but implementability (H3), hypothesis scope (H2), citation/calibration residuals, structural compliance, and gate-timing/cost gaps must be closed before it is used as a review target.

# Post-Leg Defect Fixes — R1–R5 and the Post-Assembly Gate

*   **Author:** junmi
*   **Status:** Implemented (2026-11-30) — see Implementation status
*   **Date:** 2026-11-30
*   **Decisions locked:** quote-or-ask for derived story rows (R4, no criteria generation); read-only fix register only, no vision/RAG/mutation (R5 per M1); exactly one new post-assembly gate, `Phase.FINAL`, after the diagram phase (M5); the two new deterministic findings are `blocker` and hold delivery until resolved or explicitly acknowledged (M6); a fully-failed critic run records an explicit gate item instead of shipping silently (M12); non-generated story rows relabel "non-derived" (M13); the KPI metric table is documented as the assembler-owned exception to the reuse-ids rule (M14).
*   **Source of record:** the Goldfish review conclusions on the post-leg evaluation brief (evidence: `docs/baseline/13-post-leg-evaluation-brief.md`, `docs/baseline/14-goldfish-consolidated-report.md`) applied to the recorded leg `ba-20261130-151723-e03e2b` (53-page PDF, `review_rounds: 0`, 10 lint findings, 0 blockers).

--------------------------------------------------------------------------------

## Overview

The recorded leg shipped a 53-page functional specification with `status: done` while four defect classes survived both the deterministic lint and the (never-running) LLM critic: dash rows rendered inside the 4.1–4.5 tables (P1), 14 derived story rows with a hardcoded acceptance cell (P2), an all-TBD KPI Traces-to column (P3), and a review layer that saw none of it (P4).

The review closed the three hypotheses and narrowed the five recommendations to an implementable set. This design implements that set:

- **R1** — fix the duplicate separator at the source (`_attribute_nfr_rows` / `ensure_nfr_subsections`).
- **R2** — deterministic, confidence-gated semantic trace for the KPI Traces-to column.
- **R3** — two new deterministic lint findings, severity `blocker`, that hold the gate.
- **R4** — derived story rows quote the source FR's register acceptance (never invented); the sponsor confirms or discards them at a new gate.
- **R5** — one read-only final pass over the assembled markdown produces a fix register for the same gate.
- **Gate** — one new `Phase.FINAL` between the diagram phase and the deliver phase, the single workflow contract change.
- **P4 robustness** — when all critic rungs fail (the recorded leg's actual failure), the run records an explicit gate item instead of shipping silently.

Line numbers below are anchors from the current tree (`027f975` plus the uncommitted P3 work). Re-anchor during implementation.

## The Problem

Four defects shipped, and the mechanisms that should have caught them did not:

1.  **P1 (dash rows).** `ensure_nfr_subsections` (`spec.py:2412`) keeps the writer's drafted table, then `_attribute_nfr_rows` (`spec.py:2209`) emits its own header + separator for the block. The drafted separator is carried through the all-placeholder guard (the "separator belongs directly under a header" check, ~`spec.py:2253-2256`) as a second separator; the renderer (`artifacts/typst.py:345`, separator consumption only at table index 1, `typst.py:406`) renders the second one as a body row of dashes. Confirmed in the recorded PDF (pages 8–9).
2.  **P2 (derived stories).** The story generator (`generate_missing_stories`, `spec.py:1720`) mints a row for every FR not provably covered, rendered with the acceptance cell hardcoded to `derived — no acceptance criteria captured` (`spec.py:1559/1579`). No one ever saw these rows in a decision point: the approval gate runs pre-drafting and cannot see them.
3.  **P3 (all-TBD Traces-to).** `_metric_traces` (`spec.py:2968`) only regex-traces ids that appear inside the KPI's own text — which never happens, because the KPI writer is told not to write requirement ids (`spec.py:150-152`) even though the shared section prompt says the opposite (`prompts/section.md.j2:7`). Every cell renders `TBD`.
4.  **P4 (blind review).** All three critic rungs failed in the recorded leg (`calls: 0, failures: 3`, `review_rounds: 0`), and the deterministic lint has no finding class for any of P1–P3. The run still shipped `status: done`.

The review's conclusions (consolidated report, majors M1–M14) bound what gets built:

| Conclusion | Decision |
|---|---|
| M1 | H3 (vision-capable, RAG-using final fixer) is not implementable on this pipeline. Ship only the narrower R5: read-only fix register over the assembled markdown. No vision, no RAG, no mutation. P4 is addressed by review robustness + deterministic lint, not a second critic phase. |
| M2 | H2 ("stories fully created") is rejected — it contradicts the recorded non-goal (never invent acceptance criteria). R4 is quote-or-ask: derived rows quote the source FR's register acceptance or show a visible gap; the sponsor confirms/discards at a new gate. |
| M3 | H1 is confirmed with a confidence gate: deterministic significant-word match (reuse `_significant_words`/`_story_covers` semantics, no curated topic map); non-matches become `TBD — see evidence`, not bare TBD. Id pairings corrected (Sign-off email documents ↔ FR-015; Late rent rate ↔ FR-003). |
| M4 | P1 is a structural duplicate-separator defect; fix it where the block is normalized, not with a lint alone. |
| M5 | R4/R5 need **one explicit new post-assembly gate**, owned by the workflow. The "no workflow redesign" non-goal is rescoped to "no workflow change beyond that single gate." |
| M6 | The new deterministic findings must hold the gate: severity `blocker`, resolved or explicitly acknowledged by the sponsor before delivery. |
| M12 (partial) | A review in which every critic rung fails must not collapse silently to the lint and ship `done`. It records an explicit gate item. |
| M13 | "Sponsor-captured" is not provable from the artifacts for the 9 non-derived rows. Relabel them "non-derived". |
| M14 | Resolve the prompt tension: the KPI metric table is the one table whose id/trace columns the assembler owns. |

Out of the review's findings, two are deliberately **not** in this design: the adaptive 40-question interview budget (M12's other half — interview-phase redesign, separate design) and the vision-capable pass (M1 — parked).

## Goals

*   G1: 4.1–4.5 tables render with exactly one header row and one separator row per subsection; no dash body rows; no `…` truncation inside 4.x table cells.
*   G2: Every KPI row whose ledger partner matches with confidence carries a real Traces-to (≤ 3 ids); every remaining cell carries `TBD — see evidence: <closest match and reason>` — never a bare `TBD`.
*   G3: Two new lint findings (`placeholder_table_row`, `kpi_trace_missing`) fire on the recorded leg's document and do not fire on clean tables; both are `blocker` and hold delivery until resolved or acknowledged at the gate.
*   G4: At the new gate, the sponsor sees every derived story row with its quoted (or visibly absent) register acceptance and confirms or discards it. Confirmed rows render as real section-9 rows; discarded rows appear in section 14 as named gaps; section 14.1 reports confirmed/discarded counts.
*   G5: The final pass returns a structured fix register (target, defect class, proposed text, evidence pointer) for persistent defects whose information exists elsewhere in the document. It never mutates anything. On call failure, the gate proceeds and records `final_pass_not_run`.
*   G6: If all critic rungs fail, the review records a `review_critic_not_run` blocker gate item; the run never presents as a clean `done` without the sponsor having seen that the critic did not run.
*   G7: Zero new LLM calls in Phase A (R1/R2/R3/robustness/labels/prompts). Phase B adds exactly one LLM call (the final pass) and one sponsor gate.

## Non-Goals

*   No second LLM critic phase, no vision model, no RAG in the final pass (M1).
*   No acceptance-criteria generation by any component (M2) — criteria are quoted from the FR register or shown as a gap.
*   No PDF mutation, no in-place artifact fixes, no re-running the review round after the gate (the gate applies decisions and reassembles once).
*   No interview-phase changes: the 2-round / 40-question budget is untouched (follow-up design).
*   No changes to the renderers (`typst.py`, html, reportlab) beyond what R1 requires of the assembler's output.
*   No re-verification of the recorded leg itself.

## Open Questions

*   **Q1 (R2 calibration):** the exact tie-break constant (top-2 score ratio) for the confidence gate is an implementation choice. Calibrate against the recorded-leg fixture so the M3-corrected pairings resolve (e.g. "Per-tenant ledger reconciliation" ↔ FR-001, "Sign-off email documents" ↔ FR-015) and no false positive fires on "ledger" across FR-001/DAT-005/NFR-003/NFR-014.
*   **Q2 (gate payload scope):** whether the gate also surfaces `pdf_qa.json` results (e.g. `band_cut_weight: 1`) to the sponsor. R5 is markdown-only per the review; showing render-time QA results at the gate is a display change, not a new pass — default is no, decide during implementation.
*   **Q3 (acknowledgement record):** the exact metadata shape for a sponsor acknowledgement of an unresolved blocker finding (proposed: `gate_acknowledgements: [{finding_line, acknowledged_at, notes}]` in `metadata.json`).

## Critical User Journeys (CUJs)

### CUJ 1: A clean 4.x section ships with honest KPI traces (Phase A, no sponsor action)

*   **Given**: a session whose drafted 4.x tables and KPI register look like the recorded leg (id-less drafted table + ledger-gap rows appended; KPI rows with no ids in their own text).
*   **When**: assembly runs (`assemble_spec`).
*   **Then**: each 4.x subsection renders one table with one header and one separator (G1); each KPI row shows a real Traces-to or `TBD — see evidence: …` (G2); `lint_spec` reports `placeholder_table_row`/`kpi_trace_missing` only for genuinely defective tables/cells (G3).

### CUJ 2: The sponsor decides the derived story rows (Phase B)

*   **Given**: assembly minted derived story rows for uncovered FRs; the final pass (or its recorded failure) is complete; the run is at `Phase.FINAL`.
*   **When**: the sponsor opens the gate and, per derived row, reads the quoted register acceptance (or the visible gap marker) and the source FR citation, then confirms or discards.
*   **Then**: confirmed rows render in section 9 as real rows carrying the quoted criteria and `(source: FR-0xx)`; discarded rows are absent from section 9 and appear in section 14 as named gaps (`story discarded by sponsor for FR-0xx`); section 14.1 reports the counts (G4); the deliver phase renders the reassembled document.

### CUJ 3: Infra failure degrades visibly, never silently (Phase B)

*   **Given**: the model lane is under load (the recorded leg's condition): all three critic rungs fail, and the final pass call fails too.
*   **When**: the run reaches `Phase.FINAL`.
*   **Then**: the gate presents the deterministic lint findings, the derived-story decisions, and two explicit items — `review_critic_not_run` and `final_pass_not_run` — each requiring resolution or explicit acknowledgement before delivery (G5, G6); `metadata.json` records the acknowledgement; the document's status is honest about what ran.

## Technical Plan (Architecture)

### Phase split

*   **Phase A — deterministic, no contract change, zero LLM cost.** R1, R2, R3, the degraded-review gate item, the "non-derived" relabel, the prompt-tension fix. Lands behind no flag; behavior change is confined to document content and lint output.
*   **Phase B — one contract change, one LLM call, one sponsor gate.** The new `Phase.FINAL` with R4 (story decisions) and R5 (fix register). Behind `workflow.final_gate` (default on); off = today's path (diagram → deliver, derived rows render as today). `final_pass.enabled` (default on) separately disables the R5 LLM call, leaving the gate with story decisions + lint only.

### Pipeline shape after Phase B

```text
intake → interview ⇄ clarify → summary → approval (existing, pre-drafting, unchanged)
       → draft (assembly mints derived rows)
       → review (lint first, then critic; degraded → gate item queued)
       → diagram (swimlane summary now exists)
       → FINAL  (NEW gate, owned by _step_final)
             1. fresh deterministic lint over the assembled markdown
             2. final pass (one LLM call, ~18k-char window): read-only fix register
             3. sponsor decides: confirm/discard each derived row;
                apply/skip/acknowledge each fix item and each blocker finding
             4. apply decisions → dirty sections → reassemble once
       → deliver (renders the reassembled document)
```

The gate is after the diagram phase because the swimlane summary (R5's input for unattributed steps) only exists then, and before deliver so the deliver phase renders the final state. It reuses `AwaitKind.APPROVAL` for the sponsor wait — the new part is the payload (story rows, fix register, gate items), not a new await mechanism. No existing stage changes its job; the module docstring phase list (`workflow.py:15`) gains the one phase.

### R1 — duplicate separator, at the source

In `_attribute_nfr_rows` (`spec.py:2209`), normalize the block before the all-placeholder guard: a separator row that is not directly under the header the function emits is a duplicate and is dropped (the guard at ~`spec.py:2253-2256` then sees exactly one header + one separator). In `ensure_nfr_subsections` (`spec.py:2412`), merge the second appended ledger-gap table into the drafted table, so each 4.x subsection is one table with one header/separator — this also removes the 4.1–4.3 vs 4.4/4.5 layout asymmetry. `_cell` (`spec.py:479`) gains an optional cap parameter; the 4.x path passes no cap (the typst renderer wraps long cells), other tables keep the 160-char default.

### R2 — confidence-gated semantic trace

New deterministic stage in the assembler after the metric merge, replacing the citation-only logic of `_metric_traces` (`spec.py:2968`) as the sole source of Traces-to: for each KPI row, compute significant-word overlap (`_significant_words`, `spec.py:1622`) between the metric title+body and each FR/NFR/DAT ledger item's title+body. A match requires ≥ 2 shared significant words (the `_story_covers` threshold, `spec.py:1685`). Tie-break: if the runner-up item shares the same count as the top item, no auto-fill (ambiguity is an evidence-bearing TBD, not a guess). Max 3 ids per cell. No match or tie → `TBD — see evidence: <closest item id(s)> — shared: <words>` (or `— none` when no item shares a significant word). No curated topic map; no LLM.

### R3 — two blocking findings

Inside `lint_spec` (`spec.py:4277+`), two new findings, both `severity="blocker"` (the `LintFinding` schema already supports it, `spec.py:3945`):

1.  `placeholder_table_row` — any table row, at any position, whose cells are all placeholder: empty, `-`, `--`, `---`, `:---` variants, or a markdown separator row appearing anywhere other than directly under a header (the `_SEP_ROW_RE` shape, `typst.py:191`). Scoped: it does not re-report tables that `malformed_markdown_table` or `table_headers_without_separator` already flag — a table gets one finding per existing class, plus this one only for the all-placeholder-row defect they miss.
2.  `kpi_trace_missing` — a KPI register row (section 10.1) whose Traces-to cell is empty. After R2, a resolved cell is a real id list and an unresolved one is `TBD — see evidence: …` (non-empty), so this fires only on genuinely empty cells — the pre-R2 defect.

### P4 robustness — degraded review state

The review verdict gains `degraded: bool = False` (true when zero successful critic calls across all rungs — the recorded leg's shape). `_step_review` (`workflow.py:1354`) enqueues a blocker gate item `review_critic_not_run` when the verdict is degraded, so the item travels to the `Phase.FINAL` gate regardless of lint cleanliness. The final pass gets the symmetric `final_pass_not_run` item on call failure. Neither item is dismissible without an explicit sponsor acknowledgement recorded in metadata.

### R4 — quote-or-ask story rows

`generate_missing_stories` is unchanged: it still mints derived rows. What changes is their content at the gate and their fate. At `Phase.FINAL`, each derived row presents: the generated story text, its `(source: FR-0xx)` citation, and the acceptance cell — the source FR's own register acceptance quoted verbatim, or, when the FR carries no register acceptance, a visible gap marker (`no acceptance captured for FR-0xx`) — never invented text. Sponsor decisions: **confirm** → the row renders in section 9 as a real row (quoted criteria + source citation); **discard** → the row is removed from section 9 and section 14 gains a named gap (`story discarded by sponsor for FR-0xx`). Section 14.1 reports confirmed/discarded counts. Decisions are stored per-row on the session state (new schema, below) so the reassembly is deterministic. The 9 non-generated rows are relabeled "non-derived" in section 9/14.1 rendering and the story-generation design doc (M13).

### R5 — read-only fix register

A new role (`roles/final_pass.py`) makes one LLM call at the gate with the assembled markdown (same rotating head/tail window as the critic, `CRITIC_SPEC_BUDGET_CHARS`), the lint findings, the interview answers, the story register, the ledger, and the swimlane summary. It returns a structured register of fix items — each: target (section id / row id), defect class (e.g. `tbd_with_evidence_available`, `empty_row`, `truncated_cell`, `swimlane_unattributed`), proposed text, and an evidence pointer (where in the document the information exists). It never mutates state; applying a fix is the sponsor's action at the gate, which marks the affected section dirty. Applied fixes and confirmed stories reassemble once before deliver.

### Prompt tension (M14)

The KPI guidance (`spec.py:150-152`) states the exception explicitly: the metric table has no id column, and requirement ids appear in the assembler-owned Traces-to column only. The shared section prompt (`prompts/section.md.j2:7`) scopes its rule: reuse requirement ids exactly in prose that cites requirements; assembler-owned tables (KPI metrics) are the exception.

## Alternatives Considered

*   **Vision-capable final pass (H3 as framed).** *Pros:* could see rendered-PDF defects the markdown cannot. *Cons:* no image-input path or vision model exists under `src/ba_agent`; would bypass the audited renderers; a PDF-mutating LLM has no audit trail; adds a second LLM rung to the phase that already failed 0/3. *Reason for rejection:* review conclusion M1 — rejected as framed; the narrower R5 ships instead.
*   **Fully generated stories with LLM-authored acceptance criteria (H2).** *Pros:* "complete" rows. *Cons:* invents criteria — the recorded design non-goal ("strictly quote the register"); a generated criterion is exactly the hallucination class the review layer exists to catch. *Reason for rejection:* review conclusion M2 — R4 is quote-or-ask.
*   **Reuse the existing pre-drafting approval gate for story confirm/discard.** *Pros:* no new phase. *Cons:* it runs before assembly, when derived rows do not exist yet; it cannot see them. *Reason for rejection:* review conclusion M5 — the gate must be post-assembly.
*   **Lint-only for P1 (no source fix).** *Pros:* smallest diff. *Cons:* reports the defect after shipping, not prevents it. *Reason for rejection:* the brief's R1 analysis — a blocking finding (R3) catches regressions, but the defect class must not be produced in the first place.
*   **RAG in the final pass.** *Pros:* the retrieval stack exists. *Cons:* `KnowledgeService`/`KnowledgeRetriever` answer document-internal citation queries over a pinned corpus, not whole-artifact defect queries; a document-level query type is new work. *Reason for rejection:* M1/M14 — R5 reads the assembled markdown directly; RAG is a follow-up.
*   **Adaptive question budget (M12's other half).** *Pros:* stops the 40-question cap silently dropping material gaps. *Cons:* interview-phase redesign outside this gate's scope. *Reason for deferral:* separate design; this plan's non-goal list excludes interview changes.

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Cost/latency:** Phase A adds zero LLM calls and is bounded by one extra pass over the assembled markdown (deterministic string work). Phase B adds exactly one LLM call (~18k-char window, same budget and rungs as the critic) and one sponsor gate (human latency, one approval).
*   **Rollout/rollback:** `workflow.final_gate` (default on) — off restores today's diagram → deliver path with derived rows rendering as they do today. `final_pass.enabled` (default on) — off skips the R5 call; the gate then carries story decisions + lint + any `review_critic_not_run` item. Both are plain config keys in `config.py` with defaults, overridable per-run.
*   **Audit trail:** story decisions, applied fixes, and blocker-finding acknowledgements are recorded in `metadata.json` (proposed shape in Q3). The gate is the only point where deliverables change after assembly; the change is a deterministic reassembly from recorded decisions, not an in-place edit.
*   **Over-blocking risk (M6 acknowledged):** `blocker` severity on the two new findings means a single all-placeholder row holds delivery. The scope is narrow (all-placeholder rows; empty KPI Traces-to), and the acknowledgement path exists precisely so a false positive never dead-ends a run — but every false positive costs one sponsor look. The calibration fixture (Q1) is the control.

--------------------------------------------------------------------------------

### Additional Resources

*   `docs/baseline/13-post-leg-evaluation-brief.md` (post-leg evaluation brief; reviewed target) and `docs/baseline/14-goldfish-consolidated-report.md` (Goldfish consolidated report, M1–M14) — this design's evidence, copied from the review scratch directory (`scratch/egm_eval/`) at finalization.
*   Recorded leg artifacts: `scratch/leg_8080/outputs/ba-20261130-151723-e03e2b/` (`functional_specification.md`, `pdf_qa.json`, `metadata.json`, `interview.jsonl`) — session scratch, pruned after 24h; the baseline copies above are the durable record.
*   `docs/designs/2026-11-29-deliverable-defect-review.md` (the P1–P5/F-number lineage), `docs/designs/2026-11-30-story-generation.md` (the story non-goals this design extends).

### Future Improvements

*   **Adaptive question budget** (M12): materiality-gated interview budget instead of a flat 2×5 cap.
*   **Vision-capable render audit** (H3, parked): only becomes viable if a vision model path is added under `src/ba_agent` with an audit trail for any proposed render change.
*   **Document-level RAG query type** for whole-artifact defect queries over the existing retrieval stack.
*   **`band_cut_weight` as a finding:** the recorded leg has one band flagged cut that never surfaced as a lint/QA finding (brief §10 unknown).

--------------------------------------------------------------------------------

## Detailed Implementation Plan

### Target Files to Create/Modify

#### Phase A

#### 1. `src/ba_agent/spec.py` (Modify)

*   **R1:** `_attribute_nfr_rows` (`spec.py:2209`) — before the all-placeholder guard (~`spec.py:2253-2256`), drop any separator row not directly under the emitted header (normalize to exactly one header + one separator). `ensure_nfr_subsections` (`spec.py:2412`) — merge the appended ledger-gap table into the drafted table (one table per 4.x subsection). `_cell` (`spec.py:479`) — optional cap parameter; the 4.x path passes no cap.
*   **R2:** new deterministic stage after the metric merge; `_metric_traces` (`spec.py:2968`) becomes the citation-only fallback for ids already present in the KPI text. New helper (e.g. `_metric_ledger_trace`) using `_significant_words` (`spec.py:1622`): ≥ 2 shared significant words to match, top-2 tie → no auto-fill, ≤ 3 ids, else `TBD — see evidence: …`.
*   **R3:** `lint_spec` (`spec.py:4277+`) — add `placeholder_table_row` (all-placeholder body rows and out-of-position separator rows; scoped against `malformed_markdown_table`/`table_headers_without_separator`) and `kpi_trace_missing` (empty Traces-to on 10.1 rows); both `severity="blocker"`.
*   **R4 rendering (Phase B, listed here because the file is shared):** section 9 rendering (`spec.py:1559/1579`) renders confirmed derived rows with quoted acceptance + source citation, and "non-derived" label for the non-generated rows (`spec.py:1558/1578/1781/1784` relabel); section 14 named gaps for discarded rows; 14.1 confirmed/discarded counts.
*   **C9:** KPI section guidance (`spec.py:150-152`) — state the assembler-owned Traces-to exception explicitly.

#### 2. `src/ba_agent/roles/review.py` (Modify)

*   The critique verdict reports `degraded=True` when zero successful critic calls across all rungs (the recorded leg's 0/3 shape). No prompt change; the role already runs the rungs — it must only stop hiding the all-failure state.

#### 3. `src/ba_agent/workflow.py` (Modify)

*   **Phase A:** `_step_review` (`workflow.py:1354`) — when the verdict is degraded, enqueue the `review_critic_not_run` blocker gate item so it reaches `Phase.FINAL` (Phase B) or, when `final_gate` is off, surfaces in the deliver metadata as a recorded warning (the gate item has a home in both modes).
*   **Phase B:** new `_step_final` handler; dispatch table entry (`workflow.py:192-200`); module docstring phase list (`workflow.py:15`) gains `final`. Handler: fresh `lint_spec` over `assemble_spec(state)` → final-pass role call (or recorded failure) → present gate (story rows + fix register + gate items) via the existing `AwaitKind.APPROVAL` plumbing with the extended payload → on decisions: apply story decisions and applied fixes, mark dirty sections, reassemble once (`state.spec_markdown = assemble_spec(state)`), re-run the deterministic lint to verify blocker findings cleared (unresolved ones require explicit acknowledgement) → `Phase.DELIVER`. Flag-off path: `Phase.DIAGRAM` goes straight to `Phase.DELIVER` (today's behavior).

#### 4. `src/ba_agent/schemas.py` (Modify)

*   Review verdict: `degraded: bool = False`.
*   Phase B: `Phase.FINAL` enum member (`Phase` at `schemas.py:343`); story-decision record (`row_id`, `decision: confirmed|discarded`, `accepted_at`); fix-item record (`target`, `defect_class`, `proposed_text`, `evidence`); gate-item record (`kind: review_critic_not_run|final_pass_not_run|blocker_finding`, `finding_line`, `resolution: resolved|acknowledged`, `notes`); gate payload on the approval event.

#### 5. `prompts/section.md.j2` (Modify)

*   Line 7 rule scoped: reuse requirement ids exactly in prose citing requirements; assembler-owned tables (the KPI metric table) are the exception — ids there appear only in the Traces-to column.

#### 6. `docs/designs/2026-11-30-story-generation.md` (Modify)

*   Non-Goals updated: the derived row's acceptance cell quotes the source FR's register acceptance (or shows a visible gap) — replacing "a generated story carries none" as the mechanism; the confirm/discard gate documented; "sponsor-captured" wording for the non-generated rows replaced with "non-derived" (M13).

#### 7. `tests/test_units.py` (Modify) — Phase A tests

*   R1: a drafted 4.x block with an id-less table + appended ledger-gap rows assembles to one header + one separator, no dash body row; no `…` clip inside 4.x cells; other tables keep the 160-char cap.
*   R2: fixture KPI rows — the M3-corrected pairings resolve to real ids ("Per-tenant ledger reconciliation" → FR-001, "Sign-off email documents" → FR-015); the "ledger" ambiguity (FR-001/DAT-005/NFR-003/NFR-014) produces a tie → `TBD — see evidence`; no match → `TBD — see evidence: … — none`; never a bare `TBD`; ≤ 3 ids.
*   R3: `placeholder_table_row` fires on the recorded leg's 4.x slice and on an out-of-position separator; does not fire on a clean table; does not double-report a table already flagged by `malformed_markdown_table`/`table_headers_without_separator`. `kpi_trace_missing` fires on an empty Traces-to cell and not on a `TBD — see evidence: …` cell. Both carry `severity="blocker"`.
*   Degraded review: a critique in which every rung fails yields `degraded=True` and the queued `review_critic_not_run` item.
*   Relabel: section 9/14.1 text says "non-derived", not "sponsor-captured", for non-generated rows.

#### 8. `tests/fixtures/` (Create) — recorded-leg slices

*   Minimal slices of the recorded leg's `functional_specification.md` (4.x block, 10.1 KPI table, section 9/14.1 region) checked in as fixtures so R1–R3 and the relabel tests run offline without the full 109k-char document.

#### Phase B

#### 9. `src/ba_agent/roles/final_pass.py` (Create)

*   Read-only reviewer role: one call, critic-style window over the assembled markdown plus lint findings, interview, story register, ledger, swimlane summary. Returns the structured fix register (or a recorded failure — `final_pass_not_run`). Structured-output rung handling mirrors `roles/review.py`. No mutation primitives of any kind.

#### 10. `src/ba_agent/roles/__init__.py` (Modify)

*   Export `final_pass` alongside the existing roles.

#### 11. `src/ba_agent/config.py` (Modify)

*   `workflow.final_gate: bool = True`, `final_pass.enabled: bool = True`, with the off-path semantics described under NFR.

#### 12. `src/ba_agent/web/app.js` (Modify)

*   The approval card (rendered for `snapshot.awaiting === "approval"`, `app.js:320-342`) gains, for the `Phase.FINAL` payload: the derived-story list with confirm/discard controls and the quoted acceptance text, the fix-register list with apply/skip controls, and the gate-item list with the explicit acknowledge control (acknowledgement is the only way past an unresolved blocker finding). Existing approval flows (summary approval) render unchanged when the payload lacks the new fields. `src/ba_agent/web/index.html` changes only if the new lists need containers that do not exist.

#### 13. `tests/test_units.py` (Modify) — Phase B tests

*   Gate sequencing: `Phase.DIAGRAM → Phase.FINAL → Phase.DELIVER`; flag-off path is `Phase.DIAGRAM → Phase.DELIVER` with derived rows rendering as today.
*   R4 outcomes: confirmed row → section 9 real row with quoted acceptance + source citation; discarded row → absent from section 9, named gap in section 14, 14.1 counts correct; FR with no register acceptance → visible gap marker, never invented text.
*   R5: applied fix → section marked dirty → one reassembly before deliver; final-pass call failure → gate proceeds with lint + story decisions + `final_pass_not_run` recorded.
*   Gate holding: an unresolved `blocker` finding blocks deliver until acknowledged; acknowledgement lands in metadata.
*   Degraded-review item visible at the gate (CUJ 3 end-to-end at unit level).

#### 14. `docs/designs/2026-11-30-post-leg-defect-fixes.md` (Create)

*   This document, finalized (target of the finalization step).

#### 15. `docs/baseline/13-post-leg-evaluation-brief.md` and `docs/baseline/14-goldfish-consolidated-report.md` (Create)

*   Copies of `evaluation_brief.md` and `consolidated_review_report.md` — this design's cited evidence, per the `docs/baseline/` convention enforced by `scripts/doc_link_check.py` (gate `test_evidence_documents_cite_paths_that_exist`). Numbering follows the existing baseline sequence (next free numbers confirmed at finalization).

#### 16. `docs/designs/SITEMAP.md` (Modify)

*   Register this design: approved date, the locked decisions (quote-or-ask R4, read-only R5, single post-assembly gate, blocking findings with acknowledgement path), evidence = the two baseline files.

### Verification Plan

*   **Statics (repo convention):** `ruff check .`, `ruff format --check .`, `mypy src`, `node --check src/ba_agent/web/app.js`.
*   **Unit tests:** `pytest` from the repo root — `addopts` already carry `-m 'not live'`; never pass `-m` yourself. All new Phase A tests green before Phase B starts; the full suite green before either phase lands.
*   **Offline repro (the recorded leg, no model calls):** `assemble_spec(state)` + `render_spec_pdf` over the recorded leg's state (the established FSD-repro harness; `BA_CONFIG` pointed at a scratch dir for any scripted run). Assert: 4.x tables render dash-free (re-run `pdftotext` over the rebuilt PDF, pages with section 4), 10.1 Traces-to resolved or `TBD — see evidence`, and the two new findings' behavior against the rebuilt markdown.
*   **Live leg (optional, after Phase B):** one 8080-lane oracle-persona run with the scratch `BA_CONFIG` (strata @ `127.0.0.1:8080/v1`, model `Inkling 2 Mini`), doctor green first. Verify: the gate payload arrives with story rows + fix register; decisions applied; `metadata.json` carries the decision/acknowledgement records; the delivered PDF matches the post-decision reassembly.
*   **Regression:** the PASS-leg contract is unchanged in shape — same phases, same events, one added phase that is flag-off compatible; existing approval flows untouched.

## Implementation status (2026-11-30)

*   **Phase A and Phase B implemented.** All of R1–R5 and M12–M14 are in the tree: the duplicate-separator fix at the source (R1), the confidence-gated `Traces to` filling (R2), the `placeholder_table_row` / `kpi_trace_missing` blocker findings (R3), the degraded-review state (M12), quote-or-ask story rows (R4), and the read-only fix register (R5) behind `Phase.FINAL` (M5), with the gate UI in `src/ba_agent/web/app.js` and the gate payload on the approve endpoint in `src/ba_agent/server/app.py`.
*   **Statics and suite green on this tree:** `ruff check .`, `ruff format --check .`, `mypy src`, `node --check src/ba_agent/web/app.js` all pass; full suite 861 passed, 1 deselected.
*   **Live leg (the plan's optional verification) passed.** One oracle-persona run on the 8080 lane (model `Qwen3.8-27B QUASAR NVFP4`), session `ba-20261130-203440-1f8f3c`: the driver died at ~70 min on its own polling GET (a 30 s client read timeout against a busy server event loop) — harness fix: the polling GET uses `timeout=120.0` and retries the tick instead of dying (`scripts/e2e_lmstudio.py`); resumed with `--resume` and reached `Phase.DONE` with `E2E RESULT: Pass`. The gate arrived with 49 story items and 5 fix items, decisions applied, `metadata.json` carries the decision/acknowledgement records. Evidence retained at `scratch_e2e/e2e_oracle_20261130/` (bundle, state db, driver logs, scratch config, resume/re-render scripts) — the bundle there is the post-follow-up re-render.
*   **Follow-up found in the delivered artifact, outside R1–R5 scope — §10.3 Dashboard Requirements.** The 10.3 builder selected with a nine-word substring matcher (`report`, `view`, `log`, …), so on this leg it dragged 55 junk requirement rows into its table (MFA via `log`⊂`logins`, access-review via `view`⊂`review`, 7-year retention via `report`) and jammed 113 of 117 metrics into one cross-reference sentence. Fixed as a single register: every requirement whose sentence states a display obligation (word-boundary verb+object test `_states_a_display` in `src/ba_agent/spec.py`) renders as ONE table with the obligation text leading and the id in a reference column — the text-leading shape is what keeps a KPI id from being dashed as a 10.1 repeat by `align_register_rows`, and the prose cross-reference no longer exists. Verified on the re-rendered bundle: 21 rows, 0 dashed rows, 0 prose cross-reference, lint 19 warnings / 0 blockers, `duplicate_register_ids` quiet.
*   **Nothing left open in this plan's scope.** Both CUJs have their evidence on disk.
*   **Landing record:** the work shipped directly as `bababe4` (2026-12-01); no OpenSpec change carries it — the commit and this section are the record.

--------------------------------------------------------------------------------

*Drafted with EGM*

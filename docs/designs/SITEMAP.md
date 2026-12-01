# Design sitemap

Design documents live here as `YYYY-MM-DD-<slug>.md`. Superseded drafts move to `archive/` with a `-vN`
suffix. Evidence that a design cites stays in `docs/baseline/`, and every path those documents cite is checked by
`scripts/doc_link_check.py` (gate: `test_evidence_documents_cite_paths_that_exist`).

| Design | Status | Evidence it rests on |
|---|---|---|
| [2026-12-01-pdf-diagram-split-and-ink-aware-banding.md](2026-12-01-pdf-diagram-split-and-ink-aware-banding.md) | **draft v3, 2026-12-01 — Goldfish Stages 5-9 done (zoom-out, inventive catalyst, comprehension, style, structural, design critic, intermediate zoom-out, plan batch: implementation readiness + codebase details + plan style); consolidated at `docs/baseline/16-diagram-pagination-goldfish-review.md` — 5 blockers closed, v3's rewritten plan section is author-reviewed only** — Change A only: band cuts that slice wrapped labels (the geometry scan resolves `em` offsets against the wrong unit and cannot see a wrapped label as a block), band boxes rewritten to their drawn extent (grown as well as trimmed), figure-page assembly with page-of captions, absolute From/Continue page numbers and one figure number per diagram, and the QA gates that would have caught all four. Splitting diagrams from their Mermaid source with off-page connector nodes is **Change B**, named and deferred (D0, D8) | `docs/baseline/15-diagram-pagination-evidence.md` (corpus defined once: 38 stored sources, 22 banded, 47 cuts, 7 with a worst cut ≥3; 27 stored `pdf_qa.json`, all carrying `band_cut_weight`, 5 at ≥3, 1 warning, all `"ok": true`; 2 of 22 banded sources have any `<text>` label at all; live-session cut rows vs drawn label boxes; prototype before/after PDFs and sequence-page clips) |
| [2026-11-30-post-leg-defect-fixes.md](2026-11-30-post-leg-defect-fixes.md) | **approved 2026-11-30** — post-leg defect fixes on `ba-20261130-151723-e03e2b`: R1 dash-row source fix, R2 confidence-gated KPI trace, R3 two blocking lint findings, R4 quote-or-ask story rows + one new post-assembly gate (`Phase.FINAL`), R5 read-only fix register, degraded-review gate item; two phases (deterministic / contract) | `docs/baseline/13-post-leg-evaluation-brief.md`, `docs/baseline/14-goldfish-consolidated-report.md` (Goldfish consolidated review, M1–M14) |
| [2026-11-30-story-generation.md](2026-11-30-story-generation.md) | **approved 2026-11-30** — P3 point 4: generated stories for un-covered functional requirements, marked derived, counted in section 14, honest gap fallback | `docs/designs/2026-11-29-deliverable-defect-review.md` (P3 point 4); no `docs/baseline/` evidence — design-only |
| [2026-11-30-readable-permission-matrix.md](2026-11-30-readable-permission-matrix.md) | **approved 2026-11-30** — P3 point 2: readable matrix — compact action labels, id-cited footnotes, per-role coverage persisted | same |
| [2026-11-30-swimlane-actor-source-counting.md](2026-11-30-swimlane-actor-source-counting.md) | **approved 2026-11-30** — P3 point 3: `swimlane_actor_sources` surfaced in `spec_stats` and the manifest | same |
| [2026-11-30-swimlane-node-row-link.md](2026-11-30-swimlane-node-row-link.md) | **approved 2026-11-30** — P3 point 1 of the defect review: node→row link, 1:1, model-emitted/code-validated; the actor column untouched | `docs/designs/2026-11-29-deliverable-defect-review.md` (F-P-number section, P3 point 1); no `docs/baseline/` evidence — design-only, no live measurement this pass |
| [2026-11-28-deliverables-latency-and-agents-redesign.md](2026-11-28-deliverables-latency-and-agents-redesign.md) | **approved 2026-11-28** — all 6 architectural decisions locked in (`D1A`, `D2A`, `D3A`, `D4B`, `D5A`, `D6A` + trigger-gated Phase 5 LangGraph option) | `docs/baseline/12-egm-code-review-report.md` (with visual PDF evidence under `docs/baseline/assets/12-egm-review/`), `docs/baseline/11-confirmation-loop-benchmark.md` |
| [2026-11-24-grounded-writer-reviewer-pinned-corpus.md](2026-11-24-grounded-writer-reviewer-pinned-corpus.md) | **approved 2026-11-24** — implemented as five OpenSpec changes, see the phase map below | `docs/baseline/03-writer-reviewer-rag-evidence.md` (run #9 forensics, Transplant A), `docs/baseline/04-baseline-vs-current-writer-reviewer-rag.md`, `docs/baseline/05-retrieval-corpus-measurement.md` (retrieval quality over the pinned corpus), `docs/baseline/06-deterministic-spine-measurement.md` (before/after on run #9's saved state) |
| [archive/2026-11-24-grounded-writer-reviewer-pinned-corpus-v1.md](archive/2026-11-24-grounded-writer-reviewer-pinned-corpus-v1.md) | superseded by v2 | same |

## Delivery: the five OpenSpec changes

| # | Change | Work packages | State (2026-11-24) |
|---|---|---|---|
| 1 | `fix-deterministic-spine-and-telemetry` | WP0, WP3, WP4 | **applied, archived** as `2026-11-24-fix-deterministic-spine-and-telemetry`; evidence `docs/baseline/06-*` incl. live run #10 |
| 2 | `add-cpu-embedding-corpus-phase` | WP9, WP1 (corpus gate) | **applied and live-measured** — corpus shipped (21 docs / 594 chunks), web chunking fixed, CPU ONNX embeddings, corpus precondition on the interview with a visible opt-out (tasks 1.1–7.3 ticked except 1.4). Open by decision: 1.4 (a 364 MB live `state/ba_agent.db` under a running `serve`, 94 sessions; safe form recorded in the task), and the product `rank()` still trails the audit's fusion MRR by 0.017 (0.548 vs 0.565) |
| 3 | `ground-interview-questions-and-coverage` | WP6, WP2, **+ answer-side retrieval (witness, `gap_analysis`, repair, claims audit) — the seam phase 2's live runs proved missing** | next; authored when its turn comes |
| 4 | `add-claims-and-coverage-review` | WP5 | named in the design |
| 5 | `extend-spec-template-tiered` | WP7, WP8 | named in the design |

Related history: the OpenSpec change `align-fsd-structure-and-layout` (structure, numbering and layout
defects) was archived 2026-11-24 to `openspec/changes/archive/2026-11-24-align-fsd-structure-and-layout/`;
its live-run verification record is `docs/baseline/02-gate7-live-verification.md`.

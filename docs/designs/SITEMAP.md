# Design sitemap

Design documents live here as `YYYY-MM-DD-<slug>.md`. Superseded drafts move to `archive/` with a `-vN`
suffix. Evidence that a design cites stays in `docs/baseline/`, and every path those documents cite is checked by
`scripts/doc_link_check.py` (gate: `test_evidence_documents_cite_paths_that_exist`).

| Design | Status | Evidence it rests on |
|---|---|---|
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

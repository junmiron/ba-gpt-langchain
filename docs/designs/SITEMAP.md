# Design sitemap

Design documents live here as `YYYY-MM-DD-<slug>.md`. Superseded drafts move to `archive/` with a `-vN`
suffix. Evidence that a design cites stays in `docs/baseline/`, and every path those documents cite is checked by
`scripts/doc_link_check.py` (gate: `test_evidence_documents_cite_paths_that_exist`).

| Design | Status | Evidence it rests on |
|---|---|---|
| [2026-11-24-grounded-writer-reviewer-pinned-corpus.md](2026-11-24-grounded-writer-reviewer-pinned-corpus.md) | **approved 2026-11-24** — implemented as five OpenSpec changes, see the phase map below | `docs/baseline/03-writer-reviewer-rag-evidence.md` (run #9 forensics, Transplant A), `docs/baseline/04-baseline-vs-current-writer-reviewer-rag.md`, `docs/baseline/05-retrieval-corpus-measurement.md` (retrieval quality over the pinned corpus), `docs/baseline/06-deterministic-spine-measurement.md` (before/after on run #9's saved state) |
| [archive/2026-11-24-grounded-writer-reviewer-pinned-corpus-v1.md](archive/2026-11-24-grounded-writer-reviewer-pinned-corpus-v1.md) | superseded by v2 | same |

## Delivery: the five OpenSpec changes

| # | Change | Work packages | State (2026-11-24) |
|---|---|---|---|
| 1 | `fix-deterministic-spine-and-telemetry` | WP0, WP3, WP4 | **applied, archived** as `2026-11-24-fix-deterministic-spine-and-telemetry`; evidence `docs/baseline/06-*` incl. live run #10 |
| 2 | `add-cpu-embedding-corpus-phase` | WP9, WP1 (corpus gate) | **partly applied** — corpus shipped (21 docs / 594 chunks), web chunking fixed, CPU embeddings live (608 chunks in 21.7 s), corpus gate on the manifest list (tasks 1.x, 2.1–2.2, 3.x, 5.1a measured); fusion weights, the intake refusal and the labelled audit open |
| 3 | `ground-interview-questions-and-coverage` | WP6, WP2 | named in the design; authored when its turn comes |
| 4 | `add-claims-and-coverage-review` | WP5 | named in the design |
| 5 | `extend-spec-template-tiered` | WP7, WP8 | named in the design |

Related history: the OpenSpec change `align-fsd-structure-and-layout` (structure, numbering and layout
defects) was archived 2026-11-24 to `openspec/changes/archive/2026-11-24-align-fsd-structure-and-layout/`;
its live-run verification record is `docs/baseline/02-gate7-live-verification.md`.

# Design: fix-deterministic-spine-and-telemetry

## Context

Full analysis and measurements: `docs/designs/2026-11-24-grounded-writer-reviewer-pinned-corpus.md` (§1-§2,
WP0/WP3/WP4) and `docs/baseline/03-writer-reviewer-rag-evidence.md` §8. This change implements the phases of
that design that are provable **offline**: no model call changes, no prompt text changes, no retrieval changes.

Measured starting point (run #9, `outputs/ba-20261124-062828-4ecd92`):

| Measure | Run #9 | Reference deliverable |
|---|---|---|
| `FR-` ids across the document | 16 | 66 contiguous |
| Register kinds sharing one counter | all (`requirement_seq`) | per-kind |
| `_missing_` sentinel printed | 5 | 0 |
| Placeholder `KPI-001…KPI-009` in §10 with the note "No requirement id is shown here" | yes | 7 rows with owner + cadence |
| `TBD` placeholders | 164 | 5 |
| Reported `prompt_chars` | 282,924 over 73 calls, writer streaming uncounted | n/a |

## Decisions

1. **Mint at capture, per kind.** Chosen over renumbering at assembly because identifiers already appear in
   model prose, use-case labels, diagram labels and the traceability appendix
   (`spec.py:1317`, `1760-1767`, `2772-2773`); renumbering would mean rewriting prose, which is how identifiers
   get corrupted. Chosen over freeze-at-summary because the transplant probe shows the ledger is complete before
   drafting begins.
2. **The grammar check follows the minting site.** `artifacts/qa.py:136` currently matches
   `ASM|DEC|RISK|Q-\d{3}` while `roles/analysis.py` writes `ASSUMPTION-7`, `DECISION-8`, `CONSTRAINT-9`,
   `OPEN-10`, `FACT-11`. The fix aligns the checker to one canonical shape and keeps the old shape readable
   through a compatibility alias so saved runs stay analysable.
3. **Provenance is three classes, not a boolean.** `said` (stakeholder stated), `confirmed` (checked against an
   artefact), `standard` (recommended practice, no stakeholder statement). A strict claim-to-answer audit alone
   predicts a deliverable that is correct and **shorter and id-poorer** than run #9; the classes keep useful
   standard practice in the document without presenting it as a request.
4. **Telemetry is a gate, not a report.** `stream_text` (`models.py:768-796`) records nothing today, so the
   cost numbers in the design were produced by an offline replay script. After this change the number comes
   from the run itself.

## Risks

- **Saved-run compatibility.** Old states carry the shared-sequence identifiers; the linter must not call a
  historical bundle invalid. Mitigation: the checker recognises both grammars, the writer emits one.
- **Test churn.** 672 tests pin some current shapes (one already asserted the `_missing_` sentinel).
  Mitigation: update assertions in the same task group that changes the behaviour, never deferred.
- **Richness regression.** Strict provenance can shorten output. Mitigation: the `standard` class plus a lint
  that counts it, so the trade-off is visible per run instead of silent.

## Open questions

- None blocking. Whether the `confirmed` class is ever populated without document upload in the session is
  answered in task 3.2: it is not, so the class stays reserved and the lint treats zero as acceptable.

# Proposal: fix-deterministic-spine-and-telemetry

## Why

The rewrite's deliverable loses information the code already holds, and nobody can see it happening. Run #9
(`outputs/ba-20261124-062828-4ecd92`) minted 16 `FR-` ids against 215 ledger rows on a **shared** sequence
(`FR-017` and `KPI-032` are the same counter), printed the internal sentinel `_missing_` 5 times, and admitted
in §10 that "no requirement id is shown here because no KPI requirement was captured". `docs/baseline/03` §8
shows the same pipeline turning the reference project's own transcript into 47-70 requirement rows with an
**empty** corpus — so the reported quality gap is structural, not model quality, and it is fixable in code.

Telemetry is part of the same problem: `ModelGateway.stream_text` records no prompt or completion size
(`models.py:768-796`), so the 73-call run reports `prompt_chars: 282,924` while the writer alone renders
271,153 characters per pass (measured offline on run #9's state). No cost claim about this project is currently
falsifiable.

## What Changes

- One identifier owner per kind, minted at capture; every other minting site deleted.
- The deliverable checks recognise the identifier grammar the code actually emits (today
  `artifacts/qa.py:136` looks for `ASM|DEC|RISK|Q-\d{3}` while `roles/analysis.py` mints
  `ASSUMPTION-7`, `DECISION-8`, `CONSTRAINT-9`, `OPEN-10`, `FACT-11` — six of seven kinds are invisible to QA).
- Drafted tables and drafted ids are rebuilt from the ledger; assembly never renumbers.
- Claims carry a provenance class (`said` / `confirmed` / `standard`) and assembly keeps a claim→ledger-row map.
- Every model call — streaming included — reports prompt and completion size, labelled by call site.
- Six new assembly lints, named for what they actually catch: `drafted_identifiers_invented` (blocker),
  `identifier_section_mismatch` (blocker), `register_identifiers_gapped`, `register_empty_kind`,
  `ungrounded_claims`, `auto_filled_subsections`. The placeholder names this proposal first carried
  (`ids_absent_from_registers`, `drafted_identifiers_replaced`) were dropped: assembly replaces nothing it did
  not already fold into the generated table, so the check reports the drafted id instead of announcing a
  replacement.

No prompt text, section spine or renderer changes in this phase; retrieval, elicitation and the reviewer come in
the following phases.

## Capabilities

### New Capabilities

- `spec-traceability`: who may mint an identifier, what a claim must point at, and what the assembly lints
  must report.

### Modified Capabilities

- `functional-specification-document`: registers must show contiguous per-kind identifiers and label rows that
  assembly filled from data instead of drafting.

## Impact

- `src/ba_agent/schemas.py` (`new_requirement_id:905`, per-kind counters), `src/ba_agent/roles/analysis.py`
  (six `len(state.ledger) + 1` sites at `:42,:80,:96,:117,:129,:176`), `src/ba_agent/artifacts/qa.py:136`,
  `src/ba_agent/spec.py` (`lint_spec:2719`, drafted passthroughs `:1171,:1312-1319,:1843-1863`,
  `ensure_kpi_subsections:1709`), `src/ba_agent/models.py` (`stream_text:768-796`).
- Verification is offline: re-assemble the saved states (`scratch/live_state9`, transplant A) with
  `assemble_spec` — zero model calls — and compare identifier censuses before/after.

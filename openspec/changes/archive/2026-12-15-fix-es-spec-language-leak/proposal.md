# Proposal: fix-es-spec-language-leak

## Why

Two es legs (2026-12-14 `5a759e3`, 2026-12-15 `61c16fd`) both passed the driver
contract but failed the zero-English-leakage observable: es deliverables ship English
subsection headings (33 H3s on 12-15), fixed assembler chrome ("The solution includes:",
"no role evidence in the ledger" ×39, "(entry point)/(terminal)"), a duplicated
English+Spanish section-2 set, and English drafting-guidance heading names the model
copies into es sessions. Every target is a deterministic assembly literal in
`spec.py`/`i18n.py`, engine-independent (findings §H). `a07a7d0` stays Pending until
fixed. Fix scope per `es_leak_findings.md` §I; owner go-ahead 2026-12-15.

## What Changes

- Route the ~18 inventoried heading constants, section-mapping tuples, and
  chrome/fallback literals through the existing i18n dicts (`ASSEMBLY_STRINGS`,
  `SECTION_ES`, `RENDERER_STRINGS` pattern) with es values; the en path stays
  byte-identical (existing invariant + tests).
- Normalize section 2 for es sessions: map model-drafted English headings onto the
  Spanish i18n keys (the mapping already exists at `spec.py:691-695`) and merge into
  the ledger-driven set — one heading set ships, model bullets preserved.
- Make drafting guidance language-aware: es sessions receive Spanish heading names
  (the `SECTION_ES` guidance tuples already exist and are currently discarded); en
  guidance unchanged. `prompts/` untouched (FROZEN).
- Localize table-cell fallback strings and status markers ("no acceptance criteria
  captured", "(entry point)/(terminal)", TBD cells) — gaps still surface; the §E
  capture gaps are out of scope and must not be hidden.
- Offline tests: es chrome census (zero inventoried literals in an assembled es
  fixture), §2 single-set test, en byte-identity guard; the existing 160-test es
  suite stays green.

## Capabilities

- **New Capabilities**: none.
- **Modified Capabilities**:
  - `functional-specification-document` — MODIFY "Spanish Functional Specification
    assembly and static sections": extend coverage from the 15 section headings to
    subsection headings, fixed chrome, table-cell fallbacks, §2 normalization, and
    language-aware drafting guidance.
  - `localization` — ADD "Spanish deliverables carry no fixed English chrome": the
    end-to-end guarantee across md/pdf/html surfaces plus the en byte-identity
    invariant.

## Impact

- `src/ba_agent/spec.py` (heading constants, mapping tuples, guidance kwargs, §2
  normalization, fallback cells), `src/ba_agent/i18n.py` (es entries).
- `tests/test_spanish_support.py` plus new es-chrome tests; en byte-identity tests
  stay green.
- No prompt/persona changes (FROZEN untouched); no API, config, or dependency
  changes; no model calls (deterministic assembly).
- After the fix: an es live re-run only on a §13 trigger (HIGH change → propose a
  leg with a named question; never routine).
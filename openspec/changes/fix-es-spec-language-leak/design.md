# Design

## Context

See proposal.md — Why. The localization machinery already exists and is partially
wired: `spec.py` imports 15+ i18n dicts (`ASSEMBLY_STRINGS`, `SECTION_ES`,
`RENDERER_STRINGS`, `MOSCOW_LABELS`, … at `spec.py:25-40`); `i18n.SECTION_ES`
(`i18n.py:256`) is `dict[str, tuple[es_title, es_guidance]]` — Spanish guidance
tuples already exist, but the `spec.py` call sites (`:257/:267/:293`) discard them
as `_guidance`; the en path's byte-identity to pre-i18n behaviour is a documented
invariant (`spec.py:284`) guarded by tests. The leak classes are: heading constants
and mapping tuples not routed through i18n (`_ROLE_SUMMARY_HEADING` `:914`,
`_PERMISSION_MATRIX_HEADING` `:978`, `("Dependencies", …)` `:2732`, …), fixed
chrome/fallback literals, English drafting-guidance kwargs (`:100-102/:138/:148/
:201`) that es sessions' models copy verbatim, and section-2 normalization: the
English→i18n-key mapping exists (`spec.py:691-695`) but never merges the
model-drafted English set into the ledger-driven Spanish set. The i18n es values
themselves are correct (findings §B — no i18n data bug).

## Goals / Non-Goals

**Goals:**
- Zero inventoried fixed-English literals in assembled es deliverables (md/pdf/html).
- One canonical section-2 heading set for es sessions, model content preserved.
- Spanish drafting guidance for es sessions; en guidance and en output untouched.
- The en byte-identity invariant stays structurally true (es values live only in
  i18n es entries; en code paths are not forked).

**Non-Goals:**
- The §E capture gaps (FR-002 acceptance criteria, 13 FRs without role evidence) —
  pipeline-capture issues for fix-phase analysis; localization must surface them,
  not hide them.
- `prompts/` and persona files (FROZEN); i18n es data corrections (values already
  correct per findings §B).
- The 14.2 dangling-"for" heading truncation wording and other cosmetic notes
  (findings §F) — separate concerns.

## Decisions

1. **Route every leaked literal through the existing i18n dicts** (es-only entries;
   en lookups resolve to the current constants unchanged). Rationale: the en
   byte-identity invariant then holds by construction — no es branch can touch the
   en path. Alternative considered: es-specific assembly branches (rejected — forks
   every generator and doubles the maintenance surface).
2. **Section-2 normalization reuses the existing mapping** (`spec.py:691-695`):
   model-drafted English headings map to Spanish i18n keys; their content merges
   into the ledger-driven set (bullets re-homed under Spanish headings, deduped
   against ledger content); a heading with no mapping is reported, never shipped
   silently in English. Alternatives considered: dropping the model-drafted set
   (rejected — loses captured content); normalizing at lint time (rejected — lint
   already passes on es; the defect is assembly-side).
3. **Guidance becomes language-aware via the existing `SECTION_ES` guidance
   tuples** (currently discarded): es sessions receive Spanish heading names; en
   guidance strings stay byte-identical. The es guidance text is model-facing —
   reviewed in this proposal (owner go-ahead 2026-12-15 covers the draft; code
   changes await an explicit apply).
4. **Fallbacks and markers localize through the same dicts; gap marking stays
   visible** — a localized "sin criterios de aceptación capturados" still flags the
   gap (findings §E).
5. **Census-based tests**: an es fixture assembles the full FSD and a census asserts
   zero fixed-English literals from the inventory (both legs' lists as fixture
   source), plus the §2 single-set test, the en byte-identity guard, and the
   existing 160-test es suite green. A census catches literals added later even if
   they are not on today's list. *(Superseded 2026-12-15, results review Z1: the
   census counts only its pinned inventory — 68 literals plus the persona pattern —
   over the two frozen fixtures; a literal added later is not caught automatically.
   The structure-driven AST guard is deferred as YAGNI until a second leak class
   appears, per owner decision.)*

> **Shape note (D4 — results review 2026-12-15, declared asymmetry):** the es §2 fold
> absorbs the heading text of a second drafted block into the canonical Spanish set,
> while the en path relocates the same block under its own English heading. Content is
> preserved in both languages (bullets re-homed, deduped); only the heading text is
> absorbed, es-only. Intentional shape difference — no behavior change planned.

## Risks / Trade-offs

- [Spanish guidance changes es model behaviour] → assembly-side census + offline
  tests guard the deterministic surface; an es live re-run happens only on a §13
  trigger (HIGH change, named question required).
- [Normalization drops or misplaces model content] → merge preserves bullets;
  unmapped headings are reported, not dropped.
- [en regression] → byte-identity tests + full offline suite; es values live only
  in i18n es entries by Decision 1.
- [Inventory drift — new fixed-English literals added later] → the census test
  fails on any fixed English literal in es output, not only on today's list.
  *(Superseded 2026-12-15, results review Z1: the census fails only on literals in
  its pinned inventory; a literal added later ships until review or a structure-driven
  AST guard catches it — the guard is deferred as YAGNI until a second leak class
  appears, per owner decision.)*

## Migration Plan

Not applicable — no deployment surface. Rollback = revert the implementation
commit.
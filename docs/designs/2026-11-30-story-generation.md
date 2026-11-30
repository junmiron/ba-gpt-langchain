# Story Generation for the Register's Gaps

* **Author:** junmi
* **Status:** Approved (2026-11-30) — sponsor directive: finish the remaining P3 points so work continues to implementation
* **Date:** 2026-11-30
* **Scope:** P3 point 4 of the 2026-11-29 deliverable defect review. Not the node→row link (point 1, approved 2026-11-30), not the readable matrix (point 2), not actor-source counting (point 3).

---

## Overview

Section 9 (User Stories by Role) is assembled from whatever stories the use-case writer produced. Functional requirements with no story captured are simply invisible in that section — the writer's cap of `min(8, max(3, len(requirements)))` silently truncates coverage for a run like leg D (39 functional requirements), and the missing FRs evaporate into section 9's asymmetry. The defect review's P3 point 4 is "only then consider generating stories" — but that consideration needs an honest design: generated stories must never masquerade as sponsor-captured ones, must never invent intent, and must be counted in the section that reports gaps.

This design generates stories at assembly time — only for functional requirements that no writer captured — marks them `standard` provenance with a visible marker, cites their source FR, counts them separately in section 14 (Open Questions & Gaps), and keeps the honest fallback: when the register cannot name a role, the gap prints "no story captured for FR-0xx" instead of an invented story.

## The Problem

1. The writer cap silently truncates functional coverage — with 39 FRs, 8 use cases carry 8 stories; the other 31 FRs are invisible in section 9.
2. The use-case writer's `US-NN` ids are model-invented strings — two stories with the same id collapse silently in `render_user_stories_by_role`'s dedupe (`spec.py:1236`), and there is no US id family to anchor generated stories to anything.
3. Roles come from the summary's approved stakeholders (section 6), not from the requirements — requirements carry no role field — so any generated story must assign its role from evidence or print no role, never guess.
4. `claims_grounded 228 / ungrounded 0` shows that a story generated from a ledger row is trivially grounded — but it would still invent intent. Every generated story must be visibly marked derived, not presented as sponsor-captured.
5. Section 14 is the section that reports gaps — it needs the generated-story count, or the gap stays invisible.

## Goals

* Every functional requirement has a visible home in section 9 — a captured story (writer-written, deduplicated by id) or a generated story (derived from the requirement register, marked, cited, never invented).
* Generated stories mint `US-NNN` ids from a persistent per-kind counter (`story` → `US` in `ID_PREFIX_BY_KIND`), never from a renderer-time mint, so replay is byte-stable.
* Every generated story carries `provenance="standard"` and a visible marker ("derived — not sponsor-captured"); it never invents acceptance criteria — its source FR's own criteria stay in the register.
* Section 14 counts generated stories separately and lists the FRs that got no story at all ("no story captured for FR-0xx" — the honest fallback).
* Writer cap is raised so no functional requirement is silently dropped — the cap becomes the number of functional requirements, subject to a 12-case ceiling for prompt size, with the gap filled by generated stories rather than silently truncated.

## Non-Goals

* Not a change to the use-case writer's prompt — only the cap constant.
* Not a change to story-grouping rules in `render_user_stories_by_role` — stories from both sources print in the same table, by role, in one place.
* Not acceptance criteria generation — a generated story carries none; the FR's own criteria live in the register.
* Not the node→row link (point 1), the readable matrix (point 2), or actor-source counting (point 3).

## Critical User Journeys (CUJs)

### CUJ 1: Audit a full register

*   **Given**: A delivered run with 39 functional requirements.
*   **When**: The sponsor opens section 9.
*   **Then**: Every FR has a visible home — a captured story under the matching role, or a clearly marked generated story citing its source FR; nothing silently vanishes.

### CUJ 2: Catch a fabricated story

*   **Given**: A generated story in section 9.
*   **When**: The sponsor reads the acceptance column.
*   **Then**: It reads "derived from FR-012 — no acceptance criteria captured", not a quote of unstated criteria.

### CUJ 3: Count the gaps

*   **Given**: The sponsor opens section 14.
*   **When**: They read the generated-story line and the "no story captured" list.
*   **Then**: Generated stories are counted separately; FRs with no role evidence list their id explicitly — the section says what it cannot fill.

## Technical Plan

### Data flow

```text
state.ledger (requirements) ──▶ generate_missing_stories(state)  [once, idempotent, at assembly]
                                  │
                                  ├──▶ captured stories (writer, by-id dedupe — unchanged path)
                                  │
                                  ├──▶ role evidence? ─yes─▶ mint US-NNN (mint_id("story")) — stored on state.generated_stories
                                  │        │ no story captured? ──no──▶ "no story captured for FR-0xx" (section 14)
                                  │        ▼
                                  │   section 9: generated story prints in the role table (same table)
                                  │
                                  └──▶ section 14: counts + source ids
state.generated_stories (stored, JSON-serializable) ─▶ replay renders the same rows byte-identically
```

### Components and files

1. **`src/ba_agent/schemas.py`**
   * `ID_PREFIX_BY_KIND` gains `"story": "US"` — the US id family.
   * New nested model `GeneratedStory` (`id: str`, `story: str`, `source_fr: str`, `role: str`, `provenance: Literal["standard"]`) — stored in `state.generated_stories` (additive, JSON-safe).
2. **`src/ba_agent/spec.py`**
   * `generate_missing_stories(state)` — computes functional requirements absent from the writer drafts (section 8 + section 9), matches each to approved stakeholders via capability evidence (`_role_variants` in subject/body), and mints `state.mint_id("story")` — once, idempotently, only for the missing FRs. Unresolvable-role FRs are recorded as `no-story` lines for section 14, not stories.
   * `render_user_stories_by_role` — reads `state.generated_stories` in addition to the written sections, and renders them in the same role tables, marked `(derived — not sponsor-captured)` with the source FR cited. Captured and generated rows are never deduped against each other.
   * `render_open_questions` (or the section-14 renderer) — prints the generated-story count line and the "no story captured for FR-0xx" list, separately from the gaps.
   * `render_traceability` — unchanged; the FR's own criteria stay in the register.
3. **`src/ba_agent/roles/writing.py`** — `max_use_cases` becomes `min(len(functional_requirements), 12)` (was `min(8, max(3, len(requirements)))`) — the writer is asked to cover every functional requirement, with a 12-case ceiling for prompt size; the gap is filled by generated stories, not silently dropped.
4. **`tests/test_units.py`** — pin: mint sequence monotonicity and idempotency (second render adds nothing); same-id stories from two drafts collapse once; a generated story is marked and cited; section 14 counts them; replay-stable state round-trip.

### Failure modes

* **No role evidence** — FR recorded as no-story; printed in section 14 — never a story invented to fill the table.
* **Writer already captured a story for the FR** — the generated pass never touches it (captured wins; the generated set is `missing FRs` by exact-FR-id, not by story-id).
* **Replay** — `state.generated_stories` is stored and re-read; re-render is byte-identical; minting never runs again.
* **Model-written id collides with a minted id** — impossible: minted ids are `US-NNN` (three digits, persistent counter); model ids are `US-NN` as the writer emits them, and a real collision would be visible in the dedupe test, not silently dropped (generated rows are excluded from the dedupe path).
* **Ledger edits after generation** — re-renders are idempotent but not re-minting: a stored state re-rendered post-upgrade re-prints the stored stories, not re-generated ones. A ledger edit that closes a gap does not remove a generated story — the honest fact is that the requirement was un-covered when the deliverable was built.

## Alternatives Considered

### Alternative A: assembly-time generation with a stored list (chosen)

Deterministic, replay-stable, honest about what it is. Rejected the alternative below.

### Alternative B: prompt-level fix only — raise the writer's cap (rejected)

The cap alone cannot honestly close a gap the writer cannot cover: the writer invents stories for requirements it may not cover, and a generated id from the writer would collide with `US-01`. It is kept as part of this design (cap raise) for prompt-shape reasons, with the assembler filling the gap deterministically.

### Alternative C: never generate — print "no story captured for FR-0xx" everywhere (rejected as default)

Honest for the unresolvable case; the wrong default for the resolvable case — a FR with a clear role and text leaves the sponsor staring at an empty row where a story would help. Kept as the honest fallback for exactly that case.

### Alternative D: generated stories at write time (writer-produced) (rejected)

The writer is already asked to produce UC-NN stories; generating at write time would put a model in charge of the ids and roles the review explicitly wants deterministic and marked. Assembly-time generation keeps the ids monotonic and the provenance honest.

## Non-Functional Requirements (NFRs)

* **Performance** — one extra pass over functional requirements at assembly; O(FRs) work.
* **Determinism / replay** — generated stories are stored, never minted at render time; the deliverable is byte-stable across replays.
* **Backward compatibility** — stored legs with no `generated_stories` field render unchanged, with the section-14 count absent (the field is absent on legacy state).

## Detailed Implementation

### Target Files to Create/Modify

#### 1. `src/ba_agent/schemas.py` (Modify)

*   **Type / Scope**: Python package — schemas/state
*   **Proposed Changes**: `ID_PREFIX_BY_KIND` gains `"story": "US"`; new `GeneratedStory` model; `SessionState` gains `generated_stories: list[GeneratedStory] = []` (JSON-serializable, additive).

#### 2. `src/ba_agent/spec.py` (Modify)

*   **Type / Scope**: Python package — assembly / render
*   **Proposed Changes**: `generate_missing_stories(state)`; `render_user_stories_by_role` reads the stored generated list and renders in the same tables with marks; section 14 counts and lists.

#### 3. `src/ba_agent/roles/writing.py` (Modify)

*   **Type / Scope**: Python package — use-case writer
*   **Proposed Changes**: cap becomes `min(len(functional_requirements), 12)`.

#### 4. `tests/test_units.py` (Modify)

*   **Type / Scope**: Unit tests
*   **Proposed Changes**: idempotency, role resolution, marking, section-14 count, dedupe rules, replay stability.

### Verification Plan

*   **Unit Tests**: the anchors above; `pytest` (repo addopts `-m 'not live'`).
*   **Leg-level**: a section-9 render on a leg with many functional requirements: every FR has a visible home; section 14 carries the counts; stored legs re-render byte-stably.
*   **Acceptance criteria**: generated stories are visibly marked; nothing invents acceptance criteria; the gap list is explicit; replay is clean.

## Future Improvements

*   **1:1 story coverage** — one story per functional requirement, not per missing one, is a larger design; this design fills only the gaps.
*   **Generated-story provenance** — a second leg that wants sponsor-confirmed stories can re-verify the derived ones; not this design's job.

*Drafted with EGM*

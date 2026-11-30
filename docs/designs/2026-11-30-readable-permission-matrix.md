# Readable Permission Matrix

* **Author:** junmi
* **Status:** Approved (2026-11-30) — sponsor directive: finish the remaining P3 points so work continues to implementation
* **Date:** 2026-11-30
* **Scope:** P3 point 2 of the 2026-11-29 deliverable defect review (section 5.6, leg D). Not the node→row link (point 1, approved 2026-11-30), not actor-source counting (point 3), not story generation (point 4).

---

## Overview

Section 5's permission matrix answers "who may do what". Today it answers it badly. The action column shows whole requirement sentences, casefolded and truncated to 60 characters — so the action a sponsor reads is one of several never-shown-in-full strings, and a reviewer cannot tell at a glance whether a capability or permission actually exists. The role column carries the same test `_lane_actor` applies — a role substring in a line of the ledger — so the matrix adds no information beyond the swimlane's actor column. And the per-role set (which actions each role was recorded to have) is computed and discarded inside the renderer; it never reaches the stats or the manifest.

This design makes the matrix readable without making it a third seat of authority: compact, word-boundary-truncated action labels with the full ledger wording in a labelled footnote that carries the source requirement id, a persistent per-role coverage tally in `spec_stats`, and honest "not recorded" cells that are not allowed to read as prohibitions.

## The Problem

* Whole requirement sentences as matrix actions — a reader scans six columns of truncated prose and cannot tell what is being asked of whom.
* `:803` truncation cuts actions mid-word at 60 chars; `_cell` appends `…` without the reader ever seeing the rest.
* `per_role` is never persisted — the tally evaporates when the table prints.
* `_role_capabilities` matches on a role substring in any functional requirement — the same test the swimlane's actor column applies (`_lane_actor`), so the matrix cannot disagree with the swimlane even when the two use different evidence: it cannot tell "the register names the manager to approve the refund" from "something unrelated contains the word manager".

## Goals

* Every action cell carries a compact label (≤ 80 chars at a word boundary) with the full ledger wording and the source requirement id in a footnote below the table — never a truncated mid-word action.
* The role-capability match is tied to exact register ids, not a bare substring test.
* `spec_stats` gains `permission_matrix` — actions count, per-role covered counts, and the roles the register does not cover — printed into `metadata.json` verbatim.
* Cells keep the honeypot semantics: an empty cell is a missing-evidence dash, never a prohibition.

## Non-Goals

* Not a third evidence tier or an actor column — the matrix remains a role-permission grid, and the node→row link (point 1) remains untouched.
* Not a change to `_role_permissions`, `role_personas_filled`, or the role-summary table.
* Not a new lint finding — coverage lands in stats/manifest; a gate is P7-family, not P3.

## Critical User Journeys (CUJs)

### CUJ 1: Audit the grid

*   **Given**: The sponsor opens section 5's matrix in a delivered document.
*   **When**: They scan an action row, spot one full wording via the footnote, and check the role column.
*   **Then**: Every action is legible; the footnote proves which register ids justify it; the tally line below the table states what is covered and what is not.

### CUJ 2: Legacy leg

*   **Given**: A stored leg.
*   **When**: It is re-rendered.
*   **Then**: The grid prints with the new labels and footnotes; cells, dashes and notes are unchanged in meaning.

## Technical Plan

### Data flow

```text
_role_capabilities / _role_permissions
        │ (now return (label, ids) pairs — extended, not replaced)
        ▼
_role_permission_matrix
  compact label[i] ──▶ table cell
  full wording + ids ──▶ footnote: * [i] FR-012: <full text>
  per_role sets ──▶ coverage line + spec_stats["permission_matrix"]
        │
        ▼
metadata.json (spec_stats verbatim)
```

### Components and files

1. **`src/ba_agent/spec.py`**
   * `_role_capabilities` extended to return `(label, ids)` pairs — the original label (the ledger's own wording, unbounded) plus the requirement ids behind it. Deduped by label as today.
   * `_role_permission_matrix` renders:
     * header cells as today (roles truncated at 24 — cosmetic, kept);
     * action cells as the compact label: the first meaningful clause ≤ 80 chars, truncated at a word boundary (`…` only when the clause is genuinely long);
     * a footnote below the table: `* [1] FR-004, FR-011: <full ledger wording>` — one line per action, ids and wording, in the same order as the table;
     * a coverage line: `N action(s) recorded · role coverage: A 5/5, B 3/5, C 0/5` — roles with no recorded action are named.
   * `spec_stats` gains `permission_matrix`: `{"actions": n, "roles": {role: {"covered": n, "total": n}}, "uncovered_roles": [...]}` — additive, printed into `metadata.json`.
2. **`tests/test_units.py`** — pin: compact label is word-boundary truncated (no mid-word cut); footnote carries the requirement id; `spec_stats.permission_matrix` is present with the right counts; legacy fixture (no roles) still renders the honest TBD.

### Failure modes

* **No actions** — the section renders the honest TBD and `permission_matrix` reports zeros, as `swimlane_actor_sources` does.
* **Role with no capabilities** — its cells are all dashes, the role is enumerated in `uncovered_roles`, and no cell reads as "no".
* **Two roles' actions deduped** — the dedup is by label, as today; the footnote lists the ids of every role whose capability produced that label.

## Alternatives Considered

### Alternative A: full sentence in the cell (rejected)

The current behavior. The matrix is a grid the sponsor scans; six columns of long prose is a wall — the defect review's whole point.

### Alternative B: wrap the action column via `<br/>` (rejected)

Markdown table cells with embedded `<br/>` render inconsistently across GitHub/pdf and the sponsor's viewer; word-boundary labels plus footnotes are portable and keep the table legible.

### Alternative C: extension ids only, drop wording (rejected)

The footnote must stay a complete statement — an id alone cannot tell a sponsor what the action means.

## Non-Functional Requirements (NFRs)

* **Performance** — no new parse passes; the matrix is a pure render over the same ledger data.
* **Determinism** — ids and labels are pure functions of the ledger; replay-stable.
* **Backward compatibility** — the table keeps the same columns and the same note semantics; only the action cells and footnotes change shape.

## Detailed Implementation

### Target Files to Create/Modify

#### 1. `src/ba_agent/spec.py` (Modify)

*   **Type / Scope**: Python package — assembly / render
*   **Proposed Changes**: `_role_capabilities` returns `(label, ids)` pairs; matrix renders compact labels, footnotes, coverage line; `spec_stats` gains `permission_matrix`.

#### 2. `tests/test_units.py` (Modify)

*   **Type / Scope**: Unit tests
*   **Proposed Changes**: compact-label/footnote/stats anchors; legacy fixture unchanged.

### Verification Plan

*   **Unit Tests**: the new anchors; `pytest` (repo addopts `-m 'not live'`).
*   **E2E/Integration**: a rendered leg's matrix shows readable actions, footnotes with ids, and the coverage line; `metadata.json` carries `permission_matrix`.
*   **Acceptance criteria**: the sponsor can answer "which rows justify this grid" from the document itself; the ids are always in the footnote, never lost to truncation.

*Drafted with EGM*

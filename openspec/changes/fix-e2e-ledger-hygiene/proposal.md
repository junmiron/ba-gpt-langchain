# Proposal

## Why

The 2026-12-09 review of `docs/e2e_pending.md` (pasted by the owner, saved verbatim at `.scratch/changes/fix-e2e-ledger-hygiene/review-input.md`) found three defects in the ledger that AGENTS.md section 13 depends on as a per-SHA justification list:

1. The `a580d75` row measures 1,336 characters — an outlier ~1.7x the next-longest row now (~2.6x the longest row when it was written; the review says "about three times"). Its evidence cell records that the gate run covered "a580d75 + dd391c2 (committed) plus the uncommitted working tree", so the row attributes to one commit evidence that commit does not contain — breaking the per-SHA rule the ledger exists for (section 13: a PASS confirms only entries whose commit SHA is contained in the launched tree). Its quarantine inventories (893 files / 81 MB; 2,335 files / 175 MB; U2; scratch_e2e held) are alignment-record content — verified to already live, in more detail, in the archived `align-workspace-with-agents-policy` record (design.md:103/:106/:138/:190/:284, tasks.md:44), so trimming loses nothing; archived records are immutable (AGENTS.md section 1), so the ledger cannot be their home either. The pagination follow-up the row announces was discharged by `c68dd89`.
2. The headline "**Unverified HIGH entries: 0.**" hides an accepted HIGH debt: `bf55fde` (2026-12-05) is still HIGH in the Pending table and was never run live (accepted on offline coverage by the owner 2026-12-07). A hand-maintained "0" quiets the section-13 reporting rule — an agent reading only the headline concludes there is nothing to report.
3. Rows have grown from ~110 characters to 422–777 over the sprint; section 13 step 4 asks for a one-line description per entry. The review recommends a cap of roughly 300 characters with the narrative left in the commit message.

The review supplies owner-sanctioned replacement text for the trimmed row and the HIGH headline, with instructions: use the text, cite only commands and counts actually run, and do not commit.

## What Changes

- **Trim the `a580d75` row** to the review's replacement (~340 chars, "roughly 300" plus the provenance sentence). Every cited count was cross-checked against the original row's recorded evidence before adoption — validate --all 10/0, suite 966 passed / 1 deselected, 214 s (row records 214.36 s), config_audit 0 dead/0 drift, doc_link 0 broken, check_workspace 0/0 — all match; the provenance caveat ("Run on a580d75 + dd391c2 with change-1 edits still uncommitted") is kept. No new claims are introduced. "change-1" is the review's label for the change committed as `281b88b`; kept verbatim per "use the text above" — the owner may prefer naming it.
- **Rewrite the HIGH-count paragraph**: headline becomes "**Unverified HIGH entries: 0. Accepted on offline coverage: 1** (`bf55fde`, owner, 2026-12-07)" plus the review's double-check sentence, and the status-report convention "0 open, 1 accepted (age N days)". The existing verbatim endorsed named question and test detail stay below the headline, deduplicated — the review's compression would drop the verbatim question that section 13 wants a future leg to carry. Flagged as an interpretation; owner-strikeable.
- **Add the row-cap rule to the ledger header**: ~300 characters max, one-line description (section 13 step 4), narrative belongs in the commit message or change record; rows committed before the rule are grandfathered.
- **Apply the cap to the three rows written 2026-12-09** (`33aab54`/`e500b26`/`c68dd89`, currently 777/759/755 chars): trimmed to <=~300 keeping date/SHA/class/coverage essence; every count cited was actually run this session; the dropped narrative lives in the archived change records and commit messages. Flagged as an extension beyond the review's letter (it sanctioned only the a580d75 trim and the HIGH wording) — owner-strikeable. Older rows (including `0804284` at 587) are grandfathered; the owner may extend the cap to them with one word.

**Out of scope — recorded for owner decision; two decided 2026-12-09 ("do both"), now tasked as tasks.md §3; the third remains out of scope:**

- ~~The review's optional consolidation~~ **DECIDED**: tasked as §3.1 — a single "workspace policy alignment (docs/chore, no product surface)" row listing `17b653b/a580d75/d2635e7/8e5fbe7`, extended as further housekeeping lands. `281b88b` is excluded from it (standalone row — next bullet); `d524206` is excluded (it carried the deliverable-qa R13 spec sync — a spec event, not pure housekeeping; the owner may add it with one word). Multi-SHA style per the `8d25544/0603895/e6b4dd1` precedent.
- ~~Whether `281b88b` gets its own row~~ **DECIDED**: tasked as §3.2 — own LOW row citing the recorded 214.36 s run (966/1) whose tree covered change-1's content as uncommitted edits; the review's clean-tree preference is addressed in tasks.md §3.2 (worktree run rejected: editable-install isolation + disproportionality for a docs-only commit).
- Policy/runbook sync ("change 2"). Verified current state: AGENTS.md section 13 already carries the unattended-leg text (added by `281b88b`), while `docs/e2e_policy_20261205.md` and `docs/e2e_runbook.md` have zero mentions (policy:133/:153 still carry the absolute ask-first rule) — the divergence the review warns about already exists; the "section 13 wins" preamble bridges it and AGENTS.md is internally consistent (ask-first carries the "unless an unattended authorization below covers it" carve-out). `AGENTS.change2.md` exists nowhere in the repo or `.scratch/`. When a policy-sync change is opened, it must apply AGENTS + policy + runbook together. `redirect-e2e-outputs` remains the known follow-up (runbook:15; archived design.md:158 "must land BEFORE the next live E2E leg").

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. No spec covers `docs/e2e_pending.md` — it is a records artifact, not a spec capability (the seven existing specs: confirmation-session, deliverable-qa, deliverable-rendering, functional-specification-document, interview-elicitation, knowledge-retrieval, spec-traceability — none touch the E2E ledger). The edits change no spec-level behavior, so `.openspec.yaml` declares `skip_specs: true`.

## Impact

- **Files:** `docs/e2e_pending.md` only. No code, no prompts/personas (FROZEN surface untouched), no model config, no specs, no policy/runbook.
- **Risk class: LOW** (section 13: docs/records only; cannot justify a live leg).
- **Verification:** offline gates — doc_link_check, check_workspace --strict, openspec validate --all, full offline suite once (Tier 2); ledger read-back: Pending table still 17 rows (edited, none added/removed), bf55fde row byte-identical, Verified and Offline-cheap-tier sections untouched, `git diff` shows only intended edits.
- **No commit from the agent** (the review's instruction plus the standing rule); the owner commits.
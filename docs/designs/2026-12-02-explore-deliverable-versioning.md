# Explore: "support versioning with git" — for the agent's output, not this repo

Scheduled explore session (`openspec-explore` stance: read-only, nothing implemented, no change scaffolded),
2026-12-02. The owner's question: *"support versioning with git"*. The phrase hides three different asks — undo for a
run, "what changed between v2 and v3" for a reviewer, and audit-at-sign-off ("these exact bytes were approved"). What
gets versioned decides the mechanism.

## Elephant verification

The anchors below were re-checked after the run and hold: `SCHEMA_VERSION = 3` at `src/ba_agent/store.py:30`,
`save_state` at :337, `trim_events` at :460 (retention constant `DEFAULT_EVENT_RETENTION`),
`document_version(state)` at `src/ba_agent/spec.py:281`, `LedgerItem.absorb` at `src/ba_agent/schemas.py:1108`, the four
`state.spec_markdown = assemble_spec(state)` sites in `src/ba_agent/workflow.py` (:1250, :1776, :1813, :2158) plus the
reset at `src/ba_agent/runtime.py:248`, the `artifacts` table keyed `(name, session_id)` at `store.py:143`,
the title-page date at `spec.py:338`, and `resolved_section_body` at `spec.py:2822`.

## 1. What exists today

**Versioning of data *shape*, not of data.** The SQLite store has a real migration ladder — `SCHEMA_VERSION = 3`
(`store.py:30`), a `schema_version` table stamped v1 on fresh databases and upgraded through `MIGRATIONS`
(:249-273), and a `RuntimeError` refusing to open a newer database (:260-265). That solves schema evolution. It gives
zero per-run document history.

**History is actively destroyed at four places:**

| Layer | What happens | Citation |
|---|---|---|
| Session state | `save_state` is an `UPDATE ... state_json=?` — every phase transition overwrites the whole blob | `store.py:337-355` |
| Assembled document | `state.spec_markdown` is a single slot, re-assigned at four workflow sites, reset at runtime | `workflow.py:1250, 1776, 1813, 2158`; `runtime.py:248` |
| Event log | append-only `events`, but trimmed to 5000 rows on **every** state save | `store.py:93, 356`; `trim_events` :460-468 |
| Artifact manifest | `artifacts` primary key is `(session_id, name)`; writes are `INSERT OR REPLACE`, so only the latest sha256 per name survives | `store.py:143-152, 478-482` |

**The filesystem is equally flat.** `write_deliverables` (`src/ba_agent/export.py:69-162`) writes the bundle (markdown,
HTML, PDF, `interview.jsonl`, diagrams, and `metadata.json` carrying per-file sha256 from `WrittenArtifact`) into
`outputs/<session-id>/` with fixed filenames, so `cli.py export` on a stored session **silently overwrites the previous
bundle**. 29 such bundles (~2.5 MB each, dominated by SVG + PDF + HTML) sit under `outputs/`, which is gitignored
(`.gitignore:8-9`: `outputs/`, `e2e_outputs/`). `git log -- outputs/` is empty — nothing has ever git-tracked a
deliverable.

**Versioning semantics exist without version storage.** `LedgerItem.absorb` (`schemas.py:1108-1143`) folds
restatements into a row: the body stays as first captured, acceptance criteria accumulate, only empty columns are
filled. The *policy* for what changed is settled; the *record* of what changed is thrown away. And
`state.sections: dict[str, str]` plus `resolved_section_body(state, section_id)` mean the assembler is already
section-granular — a section-level diff has a natural seam.

**The determinism precondition holds.** `assemble_spec` is documented and structured as deterministic assembly in
template order, a pure function of `(state, version)`. The one non-determinism is the title page:
`("Date", date.today().isoformat())` (`spec.py:338`). So re-assembling a saved state later reproduces the document
modulo the date stamp.

**Id stability across versions holds *within* a session.** `requirement_seq` is deprecated (`schemas.py:1244`); ids come
from per-kind counters via `mint_id`, with `_sync_id_counters` for legacy states, and the promoted `spec-traceability`
spec makes it a requirement: "One owner mints identifiers, at capture, per kind. No other code path SHALL allocate,
re-allocate or renumber." A diff of two versions of the same session is therefore clean — FR-12 stays FR-12. Across
sessions ids restart at 1, so any inter-session diff is noise.

**Sign-off is a boolean, not a seal.** `_apply_approval` emits `APPROVAL {approved, notes, source: human|simulated}`
(`workflow.py:700`) and sets `state.approved_summary = True` (:703). The approval is tied to whatever state existed at
click time — no hash, no version id. The human invariant is real and tested: `tests/test_human_lane.py` asserts a
simulated stakeholder may answer questions while `state.awaiting` still parks at `AwaitKind.APPROVAL` for a real
person, and the modelled approver emits `source: "simulated"`.

**The project already versionizes its own evidence outside the product, and it works.** The numbered
`docs/baseline/*` findings documents carry revision logs anchored to git commits, enforced by
`scripts/doc_link_check.py` and `docs/.link-check-allow`. Outside git, the recovery precedent is file-level:
`scratch_e2e/arms/saved_6bc/{c1,c2,c3}_snapshot.db` — whole-database snapshots used to recover arm runs, themselves
gitignored.

```
 WHERE HISTORY DIES (one session's life)

 interview --> ledger rows --absorb()--> [latest row only]      schemas.py:1108
                    |
                    v
          assemble_spec(state) --> state.spec_markdown         workflow.py:1250,1776,
                    |                  (overwritten 4x)                                    1813,2158
                    v
          write_deliverables --> outputs/<sid>/<fixed name>    export.py:69
                    |                  (CLI export re-overwrites)              cli.py
                    v
          APPROVAL {approved:true} --> approved_summary=True   workflow.py:700-703
                                       (no hash, no version id)
                    v
          .gitignore:8 --> git never sees any of it
```

## 2. Mechanisms compared

| | A. git per session (worktree/branch tracking `outputs/`) | B. commit bundles to the project repo | C. version table in the store (assembled markdown + sha256 per round) | D. hash-chain manifests in `outputs/` (`<session>/v-N/` dirs) |
|---|---|---|---|---|
| Undo / "restore v2" | yes | yes | yes (rows are the document) | yes (dirs) |
| Blame (who changed FR-12) | commit authorship only — the engine is one author, so useless here | same | join version → `review_rounds` / gate round; the ledger keeps the semantics | partial |
| "What changed between v2 and v3" | `git diff` on the markdown works, polluted by PDF/SVG binaries and CRLF | same | in-process section diff via `resolved_section_body` | diff files on disk |
| Audit at sign-off ("these bytes were approved") | only if you commit at the approval instant and record the commit in state | same | `approved_sha256` column — exact | exact via per-directory manifest |
| The agent/reviewer reads history | must shell to git inside the product's runtime | same | trivial — same database | trivial-ish |
| Multi-writer / merge | the only column where git wins, and this is a single-user LAN app | — | n/a | n/a |
| Windows cost | `core.autocrlf=true` is set and there is **no `.gitattributes`**; source `.py` checks out CRLF while assembled markdown is LF-joined, so phantom churn on every checkout; git identity of the service user is a deployment question; 2.5 MB of binaries per version forever | same, plus repo bloat | none new | none new |
| Failure mode | sidecar history drifts from state, so the engine cannot trust it | mixes 29 throwaway runs into the evidence repo | `state_json` adjacency bloat if recorded too often | bundle folders grow, no queryability |

## 3. Recommendation

**Record versions in the store (C); let git stay the human evidence layer it already is.** The versioning event has to
happen where history currently dies — the instant `state.spec_markdown` is overwritten — and that is inside the engine,
not at a file boundary. A git worktree under `outputs/` is a sidecar that can drift from state, pays the CRLF / binary /
identity tax, and buys merge semantics this single-user, single-machine app does not need. The store is already the
system of record with a twice-exercised migration pattern (v2, v3), so a `document_versions` table is migration v4 and
the same discipline.

**Smallest first slice:**

1. Migration v4: `document_versions(session_id, version, review_rounds, sha256, markdown, created_at)` — one row each
   time `assemble_spec` output replaces `state.spec_markdown` **at a review/deliver boundary**, not blindly at all four
   sites.
2. Stamp `approved_document_sha256` at approval (`workflow.py:700-703`) and put it in `metadata.json`'s final block —
   that closes the "signed version vs a later edited one" hole without any git.
3. A section-level diff helper over two recorded versions (the `sections` dict plus stable ids makes the diff quiet).
4. Optional later, one-line policy: at sign-off, export the signed bundle into a git-tracked evidence tree exactly
   once — the same shape as the `docs/baseline` revision-log convention that already passes review.

## 4. Risks / what would falsify this

- **The determinism claim may be softer than the docstring.** `assemble_spec` reads derived state (stories minted at
  assembly per `schemas.py:1207-1213`) — the docstring claims replay is byte-stable; verify it rather than assume it.
- **Recording frequency could bloat storage** (four assemble sites × review cycles). Mitigation: record only at
  review-round close and delivery.
- **The event trim (5000 rows) means the version table becomes the audit spine.** If the owner wants the event log as
  audit too, retention has to move in the same change.
- **Cross-session versioning is out of scope and would break the id-stability premise** — diffing two sessions is noise
  by construction.

**Cheap spike (~30 min, fully offline, no model calls):** load all 29 stored sessions from `state/ba_agent.db`
read-only, call `assemble_spec(state)` twice per session and byte-compare (proves determinism modulo the `date.today()`
stamp); then bump a copy's `review_rounds`, re-assemble, and look at the section-level diff for human readability. One
probe settles both the determinism assumption and the diff-quality assumption, and its output doubles as the demo for
the consistency-review sibling.

## 5. Owner questions

1. **Who reads the history?** A human auditor in git, the web UI timeline, or the agent itself (the reviewer)? That is
   the fork: human-in-git pulls toward the evidence-export half; agent/UI pulls hard toward the store-table half. The
   recommendation above assumes at least one of the latter two exists.
2. **Granularity:** per assembled document per review round, per ledger row (making `absorb` keep what it folded), or
   full-state snapshots (the `saved_6bc` precedent)? Document-level is where "v2 vs v3" and sign-off both live;
   row-level is a bigger feature.
3. **Does sign-off seal bytes or bless a living document?** Should `approved=true` pin the exact sha256 of the delivered
   version (the audit question demands it), or is post-approval editing of the same session expected to stay covered by
   the original approval?
4. **Cross-session continuity on the same project** ("the January FSD v1, the March FSD v2") — in or out? Out keeps this
   small; in is a different change with an id-reconciliation design.

## 6. Proposed capture (not created)

**`add-deliverable-version-history`** — new capability `deliverable-versioning`; touches `functional-specification-document`
(the title-page `Version` field gains a stored referent), `spec-traceability` (the mint-once id rule becomes the
load-bearing guarantee that version diffs are quiet), and `deliverable-qa` (manifest sha256s extend to version rows);
later the confirmation-session work would land its regenerated sections as new versions.

**Ordering flag against the consistency-review sibling:** a section-level diff of the assembled spec is the substrate
for that feature, so versioning goes **first**. The consistency reviewer's core question — what changed since the last
round, so what should be re-checked — is a query over two recorded versions; without the recording it would have to
invent its own snapshotting and the two designs collide. Note that the applied-but-unarchived
`add-reviewer-confirmation-session` change already regenerates only touched sections, i.e. it is *producing* unrecorded
new versions today — which is exactly the hole slice 1 fills.

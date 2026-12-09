# Proposal

## Why

The align-workspace §4 contract work collected every inaccuracy found in the eight README-bearing subtrees into `.scratch/reports/readme-imprecisions.md` (owner ruling 2026-12-08: "listed only, not edited ... The human fixes them here or takes them in a small docs change"). The two file-corruption items (`src/ba_agent/README.md` `:49-50`, `src/README.md` `:8-9`) were removed in `be3b747`; every other entry stays documented-only until now. The owner ruled 2026-12-09: "item 3 likewise" — one small docs change, same shape as fix-stale-citations.

Re-verified against the current tree 2026-12-09 (HEAD `d524206`): every line anchor in the list still lands — the 7 `python -m pytest -q` lines, the 3 `(none)` export lines, `ChatContext` (`chat_tools.py:22`), `DEFAULT_SUBJECTS` (`interview.py:17`, used `:36`/`:94`), `renderFinalGateCard` (`app.js:336`). No source file changed since the list was written (only docs/openspec commits), so the list's "what is true" column stands as written.

## What Changes

Inaccuracy fixes only. The list's policy observations (private helper names inside Interface lists) are NOT inaccuracies and stay untouched — owner ruling 2026-12-08 (G2): the README stays the human overview; private names are a policy observation, not a wrong fact.

1. `src/ba_agent/tools/README.md` — `:7` `(none)` → the real re-exports (`Sandbox`, `build_chat_tools`, `get_sandbox`, per `__all__`); `:13` the mutating-tools claim (`SessionManager.mutate` + events — neither exists in the package) → the two mutating tools run under the per-session lock through `ChatContext.mutate`, which persists the result; `:14` the result cap (`MAX_TOOL_RESULT_CHARS` lives outside the package, in `agent_loop.py:31`) → the package's own caps (`read_artifact` truncates at 12,000 chars; `search_knowledge` clamps `max_results` into 1..8; `Sandbox.read_text` truncates at `max_chars`, default 20,000); `:22` pytest line.
2. `src/ba_agent/server/README.md` — `:7` `(none)` → `create_app`, `run`; `:23` pytest line.
3. `src/ba_agent/roles/README.md` — `:7` `merge_triage` signature gains `source_channel="human"` (`analysis.py:40-47`); `:9` `DEFAULT_SUBJECTS` "was retired" → live (`interview.py:17`); `:10` `CRITIC_SPEC_HEAD_CHARS`/`CRITIC_SPEC_TAIL_CHARS` → the real `CRITIC_SPEC_HEAD_BUDGET_CHARS`/`CRITIC_SPEC_TAIL_BUDGET_CHARS` (+ `CRITIC_SPEC_BUDGET_CHARS`); `:12` `(none)` → the six re-exported submodules; Interface omits `final_pass.py` → add its public surface (`run_final_pass`, `fixes_as_dicts`, `WRITABLE_FIELDS`, `PLAN_FIELDS`, `PLAN_ITEM_ID`); `:25` pytest line.
4. `src/ba_agent/web/README.md` — `:10` render-function list omits `renderFinalGateCard` → add; `:25` pytest line.
5. `scripts/README.md` — `:10` "They insert `src/` and `tests/` onto `sys.path`" (stated for every script) → qualified: 10 of the 28 never mention `sys.path`; `:65` "All scripts resolve repository paths from `parents[1]`" → qualified: 4 do not contain it; `:88` pytest line; and the coverage gap — the Interface section documents 8 of the 28 top-level scripts → add the 20 missing entries at purpose level (one line each, adapted from `scripts/EGM.md`'s drift-reviewed groupings, as a grouped subsection so the 8 detailed entries stay untouched). Judgment recorded: the list frames the gap as "20 are undocumented"; `EGM.md` already carries vetted purpose lines; a pointer-only fix would leave the README's own Interface section incomplete.
6. `src/ba_agent/artifacts/README.md` — `:8` `build_html` signature gains the `cover` parameter (`html.py:443-450`); `:9` `audit_pdf` gains `*, engine` (`qa.py:974`); `:32` pytest line.
7. `src/ba_agent/README.md` — `:18` `mermaid_utils.py` list missing 7 of 18 public symbols → complete; `:24` `sanitize.py` list missing 7 of 9 public symbols → complete; `:48` pytest line.
8. `src/README.md` — NO edit: its only listed item (EOF/path corruption `:8-9`) was removed in `be3b747`, and the `:7` link note is explicitly "not wrong". Verify-only task.

Additionally observed beyond the list (owner may strike at the apply gate): `scripts/README.md` `:12-13` "This directory contains direct source files only. The only subdirectory is `__pycache__`" — false since `qa/` became tracked (it holds the committed pagination probes). Same family (README accuracy), one-line fix; phrased so it stays true after `retire-pagination-qa-scripts` applies (qa/ survives with one probe).

Citation discipline (fix-stale-citations precedent): the list's line anchors are evidence for locating each fix, not necessarily the fix's wording — where a line number can drift, cite the symbol/file instead. Each task re-reads its target by content before patching.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- None — no requirement changes. `skip_specs: true` is declared in `.openspec.yaml` (docs-only change).

## Impact

- Affected docs: 7 READMEs edited (the 8th, `src/README.md`, verify-only), ~25 corrected/added lines + ~20 one-line purpose entries in `scripts/README.md`.
- Affected code/contracts/specs: none — no public interface changes, no private names added (G2 policy holds).
- Risk: LOW (§13 docs class). `doc_link_check.py` re-runs over any path citations the edits add (all cite in-tree files/symbols).
- Ledger: a `docs/e2e_pending.md` row follows the commit per §13 (LOW, docs class).
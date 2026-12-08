## 1. Set up
- [x] 1.1 Confirm AGENTS.md and .gitignore entries are committed
      (evidence: `17b653b` — AGENTS.md byte-identical to the M1-approved merge source, sha256
      `14d2951b…`, 17,390 chars; `.gitignore` §11 block at lines 56–63; hygiene check's gitignore
      ERROR + safety-net WARN cleared)
- [x] 1.2 Record baselines: Tier 2 commands, `openspec validate --all`
      (evidence: audit.md §8 — ruff 0, format 0 (162 files), mypy 0 (41 files), config_audit 0
      (77 fields/0 dead/0 drift), doc_link_check 0 (49 docs), `openspec validate --all` 8/0,
      pytest **966 passed / 1 deselected / 222.58 s / exit 0** (log:
      `.scratch/reports/test/baseline-full-suite.log`), check_workspace 13E/4W exit 1 = the
      pre-phase-3 state)

## 2. Audit (read-only)
- [x] 2.1 Classify top-level entries
- [x] 2.2 List non-standard content inside openspec/
- [x] 2.3 List documents and planning files outside OpenSpec
- [x] 2.4 List tracked and untracked tool output and stray files
- [x] 2.5 Report harness files (.hermes.md, AGENTS.override.md, opencode.json)
- [x] 2.6 List source directories and which have a README.md
- [x] 2.7 Map tests and CI to Tier 1, 2 and 3 and note gaps
- [x] 2.8 Write audit.md with the disposition table
      (evidence: `.scratch/changes/align-workspace-with-agents-policy/audit.md` — §1–§11,
      disposition table §11, UNKNOWNs U1–U6; read-only, nothing moved)
- [x] 2.9 Gate G1: human approval
      (evidence: owner approved 2026-12-07 with U1–U6 answers + table edits — recorded in design.md
      "G1 decisions (recorded as given)" and "G1 blocker report")

## 3. Migrate and clean
- [x] 3.1 Untrack files that should be ignored
      (evidence: nothing left to untrack — the only tracked should-be-ignored file was the root
      drift report, untracked in `8b4a0c6` and moved to `.scratch/reports/drift/`; audit §4 found
      no other tracked ignored files; `check_workspace.py` scratch-tracked check clean)
- [x] 3.2 Migrate and remove non-standard content inside openspec/
      (evidence: no-op — audit §2: `openspec/` holds only `config.yaml`, `specs/` (7 capabilities),
      `changes/`; `check_workspace.py` openspec checks report no extra entries in any change)
- [x] 3.3 Handle planning and design documents outside OpenSpec
      (evidence: G1 disposition = all KEEP — `docs/designs/`, `docs/baseline/`, `docs/features/`,
      `ANALYSIS`/`DESIGN`/`RETROSPECTIVE` grandfathered; follow-ups recorded in design.md
      "Out-of-scope follow-ups"; no move authorized, none made)
- [x] 3.4 Handle stray EGM output and scratch-like directories
      (evidence: stray EGM output done pre-change (drift report, `8b4a0c6`); `e2e_outputs/` (U1),
      `scratch_probe/`, `.scratch_probe/` quarantined 2026-12-07 (G4 record captured); owner
      rulings 2026-12-07 closed the rest — `scratch/` quarantined after a clean invocation
      pre-check (2,335 files before = 2,335 after, 175 MB, zero errors), `scratch_e2e/` HELD at
      root with the temporary allowlist entry + verbatim removal comment (rulings #1/#2,
      design.md "G1 blocker report"))
- [x] 3.5 Redirect tool output to .scratch/
      (evidence: pyproject — pytest `cache_dir`, mypy `cache_dir`, ruff `cache-dir`, coverage
      `data_file` all under `.scratch/cache/`; root `.pytest_cache/ .mypy_cache/ .ruff_cache/
      __pycache__/ .coverage` deleted; verified: tool runs recreate caches only under
      `.scratch/cache/`, no `.coverage*` in root after a `--cov` run; pytest tmp stays on the
      system temp per the measured U4 A/B — pyproject comment applied, AGENTS.md §3 line pending
      owner (protected-file guard blocked the write; text ready, 244 chars))
- [x] 3.6 Add check_workspace.py, set the allowlist, wire it into Tier 2
      (evidence: promoted to `scripts/check_workspace.py` with the G1-frozen allowlists (design.md
      "G1 final allowlists"; tolerated set empty per the owner table edit); ruff check + format
      --check clean including the new script (163 files); `scripts/README.md` contract updated;
      local Tier 2 command set documented in design.md; CI wiring = recorded follow-up per the
      owner's "local Tier 2 only")
- [x] 3.7 Re-run Tier 2 and compare with the baseline
      (evidence: full Tier 2 re-run 2026-12-07 on the design.md command set — ruff check exit 0;
      format --check exit 0 (163 files); mypy exit 0 (41 files); config_audit exit 0
      (77 fields / 0 dead / 0 drift); doc_link_check exit 0 (49 docs, 0 broken — the new
      `check_workspace.py` citations resolve); `openspec validate --all` 8 passed / 0 failed;
      pytest **966 passed / 1 deselected / 228.11 s / exit 0** vs baseline 966/1/222.58 s —
      identical counts, +5.5 s cold-cache noise (log:
      `.scratch/reports/test/phase3-full-suite.log`); check_workspace **2E/0W** exit 1 = the two
      U2(b)-HELD folders vs baseline 13E/4W; root clean of caches after the full run;
      collect-only 966/967 unchanged (U2(d)))
- [x] 3.8 Human commits phase 3
      (evidence: committed as `a580d75` on `chore/align-workspace`, parent `8b4a0c6` —
      exactly the four reported paths (7 files, 931 insertions / 2 deletions): pyproject.toml,
      scripts/README.md, scripts/check_workspace.py, openspec/changes/align-workspace-with-
      agents-policy/. Excluded, per pending owner rulings: the external `docs/designs/2026-12-05-
      spec-versioning-and-git.md` working-tree edit (resolved 2026-12-08 — owner confirmed
      authorship of the 12/12 `scratch/` → `.scratch/tmp/` substitution; committed separately
      as `dd391c2`) and the ledger row — ruling #6: the owner
      now holds the SHA `a580d75` and will send the one-row wording; `scripts/check_gate_claims.py`
      ruled out 2026-12-08 (owner: the file does not exist in this repo — the ruling reference
      was a mistake, it belongs to another project); no claim-check run is performed. This 3.8
      tick was committed in `384d4ca` (with the gate ruling); the ledger row went in
      separately as `f02f772`.)

## 4. Directory contracts (agent runs EGM bootstrap after authorization)
- [x] 4.1 Prepare subtree list and filename decision
      (evidence: subtree list = audit.md §6 — 8 README-bearing dirs take `target_filename=EGM.md`
      (`src/`, `src/ba_agent/`, `{artifacts,roles,server,tools,web}/`, `scripts/`); filename
      decision per AGENTS.md §7 + design.md:25-27 (EGM.md wherever a human README exists);
      read-only survey fixed per-dir direct-source counts (scripts 28, ba_agent 24, roles 7,
      artifacts 5, tools 3, server 2, src 0, web 0); `tests/` (no README, test-only — bootstrap
      prunes test dirs) and `prompts/` (templates, FROZEN) excluded; pilot = `src/ba_agent/tools/`
      per owner; §4.3 order bottom-up (leaves → `src/ba_agent/` → `src/`))
- [x] 4.2 Pilot subtree: run, review, Gate G2, commit
      (evidence: pilot = `src/ba_agent/tools/EGM.md`, generated + grounded (every cited symbol
      exists in source) + G2-tweaked to public-interface-only per the owner ruling of
      2026-12-08; Gate G2 approved as pilot with that one change; committed `9b71f2e`.)
- [x] 4.3 Remaining subtrees, one commit each
      (evidence: the 7 remaining subtree contracts (`scripts/`, `src/`, `src/ba_agent/`, and
      `{artifacts,roles,server,web}/`) generated, grounded and gated; committed as two commits —
      leaves `ce0d791`, parents `2709172` — grouped per the owner's 2026-12-08 approval of the
      proposed structure rather than one-per-subtree. Final Correctness Verification clean:
      0 broken links, no private-name leaks, 0 fabricated symbols. Gates green:
      check_workspace --strict 0, doc_link_check 50 docs / 0 broken, openspec validate --all
      10/0. README imprecisions collected (not edited) in
      `.scratch/reports/readme-imprecisions.md`, 8 sections.)
- [x] 4.4 Delete bootstrap worker files from <tools>/scratch/
      (evidence: §4 ran as Direct Execution — no bootstrap workers were spawned; `find
      <tools>/scratch/Ba_langchain -type f` returned 0 worker files; the empty `egm-bootstrap/`
      working directory was removed. Nothing to delete.)

## 5. Drift (agent runs EGM drift report after authorization)
- [x] 5.1 Drift on contract files, fix, re-run (max 2 rounds)
      (evidence: run 2026-12-09, Direct Execution like 4.4 — all 8 contracts read in full;
      scripted AST/grep sweep of every cited symbol, constant, route, line citation,
      re-export, signature, exit code and test file against source at `7938660`. Round 1:
      5 divergences in 2 contracts — artifacts claimed PNG output and an optional `mmdc`
      spawn (both live in `roles`/`mermaid_utils`); scripts claimed a flat directory, a bare
      "Twenty-eight scripts" count and an unscoped `__main__`-guard invariant, missing
      `scripts/qa/` (3 committed probes, added `1c8960c`, present at contract time `ce0d791`).
      Other 6 contracts: no drift. Both contracts fixed in-run; round 2 re-verified every
      corrected claim, all green. Gates after the fix: check_workspace --strict exit 0
      (0 errors/0 warnings), openspec validate --all exit 0 (10/0), doc_link_check exit 0
      (50 docs/0 broken). Report: `.scratch/reports/drift/2026-12-09_DRIFT_REPORT.md`. The
      two contract fixes are uncommitted working-tree edits awaiting the owner's commit.)
- [ ] 5.2 Drift on existing docs/designs/ (if present)
- [ ] 5.3 Drift on one openspec/specs/ capability as a trial (if specs exist)
- [ ] 5.4 Triage findings and record follow-ups in design.md
- [ ] 5.5 Gate G3: human approval

## 6. Verify
- [ ] 6.1 Run Tier 2 after the final edit, with check_workspace.py --strict
- [ ] 6.2 Confirm root, openspec/ and docs/ match the allowlist
- [ ] 6.3 Confirm tool output lands under .scratch/

## 7. Close
- [ ] 7.1 Empty .scratch/tmp/
- [ ] 7.2 Gate G4: human approval
- [ ] 7.3 Delete .scratch/changes/align-workspace-with-agents-policy/
- [ ] 7.4 Archive the change
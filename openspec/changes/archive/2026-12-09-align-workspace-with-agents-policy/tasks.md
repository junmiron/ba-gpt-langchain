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
      two contract fixes were committed as `a946ad6` (owner-authorized, 2026-12-09); the
      5.1 tick went in with them.)
- [x] 5.2 Drift on existing docs/designs/ (if present)
      (evidence: run 2026-12-09, Direct Execution — scope 16 active docs + SITEMAP.md
      (443,823 B), `archive/` excluded per the owner-accepted framing; tree at `a946ad6`,
      clean. Scripted extraction (`.scratch/tmp/verify_drift_52.py` →
      `drift52_extract.txt`) + per-doc adjudication: all 17 SHA tokens `git cat-file`-checked
      (15 verified; 2 "misses" are file-content sha256 prefixes — false positives), 149
      unresolved path cites adjudicated by class (bare filenames, external repo, historical
      leg artifacts, quarantined scratch, allow-listed planned paths —
      `docs/.link-check-allow:7`/`:11` verified), present-tense numerics re-measured.
      Findings: SITEMAP 5 (index omits 6 of 16 active docs incl. the defect-review it cites
      as evidence; `:27` row 3 "next" though archived 2026-12-02 (`c8d709f`); `:9` cites
      `scratch/egm-20261205/` now quarantined; `:12-16` "approved" understate — all five
      landed in `bababe4`; `:11` presents the withdrawn print-parity half as live) + 2
      dated-column minors. Docs: 11-24 header "awaiting author approval" contradicts its own
      delivery section (`:168` "not yet archived" stale too); 11-29 header "no decisions
      taken yet" stale (P1 shipped `79ba77b` same day; P3 → four approved designs);
      12-01-diagram "draft v3" stale (Change A archived 2026-12-02). Minors: post-leg anchor
      `workflow.py:1244`→`1354`; print-parity "six requirements" now 24; explore-post-update
      anchor `workflow.py:685-744` gone; 11-28 cites renamed `prompts/probe.md.j2`. 10 of
      17 files clean. Spot-verified accurate: corpus 21/594/291,688 (manifest totals),
      design_draft lineage 621/737/843 (quarantine `wc -l`), `render_svg` `mermaid_utils.py:499`,
      `diagram.py:53` gate, `_step_link_verdicts` `spec.py:1334`, `_mermaid_graph`
      `spec.py:1118`, `Phase` `schemas.py:343`, `max_concurrency: 1` `config.yaml:26`,
      `shape_fix_repro.py`/`corpus_definition.py`/`rearm2_20261202`/run-#10 dir exist.
      No design-doc edits this run (drift skill: design-document edits wait for the owner's
      post-report decision); fixes proposed in the report for §5.4/G3. Report: Run 2 section
      of `.scratch/reports/drift/2026-12-09_DRIFT_REPORT.md`. Gates after the tick:
      check_workspace --strict exit 0, openspec validate --all exit 0 (10/0), doc_link_check
      exit 0 (50 docs/0 broken).)
- [x] 5.3 Drift on one openspec/specs/ capability as a trial (if specs exist)
      (evidence: run 2026-12-09, Direct Execution — target `deliverable-qa`
      (24 requirements, 464 lines, 25,233 B), chosen because the §5.1/§5.2 findings
      touched its machinery; spec read-only per §1 rule 4 (spec fixes go through a
      change). Scripted extraction (`.scratch/tmp/verify_drift_53.py` →
      `drift53_extract.txt`, 192 lines: every file:line citation resolved with the
      cited line shown, every backticked token classified, leg ids and numeric lines
      collected) + targeted probes. 1 finding: stale anchor at spec:288
      `workflow.py:1363` — that line is now a comment; the source-gated ask/no-ask
      routing is `askable_text()` at `workflow.py:1425-1429` (gate at `:1429`); the
      protection is intact, corroborated by the `roles/review.py:285-289` comment.
      The spec's other explicit citation `review.py:215` is exact (lint-blocker
      filter). ~20 ZERO-hit tokens adjudicated prose/scenario values, resolved
      cross-references (`deliverable-rendering` capability exists), or runtime
      artifact names (`pdf_qa.json`); the 3 leg ids and their figures are dated
      records (96/39/57 tag figures independently corroborated by the `qa.py:80`
      comment); the corpus claim matches the §5.2-verified corpus. Behavioral
      spot-checks all map to matching code: R02 caption math (`qa.py:73`/`:319`),
      R06 split-aware regex (`qa.py:83`), R12 config log (`e2e_lmstudio.py:271-279`),
      R13 full chain (reset/re-stamp `review.py:290-293`, fallback-only `degraded=True`
      `:307`, schema strip `schemas.py:871-880`, `"ai"` coercion), R14 marker
      (`workflow.py:1711-1712` + `test_pipeline.py:349-350`), R15
      (`workflow.py:2023`/`:2082-2089` + `test_machine_remediation.py:238`/`:365`),
      R17 (`workflow.py:791`/`:803` + `_checklist_identity` `:1153-1171`), R18
      (`config.py:457` + `test_provider_profiles.py:88-92`), R19/R20 field names,
      table-geometry field names in `qa.py`. No spec edits. Report: Run 3 section of
      `.scratch/reports/drift/2026-12-09_DRIFT_REPORT.md`. Gates after the tick:
      check_workspace --strict exit 0 (0/0), openspec validate --all exit 0 (10/0),
      doc_link_check exit 0 (50 docs/0 broken).)
- [x] 5.4 Triage findings and record follow-ups in design.md
      (evidence: 2026-12-09 — design.md gained the section "§5 drift triage and
      follow-ups": an item/status/where table over all three runs. Closed: §5.1
      (5 divergences, `a946ad6`) and the §5.2 owner-approved fixes (SITEMAP 5 +
      3 status lines, `b081e51`, read-back verified, gates 0/0). Open for owner
      decision: the 4 minor anchor/metric notes, the optional implementation
      notes, the 2 dated-column minors. Open needing an OpenSpec change: the
      §5.3 stale anchor (`workflow.py:1363` → `askable_text()` `:1425-1429`;
      §1 rule 4 forbids direct spec edits). No drift fix lands in this change
      (Non-Goals held). G3 presents the table.)
- [x] 5.5 Gate G3: human approval
      (evidence: G3 approved by the owner 2026-12-09 ("Gate G3 (§5.5)") after the
      §5.4 triage table was presented: 3 runs, 13 findings adjudicated, closed
      items committed (`a946ad6`, `b081e51`), open items recorded in design.md
      for owner decision / follow-up changes. No E2E leg proposed or run
      (ledger: 0 unverified HIGH; oldest pending `fe5b385`, 2026-12-05, LOW).)

## 6. Verify
- [x] 6.1 Run Tier 2 after the final edit, with check_workspace.py --strict
      (evidence: 2026-12-09, after `b081e51` + the triage edits, frozen set per
      design.md: ruff check passed; ruff format --check 171 files clean; mypy src
      0 issues (41 files); config_audit 77 declared / 0 dead / 0 drift;
      doc_link_check exit 0 (50 docs / 0 broken); openspec validate --all 10/0;
      pytest -q **966 passed / 1 deselected / 1 warning / 232.06 s / exit 0**
      (the warning is the pre-existing site-packages RequestsDependencyWarning
      (chardet), same as the phase-3 closing run); check_workspace.py --strict
      exit 0 (0 errors / 0 warnings; AGENTS.md 17,967 chars). BA_CONFIG unset
      before the suite.)
- [x] 6.2 Confirm root, openspec/ and docs/ match the allowlist
      (evidence: root listing matches ALLOWED_TOP_LEVEL_DIRS + ALLOWED_ROOT_MARKDOWN
      + the tracked root files listed in design.md Context — the gate's exit 0
      enforces exactly this; `openspec/` = {changes, config.yaml, specs} (§1
      structure; validate 10/0); `docs/` = allowed KEEP dir, every citation
      resolves (0 broken over 50 docs). No `__pycache__` at root.)
- [x] 6.3 Confirm tool output lands under .scratch/
      (evidence: `.scratch/cache/{pytest,mypy,ruff,coverage}` all present; the
      suite's pytest cache landed in `.scratch/cache/pytest` (CACHEDIR.TAG + v/);
      no `.pytest_cache`/`.mypy_cache`/`.ruff_cache`/`.coverage` at root, checked
      before AND after the full suite run.)

## 7. Close
- [x] 7.1 Empty .scratch/tmp/
      (evidence: 2026-12-09 — before: 30 entries (U4 `ab_*.log`, the AGENTS.md
      drafts `ag_*.md`/`AGENTS.new.md` already applied by the owner,
      `config.merged.yaml`, `cov.log`, `egm-20261205/`, the five `verify_drift*.py`
      scripts and the two drift extracts — methodology recorded in the report);
      after: 0 files. `<tools>/scratch/Ba_langchain`: 0 files (§4.4 re-verified).
      `git status --ignored`: only this phase's two tracked modifications +
      gitignored ecosystem/runtime dirs per §2/§3; no stray root file, no EGM
      output at root (`check_workspace --strict` exit 0).)
- [x] 7.2 Gate G4: human approval
      (evidence: owner approved 2026-12-09 — "Approve — delete the change dir
      (incl. quarantine) and archive". U1 presentation given: quarantine 256M /
      3,241 files / newest mtime 2026-12-07 16:31 (`scratch/gate_207733d.txt`),
      top-level contents listed (e2e_outputs 81M, scratch 175M, probes, U4 logs,
      audit.md); owner declined a backup. Ledger ruling: the U6 design.md merge
      record suffices — no `docs/e2e_pending.md` row for this LOW change
      (owner: "Sufficient — no ledger row (U6 record stands)").)
- [x] 7.3 Delete .scratch/changes/align-workspace-with-agents-policy/
      (evidence: 2026-12-09 — deleted after G4 approval; U1 stats presented and
      the owner declined a backup. Deleted contents: `quarantine/` (256M,
      3,241 files, newest 2026-12-07 16:31), `ab_A/B/C.log`, `audit.md`.
      `.scratch/changes/` now holds only `_pending/` (§3 structure);
      `.scratch/` totals 69M (cache + reports only).)
- [x] 7.4 Archive the change
      (evidence: 2026-12-09 — archived through the `openspec-archive-change`
      workflow (§1 rule 2): `mv openspec/changes/align-workspace-with-agents-policy`
      → `openspec/changes/archive/2026-12-09-align-workspace-with-agents-policy/`
      (.openspec.yaml + proposal.md + design.md + tasks.md moved; target
      re-checked empty immediately before the move). Specs: no delta specs
      (`skip_specs`; `existingOutputPaths` empty) — sync skipped, main specs
      untouched. Status at archive: artifacts proposal/design/tasks done, specs
      skipped; tasks 34/35 at move time (7.4 is this task), 35/35 after this
      tick. Post-move gates: `openspec validate --all` 9 passed / 0 failed (the
      archived change is no longer an active validate item), `check_workspace
      --strict` 0/0. Lifecycle `completed` actions: both skipped per their own
      instructions — contract-refresh (no source dir's public interface changed
      in this change; `scripts/EGM.md` was refreshed in §5.1, `a946ad6`) and
      drift-check (<10 source files touched, no public-interface change, and 0
      changes archived since the 2026-12-09 drift report).)
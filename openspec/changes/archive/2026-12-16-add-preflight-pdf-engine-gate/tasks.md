# Tasks: add-preflight-pdf-engine-gate

Class: LOW (§13 — harness-script plumbing). Implemented the same night (owner decision
2026-12-15 + unattended authorization, verbatim): "Add a preflight check that fails if
the PDF engine would be ReportLab, with an offline test (LOW). No re-leg until that
lands and I approve one." — the owner's unattended-leg authorization in the same
message supplies the approval for the confirmation leg.

## 1. Implementation

- [x] 1.1 `resolve_pdf_engine(repo_root, env, which)` in `scripts/e2e_preflight.py`
  mirroring `find_typst`'s order (BA_TYPST_BIN -> PATH -> vendor/typst/), returning
  engine + detail; wired as check 8 after "clean tree"; module-docstring checklist
  item added. Evidence: commit `fc90a54` (2026-12-16).
- [x] 1.2 Offline test `tests/test_e2e_preflight_pdf_engine.py`: importlib-loads the
  script; cases — override to an existing file passes; override to a missing file falls
  through (and the detail names it); PATH typst passes; vendored binary under a fake
  root passes; nothing resolvable fails with the arming instruction. Evidence: 5 passed
  (pytest -q, 1.03 s) at `fc90a54`.
- [x] 1.3 Runbook: arm-checklist bullet (set `BA_TYPST_BIN` to the main checkout's
  vendored binary; preflight fails otherwise) + Environment note. Evidence: commit
  `fc90a54`.
- [x] 1.4 Gates: ruff check ✓, ruff format --check ✓ (both files), targeted pytest 5
  passed ✓, `openspec validate --all --strict` 20/20 ✓, `check_workspace.py` 0 errors /
  1 known warning (AGENTS.md size) ✓, mypy src ✓ (57 files) — all at `fc90a54`.

## 2. First use

- [x] 2.1 The owner-authorized unattended confirmation leg arms with the check green
  (engine resolves to Typst via `BA_TYPST_BIN`). Evidence: leg `leg_es_reconfirm_20261216`
  preflight 9/9 at arming (2026-12-16 00:01 local), check 8 resolved via `BA_TYPST_BIN`
  to the vendored binary; the leg ran the Typst lane and produced a PDF (160 pages,
  `pdf_qa` ok=true, 371/371 requirements). The ledger row `fc90a54` was cleared by that
  leg (session `ba-20261215-230231-ab9737`, launched tree `1b6514e5`) — see
  `docs/e2e_pending.md` Verified.
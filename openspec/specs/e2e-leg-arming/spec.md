# e2e-leg-arming Specification

## Purpose

The leg-arming preflight resolves the PDF engine the same way the application does and fails the arm when the leg would render on the ReportLab fallback, so every live leg runs the Typst lane the deliverable QA expects.

## Requirements

### Requirement: Leg arming fails fast when the PDF engine would fall back to ReportLab

The leg preflight SHALL resolve the PDF engine the same way the application does
(`BA_TYPST_BIN` when it names an existing file, then `typst` on `PATH`, then a binary
under the launched tree's `vendor/typst/`) and SHALL fail the arm when that resolution
yields ReportLab — the preflight never imports the application package; it mirrors the
resolution order. When the arm fails, the check's detail SHALL name the variable to set
and the vendored-binary location to point it at.

#### Scenario: BA_TYPST_BIN points at the vendored binary

- **WHEN** `BA_TYPST_BIN` names an existing file at arm time
- **THEN** the check passes and its detail names the resolved path

#### Scenario: Nothing resolves to Typst

- **WHEN** `BA_TYPST_BIN` is unset or names a missing file, `typst` is not on `PATH`,
  and the launched tree holds no vendored binary
- **THEN** the arm fails with the arming instruction (set `BA_TYPST_BIN` to the main
  checkout's vendored binary), and no leg launches on the fallback engine

#### Scenario: A broken override does not mask a working PATH binary

- **WHEN** `BA_TYPST_BIN` names a missing file but `typst` is on `PATH`
- **THEN** the check passes via PATH and the detail records the skipped override
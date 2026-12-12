# Golden Diagram Set (`tests/golden/diagrams/`)

Synthetic benchmark suite for evaluating Mermaid authoring (`A_mermaid_text`), IR authoring (`B_ir`), and IR + reviewer (`C_ir_review`) per Spike Plan S2 (`docs/designs/2026-12-12-spike-plan-s1-s2.md`, Section 4).

## Layout

```text
tests/golden/diagrams/
├── README.md
├── thresholds.md                     # pre-registered BEFORE any S2 LLM call
├── schema/
│   └── defect_types.md               # 6-type seeded defect taxonomy
└── cases/
    └── <case_id>/
        ├── meta.json                 # domain, size_class, tags, source, notes
        ├── spec_rows.json            # FR-/INT- rows: id, text, actor, kind
        ├── reference_ir.json         # hand-reviewed ProcessDiagram IR JSON
        ├── baseline.mmd              # Mermaid flowchart TD derived from reference_ir
        └── seeded/                   # present on 8 cases
            └── <defect_id>.json      # mutated diagram_ir + expected defect list
```

## Privacy & Composition Rules

1. **Synthetic or already-approved specs only**: never commit real customer specs or trace exports here. Every file MUST carry `"source": "synthetic"` or `"approved"` in `meta.json`.
2. **Initial 16-case mix**:
   - `8` clean cases (`small` / `typical`)
   - `4` cases with loops or parallel branches (`"loop"` / `"parallel"`)
   - `2` cases near the node budget cap (`20–24` nodes, `"large"`)
   - `2` cases with long labels (near 80-char cap, `"long_labels"`)
   - `8` seeded defect variants attached to 8 of the cases, covering all 6 taxonomy types.
3. **Traceability**: each seeded file in `seeded/` mutates a known `reference_ir.json` so ground-truth expectations are unambiguous.

## Adding a Case

1. Create `cases/<case_id>/{meta.json,spec_rows.json,reference_ir.json,baseline.mmd}`.
2. Verify with `.venv/Scripts/python.exe scripts/eval/s2/run_s2.py --dry-run` and `.venv/Scripts/python.exe -m pytest tests/test_s2_spike.py -q`.

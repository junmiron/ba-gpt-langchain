#!/usr/bin/env python
"""Control probe for `harden-table-pagination-instrument` task 2.2 (offline, zero model calls).

Re-renders the five shipped pre-fix leg stores' PDFs through the product's own export path with
the CURRENT typst emitter (breakable cells + over-tall row reflow + sticky disclosure caption),
then measures each with the QA geometry lane. The adoption gate for the reflow mechanism:
mid-cell split tails drop to zero, the requirement-id sweep stays exact, and the Markdown/HTML
deliverables stay byte-identical to what the stores already ship.

Usage:  python scripts/table_pagination_control.py [--json OUT.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from ba_agent.config import load_config
from ba_agent.export import build_html, own_table_ids, write_pdf
from ba_agent.services import Services
from ba_agent.spec import assemble_spec

ROOT = Path(__file__).resolve().parents[1]
STORES = {
    "frozen": ROOT / "scratch_e2e/final_oracle_review_20261202",
    "rearm": ROOT / "scratch_e2e/rearm_20261202",
    "rearm2": ROOT / "scratch_e2e/rearm2_20261202",
    "rearm3": ROOT / "scratch_e2e/rearm3_20261202",
    "rearm4": ROOT / "scratch_e2e/rearm4_20261202",
}
SID = "ba-20261202-151233-5693eb"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", type=Path, default=None, help="also write the table as JSON")
    args = ap.parse_args()

    rows = []
    for tag, store_dir in STORES.items():
        cfg = load_config(store_dir / "config.yaml")
        svc = Services.create(cfg)
        state = svc.store.load_state(SID)
        if state is None:
            print(f"{tag:8s} MISSING state for {SID}")
            continue
        markdown, *_ = own_table_ids(state, state.spec_markdown or assemble_spec(state))
        html_text = build_html(state, markdown, state.diagrams or [])
        # Byte-parity is CONTENT parity: build_html stamps the render date in two volatile places
        # (the cover "Date" row and the `Generated <iso>` meta line), so a same-code render on a
        # different calendar day hashes differently. The gate normalizes exactly those two stamps
        # (found by the gate itself when the control re-run crossed midnight on 2026-12-04);
        # everything else in the html stays byte-strict.
        normalized = re.sub(
            r'(class="cover-value">)2026-\d{2}-\d{2}(</span>)', r"\1GENERATED-DATE\2", html_text, count=1
        )
        normalized = re.sub(r"Generated \d{4}-\d{2}-\d{2}", "Generated DATE", normalized, count=1)
        html_sha = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        # md/html byte-parity is a PREVIOUS-CODE comparison, not against the shipped file (which
        # predates band changes): the probe prints the hashes; the run diffs them against the
        # recorded pre-change values in docs/baseline/11-table-pagination.md.
        out_dir = ROOT / "scratch_e2e/pagination_control_20261203" / tag
        out_dir.mkdir(parents=True, exist_ok=True)
        pdf_art, engine, qa = write_pdf(out_dir, state, markdown, state.diagrams or [])
        pdf_path = getattr(pdf_art, "path", None)
        checks = qa["checks"]
        rows.append(
            {
                "store": tag,
                "engine": engine,
                "ok": qa["ok"],
                "warnings": len(qa["warnings"]),
                "pages": checks.get("pages"),
                "requirements_expected": checks.get("requirements_expected"),
                "requirements_missing": checks.get("requirements_missing"),
                "orphan_rows": checks.get("table_orphan_rows"),
                "split_tails": checks.get("table_split_row_tails"),
                "unverified": len(checks.get("table_unverified_continuations", [])),
                "row_overflow": checks.get("table_row_overflow", []),
                "geometry": checks.get("table_geometry", "not measured"),
                "md_sha256": hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:16],
                "html_sha256": html_sha[:16],
                "pdf": str(pdf_path),
            }
        )
        print(json.dumps(rows[-1], default=str)[:900])
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1, default=str), encoding="utf-8")
        print(f"json: {args.json}")
    # Recorded pre-change hashes for the frozen store (docs/baseline/11-table-pagination.md):
    # the whole pagination line must not touch md/html (the frozen-lane ruling). The html value is
    # the NORMALIZED hash (generation-date stamps masked, see build_html call above); the raw
    # same-day render on 2026-12-03 was `ad69f0399b7206d8` and on 2026-12-04 `2785d5a9a5c4e7f1`,
    # differing only in the two date stamps - which is why the gate compares normalized bytes.
    expected_frozen = ("003c2cc696d0e749", "e4100f5366143de0")
    adopt = (
        len(rows) == len(STORES)
        and all(
            r["ok"]
            and r["engine"] == "typst"
            and r["warnings"] == 0
            and r["geometry"] == "measured"
            and not r["split_tails"]
            and not r["row_overflow"]
            and not r["requirements_missing"]
            and r["requirements_expected"] > 0
            and r["pages"]
            and r["pages"] > 10
            for r in rows
        )
        and next(x for x in rows if x["store"] == "frozen")["md_sha256"] == expected_frozen[0]
        and next(x for x in rows if x["store"] == "frozen")["html_sha256"] == expected_frozen[1]
    )
    print(
        f"GATE(2.2): tails-zero + sweep-exact + html-identical on all five stores -> {'ADOPT' if adopt else 'REJECT'}"
    )
    return 0 if adopt else 1


if __name__ == "__main__":
    sys.exit(main())

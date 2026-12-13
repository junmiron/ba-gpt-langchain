"""Offline structural and import-boundary tests for promoted ``scripts/eval/ps2/`` assets."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PS2_DIR = REPO_ROOT / "scripts" / "eval" / "ps2"
SRC_PKG = REPO_ROOT / "src" / "ba_agent"


def test_promoted_ps2_specs_thresholds_and_runner_import() -> None:
    assert (PS2_DIR / "__init__.py").is_file()
    assert (PS2_DIR / "specs.py").is_file()
    assert (PS2_DIR / "thresholds.md").is_file()
    assert (PS2_DIR / "runner.py").is_file()
    # A_html pinned assets remain strictly on spike-prototype-ps2
    assert not (PS2_DIR / "daisyui_llms.txt").exists()
    assert not (PS2_DIR / "a_html_check.mjs").exists()

    thresholds_text = (PS2_DIR / "thresholds.md").read_text(encoding="utf-8")
    assert "not reproducible from the promoted code" in thresholds_text.lower()

    if str(PS2_DIR) not in sys.path:
        sys.path.insert(0, str(PS2_DIR))
    import runner
    import specs

    assert len(specs.PS2_CASES) == 6
    assert len(specs.PS2_HELDOUT_CASES) == 4
    all_cases = (*specs.PS2_CASES, *specs.PS2_HELDOUT_CASES)
    assert len({c.case_id for c in all_cases}) == 10

    parsed = runner._parse_args(["--suite", "both", "--reps", "1", "--no-chromium"])
    assert parsed.suite == "both"
    assert parsed.reps == 1
    assert parsed.no_chromium is True

    spec_input = runner.case_to_spec_input(specs.PS2_CASES[0], rep=2)
    assert spec_input.session_id == "ps2_01_order_checkout-r2"
    assert len(spec_input.rows) == len(specs.PS2_CASES[0].rows)

    summary = runner.summarize_records(
        [
            {
                "accepted": True,
                "external_or_active_leak": False,
                "coverage_ratio": 1.0,
                "latency_s": 2.5,
                "reasoning_tokens": 100,
                "output_tokens": 50,
                "failures": [],
            }
        ]
    )
    assert summary["B_ir"]["accepted"] == "1/1"


def test_src_package_never_imports_scripts() -> None:
    violations: list[str] = []
    for py_file in sorted(SRC_PKG.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "scripts" or alias.name.startswith("scripts."):
                        violations.append(f"{py_file.relative_to(REPO_ROOT)}: import {alias.name}")
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and (node.module == "scripts" or node.module.startswith("scripts."))
            ):
                violations.append(f"{py_file.relative_to(REPO_ROOT)}: from {node.module} import ...")
    assert violations == [], f"Unexpected src -> scripts imports: {violations}"

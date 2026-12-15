"""Preflight PDF-engine gate: the arm fails when the leg's engine resolves to ReportLab.

Owner rule 2026-12-15 (add-preflight-pdf-engine-gate): future legs must run Typst —
`BA_TYPST_BIN` points at the main checkout's vendored binary at arm time. The check
mirrors `ba_agent.artifacts.typst.find_typst` without importing the app (the preflight
is standalone by design). These tests load the script via importlib and exercise the
resolver directly; no subprocess, no model connection.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "e2e_preflight.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("e2e_preflight", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def preflight():
    return _load_script()


def test_override_to_an_existing_file_resolves_typst(preflight, tmp_path):
    binary = tmp_path / "typst.exe"
    binary.write_bytes(b"")
    engine, detail = preflight.resolve_pdf_engine(tmp_path, env={"BA_TYPST_BIN": str(binary)}, which=lambda _name: None)
    assert engine == "typst"
    assert "BA_TYPST_BIN" in detail


def test_missing_override_falls_through_and_the_detail_names_it(preflight, tmp_path):
    engine, detail = preflight.resolve_pdf_engine(
        tmp_path, env={"BA_TYPST_BIN": str(tmp_path / "nope.exe")}, which=lambda _name: None
    )
    assert engine is None
    assert "BA_TYPST_BIN" in detail  # the broken override is reported, not swallowed


def test_path_typst_passes_when_override_unset(preflight):
    engine, detail = preflight.resolve_pdf_engine(
        Path("/nonexistent-root"), env={}, which=lambda _name: "C:/tools/typst.exe"
    )
    assert engine == "typst"
    assert "PATH" in detail


def test_vendored_binary_under_the_tree_passes(preflight, tmp_path):
    vendor = tmp_path / "vendor" / "typst" / "typst-x86_64-pc-windows-msvc"
    vendor.mkdir(parents=True)
    (vendor / "typst.exe").write_bytes(b"")
    engine, detail = preflight.resolve_pdf_engine(tmp_path, env={}, which=lambda _name: None)
    assert engine == "typst"
    assert "vendor" in detail


def test_nothing_resolvable_fails_with_the_arming_instruction(preflight, tmp_path):
    engine, detail = preflight.resolve_pdf_engine(tmp_path, env={}, which=lambda _name: None)
    assert engine is None
    assert "BA_TYPST_BIN" in detail  # the arming instruction names the variable

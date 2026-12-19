"""Tests for Prototype feedback ingestion schema, hash mismatch warning, Chromium round-trip, and CLI."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent / "golden"))
from prototype_irs import ORDER_CHECKOUT_SPEC_ROWS, load_golden_prototype

from ba_agent import cli
from ba_agent.config import AppConfig
from ba_agent.prototype_feedback import (
    PrototypeFeedbackBundle,
    ingest_prototype_feedback,
    normalise_element_id,
)
from ba_agent.prototype_ir import canonical_prototype_json, prototype_ir_sha256
from ba_agent.prototype_renderer import render_prototype
from ba_agent.schemas import LedgerItem, Phase, RequirementCategory, RunStatus, SessionState
from ba_agent.services import Services


def _seed_checkout_session(services: Services) -> SessionState:
    created = services.store.create_session(brief="Order Checkout Portal", title="Order Checkout Portal")
    state = SessionState(
        session_id=created.session_id,
        title="Order Checkout Portal",
        brief="Order Checkout Portal",
        phase=Phase.DONE,
        status=RunStatus.DONE,
        ledger=[
            LedgerItem(
                id=row["id"],
                kind="requirement",
                category=(
                    RequirementCategory.INTEGRATION
                    if row["id"].startswith("INT-")
                    else (
                        RequirementCategory.REPORTING
                        if row["id"].startswith("KPI-")
                        else RequirementCategory.FUNCTIONAL
                    )
                ),
                title=row["id"],
                body=row["text"],
            )
            for row in ORDER_CHECKOUT_SPEC_ROWS
            if row["id"].startswith(("FR-", "INT-", "KPI-"))
        ],
    )
    services.store.save_state(state)
    return state


def _run_chromium_comment_export(html_path: Path) -> dict[str, Any]:
    node_exe = shutil.which("node")
    if not node_exe:
        return {"skipped": True, "reason": "node binary not found on PATH"}
    script = r"""
const fs = require("node:fs");
const path = require("node:path");
const { execSync } = require("node:child_process");
const { pathToFileURL } = require("node:url");

function resolvePuppeteer() {
  try {
    const root = execSync("npm root -g", { encoding: "utf-8", stdio: ["ignore", "pipe", "ignore"] }).trim();
    for (const c of [path.join(root, "@mermaid-js", "mermaid-cli", "node_modules", "puppeteer"), path.join(root, "puppeteer")]) {
      if (fs.existsSync(c)) return require(c);
    }
  } catch {}
  return null;
}

(async () => {
  const puppeteer = resolvePuppeteer();
  if (!puppeteer) {
    console.log(JSON.stringify({ skipped: true, reason: "puppeteer package not found" }));
    return;
  }
  const browser = await puppeteer.launch({ headless: "shell", args: ["--no-sandbox"] });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 900 });
    await page.goto(pathToFileURL(path.resolve(process.argv[1])).href, { waitUntil: "load" });

    // Clear prior feedback and verify scoped DOM id on start screen
    const hdrExists = await page.evaluate(() => {
      localStorage.clear();
      return Boolean(document.getElementById("el-checkout_form--chk_hdr"));
    });

    // Comment 1 (question) on screen 1 element #el-checkout_form--chk_hdr
    await page.click("#btn-comment-toggle");
    await page.click("#el-checkout_form--chk_hdr");
    await page.select("#fb-kind", "question");
    await page.type("#fb-text", "Does FR-001 include coupon discount codes on checkout?");
    await page.click('#fb-form button[type="submit"]');
    await page.click("#btn-comment-toggle");

    // Navigate to screen 2 (order_receipt), verify scoped id, post Comment 2 (change)
    await page.click('[data-nav-screen="order_receipt"]');
    const rcptExists = await page.evaluate(() => Boolean(document.getElementById("el-order_receipt--rcpt_alert")));
    await page.click("#btn-comment-toggle");
    await page.click("#el-order_receipt--rcpt_alert");
    await page.select("#fb-kind", "change");
    await page.type("#fb-text", "Add timestamp and card last-4 to FR-002 decline alert.");
    await page.click('#fb-form button[type="submit"]');
    await page.click("#btn-export-json");

    const exportedRaw = await page.$eval("#fb-copy-area", (el) => el.value);
    console.log(JSON.stringify({ skipped: false, hdrExists, rcptExists, exportedRaw }));
  } finally {
    await browser.close();
  }
})();
"""
    proc = subprocess.run(
        [node_exe, "-e", script, str(html_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout)
    return json.loads(proc.stdout.strip())


def test_chromium_comment_export_ingest_round_trip(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    services = Services.create(config)
    state = _seed_checkout_session(services)
    proto = load_golden_prototype("order_checkout_01")
    html_text, meta = render_prototype(proto)

    out_dir = config.out_dir(state.session_id)
    html_path = out_dir / "prototype.html"
    ir_path = out_dir / "prototype_ir.json"
    html_path.write_text(html_text, encoding="utf-8")
    ir_path.write_text(canonical_prototype_json(proto), encoding="utf-8")

    res = _run_chromium_comment_export(html_path)
    if res.get("skipped"):
        pytest.skip(str(res.get("reason")))
    assert res["hdrExists"] is True
    assert res["rcptExists"] is True

    fb_file = tmp_path / "exported-feedback.json"
    fb_file.write_text(res["exportedRaw"], encoding="utf-8")

    # Snapshot exact persisted SQLite state_json before ingesting feedback
    with services.store._lock:
        before_row = services.store._conn.execute(
            "SELECT state_json FROM sessions WHERE id = ?", (state.session_id,)
        ).fetchone()
    assert before_row is not None
    before_state_json = before_row["state_json"]

    monkeypatch.setattr(cli, "get_config", lambda: config)
    rc = cli.main(["prototype", "ingest-feedback", state.session_id, str(fb_file)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "open_questions=1" in captured.out
    assert "ir_sha256_match=True" in captured.out

    report_json_path = out_dir / "prototype_feedback_report.json"
    report_md_path = out_dir / "prototype_feedback_report.md"
    questions_md_path = out_dir / "prototype_open_questions.md"
    assert report_json_path.is_file()
    assert report_md_path.is_file()
    assert questions_md_path.is_file()

    report_data = json.loads(report_json_path.read_text(encoding="utf-8"))
    assert report_data["ir_sha256_match"] is True
    assert report_data["supplied_ir_sha256"] == meta["ir_sha256"]
    assert report_data["warnings"] == []
    assert report_data["total_items"] == 2
    assert report_data["counts_by_kind"] == {"change": 1, "question": 1}

    items = report_data["items"]
    assert items[0]["screen"] == "checkout_form"
    assert items[0]["element"] == "chk_hdr"
    assert items[0]["dom_id"] == "el-checkout_form--chk_hdr"
    assert items[0]["element_matched"] is True
    assert items[0]["req_refs"] == ["FR-001"]

    assert items[1]["screen"] == "order_receipt"
    assert items[1]["element"] == "rcpt_alert"
    assert items[1]["dom_id"] == "el-order_receipt--rcpt_alert"
    assert items[1]["element_matched"] is True
    assert items[1]["req_refs"] == ["FR-002"]

    by_req = {g["req_id"]: g for g in report_data["by_requirement"]}
    assert "FR-001" in by_req
    assert "cart items" in by_req["FR-001"]["spec_text"]
    assert "FR-002" in by_req
    assert "order receipt" in by_req["FR-002"]["spec_text"]

    questions_md = questions_md_path.read_text(encoding="utf-8")
    assert "Does FR-001 include coupon discount codes on checkout?" in questions_md
    assert "Add timestamp and card last-4 to FR-002 decline alert." in questions_md

    # Verify SessionState in SQLite was NEVER mutated
    with services.store._lock:
        after_row = services.store._conn.execute(
            "SELECT state_json FROM sessions WHERE id = ?", (state.session_id,)
        ).fetchone()
    assert after_row is not None
    assert after_row["state_json"] == before_state_json


def test_ir_sha256_mismatch_warns_and_scoped_dom_id_normalises(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert normalise_element_id("checkout_form", "el-checkout_form--chk_hdr") == "chk_hdr"
    assert normalise_element_id("checkout_form", "dlg-checkout_form--chk_modal") == "chk_modal"
    assert normalise_element_id("checkout_form", "chk_hdr") == "chk_hdr"

    services = Services.create(config)
    state = _seed_checkout_session(services)
    proto = load_golden_prototype("order_checkout_01")
    out_dir = config.out_dir(state.session_id)
    (out_dir / "prototype_ir.json").write_text(canonical_prototype_json(proto), encoding="utf-8")

    fb_file = tmp_path / "stale-feedback.json"
    fb_file.write_text(
        json.dumps(
            {
                "prototype_id": proto.prototype_id,
                "ir_sha256": "0000deadbeef0000",
                "reviewer": "alice",
                "items": [
                    {
                        "id": "fb1",
                        "screen": "checkout_form",
                        "element": "el-checkout_form--chk_hdr",
                        "state": "default",
                        "req_refs": [],
                        "kind": "bug",
                        "text": "Heading clips at 1024px.",
                    },
                    {
                        "id": "fb2",
                        "screen": "unknown_screen",
                        "element": "missing_el",
                        "state": "default",
                        "req_refs": ["FR-999"],
                        "kind": "question",
                        "text": "Where did this screen go?",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(cli, "get_config", lambda: config)
    rc = cli.main(["prototype", "ingest-feedback", state.session_id, str(fb_file)])
    captured = capsys.readouterr()
    assert rc == 0
    assert "WARNING: ir_sha256 mismatch" in captured.err
    assert "ir_sha256_match=False" in captured.out

    report_md = (out_dir / "prototype_feedback_report.md").read_text(encoding="utf-8")
    assert "MISMATCH" in report_md
    assert "unknown screen 'unknown_screen'" in report_md
    assert "unknown spec row 'FR-999'" in report_md

    # Matched scoped element inherited FR-001 from IR element
    report_data = json.loads((out_dir / "prototype_feedback_report.json").read_text(encoding="utf-8"))
    assert report_data["items"][0]["element"] == "chk_hdr"
    assert report_data["items"][0]["element_matched"] is True
    assert report_data["items"][0]["req_refs"] == ["FR-001"]
    assert prototype_ir_sha256(proto) == report_data["expected_ir_sha256"]


def test_feedback_validation_and_cli_error_codes(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Invalid kind or blank text raises ValidationError
    with pytest.raises(ValidationError):
        PrototypeFeedbackBundle.model_validate(
            {
                "ir_sha256": "abc",
                "items": [
                    {
                        "screen": "checkout_form",
                        "element": "chk_hdr",
                        "kind": "invalid_kind",
                        "text": "Oops",
                    }
                ],
            }
        )
    with pytest.raises(ValidationError):
        ingest_prototype_feedback(
            {
                "ir_sha256": "abc",
                "items": [{"screen": "checkout_form", "element": "chk_hdr", "kind": "change", "text": "   "}],
            },
            load_golden_prototype("order_checkout_01"),
            SessionState(session_id="s1"),
        )

    services = Services.create(config)
    state = _seed_checkout_session(services)
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")

    monkeypatch.setattr(cli, "get_config", lambda: config)
    assert cli.main(["prototype", "ingest-feedback", "missing-sess", str(bad_json)]) == 2
    assert cli.main(["prototype", "ingest-feedback", state.session_id, str(tmp_path / "absent.json")]) == 1
    # Missing prototype_ir.json -> exit 1
    assert cli.main(["prototype", "ingest-feedback", state.session_id, str(bad_json)]) == 1


def test_concept_feedback_joins_brief_claims_preserves_sqlite_and_disambiguates_cli(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from ba_agent.idea_brief import Claim, IdeaBrief, brief_to_wire
    from ba_agent.prototype_ir import Element, Prototype, Screen, canonical_prototype_json

    services = Services.create(config)
    brief = IdeaBrief(
        title="Concept Claims",
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Email intake delays triage.",
                status="confirmed",
                proposed_by="user",
                source_turns=[0],
            ),
            Claim(
                id="c2",
                field="desired_outcome",
                text="One-day turnaround.",
                status="inferred",
                proposed_by="model",
                source_turns=[],
            ),
        ],
    )
    # Disk-only idea_brief.json (state.idea_brief stays None) to verify CLI fallback!
    created = services.store.create_session(brief="Concept Claims", title="Concept Claims")
    state = SessionState(session_id=created.session_id, title="Concept Claims", brief="Concept Claims")
    services.store.save_state(state)
    before_state_json = services.store._conn.execute(
        "SELECT state_json FROM sessions WHERE id = ?", (state.session_id,)
    ).fetchone()[0]

    session_dir = config.session_dir(state.session_id)
    session_dir.mkdir(parents=True, exist_ok=True)
    (session_dir / "idea_brief.json").write_text(brief_to_wire(brief).model_dump_json(indent=2), encoding="utf-8")

    concept_proto = Prototype(
        prototype_id="concept-fb-01",
        title="Concept Feedback",
        source_kind="idea_brief",
        actors=["broker"],
        start_screen="home",
        screens=[
            Screen(
                id="home",
                title="Home",
                actor="broker",
                archetype="blank",
                slots={"header": ["hdr"], "main": ["n1"]},
                elements={
                    "hdr": Element(type="heading", props={"text": "Home"}, req_refs=["c1"]),
                    "n1": Element(type="note", props={"text": "Assumption"}, req_refs=["c2"]),
                },
            )
        ],
    )
    spec_proto = concept_proto.model_copy(update={"source_kind": "spec"})
    (session_dir / "prototype_ir.json").write_text(canonical_prototype_json(spec_proto), encoding="utf-8")
    (session_dir / "concept_prototype_ir.json").write_text(canonical_prototype_json(concept_proto), encoding="utf-8")

    fb_file = tmp_path / "concept-feedback.json"
    fb_file.write_text(
        json.dumps(
            {
                "prototype_id": concept_proto.prototype_id,
                "ir_sha256": prototype_ir_sha256(concept_proto),
                "reviewer": "pm",
                "created": "2026-12-19T00:00:00Z",
                "items": [
                    {
                        "id": "fb1",
                        "screen": "home",
                        "element": "el-home--hdr",
                        "state": "default",
                        "req_refs": ["c1"],
                        "kind": "change",
                        "text": "Tighten wording.",
                    },
                    {
                        "id": "fb2",
                        "screen": "home",
                        "element": "el-home--n1",
                        "state": "default",
                        "req_refs": ["c2", "c99"],
                        "kind": "question",
                        "text": "Is 1 day realistic?",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(cli, "get_config", lambda: config)
    rc = cli.main(["prototype", "ingest-feedback", state.session_id, str(fb_file)])
    assert rc == 0

    out_dir = config.out_dir(state.session_id)
    assert (out_dir / "concept_prototype_feedback_report.json").is_file()
    assert (out_dir / "concept_prototype_feedback_report.md").is_file()
    assert (out_dir / "concept_prototype_open_questions.md").is_file()

    rep = json.loads((out_dir / "concept_prototype_feedback_report.json").read_text(encoding="utf-8"))
    by_req = {g["req_id"]: g for g in rep["by_requirement"]}
    assert by_req["c1"]["claim_field"] == "problem"
    assert by_req["c1"]["claim_status"] == "confirmed"
    assert by_req["c1"]["claim_clipped"] is False
    assert by_req["c1"]["claim_proposed_by"] == "user"
    assert by_req["c2"]["claim_status"] == "inferred"
    assert any("unknown brief claim 'c99'" in w for w in rep["warnings"])

    # Mismatch warning cites concept_prototype_ir.json
    mismatch = ingest_prototype_feedback(
        {
            "ir_sha256": "wrong-sha",
            "items": [{"screen": "home", "element": "hdr", "kind": "change", "text": "Fix"}],
        },
        concept_proto,
        state,
        brief=brief,
    )
    assert any("concept_prototype_ir.json" in w for w in mismatch.report.warnings)

    # Spec feedback leaves optional claim_* fields unset
    spec_res = ingest_prototype_feedback(
        {
            "ir_sha256": prototype_ir_sha256(load_golden_prototype("order_checkout_01")),
            "items": [
                {
                    "screen": "checkout_form",
                    "element": "chk_hdr",
                    "req_refs": ["FR-001"],
                    "kind": "change",
                    "text": "Ok",
                }
            ],
        },
        load_golden_prototype("order_checkout_01"),
        _seed_checkout_session(services),
    )
    assert spec_res.report.by_requirement
    for grp in spec_res.report.by_requirement:
        assert grp.claim_field is None
        assert grp.claim_status is None
        assert grp.claim_clipped is None
        assert grp.claim_proposed_by is None

    # SQLite state_json stays byte-identical
    after_state_json = services.store._conn.execute(
        "SELECT state_json FROM sessions WHERE id = ?", (state.session_id,)
    ).fetchone()[0]
    assert after_state_json == before_state_json

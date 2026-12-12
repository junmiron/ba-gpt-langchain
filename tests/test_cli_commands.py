"""`ba-agent` command behaviour: exit codes, output, and the settings each command actually applies.

Regression: the CLI is a user-facing entry point but had no execution tests at all — only an AST check
that `apply_saved_settings` was referenced. A typo in a subcommand or a swapped return code would ship
unnoticed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from ba_agent.cli import _format_doctor, _format_ladder, main
from ba_agent.config import AppConfig
from ba_agent.runtime import SessionManager
from ba_agent.schemas import LedgerItem, Phase, RunStatus, SummaryDoc
from ba_agent.services import Services
from ba_agent.store import ConsistencyReportRow, seal_act_type
from ba_agent.versioning import VersionRecorder
from conftest import FakeGateway


@pytest.fixture
def cli_env(monkeypatch, tmp_path: Path):
    """Point the CLI at a throwaway project root with a scripted gateway."""
    config = AppConfig()
    config.root = tmp_path
    config.ensure_dirs()
    monkeypatch.setattr("ba_agent.cli.get_config", lambda: config)

    monkeypatch.setattr("ba_agent.services.get_gateway", lambda _config: FakeGateway())
    return config


def _seed_finished_session(config: AppConfig) -> str:
    services = Services.create(config)
    state = services.store.create_session(brief="Claims portal for brokers; today everything is email.")
    state.phase = Phase.DONE
    state.status = RunStatus.DONE
    state.summary = SummaryDoc(
        title="Claims portal", text="A portal for broker claims.", bullets=["Email intake today"]
    )
    state.ledger.append(
        LedgerItem(id="REQ-1", kind="requirement", body="Brokers submit claims through the portal", subject="claims")
    )
    services.store.save_state(state)
    return state.session_id


# --------------------------------------------------------------------------- argument handling


def test_no_subcommand_is_an_error(cli_env):
    with pytest.raises(SystemExit) as exit_code:
        main([])
    assert exit_code.value.code == 2


def test_unknown_subcommand_is_an_error(cli_env):
    with pytest.raises(SystemExit):
        main(["bogus"])


def test_provider_flag_works_after_the_subcommand(cli_env):
    # argparse normally rejects `ba-agent sessions --provider strata`; the shared parent parser allows it.
    main(["sessions", "--provider", "strata"])
    assert cli_env.provider == "strata"
    main(["--provider", "lmstudio", "sessions"])
    assert cli_env.provider == "lmstudio"


# --------------------------------------------------------------------------- sessions


def test_sessions_lists_rows(cli_env, capsys):
    config = cli_env
    services = Services.create(config)
    services.store.create_session(brief="Claims portal for brokers")
    services.store.create_session(brief="Warehouse inventory scan")

    code = main(["sessions"])
    assert code == 0
    printed = capsys.readouterr().out
    assert "Claims portal" in printed
    assert "Warehouse inventory" in printed


def test_sessions_respects_limit(cli_env, capsys):
    config = cli_env
    services = Services.create(config)
    for i in range(5):
        services.store.create_session(brief=f"Project {i}")
    main(["sessions", "--limit", "2"])
    assert len(capsys.readouterr().out.strip().splitlines()) == 2


def test_cli_sessions_honours_a_saved_setting(cli_env, capsys):
    """The CLI must not read a different config than the browser saved."""
    config = cli_env
    services = Services.create(config)
    SessionManager(services).update_run_settings({"interview": {"max_total_questions": 9}})

    fresh = Services.create(config)
    from ba_agent.cli import apply_saved_settings

    apply_saved_settings(fresh)
    assert fresh.config.interview.max_total_questions == 9


# --------------------------------------------------------------------------- export


def test_export_of_unknown_session_returns_2(cli_env, capsys):
    assert main(["export", "does-not-exist"]) == 2
    assert "unknown session" in capsys.readouterr().err


def test_export_rebuilds_deliverables_without_a_model(cli_env, capsys):
    session_id = _seed_finished_session(cli_env)
    code = main(["export", session_id])
    assert code == 0
    printed = capsys.readouterr().out
    assert "functional_specification.md" in printed
    directory = cli_env.session_dir(session_id)
    assert (directory / "functional_specification.md").exists()
    assert (directory / "deliverable.html").exists()


# --------------------------------------------------------------------------- versions


def _seed_versioned_session(config: AppConfig, *, seal: bool = True) -> str:
    """A session with a small recorded timeline: a publish, a review round, and a (sealed) deliver."""
    services = Services.create(config)
    state = services.store.create_session(brief="Claims portal for brokers")
    recorder = VersionRecorder(services.store)
    for boundary, kind, markdown in (
        ("publish", "stored", "# Spec v1\n"),
        ("review_round", "critic_seen", "# Spec v1 (review)\n"),
    ):
        row = recorder.record(state, boundary, kind, markdown)
        assert row is not None
        services.store.save_state_and_version(state, row)
    if seal:
        row = recorder.record(
            state,
            "deliver",
            "shipped",
            "# Spec final\n",
            sealed=True,
            source="human",
            approved_at="2026-12-10T00:00:00.000+00:00",
            notes="ship it",
        )
        assert row is not None
        services.store.save_state_and_version(state, row)
    return state.session_id


def test_versions_renders_the_timeline(cli_env, capsys):
    session_id = _seed_versioned_session(cli_env)
    code = main(["versions", session_id])
    assert code == 0
    printed = capsys.readouterr().out
    # one row per boundary: seq, boundary, kind, bytes, sha256
    assert "publish" in printed and "stored" in printed
    assert "review_round" in printed and "critic_seen" in printed
    assert "deliver" in printed and "shipped" in printed
    # the seal row: source, approved_at and the shipped sha
    assert "source=human" in printed
    assert "2026-12-10T00:00:00.000+00:00" in printed
    # the derived staleness state
    assert "status: current" in printed
    # the timeline is metadata-only: the document body is not here
    assert "# Spec final" not in printed


def test_versions_per_seq_prints_the_document_bytes(cli_env, capsys):
    session_id = _seed_versioned_session(cli_env)
    code = main(["versions", session_id, "--seq", "3"])
    assert code == 0
    printed = capsys.readouterr().out
    # the bytes appear only on an explicit per-seq request
    assert "# Spec final" in printed


def test_versions_of_a_session_without_versions(cli_env, capsys):
    services = Services.create(cli_env)
    session_id = services.store.create_session(brief="Empty timeline").session_id
    code = main(["versions", session_id])
    assert code == 0
    assert "no document versions" in capsys.readouterr().out


def test_versions_of_unknown_session_returns_2(cli_env, capsys):
    assert main(["versions", "does-not-exist"]) == 2
    assert "unknown session" in capsys.readouterr().err


def test_versions_shows_staleness_after_a_rebuild(cli_env, capsys):
    """A post-delivery rebuild with different bytes flips the derived status to stale."""
    session_id = _seed_versioned_session(cli_env)
    services = Services.create(cli_env)
    state = services.store.load_state(session_id)
    assert state is not None
    row = VersionRecorder(services.store).record(state, "post_edit", "rebuilt", "# Spec final, edited\n")
    assert row is not None
    services.store.save_state_and_version(state, row)

    main(["versions", session_id])
    printed = capsys.readouterr().out
    assert "status: stale" in printed


# --------------------------------------------------------------------------- consistency


def _seed_reported_session(config: AppConfig) -> tuple[str, str]:
    """A session with one recorded version row plus one Mode 3 report row attached to it."""
    services = Services.create(config)
    state = services.store.create_session(brief="Claims portal for brokers")
    recorder = VersionRecorder(services.store)
    row = recorder.record(state, "deliver", "shipped", "# Spec final\n")
    assert row is not None
    services.store.save_state_and_version(state, row)
    report_row = ConsistencyReportRow(
        report_id="rep-test-0001",
        mode="post_edit",
        target_sha256=row.sha256,
        base_seq=row.seq,
        base_sha256=row.sha256,
        report_json=json.dumps(
            {
                "report_id": "rep-test-0001",
                "mode": "post_edit",
                "status": "complete",
                "degraded": False,
                "changed_count": 2,
                "changed_section_ids": ["title", "2-functional-requirements"],
                "sections": [],
                "findings": [
                    {
                        "id": "f-0001",
                        "kind": "section_changed",
                        "detector": "deterministic:section_diff",
                        "severity": "info",
                        "audience": "owner",
                        "status": "open",
                        "source_mode": "mode3_post_edit",
                        "statements": [],
                    }
                ],
                "created_at": "2026-12-11T00:00:00.000+00:00",
            }
        ),
        created_at="2026-12-11T00:00:00.000+00:00",
    )
    rebuilt = recorder.record(state, "post_edit", "rebuilt", "# Spec final, edited\n")
    assert rebuilt is not None
    # the report rides the rebuilt row's transaction — exactly how the engine writes it
    services.store.save_state_and_version(state, rebuilt, report_row=report_row)
    return state.session_id, "rep-test-0001"


def test_consistency_show_lists_reports(cli_env, capsys):
    session_id, report_id = _seed_reported_session(cli_env)
    code = main(["consistency", "show", session_id])
    assert code == 0
    printed = capsys.readouterr().out
    # one row per report: id, mode, target/base seq, changed count, findings count, status
    assert report_id[:18] in printed
    assert "post_edit" in printed
    assert "complete" in printed
    # the list is metadata-only: the report body (findings detail) is not here
    assert "section_changed" not in printed


def test_consistency_show_one_prints_the_full_report_read_only(cli_env, capsys):
    """Task 4.1: the per-id form prints the report (findings included) and never mutates state."""
    session_id, report_id = _seed_reported_session(cli_env)
    code = main(["consistency", "show", session_id, report_id])
    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["report_id"] == report_id
    assert parsed["report"]["status"] == "complete"
    assert [f["kind"] for f in parsed["report"]["findings"]] == ["section_changed"]

    # read-only: a second Services over the same root sees the same rows, unchanged
    check = Services.create(cli_env)
    assert len(check.store.list_versions(session_id)) == 2
    assert len(check.store.list_consistency_reports(session_id)) == 1
    assert check.store.get_consistency_report(session_id, report_id) == parsed


def test_consistency_show_of_a_session_without_reports(cli_env, capsys):
    services = Services.create(cli_env)
    session_id = services.store.create_session(brief="No reports here").session_id
    code = main(["consistency", "show", session_id])
    assert code == 0
    assert "no consistency reports" in capsys.readouterr().out


def test_consistency_show_unknown_session_and_report_return_2(cli_env, capsys):
    session_id, _ = _seed_reported_session(cli_env)
    assert main(["consistency", "show", "does-not-exist"]) == 2
    assert "unknown session" in capsys.readouterr().err
    assert main(["consistency", "show", session_id, "does-not-exist"]) == 2
    assert "unknown consistency report" in capsys.readouterr().err


# --------------------------------------------------------------------------- doctor


def test_doctor_reports_an_unreachable_backend_as_failure(cli_env, capsys, monkeypatch):
    config = cli_env
    config.provider = "lmstudio"

    class DeadGateway:
        async def health(self) -> dict:
            return {"reachable": False, "chat_models": [], "embedding_models": [], "default_model": None}

        def _ladder(self, model_id):
            return ["prompt"]

        async def aclose(self) -> None:
            pass

    monkeypatch.setattr("ba_agent.services.get_gateway", lambda _config: DeadGateway())

    code = main(["doctor"])
    captured = capsys.readouterr()
    out = captured.out
    assert code == 1, "doctor must exit non-zero when the backend is down, so CI can gate on it"
    assert "NOT REACHABLE" in out
    assert "BM25 only" in out


def test_doctor_json_flag_emits_machine_readable_output(cli_env, capsys, monkeypatch):
    class LiveGateway:
        async def health(self) -> dict:
            return {
                "reachable": True,
                "chat_models": [{"id": "m1", "state": "loaded", "capabilities": ["tool_use"]}],
                "embedding_models": [],
                "default_model": "m1",
            }

        def _ladder(self, model_id):
            return ["json_schema", "prompt"]

        async def aclose(self) -> None:
            pass

    monkeypatch.setattr("ba_agent.services.get_gateway", lambda _config: LiveGateway())

    assert main(["doctor", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["backend"]["reachable"] is True
    assert report["structured_output"]["m1"] == ["json_schema", "prompt"]
    assert report["pdf"]["engine"]


def test_format_ladder_handles_an_empty_catalogue():
    assert _format_ladder({}) == "(no chat model reported by the backend)"
    assert _format_ladder({"m1": ["json_schema", "prompt"]}) == "m1: json_schema > prompt"


def test_format_doctor_survives_a_missing_pdf_section():
    report = {
        "backend": {
            "provider": "lmstudio",
            "base_url": "http://127.0.0.1:1234/v1",
            "reachable": True,
            "chat_models": 1,
            "loaded": ["m1"],
            "tool_capable": [],
            "default_model": None,
        },
        "embeddings": {"model": None, "available": False, "vector_search_enabled": False},
        "knowledge": {"documents": 0, "chunks": 0, "bm25": True},
        "structured_output": {},
        "paths": {"project_root": ".", "db": "x.db", "outputs": "outputs"},
    }
    text = _format_doctor(report)
    assert "no model reports tool_use" in text
    assert "PDF engine     : none" in text


# --------------------------------------------------------------------------- index


def test_index_ingests_a_directory_and_dedupes_on_rerun(cli_env, capsys):
    """Indexing the same file twice must skip, not duplicate: the hash ledger is the dedupe key."""
    config = cli_env
    docs = config.root / "data"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "notes.md").write_text(
        "# Claims\n\nBrokers submit claims by email. Around 400 per month.", encoding="utf-8"
    )

    assert main(["index"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["directory"]["indexed"] == 1
    assert first["directory"]["scanned"] == 1

    assert main(["index"]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["directory"]["indexed"] == 0
    assert second["directory"]["skipped"] == 1


# --------------------------------------------------------------------------- re-seal


def _seed_re_sealable(config: AppConfig) -> str:
    """A DONE session with a gate seal, a rebuild whose bytes are on disk, and nothing else —
    the exact precondition state the re-seal verb accepts."""
    services = Services.create(config)
    state = services.store.create_session(brief="Claims portal for brokers")
    state.phase = Phase.DONE
    state.status = RunStatus.DONE
    services.store.save_state(state)
    recorder = VersionRecorder(services.store)
    seal = recorder.record(
        state,
        "deliver",
        "shipped",
        "# spec\n",
        sealed=True,
        source="human",
        approved_at="2026-12-10T12:00:00.000+00:00",
        notes="ship it",
    )
    assert seal is not None
    services.store.save_state_and_version(state, seal)
    rebuilt = recorder.record(state, "post_edit", "rebuilt", "# spec v2\n")
    assert rebuilt is not None
    services.store.save_state_and_version(state, rebuilt)
    # bytes, never write_text: Windows CRLF translation would desync the file from the row-8 sha
    (config.out_dir(state.session_id) / "functional_specification.md").write_bytes(b"# spec v2\n")
    return state.session_id


def test_re_seal_verb_seals_the_rebuild_and_prints_the_confirmation(cli_env, capsys):
    session_id = _seed_re_sealable(cli_env)
    assert main(["re-seal", session_id]) == 0
    printed = capsys.readouterr().out
    assert "re-sealed" in printed and "seq=" in printed and "act-record id=" in printed
    assert "status: current" in printed  # the re-seal flipped the stale document current
    services = Services.create(cli_env)
    seal = services.store.current_seal(session_id)
    assert seal is not None and seal_act_type(seal["notes"]) == "re-seal"
    rows = services.store.list_versions(session_id)
    assert rows[-1]["sha256"] == hashlib.sha256(b"# spec v2\n").hexdigest()


def test_re_seal_verb_refusal_exits_3_with_the_code_token(cli_env, capsys):
    """A current document (seal, no rebuild): the primitive refuses matrix row 4, the verb maps
    the refusal to exit 3 with the stable stderr token — refusals stay distinct from usage errors."""
    services = Services.create(cli_env)
    state = services.store.create_session(brief="nothing to re-seal")
    state.phase = Phase.DONE
    services.store.save_state(state)
    recorder = VersionRecorder(services.store)
    seal = recorder.record(
        state,
        "deliver",
        "shipped",
        "# spec\n",
        sealed=True,
        source="human",
        approved_at="2026-12-10T12:00:00.000+00:00",
        notes="ship it",
    )
    assert seal is not None
    services.store.save_state_and_version(state, seal)
    assert main(["re-seal", state.session_id]) == 3
    err = capsys.readouterr().err
    assert err.startswith("re-seal refused (code=no_drift):")


def test_re_seal_verb_unknown_session_exits_2(cli_env, capsys):
    assert main(["re-seal", "does-not-exist"]) == 2
    assert "unknown session" in capsys.readouterr().err


def test_versions_shows_the_re_seal_row_and_the_act_discriminator(cli_env, capsys):
    """Design (j): after a re-seal, `ba versions` shows the re-seal row, the new current seal,
    and the act-type discriminator — the operator-facing surface of the notes payload."""
    session_id = _seed_re_sealable(cli_env)
    assert main(["re-seal", session_id]) == 0
    capsys.readouterr()
    assert main(["versions", session_id]) == 0
    printed = capsys.readouterr().out
    services = Services.create(cli_env)
    seal = services.store.current_seal(session_id)
    assert seal is not None and seal_act_type(seal["notes"]) == "re-seal"
    assert f"seq={seal['seq']}" in printed  # the summary's subject IS the re-seal row
    assert "act=re-seal" in printed  # the summary carries the discriminator
    assert "status: current" in printed  # and the flipped staleness

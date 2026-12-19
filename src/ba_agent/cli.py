"""Command line interface: ``ba-agent serve | doctor | index | sessions | export | versions | re-seal | consistency | prototype``."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import sys
from pathlib import Path

from .config import configure_logging, get_config
from .runtime import SessionManager, apply_stored_model_choices, apply_stored_run_settings


def apply_saved_settings(services) -> None:
    """Overlay what the UI saved onto the config before a CLI command runs.

    Without this, `ba-agent index` chunking or `ba-agent export` diagram settings would use config.yaml
    while the browser was showing different values — the same run, two answers.
    """
    apply_stored_model_choices(services.config, services.store)
    apply_stored_run_settings(services.config, services.store, SessionManager.SETTABLE)


def configure_console() -> None:
    """Windows consoles default to a legacy codepage (cp1252); reports contain →, — and other
    characters that would raise UnicodeEncodeError. Reconfigure to UTF-8 with replacement so the
    CLI never crashes while printing a report. Also used by scripts/ so their logs stay readable."""
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):  # already-wrapped or exotic streams
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


def main(argv: list[str] | None = None) -> int:
    configure_console()
    #: Global flags shared with every subcommand so both `ba-agent --provider strata doctor` and the
    #: far more natural `ba-agent doctor --provider strata` parse. SUPPRESS keeps the subparser from
    #: clobbering a value already parsed at the top level.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--provider", choices=["lmstudio", "strata"], default=argparse.SUPPRESS, help="override config.yaml's provider"
    )
    common.add_argument(
        "--log-level", default=argparse.SUPPRESS, help="console/file log level: DEBUG, INFO, WARNING, ERROR"
    )

    parser = argparse.ArgumentParser(
        prog="ba-agent",
        description="Business Analyst interview agent (LangChain, local model backends)",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="start the web UI and API", parents=[common])
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)

    doctor = sub.add_parser("doctor", help="check LM Studio connectivity, models and knowledge base", parents=[common])
    doctor.add_argument("--json", action="store_true")

    index = sub.add_parser("index", help="ingest the knowledge base (documents + URLs)", parents=[common])
    index.add_argument("--dir", default=None)
    index.add_argument("--url", action="append", default=[], dest="urls")

    sessions = sub.add_parser("sessions", help="list stored sessions", parents=[common])
    sessions.add_argument("--limit", type=int, default=20)

    export = sub.add_parser(
        "export", help="re-assemble deliverables for a session without any model call", parents=[common]
    )
    export.add_argument("session_id")

    versions = sub.add_parser("versions", help="show a session's document version timeline (read-only)")
    versions.add_argument("session_id")
    versions.add_argument("--seq", type=int, default=None, help="print the full markdown bytes of one version seq")

    re_seal = sub.add_parser("re-seal", help="seal the latest rebuild of a finished session (owner act)")
    re_seal.add_argument("session_id")

    consistency = sub.add_parser(
        "consistency", help="show a session's consistency reports (read-only)", parents=[common]
    )
    cons_sub = consistency.add_subparsers(dest="consistency_command", required=True)
    cons_show = cons_sub.add_parser("show", help="list the session's reports, or print one by id")
    cons_show.add_argument("session_id")
    cons_show.add_argument("report_id", nargs="?", default=None, help="print the full report JSON for one report id")

    proto = sub.add_parser("prototype", help="on-demand interactive prototype commands", parents=[common])
    proto_sub = proto.add_subparsers(dest="prototype_command", required=True)
    proto_gen = proto_sub.add_parser(
        "generate", help="generate a self-contained HTML prototype from a persisted session", parents=[common]
    )
    proto_gen.add_argument("session_id")
    proto_gen.add_argument(
        "--source",
        choices=["auto", "spec", "idea_brief"],
        default="auto",
        help="input source: spec (FR/US/KPI), idea_brief (concept prototype), or auto (default)",
    )
    proto_gen.add_argument("--skin", choices=["wireframe", "plain"], default=None)
    proto_gen.add_argument("--lang", default=None, help="session/UI language code (default: from session state or en)")
    proto_gen.add_argument("--review", action="store_true", help="run optional grounded self-review pass")
    proto_gen.add_argument("--no-chromium", action="store_true", help="skip headless Chromium runtime QA")
    proto_ingest = proto_sub.add_parser(
        "ingest-feedback",
        help="validate exported prototype feedback JSON and write reports without mutating SessionState",
        parents=[common],
    )
    proto_ingest.add_argument("session_id")
    proto_ingest.add_argument("feedback_file", help="path to exported *-feedback.json file")
    proto_ingest.add_argument(
        "--source",
        choices=["auto", "spec", "idea_brief"],
        default="auto",
        help="target prototype source kind when resolving default IR file",
    )
    proto_ingest.add_argument("--ir-path", default=None, help="override path to prototype IR JSON")
    proto_ingest.add_argument("--out-dir", default=None, help="override output directory for feedback reports")

    args = parser.parse_args(argv)
    config = get_config()
    configure_logging(config, getattr(args, "log_level", "INFO"))
    if getattr(args, "provider", None):
        config.provider = args.provider

    if args.command == "serve":
        from .server.app import run

        print(f"BA agent (LangChain) → http://{args.host or config.server.host}:{args.port or config.server.port}")
        run(config, host=args.host, port=args.port)
        return 0

    if args.command == "doctor":
        report = asyncio.run(_doctor(config))
        print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else _format_doctor(report))
        return 0 if report["backend"]["reachable"] else 1

    if args.command == "index":
        from .services import Services

        services = Services.create(config)
        apply_saved_settings(services)
        result: dict = {}
        result["corpus"] = asyncio.run(services.knowledge.ensure_pinned_corpus())
        if args.dir or not args.urls:
            result["directory"] = asyncio.run(services.knowledge.index_directory(args.dir))
        if args.urls:
            result["urls"] = asyncio.run(services.knowledge.index_urls(args.urls))
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "sessions":
        from .services import Services

        services = Services.create(config)
        apply_saved_settings(services)
        for row in services.store.list_sessions(limit=args.limit):
            print(
                f"{row['id']}  {row['language']:<3} {row['phase']:<10} {row['status']:<13} "
                f"{row['updated_at']}  {row['title'][:60]}"
            )
        return 0

    if args.command == "export":
        from .export import write_deliverables
        from .services import Services

        services = Services.create(config)
        apply_saved_settings(services)
        state = services.store.load_state(args.session_id)
        if state is None:
            print(f"unknown session {args.session_id}", file=sys.stderr)
            return 2
        written = write_deliverables(services, state)
        for item in written:
            print(f"{item.bytes:>9} bytes  {item.path}")
        return 0

    if args.command == "versions":
        from .services import Services
        from .store import seal_act_type

        services = Services.create(config)
        apply_saved_settings(services)
        store = services.store
        if store.load_state(args.session_id) is None:
            print(f"unknown session {args.session_id}", file=sys.stderr)
            return 2
        if args.seq is not None:
            # Document bytes only on an explicit per-seq request (the metadata-first read contract).
            version = store.get_version(args.session_id, args.seq)
            if version is None:
                print(f"unknown version seq {args.seq}", file=sys.stderr)
                return 2
            print(f"seq {version['seq']}  {version['boundary']}/{version['kind']}  version {version['version_label']}")
            print(f"sha256: {version['sha256']}")
            print(f"bytes:  {version['bytes']}")
            print(f"created_at: {version['created_at']}  sealed: {bool(version['sealed'])}")
            if version["sealed"]:
                print(f"source: {version['source']}  approved_at: {version['approved_at']}")
                print(f"seal_act: {seal_act_type(version['notes'])}")
                print(f"notes:  {version['notes']}")
            print("-" * 72)
            print(version["markdown"])
            return 0
        rows = store.list_versions(args.session_id)
        if not rows:
            print(f"no document versions recorded for {args.session_id}")
            return 0
        print(f"{'seq':>4}  {'boundary':<12} {'kind':<11} {'bytes':>7}  {'act':<10} sha256")
        for r in rows:
            act = seal_act_type(r["notes"]) if int(r["sealed"]) else "-"
            print(f"{r['seq']:>4}  {r['boundary']:<12} {r['kind']:<11} {r['bytes']:>7}  {act:<10} {r['sha256']}")
        seal = store.current_seal(args.session_id)
        if seal is None:
            print("\nseal:   (none — the session never sealed)")
        else:
            print(
                f"\nseal:   seq={seal['seq']} {seal['boundary']}/{seal['kind']} "
                f"source={seal['source']} approved_at={seal['approved_at']} act={seal_act_type(seal['notes'])}"
            )
            print(f"        shipped sha256={seal['sha256']}")
        current = store.document_is_current(args.session_id)
        staleness = "unsealed" if current is None else ("current" if current else "stale")
        print(f"status: {staleness}")
        return 0

    if args.command == "re-seal":
        from .services import Services
        from .store import ReSealRefused

        services = Services.create(config)
        apply_saved_settings(services)
        store = services.store
        state = store.load_state(args.session_id)
        if state is None:
            # The verb convention: an unknown session is a usage error (exit 2), versions shape.
            print(f"unknown session {args.session_id}", file=sys.stderr)
            return 2
        deliverable = services.config.session_dir(args.session_id) / "functional_specification.md"
        try:
            seq, sha256, act_id = store.re_seal(state, deliverable)
        except ReSealRefused as exc:
            # The stable stderr token: ``code=<code>`` is machine-readable for scripting and for
            # the future endpoint's status mapping. Exit 3 keeps refusals distinct from usage
            # errors (the verb convention: unknown session exits 2), cli.py:147-149.
            print(f"re-seal refused (code={exc.code.value}): {exc.detail}", file=sys.stderr)
            return 3
        print(f"re-sealed {args.session_id}: seq={seq} sha256={sha256}")
        print(f"act-record id={act_id}")
        current = store.document_is_current(args.session_id)
        print(f"status: {'current' if current else 'stale'}")
        return 0

    if args.command == "consistency":
        from .services import Services

        services = Services.create(config)
        apply_saved_settings(services)
        store = services.store
        if store.load_state(args.session_id) is None:
            print(f"unknown session {args.session_id}", file=sys.stderr)
            return 2
        if args.report_id is not None:
            # The full report (metadata + parsed JSON incl. findings) only on an explicit per-id request.
            found = store.get_consistency_report(args.session_id, args.report_id)
            if found is None:
                print(f"unknown consistency report {args.report_id}", file=sys.stderr)
                return 2
            print(json.dumps(found, indent=2, ensure_ascii=False))
            return 0
        rows = store.list_consistency_reports(args.session_id)
        if not rows:
            print(f"no consistency reports recorded for {args.session_id}")
            return 0
        print(
            f"{'report_id':<18} {'mode':<10} {'target':>6} {'base':>6} {'changed':>7} {'findings':>8}  {'status':<10} created_at"
        )
        for row in rows:
            payload = row.get("report") or {}
            base_seq = row["base_seq"] if row["base_seq"] is not None else "-"
            print(
                f"{row['report_id'][:18]:<18} {row['mode']:<10} {row['target_seq']:>6} {base_seq!s:>6} "
                f"{payload.get('changed_count', '-')!s:>7} {len(payload.get('findings') or []):>8}  "
                f"{payload.get('status', '-')!s:<10} {row['created_at']}"
            )
        return 0

    if args.command == "prototype" and args.prototype_command == "generate":
        from .prototype_authoring import PrototypeAuthoringError, generate_prototype_for_session
        from .services import Services

        services = Services.create(config)
        apply_saved_settings(services)
        state = services.store.load_state(args.session_id)
        if state is None:
            print(f"unknown session {args.session_id}", file=sys.stderr)
            return 2
        try:
            res = asyncio.run(
                generate_prototype_for_session(
                    services,
                    state,
                    source=args.source,
                    skin=args.skin,
                    language=args.lang,
                    review=True if args.review else None,
                    run_chromium=not args.no_chromium,
                )
            )
        except PrototypeAuthoringError as exc:
            print(f"prototype generation failed: {exc}", file=sys.stderr)
            return 1
        for proto_item in res.written:
            print(f"{proto_item.bytes:>9} bytes  {proto_item.path}")
        print(
            f"coverage={res.coverage.ui_coverage_ratio:.2%} "
            f"(shown={res.coverage.shown_count}, noted={res.coverage.noted_count}, gap={res.coverage.gap_count}) "
            f"lint_ok={res.lint_report.ok} qa_ok={res.qa_report.ok}"
        )
        return 0

    if args.command == "prototype" and args.prototype_command == "ingest-feedback":
        from pydantic import ValidationError

        from .prototype_authoring import PrototypeAuthoringError, load_idea_brief_for_session
        from .prototype_feedback import ingest_prototype_feedback
        from .prototype_ir import Prototype, prototype_ir_sha256
        from .services import Services

        services = Services.create(config)
        apply_saved_settings(services)
        state = services.store.load_state(args.session_id)
        if state is None:
            print(f"unknown session {args.session_id}", file=sys.stderr)
            return 2

        fb_path = Path(args.feedback_file)
        if not fb_path.is_file():
            print(f"feedback file not found: {fb_path}", file=sys.stderr)
            return 1

        session_dir = services.config.session_dir(args.session_id)
        spec_ir_path = session_dir / "prototype_ir.json"
        concept_ir_path = session_dir / "concept_prototype_ir.json"

        if args.ir_path:
            ir_path = Path(args.ir_path)
        elif args.source == "spec":
            ir_path = spec_ir_path
        elif args.source == "idea_brief":
            ir_path = concept_ir_path
        else:
            candidates = [p for p in (spec_ir_path, concept_ir_path) if p.is_file()]
            if not candidates:
                print(
                    f"prototype IR not found in {session_dir} (checked prototype_ir.json and concept_prototype_ir.json)",
                    file=sys.stderr,
                )
                return 1
            if len(candidates) == 1:
                ir_path = candidates[0]
            else:
                try:
                    fb_raw = json.loads(fb_path.read_text(encoding="utf-8"))
                    fb_sha = str(fb_raw.get("ir_sha256") or "").strip() if isinstance(fb_raw, dict) else ""
                except (OSError, ValueError) as exc:
                    print(f"feedback ingestion failed: {exc}", file=sys.stderr)
                    return 1
                matched: list[Path] = []
                for cand in candidates:
                    try:
                        cand_model = Prototype.model_validate_json(cand.read_text(encoding="utf-8"))
                        if fb_sha and prototype_ir_sha256(cand_model) == fb_sha:
                            matched.append(cand)
                    except (OSError, ValueError, ValidationError):
                        continue
                if len(matched) == 1:
                    ir_path = matched[0]
                else:
                    print(
                        "both prototype_ir.json and concept_prototype_ir.json exist and feedback ir_sha256 did not "
                        "uniquely match; pass --source or --ir-path explicitly",
                        file=sys.stderr,
                    )
                    return 1

        if not ir_path.is_file():
            print(f"prototype IR not found: {ir_path}", file=sys.stderr)
            return 1

        out_dir = Path(args.out_dir) if args.out_dir else services.config.out_dir(args.session_id)
        try:
            proto_model = Prototype.model_validate_json(ir_path.read_text(encoding="utf-8"))
            if args.source != "auto" and proto_model.source_kind != args.source:
                print(
                    f"source mismatch: --source {args.source} does not match IR source_kind '{proto_model.source_kind}'",
                    file=sys.stderr,
                )
                return 1
            brief_model = None
            if proto_model.source_kind == "idea_brief":
                try:
                    brief_model = load_idea_brief_for_session(state, session_dir)
                except PrototypeAuthoringError as exc:
                    print(f"WARNING: could not load idea_brief: {exc}", file=sys.stderr)
            ingested = ingest_prototype_feedback(fb_path, proto_model, state, output_dir=out_dir, brief=brief_model)
        except (OSError, ValueError, ValidationError) as exc:
            print(f"feedback ingestion failed: {exc}", file=sys.stderr)
            return 1

        for warn in ingested.report.warnings:
            print(f"WARNING: {warn}", file=sys.stderr)
        for fb_item in ingested.written:
            print(f"{fb_item.bytes:>9} bytes  {fb_item.path}")
        print(
            f"items={ingested.report.total_items} "
            f"open_questions={len(ingested.report.open_questions)} "
            f"ir_sha256_match={ingested.report.ir_sha256_match}"
        )
        return 0

    return 1


async def _doctor(config) -> dict:
    from .artifacts import pdf_engine
    from .artifacts.typst import find_typst
    from .services import Services

    services = Services.create(config)
    apply_saved_settings(services)
    health = await services.gateway.health()
    knowledge = services.knowledge.status()
    models = list(health["chat_models"])
    loaded = [m["id"] for m in models if m.get("state") == "loaded"]
    # A server that does not report capabilities (Strata) is not a server that cannot do tool
    # calling — say "not reported" rather than "no model can".
    tool_capable = [m["id"] for m in models if "tool_use" in (m.get("capabilities") or [])]
    unreported = [m["id"] for m in models if not m.get("capabilities_known")]
    # The catalogue does not say whether these models can call tools, so prove it with one small call.
    probe = getattr(services.gateway, "probe_tools", None)
    if callable(probe):
        for model_id in unreported:
            if await probe(model_id):
                tool_capable.append(model_id)
    return {
        "backend": {
            "provider": config.provider,
            "base_url": config.active_profile.base_url,
            "reachable": health["reachable"],
            "chat_models": len(models),
            "loaded": loaded,
            "tool_capable": tool_capable,
            "tool_capability_unreported": unreported,
            "default_model": health.get("default_model"),
        },
        "embeddings": {
            "model": knowledge["embedding_model"],
            "available": bool(health["embedding_models"]),
            "vector_search_enabled": knowledge["vector_search"],
        },
        "knowledge": {
            "documents": len(knowledge["documents"]),
            "chunks": knowledge["chunks"],
            "bm25": knowledge["bm25"],
        },
        # Which rung each available model would actually walk. A quantised local model that fails
        # json_schema silently costs a full request timeout on every structured call, so the ladder
        # is worth printing even for models that are not loaded yet.
        "structured_output": {model_id: services.gateway._ladder(model_id) for model_id in [m["id"] for m in models]},
        "pdf": {
            "engine": pdf_engine(),
            "typst_binary": find_typst(),
        },
        "paths": {
            "project_root": str(config.root),
            "db": str(config.db_path),
            "outputs": str(config.root / config.paths.outputs_dir),
        },
    }


def _format_ladder(ladder: dict[str, list[str]]) -> str:
    if not ladder:
        return "(no chat model reported by the backend)"
    return "; ".join(f"{model}: {' > '.join(rungs)}" for model, rungs in ladder.items())


def _format_doctor(report: dict) -> str:
    lm = report["backend"]
    lines = [
        f"Backend        : {'reachable' if lm['reachable'] else 'NOT REACHABLE'} ({lm['provider']}) at {lm['base_url']}",
        f"Chat models    : {lm['chat_models']} available, loaded: {', '.join(lm['loaded']) or 'none'}",
        f"Tool calling   : {', '.join(lm['tool_capable']) or 'no model reports tool_use (fine — the workflow does not need it)'}",
        f"Default model  : {lm['default_model'] or '(unset — first loaded chat model will be used)'}",
        f"Embeddings     : {report['embeddings']['model']} "
        f"({'available' if report['embeddings']['available'] else 'not served by the backend'}) → "
        f"vector search {'on' if report['embeddings']['vector_search_enabled'] else 'off (BM25 only)'}",
        f"Knowledge base : {report['knowledge']['documents']} document(s), {report['knowledge']['chunks']} chunk(s)",
        f"PDF engine     : {(pdf := report.get('pdf') or {}).get('engine', 'none')}"
        + (f" (typst binary: {pdf['typst_binary']})" if pdf.get("typst_binary") else ""),
        f"Rung ladder    : {_format_ladder(report.get('structured_output') or {})}",
        f"Database       : {report['paths']['db']}",
    ]
    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

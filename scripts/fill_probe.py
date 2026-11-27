#!/usr/bin/env python
"""Fill probe: does the confirmation pass actually close TBDs on a real finished session?

openspec change ``add-reviewer-confirmation-session``, task 5.1 — the hard gate that decides
whether the benchmark arms (Group 6) may run or the elimination-at-source follow-up is required
instead. It copies run ``ba-20261126-191505-26f6bf`` (run B) state into a scratch root, rewinds
the session to the review close, enters the confirmation pass with tiny caps, injects one
fabricated concrete answer per seeded question, runs the single bounded remediation pass, and
diffs the canonical counters (the product's own ``_TBD_RE`` over the assembled spec and per
section — the same grammar ``scripts/gap_counters.py`` uses).

PRE-REGISTERED VERDICT CRITERION (fixed before the first live run — do not edit after numbers
exist): a seeded question is *targeted* when its register row names a section that held at least
one TBD at entry; it counts as *closed* when that section's TBD count is strictly lower after the
remediation pass. ``targeted_closed / targeted_answered >= 0.80`` ⇒ PASS ⇒ Group 6 proceeds.
Below that ⇒ FAIL ⇒ the elimination-at-source follow-up is required instead. Sibling survival
under the dedup guard and item→row traceability are reported, never gating.

Usage (live):
    .venv/Scripts/python.exe scripts/fill_probe.py --provider-url http://127.0.0.1:8080/v1 \
        --model "Qwen3.8-Flash-Next NVIDIA-NVFP4" --questions 5 --cycles 1 --deadline 25
Usage (mechanism check, no model calls):
    .venv/Scripts/python.exe scripts/fill_probe.py --offline
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from ba_agent.config import load_config  # noqa: E402
from ba_agent.schemas import (  # noqa: E402
    AwaitKind,
    Phase,
    RunStatus,
)
from ba_agent.services import Services  # noqa: E402
from ba_agent.spec import _TBD_RE, LLM_SECTIONS, assemble_spec, render_open_questions  # noqa: E402
from ba_agent.workflow import WorkflowEngine  # noqa: E402

DEFAULT_SOURCE_DB = Path.home() / "AppData/Local/hermes/profiles/dev-lean/cache/scratch/live_state_on_b/ba_agent.db"
RUN_B = "ba-20261126-191505-26f6bf"

# One concrete block, worded per row so has_similar() cannot fold the answers together.
CONCRETE = (
    "Agreed with the sponsor on 27 Nov 2026: peak volume 400 claims/month with a 600 winter peak; "
    "p95 response under 2 s at 200 concurrent brokers; availability 99.5% monthly; RTO 4 h and RPO 24 h; "
    "record retention 7 years; SSO via Entra ID with MFA enforced; no further regulatory constraints beyond GDPR."
)


def fabricated_answer(row_body: str) -> str:
    return f"Confirmed for “{row_body.strip().rstrip('.')}”: {CONCRETE}"


def tbd_by_section(state: Any) -> dict[str, int]:
    return {sid: len(_TBD_RE.findall(md or "")) for sid, md in state.sections.items()}


def drive(engine: WorkflowEngine, state: Any, answers: list[dict[str, Any]], cap_s: float) -> list[str]:
    """Advance to completion, answering every surfaced question with its injected reply."""

    events: list[str] = []

    async def emit(event_type: Any, payload: dict | None = None) -> None:
        p = payload or {}
        events.append(f"{event_type}:{p.get('status') or p.get('question') or p.get('message') or p.get('id') or ''}")

    async def go() -> None:
        started = time.monotonic()
        for _ in range(300):
            if state.phase in (Phase.DONE, Phase.DIAGRAM) or state.status is RunStatus.ERROR:
                break
            if time.monotonic() - started > cap_s:
                events.append("PROBE_WALLCLOCK_EXCEEDED")
                break
            if state.awaiting is AwaitKind.ANSWER:
                question = state.current_question
                if question is None:
                    break
                text = question.text or ""
                answers.append({"asked_text": text})
                reply = REPLY_BY_TEXT.get(text, fabricated_answer(text))
                await engine.submit_answer(state, question.id, answer=reply, emit=emit)
            elif state.awaiting is AwaitKind.APPROVAL:
                await engine.set_approval(state, True, "", emit=emit)
            else:
                await engine.advance(state, emit=emit)

    asyncio.run(go())
    return events


REPLY_BY_TEXT: dict[str, str] = {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "fill probe")
    parser.add_argument("--source-db", type=Path, default=DEFAULT_SOURCE_DB)
    parser.add_argument("--session", default=RUN_B)
    parser.add_argument("--root", type=Path, default=None, help="scratch root (default: temp under %TEMP%)")
    parser.add_argument("--questions", type=int, default=5)
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--deadline", type=float, default=25.0, help="confirmation wall-clock minutes")
    parser.add_argument("--probe-deadline", type=float, default=45.0, help="hard drive-loop cap, minutes")
    parser.add_argument("--provider-url", default="http://127.0.0.1:8080/v1")
    parser.add_argument("--model", default="Qwen3.8-Flash-Next NVIDIA-NVFP4")
    parser.add_argument("--offline", action="store_true", help="FakeGateway mechanism check, no model calls")
    args = parser.parse_args(argv)

    import tempfile

    root = args.root or Path(tempfile.mkdtemp(prefix="ba_fill_probe_"))
    state_dir = root / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    db = state_dir / "ba_agent.db"
    if not db.exists():
        src = sqlite3.connect(args.source_db)
        dst = sqlite3.connect(db)
        src.backup(dst)
        src.close()
        dst.close()
        print(f"copied state db -> {db}")
    prompts = root / "prompts"
    if not prompts.exists() and (ROOT / "prompts").exists():
        import shutil

        shutil.copytree(ROOT / "prompts", prompts)

    cfg = load_config(None)
    cfg.root = root
    cfg.provider = "strata"
    cfg.strata.base_url = args.provider_url
    cfg.strata.default_model = args.model
    cfg.strata.embedding_model = None
    cfg.review.confirmation_session = True
    cfg.review.confirmation_max_questions = args.questions
    cfg.review.confirmation_max_draft_cycles = args.cycles
    cfg.review.confirmation_deadline_minutes = args.deadline

    if args.offline:
        # The gateway must be the fake BEFORE Services.create: the engine's fail-fast
        # resolve_model() consults the service's gateway, so a post-hoc swap never binds.
        sys.path.insert(0, str(ROOT / "tests"))
        import conftest as cf
        from ba_agent.knowledge import KnowledgeService
        from ba_agent.store import Store
        from ba_agent.tools.sandbox import get_sandbox

        store = Store(cfg.db_path)
        fake = cf.FakeGateway()
        services = Services(
            config=cfg,
            store=store,
            gateway=fake,
            knowledge=KnowledgeService(store, fake, cfg),
            sandbox=get_sandbox(cfg),
        )
    else:
        services = Services.create(cfg)
    engine = WorkflowEngine(services)

    state = services.store.load_state(args.session)
    if state is None:
        print(f"FATAL: session {args.session} did not load from {db}", file=sys.stderr)
        return 2

    spec_before = assemble_spec(state)
    tbd_before_sections = tbd_by_section(state)
    tbd_before_total = len(_TBD_RE.findall(spec_before))
    open_rows = [e for e in state.ledger if e.kind == "open_question" and e.status == "open"]

    # Deterministic seeding order: ledger order, capped. Targets: the TBD-heaviest LLM sections,
    # assigned round-robin, so the remediation pass has real TBD text to replace.
    seeded_rows = open_rows[: args.questions]
    heavy = sorted(
        [section.id for section in LLM_SECTIONS],
        key=lambda sid: (-tbd_before_sections.get(sid, 0), sid),
    )
    heavy = [sid for sid in heavy if tbd_before_sections.get(sid, 0) > 0]
    for index, row in enumerate(seeded_rows):
        row.target = heavy[index % len(heavy)] if heavy else ""
        REPLY_BY_TEXT[row.body or row.title] = fabricated_answer(row.body or row.title)

    state.phase = Phase.REVIEW
    state.status = RunStatus.RUNNING
    state.awaiting = AwaitKind.NONE
    state.confirmation = None
    # Run B was driven with --simulate-stakeholder: its pinned state still carries the human
    # override, and the engine's auto-simulation would answer before the probe injects replies.
    state.model_overrides = {k: v for k, v in (state.model_overrides or {}).items() if k != "human"}
    services.store.save_state(state)

    print(
        f"entry: open_rows={len(open_rows)} seeded={len(seeded_rows)} targets={sorted({r.target for r in seeded_rows})} "
        f"tbd_total={tbd_before_total} tbd_sections={ {k: v for k, v in tbd_before_sections.items() if v} }"
    )

    answers: list[dict[str, Any]] = []
    events = drive(engine, state, answers, args.probe_deadline * 60.0)

    conf = state.confirmation
    spec_after = assemble_spec(state)
    tbd_after_sections = tbd_by_section(state)
    tbd_after_total = len(_TBD_RE.findall(spec_after))

    per_row: list[dict[str, Any]] = []
    for row in seeded_rows:
        sid = row.target
        before = tbd_before_sections.get(sid, 0) if sid else 0
        after = tbd_after_sections.get(sid, 0) if sid else 0
        per_row.append(
            {
                "row_id": row.id,
                "body": (row.body or row.title)[:120],
                "target": sid,
                "row_status": row.status,
                "tbd_in_target_before": before,
                "tbd_in_target_after": after,
                "targeted": bool(sid) and before > 0,
                "closed": bool(sid) and before > 0 and after < before,
            }
        )
    targeted = [r for r in per_row if r["targeted"]]
    closed = [r for r in targeted if r["closed"]]
    ratio = (len(closed) / len(targeted)) if targeted else None
    verdict = "PASS" if ratio is not None and ratio >= 0.80 else "FAIL"

    rendered = render_open_questions(state)
    traceability = {
        "answered_rows": sum(1 for e in state.ledger if e.kind == "open_question" and e.status == "answered"),
        "answered_body_leaked_into_open_questions": any(
            (r["body"][:60] in rendered) for r in per_row if r["row_status"] == "answered"
        ),
        "rendered_items_with_register_id": sum(1 for line in rendered.splitlines() if ": " in line and "OPEN-" in line),
    }
    siblings = sum(
        1 for i, a in enumerate(seeded_rows) for b in seeded_rows[i + 1 :] if (a.body or "")[:32] == (b.body or "")[:32]
    )

    out = {
        "probe": "fill_probe",
        "change": "add-reviewer-confirmation-session",
        "ran_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "session": args.session,
        "mode": "offline-mechanism" if args.offline else "live",
        "model": None if args.offline else args.model,
        "provider_url": None if args.offline else args.provider_url,
        "question_cap": args.questions,
        "cycle_cap": args.cycles,
        "deadline_minutes": args.deadline,
        "confirmation": conf.model_dump() if conf else None,
        "close_cause": conf.close_cause if conf else None,
        "tbd_total_before": tbd_before_total,
        "tbd_total_after": tbd_after_total,
        "tbd_before_by_section": {k: v for k, v in tbd_before_sections.items() if v},
        "tbd_after_by_section": {k: v for k, v in tbd_after_sections.items() if v},
        "per_row": per_row,
        "targeted": len(targeted),
        "targeted_closed": len(closed),
        "targeted_closed_ratio": ratio,
        "criterion": "targeted_closed / targeted_answered >= 0.80 (pre-registered, this docstring)",
        "verdict": verdict if not args.offline else f"MECHANISM-OK (offline; gating verdict is live-only) {verdict}",
        "sibling_duplicate_pairs_seeded": siblings,
        "traceability": traceability,
        "event_tail": events[-25:],
    }
    out_path = root / "fill_probe_verdict.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {
                k: out[k]
                for k in (
                    "close_cause",
                    "targeted",
                    "targeted_closed",
                    "targeted_closed_ratio",
                    "tbd_total_before",
                    "tbd_total_after",
                    "verdict",
                )
            },
            indent=2,
        )
    )
    print(f"verdict written: {out_path}")
    return 0 if not args.offline and verdict == "PASS" else (0 if args.offline else 1)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Baseline of the current engine: run a fixed sample brief through it and record the numbers
every later "is it better?" claim has to be measured against.

The sample is the same project as the AutoGen v1 demo (WashLoop, a laundry-shop service app),
so the two engines are compared on identical input::

    python scripts/baseline_sample.py                 # deterministic, no model, no GPU
    python scripts/baseline_sample.py --mode live     # real gateway from config.yaml
    python scripts/baseline_sample.py --transcript    # transcript-driven elicitation too

Writes:
    docs/baseline/baseline_metrics.json   machine-readable metrics
    docs/baseline/00-baseline.md          the table a human reads
Exit code 0 when the run completed and the metrics were written.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from ba_agent.artifacts import pdf_engine  # noqa: E402
from ba_agent.artifacts.qa import audit_pdf  # noqa: E402
from ba_agent.artifacts.typst import find_typst  # noqa: E402
from ba_agent.config import AppConfig  # noqa: E402
from ba_agent.knowledge import KnowledgeService  # noqa: E402
from ba_agent.runtime import SessionManager  # noqa: E402
from ba_agent.services import Services  # noqa: E402

# Same brief the AutoGen v1 sample used (TFM_BA_GPT/demo/goal.md), word for word.
GOAL = (
    'I want to launch "WashLoop", a laundry service shop app. The shop collects laundry from customers '
    "(same-day or next-day pickup), washes, folds, dry-cleans and irons it, and customers collect at the "
    "shop - home return delivery is out of scope for v1. We need a full functional specification: the "
    "end-to-end process flow, use cases, functional and non-functional requirements, roles, glossary, "
    "integrations (Stripe, Apple/Google Pay, Twilio SMS/email, our POS API for inventory and pricing), "
    "KPIs and a process diagram. Native iOS and Android apps plus a lightweight web admin portal. "
    "Budget is $15k-$18k over 12 weeks, around 200 active customers per week."
)

# A discovery transcript for the same project, so transcript-mode elicitation is measured too.
TRANSCRIPT = """
# Discovery call with the WashLoop owner — 2026-11-10

## Product overview
WashLoop is a shop-side laundry service app. Customers book a collection or drop off at the shop,
the shop processes the order (wash, fold, dry-clean, iron), and the customer collects at the shop.
Home return delivery is explicitly out of scope for v1.

## Scope and flow
In scope: booking, collection windows, check-in and item/weight recording, price confirmation,
processing status, ready-for-collection notice, payment, receipts, order close.
Out of scope: home return delivery, courier fleet management, multi-branch roll-out.
Flow: book -> confirm collection window -> collect -> check in and record items/weight ->
confirm final price -> process -> ready-for-collection notice -> customer collects -> close order.

## Actors and volumes
Roles: customer, shop staff, admin. Around 200 active customers per week, 35-40 orders per day,
peak on Monday. 12% of orders get an exception (missing item, stain, weight dispute).

## Integrations
Stripe and Apple/Google Pay for payment. Twilio for SMS and email notifications. The shop's existing
POS API for inventory and pricing; it is REST, documented, and rate-limited to 60 requests per minute.

## Constraints and KPIs
Budget $15k-$18k over 12 weeks. Native iOS and Android apps plus a lightweight web admin portal.
KPIs: order turnaround (target same day), exception rate, payment success rate, notification delivery
rate. GDPR applies: customer contact data stays in the EU.
"""

# Canned stakeholder answers so the run is reproducible without a human at the keyboard.
ANSWER = (
    "Same-day for drop-off, next-day for collection. Payment by card at booking, receipt by email. "
    "Roughly 200 customers a week, 35-40 orders a day, peak Monday. Staff use a tablet at the counter. "
    "POS API is REST and documented. Notifications by SMS and email. No home delivery in v1."
)

DELIVERABLES = {
    "functional_specification.md",
    "functional_specification.pdf",
    "deliverable.html",
    "requirements_summary.md",
    "interview.jsonl",
    "metadata.json",
}


def git_sha() -> str:
    proc = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT)
    return proc.stdout.strip() or "unknown"


def collect_diagrams(directory: Path) -> list[dict]:
    diagrams = []
    for svg_path in sorted(directory.glob("*.svg")):
        mmd_path = directory / (svg_path.stem + ".mmd")
        diagrams.append(
            {
                "title": svg_path.stem,
                "code": mmd_path.read_text(encoding="utf-8") if mmd_path.exists() else "",
                "svg": svg_path.read_text(encoding="utf-8"),
            }
        )
    return diagrams


def drive(manager: SessionManager, session_id: str, *, deadline_seconds: float = 1800.0) -> dict:
    """Advance a session the way the UI does: answer, approve, repeat, until it is done or out of time.

    The engine runs each step in a background task, so the driver awaits that task rather than
    polling. A polling loop that exits while the task is still running makes `asyncio.run` cancel
    it at the end of the loop, which leaves the session status `cancelled` and no output folder.
    """

    async def loop() -> dict:
        deadline = time.perf_counter() + deadline_seconds
        while time.perf_counter() < deadline:
            state = manager.get_state(session_id)
            if state is None or state.phase.value == "done" or state.status.value == "error":
                break
            if state.awaiting.value == "answer" and state.current_question:
                await manager.answer(session_id, state.current_question.id, answer=ANSWER)
            elif state.awaiting.value == "approval":
                await manager.approve(session_id, True)
            else:
                await manager.schedule(session_id, "advance")
            # Every command above only queues a background task. Await it: re-reading the state while the
            # task is still running makes the next command hit the "busy" guard and the loop spins until
            # the deadline.
            runtime = manager.runtimes.get(session_id)
            if runtime and runtime.task:
                try:
                    await runtime.task
                except asyncio.CancelledError:
                    break
        else:
            await manager.cancel(session_id)
        final = manager.get_state(session_id)
        return final.model_dump() if final else {}

    return asyncio.run(loop())


def count_events(store, session_id: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for event in store.get_events(session_id):
        counts[event["type"]] = counts.get(event["type"], 0) + 1
    return counts


def measure_run(
    manager: SessionManager,
    gateway,
    label: str,
    *,
    brief: str = "",
    transcript: str = "",
    deadline_seconds: float = 1800.0,
) -> dict:
    state = manager.services.store.create_session(brief=brief, transcript=transcript)
    session_id = state.session_id
    started = time.perf_counter()
    final = drive(manager, session_id, deadline_seconds=deadline_seconds)
    wall = time.perf_counter() - started
    directory = manager.services.config.session_dir(session_id)

    files = (
        {path.name: path.stat().st_size for path in directory.iterdir() if path.is_file()} if directory.exists() else {}
    )
    missing = sorted(DELIVERABLES - set(files))
    spec = (
        (directory / "functional_specification.md").read_text(encoding="utf-8")
        if "functional_specification.md" in files
        else ""
    )
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8")) if "metadata.json" in files else {}

    diagrams = collect_diagrams(directory)
    pages = 0
    if "functional_specification.pdf" in files:
        report = audit_pdf(directory / "functional_specification.pdf", spec, diagrams)
        pages = report["checks"]["pages"]

    ledger = final.get("ledger", [])
    kinds: dict[str, int] = {}
    for item in ledger:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1

    usage = getattr(gateway, "usage", {}) or {}
    prompt_chars = usage.get("prompt_chars", 0)
    completion_chars = usage.get("completion_chars", 0)

    return {
        "label": label,
        "session_id": session_id,
        "wall_seconds": round(wall, 2),
        "model_calls": usage.get("calls", 0),
        "model_failures": usage.get("failures", 0),
        "model_seconds": round(getattr(gateway, "total_model_ms", 0) / 1000, 2),
        "prompt_chars": prompt_chars,
        "completion_chars": completion_chars,
        "total_chars": prompt_chars + completion_chars,
        "estimated_tokens": round((prompt_chars + completion_chars) / 4),
        "events": count_events(manager.services.store, session_id),
        "questions": count_events(manager.services.store, session_id).get("question", 0),
        "answers": count_events(manager.services.store, session_id).get("answer", 0),
        "approvals": count_events(manager.services.store, session_id).get("approval", 0),
        "ledger": kinds,
        "total_ledger_items": len(ledger),
        "spec_chars": len(spec),
        "pdf_pages": pages,
        "diagrams": len(diagrams),
        "deliverables": sorted(files),
        "deliverable_bytes": sum(files.values()),
        "missing_deliverables": missing,
        "phase_metrics": metadata.get("phase_metrics", {}),
        "qa_ok": metadata.get("qa", {}).get("ok"),
        "phase": final.get("phase"),
        "status": final.get("status"),
    }


def markdown(runs: list[dict], mode: str, engine: str) -> str:
    lines = [
        "# Engine baseline — the current engine on a fixed sample",
        "",
        f"Measured {datetime.now(UTC).isoformat(timespec='seconds')} on commit `{git_sha()}`.",
        "",
        "Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo "
        "(`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.",
        "",
        f"Mode: `{mode}`. PDF engine: `{engine}`. No human at the keyboard: stakeholder answers are canned.",
        "",
        "| Measure | " + " | ".join(run["label"] for run in runs) + " |",
        "|---|" + "---|" * len(runs),
    ]
    rows = [
        ("Wall time (s)", "wall_seconds"),
        ("Model calls", "model_calls"),
        ("Model time (s)", "model_seconds"),
        ("Prompt chars", "prompt_chars"),
        ("Completion chars", "completion_chars"),
        ("Total chars", "total_chars"),
        ("Est. tokens (chars/4)", "estimated_tokens"),
        ("Questions asked", "questions"),
        ("Answers recorded", "answers"),
        ("Approvals", "approvals"),
        ("Requirements", None),
        ("Facts", None),
        ("Risks", None),
        ("Assumptions", None),
        ("Ledger items total", "total_ledger_items"),
        ("Spec size (chars)", "spec_chars"),
        ("PDF pages", "pdf_pages"),
        ("Diagrams", "diagrams"),
        ("Deliverable bytes", "deliverable_bytes"),
        ("QA verdict", "qa_ok"),
    ]
    for name, key in rows:
        if key is None:
            kind = name.lower().rstrip("s")
            cells = [str(run["ledger"].get(kind, 0)) for run in runs]
        else:
            cells = [str(run[key]) for run in runs]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")

    lines += ["", "## Where the time went", ""]
    for run in runs:
        lines.append(f"**{run['label']}**")
        for phase, metrics in run["phase_metrics"].items():
            lines.append(
                f"- {phase}: {metrics.get('steps', 0)} steps, {metrics.get('calls', 0)} model calls, "
                f"{metrics.get('model_seconds', 0):.1f} s model, {metrics.get('wall_seconds', 0):.1f} s wall"
            )
        lines.append("")

    lines += [
        "## Reference: the AutoGen v1 sample on the same brief",
        "",
        "From `TFM_BA_GPT/examples/sample_session/replay/meta.json` (session `sess-demo-washloop`, 2026-11-08):",
        "2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers, 2 status updates, 1 completion.",
        "Model-call counts and token usage were not recorded by v1, so those columns have no v1 baseline.",
        "",
        "## How to read this",
        "",
        "Offline numbers measure **structure** (how many steps, calls and artefacts the engine produces) not",
        "model speed — `FakeGateway` returns instantly. They are the right regression baseline for orchestration",
        "changes. Run `--mode live` against the provider you intend to ship with when you need latency figures.",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("offline", "live"),
        default="offline",
        help="offline uses FakeGateway; live uses config.yaml providers",
    )
    parser.add_argument(
        "--transcript", action="store_true", help="also run transcript-driven elicitation on the same project"
    )
    parser.add_argument("--out", default="docs/baseline", help="directory for the baseline files")
    parser.add_argument(
        "--keep",
        action="store_true",
        help="keep session output in .scratch/reports/e2e/baseline instead of a temp dir",
    )
    parser.add_argument("--deadline-minutes", type=float, default=30.0, help="per-run cap; live runs need one")
    parser.add_argument(
        "--root",
        default=".scratch/reports/e2e/baseline",
        help="session state/output directory; use a distinct one per run so runs do not share a SQLite file",
    )
    args = parser.parse_args()

    if args.keep:
        root = ROOT / args.root
        root.mkdir(parents=True, exist_ok=True)
    else:
        root = Path(tempfile.mkdtemp(prefix="ba_baseline_"))
    config = AppConfig(root=root)
    services = Services.create(config)
    if args.mode == "offline":
        from conftest import FakeGateway

        services.gateway = FakeGateway()
        services.knowledge = KnowledgeService(services.store, services.gateway, config)
    manager = SessionManager(services)

    deadline = args.deadline_minutes * 60
    runs = [measure_run(manager, services.gateway, "brief mode", brief=GOAL, deadline_seconds=deadline)]
    if args.transcript:
        runs.append(
            measure_run(manager, services.gateway, "transcript mode", transcript=TRANSCRIPT, deadline_seconds=deadline)
        )

    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": args.mode,
        "pdf_engine": pdf_engine(),
        "typst_available": bool(find_typst()),
        "sample_goal": GOAL,
        "runs": runs,
        "reference_v1": {
            "session_id": "sess-demo-washloop",
            "wall_duration_s": 2696,
            "event_count": 115,
            "agent_messages": 93,
            "stakeholder_answers": 18,
            "source": "TFM_BA_GPT/examples/sample_session/replay/meta.json",
        },
    }

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "baseline_metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (out_dir / "00-baseline.md").write_text(markdown(runs, args.mode, pdf_engine()), encoding="utf-8")

    for run in runs:
        print(
            f"{run['label']}: {run['wall_seconds']}s wall, {run['model_calls']} calls, "
            f"{run['questions']} questions, {run['total_ledger_items']} ledger items, "
            f"{run['pdf_pages']} PDF pages, {run['diagrams']} diagrams, QA ok={run['qa_ok']}"
        )
    print(f"metrics: {out_dir / 'baseline_metrics.json'}")
    print(f"report:  {out_dir / '00-baseline.md'}")
    if args.keep:
        print(f"outputs kept: {root}")
    return 0 if all(r["phase"] == "done" and not r["missing_deliverables"] for r in runs) else 1


if __name__ == "__main__":
    sys.exit(main())

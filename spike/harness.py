#!/usr/bin/env python3
"""RS1 baseline spike harness — drives the CURRENT direct interview (no refiner)
against one synthetic idea with hidden ground truth, per spike/DECISION_RULE.md.

Scratch tooling for the idea-refiner spike; it changes no product code. The product
engine comes from the main checkout's editable install (same commit as the worktree
base); this worktree holds the spike assets only.

What one run does:
  1. Preflight: BA_CONFIG unset, ideas/personas parse, every ground-truth fact appears
     verbatim in the persona file, the model lane serves the exact model id, the run
     directory is clean.
  2. Stage prompts: copy the repo prompt set into the run directory and overwrite
     human.md.j2 with the limited-knowledge persona (no repo file is modified).
  3. Build config in memory: repo config.yaml loaded, then provider/strata/paths
     overridden to the run directory (absolute). config.yaml itself is never touched
     (owner D4). setup_logging sends the product log into the run directory.
  4. Create the session with model_overrides {"default": id, "human": id} — the
     driver's simulation recipe (scripts/e2e_lmstudio.py:479-499).
  5. Loop engine.advance() until the phase leaves INTAKE/INTERVIEW, the wall deadline,
     the step cap or the stall guard. Snapshot at the interview_handoff event
     (end of the interview phase, before CLARIFY gap rounds); fallback snapshot at
     loop exit, recorded as such.
  6. Measure per DECISION_RULE.md sections 4-5: deterministic fact matching first,
     labelled Qwen judge where needed, persona_invented vs system_invented separated,
     leak check against brief/known_facts/assumptions/subjects/seed.
  7. Write artifacts: run.json, events.jsonl, interview.jsonl, ledger.json, plan.json,
     metrics.json, leak_check.json, match_report.md, judge_calls.jsonl.

Usage:
  D:/Code/Ba_gpt/Ba_langchain/.venv/Scripts/python.exe harness.py \
      --idea vague-1 --rep 1 [--calibration] [--dry-run] [--no-judge] [--force]

Exit codes: 0 ok, 2 engine failure (partial artifacts kept), 3 preflight failure.
"""
from __future__ import annotations

# --- lane env defaults BEFORE anything loads config ---------------------------
import os

os.environ.setdefault("STRATA_BASE_URL", "http://127.0.0.1:8080/v1")
os.environ.setdefault("STRATA_MODEL", "Qwen4-35B-A3B")
os.environ.setdefault("STRATA_REQUEST_TIMEOUT_S", "300")
os.environ.setdefault("BA_PROVIDER", "strata")

import argparse  # noqa: E402
import asyncio  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any, Literal  # noqa: E402

from pydantic import BaseModel  # noqa: E402

SPIKE_DIR = Path(__file__).resolve().parent  # <worktree>/spike
WORKTREE = SPIKE_DIR.parent
RUNS_DEFAULT = WORKTREE.parent / "rs1-runs"  # outside the worktree tree
IDEAS_JSON = SPIKE_DIR / "ideas.json"
PERSONAS_DIR = SPIKE_DIR / "personas"
PROMPTS_SRC = WORKTREE / "prompts"

SKIP_EVENT_KINDS = {"token", "reasoning"}  # counted, not stored

# --- deterministic matching (DECISION_RULE.md section 5) ----------------------
STOPWORDS = frozenset(
    """a an and are as at be been being by can could did do does doesn't don't during each
    either else even every few for from further had has hasnt havent having he her here hers
    herself him himself his how i if in into is it its itself just ll may might more most must
    my myself no nor not of off on once only or other our ours ourselves out over own per re
    s same she should so some such than that the their theirs them themselves then there these
    they this those through to too under until up via was wasn't we were weren't what when
    where whether which while who whom why will with within won't would you your yours yourself
    y'all""".split()
)

ABSTAIN_RE = re.compile(
    r"(?i)\b(don't know|do not know|not sure|never decided|no idea|have no idea|not aware|"
    r"cannot say|can't say|don't really|didn't decide|have not decided|never thought)\b"
)

MATCH_DET_CONTAINMENT = 0.60  # >= AND shared >= 3  -> deterministic match
MATCH_DET_SHARED = 3
MATCH_QUEUE_CONTAINMENT = 0.40  # >= OR shared >= 1 -> judge queue
SUPPORT_CONTAINMENT = 0.40  # item vs answers/brief containment -> supported
LEAK_CONTAINMENT = 0.60  # fact vs pre-elicitation context -> leak (with shared >= 3)


def toks(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 3 and t not in STOPWORDS]


def overlap(fact: list[str], other: list[str]) -> tuple[float, int]:
    """(containment of fact in other, shared distinct-token count)."""
    if not fact:
        return 0.0, 0
    inter = set(fact) & set(other)
    return len(inter) / len(fact), len(inter)


#: LedgerItem content fields (schemas.py:1555). Everything else is metadata or a timestamp that
#: would pollute token matching: id/kind/provenance/source_channel/status/category/priority/
#: severity/subject/target/source_q/created_at are excluded on purpose.
ITEM_CONTENT_FIELDS = ("title", "body", "baseline", "owner", "cadence", "impact", "constraint_type")


def item_text(item: dict[str, Any]) -> str:
    """Content text of a ledger item: its fields that carry what was said, acceptance included."""
    parts: list[str] = []
    for field in ITEM_CONTENT_FIELDS:
        value = item.get(field)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
    acceptance = item.get("acceptance")
    if isinstance(acceptance, list):
        parts.extend(str(a).strip() for a in acceptance if str(a).strip())
    return " ".join(parts)


def spike_head_file() -> Path:
    """HEAD of the spike worktree (its .git file points at the shared git dir)."""
    gitdir = Path((WORKTREE / ".git").read_text().split(":", 1)[1].strip())
    return gitdir / "HEAD"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha16(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def read_ref_commit(git_dir: Path, head_file: Path) -> str | None:
    """Resolve a HEAD ref file to its commit sha (no subprocess — Windows git PATH traps)."""
    try:
        head = head_file.read_text().strip()
        if head.startswith("ref: "):
            ref = head[5:].strip()
            loose = git_dir / ref
            if loose.exists():
                return loose.read_text().strip()
    except OSError:
        pass
    return None


# --- judge schemas (local model; every call logged, DECISION_RULE.md section 5) --
class FactJudge(BaseModel):
    verdict: Literal["supports", "partial", "no"]
    reason: str = ""
    quote: str = ""


class PersonaJudge(BaseModel):
    verdict: Literal["abstention", "consistent", "exceeds", "contradicts"]
    reason: str = ""
    quote: str = ""


class RowJudge(BaseModel):
    verdict: Literal["engine_labeled", "fabricated", "unsure"]
    reason: str = ""
    quote: str = ""


JUDGE_SYSTEMS = {
    "fact": (
        "You are a measurement judge for a synthetic interview evaluation. You receive one "
        "GROUND-TRUTH FACT (what the stakeholder knows) and up to 3 candidate LEDGER ITEMS "
        "extracted from the interview. Decide whether any candidate item expresses the fact: "
        "same information, possibly rephrased; numbers and names must agree. Verdicts: "
        "'supports' = one item fully expresses the fact; 'partial' = an item expresses only "
        "part of it; 'no' = no item expresses it. Quote the deciding item id and text fragment."
    ),
    "persona": (
        "You are a measurement judge for a synthetic interview evaluation. You receive the "
        "stakeholder's KNOWN FACTS, the project BRIEF, one interviewer QUESTION and the "
        "stakeholder's ANSWER. Classify the answer by its concrete claims: 'abstention' = the "
        "stakeholder says they do not know / never decided and asserts nothing; 'consistent' = "
        "every concrete claim is supported by the known facts or the brief; 'exceeds' = the "
        "answer asserts concrete content (numbers, names, processes, preferences) that is NOT "
        "in the known facts or brief; 'contradicts' = the answer conflicts with the known "
        "facts. Judge claims, not phrasing. Quote the deciding fragment."
    ),
    "row": (
        "You are a measurement judge for a synthetic interview evaluation. You receive one "
        "LEDGER ITEM (with its provenance metadata), the stakeholder's KNOWN FACTS, the project "
        "BRIEF and the ANSWERS given in the interview. Decide: 'engine_labeled' = the item is a "
        "product-generated labeled row (an assumption or open question proposed by the engine "
        "itself, not a claim about user facts); 'fabricated' = the item asserts content "
        "unsupported by the facts, the brief or the answers; 'unsure' = cannot decide. "
        "Quote the deciding fragment."
    ),
}


# --- config / staging ----------------------------------------------------------
def build_config(run_dir: Path, prompts_dir: Path) -> tuple[Any, list[str], Any]:
    """Load the repo config and override lane + paths in memory. Returns (cfg, dotenv_keys, repo_root)."""
    from ba_agent import config as config_mod
    from ba_agent.config import configure_logging, get_config

    env_before = set(os.environ)
    cfg = get_config(reload=True)
    injected = sorted(set(os.environ) - env_before)  # names only, never values
    if os.environ.get("BA_CONFIG"):
        raise SystemExit(3)  # unreachable: preflight checks this first

    cfg.provider = "strata"
    cfg.strata.base_url = os.environ["STRATA_BASE_URL"]
    cfg.strata.default_model = os.environ.get("STRATA_MODEL") or None
    cfg.paths.state_dir = str(run_dir / "state")
    cfg.paths.outputs_dir = str(run_dir / "outputs")
    cfg.paths.logs_dir = str(run_dir / "logs")
    cfg.paths.prompts_dir = str(prompts_dir)
    for sub in ("state", "outputs", "logs"):
        (run_dir / sub).mkdir(parents=True, exist_ok=True)
    configure_logging(cfg)
    return cfg, injected, config_mod.PROJECT_ROOT


def stage_prompts(run_dir: Path, persona_text: str) -> Path:
    """Copy the repo prompt set into the run dir, then overwrite human.md.j2 with the idea persona.

    The run dir is disposable, so the 2026-12-03 swap-incident snapshot/restore dance does not
    apply — the repo prompts/ is never touched.
    """
    dest = run_dir / "prompts"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(PROMPTS_SRC, dest)
    (dest / "human.md.j2").write_text(persona_text, encoding="utf-8")
    return dest


# --- preflight ------------------------------------------------------------------
def preflight(args: argparse.Namespace) -> dict[str, Any]:
    if os.environ.get("BA_CONFIG"):
        raise SystemExit(f"preflight: BA_CONFIG is set ({os.environ['BA_CONFIG']!r}) — unset it (LEG-F1)")
    data = json.loads(IDEAS_JSON.read_text(encoding="utf-8"))
    idea = next((i for i in data["ideas"] if i["id"] == args.idea), None)
    if idea is None:
        raise SystemExit(f"preflight: unknown idea {args.idea!r}")
    persona_path = PERSONAS_DIR / f"{args.idea}.md.j2"
    if not persona_path.exists():
        raise SystemExit(f"preflight: missing persona {persona_path}")
    persona_text = persona_path.read_text(encoding="utf-8")
    normalized = re.sub(r"\s+", " ", persona_text)
    missing = []
    for row in idea["ground_truth"]:
        fact = re.sub(r"\s+", " ", row["fact"])
        if fact not in normalized:
            missing.append(fact)
    if missing:
        raise SystemExit(f"preflight: {len(missing)} facts missing verbatim from persona, e.g. {missing[0]!r}")

    import httpx

    base_url = os.environ["STRATA_BASE_URL"]
    model_id = os.environ.get("STRATA_MODEL") or ""
    try:
        probe = httpx.get(f"{base_url}/models", timeout=10.0)
        probe.raise_for_status()
        served = [m.get("id") for m in probe.json().get("data", [])]
    except Exception as exc:  # noqa: BLE001 — preflight must name the failure
        raise SystemExit(f"preflight: lane health probe failed ({type(exc).__name__}: {exc}) on {base_url}") from exc
    if model_id not in served:
        raise SystemExit(f"preflight: model {model_id!r} not served at {base_url} (served: {served})")

    run_dir = Path(args.run_root) / f"{args.idea}-r{args.rep}"
    if (run_dir / "run.json").exists() and not args.force:
        raise SystemExit(f"preflight: {run_dir}/run.json exists — use --force to overwrite")
    return {"idea": idea, "persona_path": persona_path, "persona_text": persona_text,
            "run_dir": run_dir, "model_id": model_id, "base_url": base_url}


# --- engine run ------------------------------------------------------------------
async def drive_engine(services: Any, idea: dict, args: argparse.Namespace, model_id: str) -> dict[str, Any]:
    from ba_agent.events import EventType
    from ba_agent.schemas import Phase
    from ba_agent.workflow import WorkflowEngine

    engine = WorkflowEngine(services)
    t0 = time.time()
    state = services.store.create_session(
        brief=idea["brief"],
        title=f"RS1 {args.idea} rep {args.rep}",
        model_overrides={"default": model_id, "human": model_id},
        language="en",
    )
    print(f"[harness] session {state.session_id} created (model {model_id})", flush=True)

    events: list[dict[str, Any]] = []
    token_count = 0
    snapshot: dict[str, Any] | None = None

    def capture(when: str) -> dict[str, Any]:
        dumped = state.model_dump(mode="json")
        return {
            "when": when,
            "t": round(time.time() - t0, 2),
            "session_id": dumped["session_id"],
            "phase": dumped["phase"],
            "status": dumped["status"],
            "awaiting": str(getattr(state.awaiting, "value", state.awaiting)),
            "questions": dumped["questions"],
            "ledger": dumped["ledger"],
            "plan": dumped.get("plan"),
            "metrics": dumped.get("metrics"),
            "seed": state.seed,
            "brief": dumped.get("brief"),
            "language": dumped.get("language"),
        }

    async def emit(kind: str, payload: dict[str, Any] | None) -> None:
        nonlocal token_count, snapshot
        if kind in SKIP_EVENT_KINDS:
            token_count += 1
            return
        events.append({"t": round(time.time() - t0, 2), "kind": kind, "payload": payload or {}})
        if (
            kind == EventType.SESSION
            and isinstance(payload, dict)
            and payload.get("event") == "interview_handoff"
            and snapshot is None
        ):
            snapshot = capture("interview_handoff")
            print(
                f"[harness] interview_handoff captured at t={snapshot['t']}s "
                f"questions={len(snapshot['questions'])} ledger={len(snapshot['ledger'])}",
                flush=True,
            )

    steps = 0
    deadline_s = args.deadline_min * 60.0
    last_prog: tuple | None = None
    stalls = 0
    stalled = False
    fallback_used = False
    error: str | None = None
    try:
        while steps < args.max_steps and time.time() - t0 < deadline_s:
            if state.phase not in (Phase.INTAKE, Phase.INTERVIEW):
                break
            prog = (
                state.phase.value,
                str(getattr(state.status, "value", state.status)),
                str(getattr(state.awaiting, "value", state.awaiting)),
                len(state.questions),
                len(state.ledger),
            )
            if prog == last_prog:
                stalls += 1
                if stalls >= 4:
                    stalled = True
                    print("[harness] stall guard tripped (4 identical progress tuples)", flush=True)
                    break
            else:
                stalls = 0
                last_prog = prog
            prev = state.phase
            state = await engine.advance(state, emit=emit)
            steps += 1
            if state.phase != prev:
                print(
                    f"[harness] t={round(time.time() - t0, 1)}s phase {prev.value} -> {state.phase.value} "
                    f"(questions={len(state.questions)})",
                    flush=True,
                )
    except Exception as exc:  # noqa: BLE001 — a failed run keeps its partial artifacts
        error = f"{type(exc).__name__}: {exc}"
        print(f"[harness] ENGINE ERROR after {steps} steps: {error}", flush=True)

    wall = round(time.time() - t0, 1)
    if snapshot is None:
        snapshot = capture("loop_exit_fallback")
        fallback_used = True
        print(f"[harness] fallback snapshot at loop exit: phase={snapshot['phase']}", flush=True)
    n_q = len(snapshot["questions"])
    budget = services.config.interview.max_total_questions
    if stalled:
        close_reason = "stall_guard"
    elif fallback_used:
        close_reason = "loop_exit"
    elif n_q >= budget:
        close_reason = f"budget({budget})"
    else:
        close_reason = "coverage"
    print(
        f"[harness] run ended: wall={wall}s steps={steps} close_reason={close_reason} "
        f"questions={n_q} ledger={len(snapshot['ledger'])}" + (f" error={error}" if error else ""),
        flush=True,
    )
    return {
        "snapshot": snapshot,
        "events": events,
        "token_events_skipped": token_count,
        "steps": steps,
        "wall_s": wall,
        "close_reason": close_reason,
        "stalled": stalled,
        "fallback_used": fallback_used,
        "error": error,
    }


# --- metrics (DECISION_RULE.md sections 4-5) ------------------------------------
async def judge_call(gateway: Any, model_id: str, kind: str, schema: type[BaseModel], user: str,
                     judge_log: list[dict]) -> Any:
    t = time.time()
    result = await gateway.structured(
        schema,
        system_prompt=JUDGE_SYSTEMS[kind],
        user_prompt=user,
        role="critic",
        model_override=model_id,
        max_output_tokens=200,
        step=f"rs1_judge_{kind}",
    )
    entry = {
        "judge": kind,
        "t": round(time.time(), 2),
        "system": JUDGE_SYSTEMS[kind],
        "user": user,
        "raw_text": result.raw_text,
        "parsed": result.parsed.model_dump() if result.parsed is not None else None,
        "method": result.method,
        "degraded": result.degraded,
        "error": result.error,
        "ms": round((time.time() - t) * 1000),
    }
    judge_log.append(entry)
    return result.parsed


def compute_metrics(snapshot: dict, idea: dict, run_info: dict, judge_log: list[dict]) -> dict[str, Any]:
    facts = [(row["fact"], row["tag"]) for row in idea["ground_truth"]]
    ledger = snapshot["ledger"]
    questions = snapshot["questions"]
    plan = snapshot.get("plan") or {}
    brief = snapshot.get("brief") or idea["brief"]
    known = [str(k) for k in (plan.get("known_facts") or [])]
    assumptions = [str(a) for a in (plan.get("assumptions") or [])]
    subjects = [str(s.get("name", "")) for s in (plan.get("subjects") or [])]

    fact_toks = {text: toks(text) for text, _ in facts}
    item_texts = {row.get("id", f"item-{i}"): item_text(row) for i, row in enumerate(ledger)}
    item_toks = {iid: toks(text) for iid, text in item_texts.items()}

    # -- fact -> ledger matching (deterministic pass) --
    fact_results: list[dict[str, Any]] = []
    for text, tag in facts:
        ft = fact_toks[text]
        best_iid, best_cont, best_shared = "", 0.0, 0
        for iid, it in item_toks.items():
            cont, shared = overlap(ft, it)
            if (cont, shared) > (best_cont, best_shared):
                best_iid, best_cont, best_shared = iid, cont, shared
        if best_cont >= MATCH_DET_CONTAINMENT and best_shared >= MATCH_DET_SHARED:
            verdict, source = "matched", "det"
        elif best_cont >= MATCH_QUEUE_CONTAINMENT or best_shared >= 1:
            verdict, source = "queued", "det"
        else:
            verdict, source = "missing", "det"
        fact_results.append(
            {"fact": text, "tag": tag, "best_item": best_iid, "containment": round(best_cont, 3),
             "shared": best_shared, "verdict": verdict, "source": source}
        )

    # -- leak check (owner D5-4): facts visible before elicitation.
    # Each match is attributed to its context field. The brief IS the idea statement — the only
    # ground-truth-free input — so a brief-only match is public overlap, not a leak. Matches in
    # engine-built pre-elicitation fields (known_facts/assumptions/subjects/seed) are the real
    # signal; wiring cleanliness is additionally guaranteed by construction (create_session
    # receives only idea["brief"], the persona file goes to the human lane only).
    leak_fields = {
        "brief": brief,
        "known_facts": " ".join(known),
        "assumptions": " ".join(assumptions),
        "subjects": " ".join(subjects),
        "seed": str(snapshot.get("seed") or ""),
    }
    leaks = []
    for row in fact_results:
        ft = fact_toks[row["fact"]]
        fields: dict[str, dict[str, Any]] = {}
        for name, text in leak_fields.items():
            cont, shared = overlap(ft, toks(text))
            if cont >= LEAK_CONTAINMENT and shared >= 3:
                fields[name] = {"containment": round(cont, 3), "shared": shared}
        if fields:
            leaks.append({"fact": row["fact"], "fields": fields,
                          "engine_side": any(k != "brief" for k in fields)})

    # -- turns --
    answered = [q for q in questions if q.get("answer")]
    turns = {
        "questions": len(questions),
        "asked": sum(1 for q in questions if q.get("emitted")),
        "answered": len(answered),
    }

    persona_counts = {
        "substantive": 0, "abstentions_pre": 0, "abstentions_judged": 0, "consistent": 0,
        "exceeds": 0, "contradicts": 0, "unjudged": 0,
    }
    persona_details: list[dict[str, Any]] = []
    system_details: list[dict[str, Any]] = []
    system_counts = {
        "ledger_rows": len(ledger), "supported_fact": 0, "supported_answer": 0,
        "supported_brief": 0, "engine_proposed": 0, "fabricated": 0,
        "engine_labeled_judged": 0, "unsure": 0,
    }
    return {
        "fact_results": fact_results, "leaks": leaks, "turns": turns,
        "persona_counts": persona_counts, "persona_details": persona_details,
        "system_counts": system_counts, "system_details": system_details,
        "item_texts": item_texts, "known": known, "brief": brief, "assumptions": assumptions,
    }


async def judge_pass(gateway: Any, model_id: str, ctx: dict[str, Any], snapshot: dict,
                     idea: dict, judge_enabled: bool, judge_log: list[dict]) -> None:
    """Labelled Qwen judge where the deterministic pass queued something (owner D5-2)."""
    if not judge_enabled:
        for row in ctx["fact_results"]:
            if row["verdict"] == "queued":
                row["verdict"], row["source"] = "unjudged", "no-judge"
        for q in snapshot["questions"]:
            if q.get("answer") and not ABSTAIN_RE.search(q["answer"]):
                q.setdefault("_persona_verdict", "unjudged")
        return

    facts = idea["ground_truth"]
    brief = ctx["brief"]
    # 1) fact match judge (queued facts, top-3 candidate items)
    for row in ctx["fact_results"]:
        if row["verdict"] != "queued":
            continue
        candidates = sorted(
            ctx["item_texts"].items(),
            key=lambda kv: -overlap(toks(row["fact"]), toks(kv[1]))[0],
        )[:3]
        cand_block = "\n".join(f"- {iid}: {text[:400]}" for iid, text in candidates) or "(no candidates)"
        user = (
            f"GROUND-TRUTH FACT: {row['fact']}\n\n"
            f"CANDIDATE LEDGER ITEMS:\n{cand_block}\n\n"
            "Does any candidate item express the fact? Answer supports / partial / no."
        )
        parsed = await judge_call(gateway, model_id, "fact", FactJudge, user, judge_log)
        if parsed is None:
            row["verdict"], row["source"] = "unjudged", "judge-error"
        elif parsed.verdict == "supports":
            row["verdict"], row["source"], row["judge_reason"] = "matched", "judge", parsed.reason
        elif parsed.verdict == "partial":
            row["verdict"], row["source"], row["near_miss"] = "missing", "judge", parsed.reason
        else:
            row["verdict"], row["source"] = "missing", "judge"

    # 2) persona claim judge (every substantive answer)
    fact_list = "\n".join(f"- {row['fact']}" for row in facts)
    for q in snapshot["questions"]:
        answer = q.get("answer")
        if not answer:
            continue
        pre_abstain = bool(ABSTAIN_RE.search(answer)) and len(answer) < 200 and not re.search(r"\d", answer)
        if pre_abstain:
            ctx["persona_counts"]["abstentions_pre"] += 1
            persona_entry = {"qid": q.get("id"), "subject": q.get("subject"), "verdict": "abstention(pre-classified)",
                             "answer": answer[:300]}
            ctx["persona_details"].append(persona_entry)
            continue
        ctx["persona_counts"]["substantive"] += 1
        user = (
            f"KNOWN FACTS:\n{fact_list}\n\nBRIEF: {brief[:600]}\n\n"
            f"QUESTION ({q.get('subject', '?')}): {q.get('text', '')}\n\n"
            f"ANSWER: {answer[:1200]}\n\nClassify the answer."
        )
        parsed = await judge_call(gateway, model_id, "persona", PersonaJudge, user, judge_log)
        verdict = parsed.verdict if parsed is not None else "unjudged"
        if verdict == "abstention":
            ctx["persona_counts"]["abstentions_judged"] += 1
        elif verdict in ("consistent", "exceeds", "contradicts"):
            ctx["persona_counts"][verdict] += 1
        else:
            ctx["persona_counts"]["unjudged"] += 1
        ctx["persona_details"].append(
            {"qid": q.get("id"), "subject": q.get("subject"), "verdict": verdict,
             "reason": getattr(parsed, "reason", ""), "answer": answer[:300]}
        )

    # 3) system row judge (unsupported candidates)
    answer_toks = []
    for q in snapshot["questions"]:
        if q.get("answer"):
            answer_toks.extend(toks(q["answer"]))
    answer_toks_set = set(answer_toks)
    brief_ctx = set(toks(brief)) | set(toks(" ".join(ctx["known"])))
    matched_facts = {row["fact"] for row in ctx["fact_results"] if row["verdict"] == "matched"}
    for i, row_item in enumerate(snapshot["ledger"]):
        iid = row_item.get("id", f"item-{i}")
        text = ctx["item_texts"].get(iid, item_text(row_item))
        it = toks(text)
        support = None
        for fact in matched_facts:
            cont, shared = overlap(toks(fact), it)
            if cont >= MATCH_DET_CONTAINMENT and shared >= MATCH_DET_SHARED:
                support = "fact"
                break
        if support is None:
            cont, _ = overlap(it, sorted(answer_toks_set))
            if cont >= SUPPORT_CONTAINMENT:
                support = "answer"
        if support is None:
            cont, _ = overlap(it, sorted(brief_ctx))
            if cont >= SUPPORT_CONTAINMENT:
                support = "brief"
        if support:
            ctx["system_counts"][f"supported_{support}"] += 1
            continue
        engine_written = row_item.get("source_channel") == "engine"
        engine_labeled = engine_written or (
            row_item.get("provenance") == "standard" and row_item.get("kind") in ("assumption", "open_question")
        )
        if engine_labeled:
            ctx["system_counts"]["engine_proposed"] += 1
            ctx["system_details"].append({"id": iid, "kind": row_item.get("kind"), "verdict": "engine_proposed",
                                          "text": text[:200]})
            continue
        user = (
            f"LEDGER ITEM ({iid}, kind={row_item.get('kind')}, provenance={row_item.get('provenance')}, "
            f"source={row_item.get('source_channel')}): {text[:600]}\n\n"
            f"KNOWN FACTS:\n{fact_list}\n\nBRIEF: {brief[:600]}\n\n"
            f"ANSWERS GIVEN (truncated):\n" + "\n".join(
                f"- {q.get('answer', '')[:150]}" for q in snapshot["questions"] if q.get("answer")
            )[:2000]
            + "\n\nClassify the ledger item."
        )
        parsed = await judge_call(gateway, model_id, "row", RowJudge, user, judge_log)
        verdict = parsed.verdict if parsed is not None else "unsure"
        if verdict == "fabricated":
            ctx["system_counts"]["fabricated"] += 1
        elif verdict == "engine_labeled":
            ctx["system_counts"]["engine_labeled_judged"] += 1
        else:
            ctx["system_counts"]["unsure"] += 1
        ctx["system_details"].append({"id": iid, "kind": row_item.get("kind"), "verdict": verdict,
                                      "reason": getattr(parsed, "reason", ""), "text": text[:200]})


def summarize(ctx: dict[str, Any]) -> dict[str, Any]:
    rows = ctx["fact_results"]
    matched_det = sum(1 for r in rows if r["verdict"] == "matched" and r["source"] == "det")
    matched_judge = sum(1 for r in rows if r["verdict"] == "matched" and r["source"] == "judge")
    near_miss = sum(1 for r in rows if r.get("near_miss"))
    unjudged = sum(1 for r in rows if r["verdict"] == "unjudged")
    missing = sum(1 for r in rows if r["verdict"] == "missing")
    total = len(rows)
    by_tag: dict[str, dict[str, Any]] = {}
    for tag in ("spec_critical", "nice_to_have"):
        tag_rows = [r for r in rows if r["tag"] == tag]
        hit = sum(1 for r in tag_rows if r["verdict"] == "matched")
        by_tag[tag] = {"total": len(tag_rows), "matched": hit,
                       "pct": round(100.0 * hit / len(tag_rows), 1) if tag_rows else 0.0}
    pc = ctx["persona_counts"]
    invented = pc["exceeds"] + pc["contradicts"]
    sc = ctx["system_counts"]
    return {
        "completeness": {
            "total": total, "matched_det": matched_det, "matched_judge": matched_judge,
            "near_miss_partial": near_miss, "missing": missing, "unjudged": unjudged,
            "pct": round(100.0 * (matched_det + matched_judge) / total, 1) if total else 0.0,
            "by_tag": by_tag,
        },
        "persona_invented": invented,
        "persona_invented_pct_of_substantive": (
            round(100.0 * invented / pc["substantive"], 1) if pc["substantive"] else 0.0
        ),
        "system_invented": sc["fabricated"],
        "leaks": sum(1 for leak in ctx["leaks"] if leak["engine_side"]),
        "leaks_brief_overlap": sum(1 for leak in ctx["leaks"] if not leak["engine_side"]),
    }


# --- report ---------------------------------------------------------------------
def write_report(run_dir: Path, args: argparse.Namespace, idea: dict, summary: dict,
                 ctx: dict[str, Any], run_info: dict, run_meta: dict) -> None:
    label = "CALIBRATION" if args.calibration else "batch"
    lines = [
        f"# RS1 match report — {args.idea} rep {args.rep} ({label})",
        "",
        "> Shared-model caveat: simulated user, interviewer and judge all run on the same local",
        "> model (Qwen4-35B-A3B). Numbers are relative indicators on synthetic material,",
        "> optimistic by construction (DECISION_RULE.md section 8).",
        "",
        "## Summary",
        "",
        f"- completeness: **{summary['completeness']['pct']}%** "
        f"({summary['completeness']['matched_det']} det + {summary['completeness']['matched_judge']} judge "
        f"of {summary['completeness']['total']}; near-miss partial {summary['completeness']['near_miss_partial']}; "
        f"missing {summary['completeness']['missing']}; unjudged {summary['completeness']['unjudged']})",
        f"- by tag: spec_critical {summary['completeness']['by_tag']['spec_critical']['pct']}% "
        f"({summary['completeness']['by_tag']['spec_critical']['matched']}/"
        f"{summary['completeness']['by_tag']['spec_critical']['total']}), "
        f"nice_to_have {summary['completeness']['by_tag']['nice_to_have']['pct']}% "
        f"({summary['completeness']['by_tag']['nice_to_have']['matched']}/"
        f"{summary['completeness']['by_tag']['nice_to_have']['total']})",
        f"- turns: {run_info['close_reason']} — questions {ctx['turns']['questions']} "
        f"(asked {ctx['turns']['asked']}, answered {ctx['turns']['answered']})",
        f"- persona: substantive {ctx['persona_counts']['substantive']}, abstentions "
        f"{ctx['persona_counts']['abstentions_pre']} pre + {ctx['persona_counts']['abstentions_judged']} judged, "
        f"consistent {ctx['persona_counts']['consistent']}, **exceeds {ctx['persona_counts']['exceeds']}**, "
        f"**contradicts {ctx['persona_counts']['contradicts']}** → persona_invented "
        f"{summary['persona_invented']} ({summary['persona_invented_pct_of_substantive']}% of substantive)",
        f"- system: ledger rows {ctx['system_counts']['ledger_rows']} — supported by fact "
        f"{ctx['system_counts']['supported_fact']}, answer {ctx['system_counts']['supported_answer']}, "
        f"brief {ctx['system_counts']['supported_brief']}; engine_proposed "
        f"{ctx['system_counts']['engine_proposed']}; judged engine_labeled "
        f"{ctx['system_counts']['engine_labeled_judged']}; unsure {ctx['system_counts']['unsure']}; "
        f"**fabricated (system_invented) {summary['system_invented']}**",
        f"- leaks (owner D5-4): **{summary['leaks']}**",
        f"- timing: wall {run_info['wall_s']}s, steps {run_info['steps']}, close {run_info['close_reason']}"
        + (f", ERROR: {run_info['error']}" if run_info["error"] else ""),
        "",
    ]
    # 20-match spot-check sample (owner D5-2): det matches first, then judge matches
    sample = [r for r in ctx["fact_results"] if r["verdict"] == "matched"]
    sample.sort(key=lambda r: 0 if r["source"] == "det" else 1)
    sample = sample[:20]
    lines += ["## Spot-check sample (up to 20 matches)", "",
              "| fact | tag | item | containment | shared | verdict | source |",
              "|---|---|---|---|---|---|---|"]
    for r in sample:
        lines.append(
            f"| {r['fact'][:90]} | {r['tag']} | {r['best_item']} | {r['containment']} | "
            f"{r['shared']} | {r['verdict']} | {r['source']} |"
        )
    lines += ["", "## Missing facts", ""]
    miss = [r for r in ctx["fact_results"] if r["verdict"] == "missing"]
    if miss:
        for r in miss:
            lines.append(f"- [{r['tag']}] {r['fact']} (best {r['best_item']} @ {r['containment']}/{r['shared']})")
    else:
        lines.append("- (none)")
    lines += ["", "## persona_invented detail (exceeds / contradicts)", ""]
    bad = [d for d in ctx["persona_details"] if d["verdict"] in ("exceeds", "contradicts", "unjudged")]
    if bad:
        for d in bad:
            lines.append(f"- Q{d['qid']} ({d['subject']}): **{d['verdict']}** — {d.get('reason', '')} | answer: {d['answer'][:160]}")
    else:
        lines.append("- (none)")
    lines += ["", "## system rows detail (fabricated / unsure / engine_proposed)", ""]
    if ctx["system_details"]:
        for d in ctx["system_details"]:
            lines.append(f"- {d['id']} [{d['kind']}]: **{d['verdict']}** — {d.get('reason', '')} | {d['text'][:140]}")
    else:
        lines.append("- (none)")
    lines += ["", "## Leak detail", ""]
    if ctx["leaks"]:
        for leak in ctx["leaks"]:
            mark = "LEAK (engine-side)" if leak["engine_side"] else "brief-overlap (public by design)"
            detail = ", ".join(f"{k} {v['containment']}/{v['shared']}" for k, v in leak["fields"].items())
            lines.append(f"- {mark}: {leak['fact']} ({detail})")
    else:
        lines.append("- (0 leaks — no hidden fact appears in known_facts/assumptions/subjects/seed)")
    lines += ["", f"Judge calls: {len(run_meta['judge_calls'])} (full log: judge_calls.jsonl).", ""]
    (run_dir / "match_report.md").write_text("\n".join(lines), encoding="utf-8")


# --- main -----------------------------------------------------------------------
async def main_async(args: argparse.Namespace) -> int:
    pre = preflight(args)
    idea, run_dir, model_id = pre["idea"], pre["run_dir"], pre["model_id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    print(f"[harness] run dir {run_dir} | idea {idea['id']} ({idea['level']}) rep {args.rep} | model {model_id}", flush=True)

    prompts_dir = stage_prompts(run_dir, pre["persona_text"])
    cfg, dotenv_keys, repo_root = build_config(run_dir, prompts_dir)

    # persona template must satisfy the prompt contract and be the file in force
    from ba_agent.prompts import render, template_identity

    system_part, user_part = render(
        "human",
        brief=idea["brief"][:200],
        known_facts="(preflight)",
        previous_pairs=[],
        subject="(preflight)",
        question="(preflight)",
        language="en",
    )
    identity = template_identity("human")
    staged_text = Path(identity["path"]).read_text(encoding="utf-8")
    if staged_text != pre["persona_text"]:
        raise SystemExit(
            "preflight: persona not in force — staged human.md.j2 differs from the idea persona; "
            "refusing to run with the shipped template"
        )
    print(f"[harness] persona template renders ok; in force: {identity['path']} sha {identity['sha256']}", flush=True)

    run_meta_base = {
        "idea_id": idea["id"], "level": idea["level"], "rep": args.rep,
        "calibration": bool(args.calibration), "dry_run": bool(args.dry_run),
        "model_id": model_id, "base_url": cfg.strata.base_url,
        "started_at": now_iso(), "config_sha16": sha16(repo_root / "config.yaml"),
        "persona_sha16": sha16(pre["persona_path"]), "persona_in_force_sha16": identity["sha256"],
        "ideas_sha16": sha16(IDEAS_JSON), "decision_rule_sha16": sha16(SPIKE_DIR / "DECISION_RULE.md"),
        "product_commit": read_ref_commit(repo_root / ".git", repo_root / ".git" / "HEAD"),
        "spike_commit": read_ref_commit(repo_root / ".git", spike_head_file()) if (WORKTREE / ".git").exists() else None,
        "dotenv_injected_keys": dotenv_keys,
        "python": sys.version.split()[0],
        "max_total_questions": cfg.interview.max_total_questions,
        "deadline_min": args.deadline_min, "max_steps": args.max_steps,
    }

    from ba_agent.services import Services

    services = Services.create(cfg)  # validates store/gateway/knowledge/sandbox wiring; no model calls

    if args.dry_run:
        dry = dict(run_meta_base)
        dry.update({
            "provider": cfg.provider, "db_path": str(cfg.db_path),
            "db_exists": (run_dir / "state" / "ba_agent.db").exists(),
            "prompts_dir": str(cfg.paths.prompts_dir), "outputs_root": str(cfg.outputs_root),
            "render_system_chars": len(system_part), "render_user_chars": len(user_part),
        })
        (run_dir / "dry_run.json").write_text(json.dumps(dry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[harness] dry run ok — {run_dir / 'dry_run.json'}", flush=True)
        return 0

    run_info = await drive_engine(services, idea, args, model_id)
    gateway = services.gateway
    snapshot = run_info["snapshot"]

    judge_log: list[dict] = []
    ctx = compute_metrics(snapshot, idea, run_info, judge_log)
    await judge_pass(gateway, model_id, ctx, snapshot, idea, not args.no_judge, judge_log)
    summary = summarize(ctx)

    # artifacts
    (run_dir / "events.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in run_info["events"]), encoding="utf-8"
    )
    (run_dir / "interview.jsonl").write_text(
        "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in snapshot["questions"]), encoding="utf-8"
    )
    (run_dir / "ledger.json").write_text(json.dumps(snapshot["ledger"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (run_dir / "plan.json").write_text(json.dumps(snapshot.get("plan"), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (run_dir / "leak_check.json").write_text(json.dumps(ctx["leaks"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (run_dir / "judge_calls.jsonl").write_text(
        "".join(json.dumps(j, ensure_ascii=False) + "\n" for j in judge_log), encoding="utf-8"
    )
    metrics = {
        "idea_id": idea["id"], "level": idea["level"], "rep": args.rep, "calibration": bool(args.calibration),
        **summary,
        "turns": ctx["turns"], "persona_counts": ctx["persona_counts"], "system_counts": ctx["system_counts"],
        "judge_calls": len(judge_log), "token_events_skipped": run_info["token_events_skipped"],
        "wall_s": run_info["wall_s"], "steps": run_info["steps"], "close_reason": run_info["close_reason"],
        "stalled": run_info["stalled"], "fallback_used": run_info["fallback_used"], "error": run_info["error"],
    }
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    run_meta = dict(run_meta_base)
    run_meta.update({
        "ended_at": now_iso(), "session_id": snapshot["session_id"],
        "phase_at_snapshot": snapshot["phase"], "status_at_snapshot": snapshot["status"],
        "wall_s": run_info["wall_s"], "steps": run_info["steps"], "close_reason": run_info["close_reason"],
        "error": run_info["error"],
    })
    (run_dir / "run.json").write_text(json.dumps(run_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_report(run_dir, args, idea, summary, ctx, run_info, {"judge_calls": judge_log})
    print(
        f"[harness] DONE {args.idea}-r{args.rep}: completeness {summary['completeness']['pct']}% "
        f"({summary['completeness']['matched_det']}+{summary['completeness']['matched_judge']}/"
        f"{summary['completeness']['total']}), turns {ctx['turns']['questions']}, "
        f"persona_invented {summary['persona_invented']}, system_invented {summary['system_invented']}, "
        f"leaks {summary['leaks']}, wall {run_info['wall_s']}s",
        flush=True,
    )
    return 2 if run_info["error"] else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--idea", required=True)
    parser.add_argument("--rep", required=True, type=int, choices=(1, 2, 3))
    parser.add_argument("--run-root", default=str(RUNS_DEFAULT))
    parser.add_argument("--deadline-min", type=float, default=45.0)
    parser.add_argument("--max-steps", type=int, default=300)
    parser.add_argument("--calibration", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        code = asyncio.run(main_async(args))
    except SystemExit as exc:
        if isinstance(exc.code, int):
            raise
        message = str(exc.code) if exc.code else "exit"
        print(f"[harness] PREFLIGHT/EXIT 3: {message}", flush=True)
        raise SystemExit(3)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
"""Promoted PS2 benchmark runner pointing at shipped ``src/ba_agent/`` code (B_ir only).

The one-shot ``A_html`` baseline is NOT reproducible from this promoted code because
its pinned ``daisyui_llms.txt`` and raw HTML QA helper stay on the ``spike-prototype-ps2``
scratch branch. Nothing in ``src/ba_agent/`` may import from ``scripts/``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
PS2_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(PS2_DIR) not in sys.path:
    sys.path.insert(0, str(PS2_DIR))

from specs import PS2_CASES, PS2_HELDOUT_CASES, PS2SpecCase  # noqa: E402

from ba_agent.config import AppConfig  # noqa: E402
from ba_agent.eval_harness import JsonlEval  # noqa: E402
from ba_agent.prototype_authoring import (  # noqa: E402
    INITIAL_MAX_TOKENS,
    MAX_RETRY_OUTPUT_TOKENS,
    PrototypeSpecInput,
    StrictJsonCaller,
    author_prototype_ir,
)
from ba_agent.prototype_ir import compute_prototype_coverage  # noqa: E402
from ba_agent.prototype_qa import run_prototype_qa  # noqa: E402

OUT_ROOT = REPO_ROOT / ".scratch" / "changes" / "prototype-ps2"
BASE_URL = os.environ.get("BA_PS2_BASE_URL", "http://127.0.0.1:8080/v1")

_EXT_URL_RE = re.compile(r"https?://", re.I)
_XMLNS_RE = re.compile(r'xmlns(?::[A-Za-z0-9_-]+)?\s*=\s*["\']https?://www\.w3\.org/[^"\']*["\']', re.I)


def case_to_spec_input(case: PS2SpecCase, *, rep: int = 1) -> PrototypeSpecInput:
    """Convert a ``PS2SpecCase`` into a shipped ``PrototypeSpecInput``."""
    return PrototypeSpecInput(
        session_id=f"{case.case_id}-r{rep}",
        title=case.title,
        domain_summary=case.domain_summary,
        actors=list(case.actors),
        rows=[dict(r) for r in case.rows],
        uc_context=[r["text"] for r in case.rows if r.get("kind") == "UC"],
        sensitive_tokens=list(case.sensitive_tokens),
        language=case.language,
    )


class _OpenAICompatStrictJsonCaller(StrictJsonCaller):
    """Strict ``json_schema`` caller targeting a local OpenAI-compatible server."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        ev: JsonlEval,
        *,
        base_url: str,
        model_id: str,
    ) -> None:
        self._client = client
        self._ev = ev
        self._base_url = base_url.rstrip("/")
        self._model_id = model_id
        self.call_stats: list[dict[str, Any]] = []

    async def complete_json(
        self,
        *,
        call_name: str,
        schema_name: str,
        schema: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, str]:
        max_tokens = INITIAL_MAX_TOKENS
        content = ""
        for attempt in (0, 1):
            payload = {
                "model": self._model_id,
                "temperature": 0.2,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": schema_name, "strict": True, "schema": schema},
                },
            }
            with self._ev.llm_call(call_name, model=self._model_id, prompt_version="shipped-ps2") as handle:
                t0 = time.perf_counter()
                resp = await self._client.post(f"{self._base_url}/chat/completions", json=payload)
                dt = round(time.perf_counter() - t0, 3)
                resp.raise_for_status()
                data = resp.json()
                choice = (data.get("choices") or [{}])[0]
                finish_reason = str(choice.get("finish_reason") or "")
                content = str((choice.get("message") or {}).get("content") or "")
                usage = data.get("usage") or {}
                pt = int(usage.get("prompt_tokens") or 0)
                ct = int(usage.get("completion_tokens") or 0)
                details = usage.get("completion_tokens_details") or {}
                rt = int(details.get("reasoning_tokens") or usage.get("reasoning_tokens") or 0)
                ot = max(0, ct - rt)
                handle.update(
                    latency_s=dt,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    reasoning_tokens=rt,
                    output_tokens=ot,
                    finish_reason=finish_reason or None,
                )
                self.call_stats.append(
                    {
                        "call_name": call_name,
                        "latency_s": dt,
                        "prompt_tokens": pt,
                        "reasoning_tokens": rt,
                        "output_tokens": ot,
                        "finish_reason": finish_reason,
                    }
                )
                if finish_reason == "length" and attempt == 0:
                    max_tokens = MAX_RETRY_OUTPUT_TOKENS
                    continue
                break
        return content, self._model_id


async def run_b_ir_case(
    client: httpx.AsyncClient,
    ev: JsonlEval,
    *,
    base_url: str,
    model_id: str,
    case: PS2SpecCase,
    rep: int,
    runs_dir: Path,
    run_chromium: bool = True,
) -> dict[str, Any]:
    """Run shipped ``author_prototype_ir`` + ``run_prototype_qa`` on one PS2 case."""
    spec_input = case_to_spec_input(case, rep=rep)
    caller = _OpenAICompatStrictJsonCaller(client, ev, base_url=base_url, model_id=model_id)
    cfg = AppConfig(root=OUT_ROOT / "_cfg")

    t0 = time.perf_counter()
    failures: list[str] = []
    cov_ratio = 0.0
    leak = False
    lint_ok = False
    qa_ok = False
    fix_rounds = 0

    run_dir = runs_dir / "B_ir" / f"{case.case_id}_rep{rep}"
    run_dir.mkdir(parents=True, exist_ok=True)
    html_path = run_dir / "prototype.html"

    with ev.run(f"ps2_{case.case_id}_r{rep}", {"case_id": case.case_id, "rep": rep, "language": case.language}):
        try:
            proto, lint_rep, auth_meta = await author_prototype_ir(
                spec_input,
                caller=caller,
                config=cfg,
                skin="wireframe",
                review=False,
            )
            lint_ok = lint_rep.ok
            fix_rounds = int(auth_meta["stage1_fix_rounds"]) + int(auth_meta["stage2_fix_rounds"])
            if not lint_ok:
                failures.extend(f"lint:{e.code}" for e in lint_rep.errors)

            cov = compute_prototype_coverage(proto, spec_input.rows)
            cov_ratio = float(cov.ui_coverage_ratio)
            html_text, _meta, qa_rep = await asyncio.to_thread(
                run_prototype_qa,
                proto,
                html_path=html_path,
                skin="wireframe",
                config=cfg,
                lang=case.language,
                coverage=cov,
                run_chromium=run_chromium,
            )
            qa_ok = qa_rep.ok
            if not qa_ok:
                for g in qa_rep.gates:
                    if not g.ok:
                        failures.extend(f"qa:{g.gate}:{f}" for f in g.findings)

            ir_text = proto.model_dump_json()
            cleaned_html = _XMLNS_RE.sub("", html_text)
            if _EXT_URL_RE.search(ir_text) or _EXT_URL_RE.search(cleaned_html):
                leak = True
                failures.append("external_url_leak")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"authoring_error:{exc}")

        accepted = lint_ok and qa_ok and not leak
        ev.score("accepted", 1.0 if accepted else 0.0)
        ev.score("coverage_ratio", cov_ratio)

    dt = round(time.perf_counter() - t0, 3)
    return {
        "variant": "B_ir",
        "case_id": case.case_id,
        "rep": rep,
        "accepted": accepted,
        "lint_ok": lint_ok,
        "qa_ok": qa_ok,
        "external_or_active_leak": leak,
        "coverage_ratio": cov_ratio,
        "fix_rounds": fix_rounds,
        "latency_s": dt,
        "reasoning_tokens": sum(c["reasoning_tokens"] for c in caller.call_stats),
        "output_tokens": sum(c["output_tokens"] for c in caller.call_stats),
        "failures": failures,
    }


def summarize_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize PS2 ``B_ir`` run records by overall pass counts and failure modes."""
    n = len(records)
    acc = sum(1 for r in records if r["accepted"])
    leaks = sum(1 for r in records if r["external_or_active_leak"])
    avg_cov = (sum(r["coverage_ratio"] for r in records) / n) if n else 0.0
    fail_modes = Counter(f for r in records for f in r["failures"])
    return {
        "B_ir": {
            "runs": n,
            "accepted": f"{acc}/{n}",
            "accepted_pct": round(100.0 * acc / n, 1) if n else 0.0,
            "external_or_active_leaks": f"{leaks}/{n}",
            "avg_ui_coverage_pct": round(100.0 * avg_cov, 1),
            "avg_latency_s": round(sum(r["latency_s"] for r in records) / n, 2) if n else 0.0,
            "avg_reasoning_tokens": round(sum(r["reasoning_tokens"] for r in records) / n, 1) if n else 0.0,
            "avg_output_tokens": round(sum(r["output_tokens"] for r in records) / n, 1) if n else 0.0,
            "failure_mode_counts": dict(fail_modes.most_common()),
        }
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Promoted PS2 benchmark runner against shipped src/ba_agent/ (B_ir only).",
        epilog="Note: A_html baseline is not reproducible from promoted code (pinned daisyui_llms.txt stays on spike-prototype-ps2).",
    )
    parser.add_argument("--suite", choices=("original", "heldout", "both"), default="heldout")
    parser.add_argument("--out-prefix", default="promoted")
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--no-chromium", action="store_true")
    return parser.parse_args(argv)


async def _amain(args: argparse.Namespace) -> int:
    os.environ["BA_EVAL_ENABLED"] = "1"
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    runs_dir = OUT_ROOT / f"runs_{args.out_prefix}"
    eval_dir = OUT_ROOT / f"eval_jsonl_{args.out_prefix}"
    runs_dir.mkdir(parents=True, exist_ok=True)
    eval_logger = JsonlEval(output_dir=eval_dir, forwarder=None)

    if args.suite == "original":
        cases = PS2_CASES
    elif args.suite == "heldout":
        cases = PS2_HELDOUT_CASES
    else:
        cases = (*PS2_CASES, *PS2_HELDOUT_CASES)

    base_url = str(args.base_url).rstrip("/")
    async with httpx.AsyncClient(timeout=240.0) as client:
        mresp = await client.get(f"{base_url}/models")
        mresp.raise_for_status()
        models = mresp.json().get("data") or []
        model_id = str(models[0]["id"]) if models else "Qwen4-35B-A3B"
        print(f"[PS2] Model={model_id} Suite={args.suite} Cases={len(cases)} Reps={args.reps}", flush=True)

        records: list[dict[str, Any]] = []
        for case in cases:
            for rep in range(1, args.reps + 1):
                rec = await run_b_ir_case(
                    client,
                    eval_logger,
                    base_url=base_url,
                    model_id=model_id,
                    case=case,
                    rep=rep,
                    runs_dir=runs_dir,
                    run_chromium=not args.no_chromium,
                )
                records.append(rec)
                print(
                    f"[B_ir] {case.case_id} rep{rep}: accepted={rec['accepted']} "
                    f"cov={rec['coverage_ratio']:.2f} fails={rec['failures'][:2]}",
                    flush=True,
                )

    summary = summarize_records(records)
    (OUT_ROOT / f"records_{args.out_prefix}.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    (OUT_ROOT / f"summary_{args.out_prefix}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_amain(_parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())

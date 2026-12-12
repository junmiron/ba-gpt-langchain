#!/usr/bin/env python3
"""Run one synthetic evaluation trace end to end (JSONL always + optional Langfuse verification)."""

from __future__ import annotations

import argparse
import base64
import json
import os
import time
from pathlib import Path

import httpx

from ba_agent.eval_harness import JsonlEval, LangfuseForwarder, use_eval


def _load_env_file(env_path: Path) -> dict[str, str]:
    loaded: dict[str, str] = {}
    if not env_path.exists():
        return loaded
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        loaded[k.strip()] = v.strip()
    return loaded


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute one synthetic end-to-end evaluation trace.")
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=Path(".scratch/eval/runs"),
        help="JSONL output directory (default: .scratch/eval/runs)",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path(".scratch/eval/.env"),
        help="Optional Langfuse .env file produced by init_env.py",
    )
    parser.add_argument("--run-id", default="dummy-p3-001", help="Run identifier")
    parser.add_argument("--verify-langfuse", action="store_true", help="Verify ingestion via Langfuse HTTP API.")
    args = parser.parse_args()

    env_map = _load_env_file(args.env_file)
    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY") or env_map.get("LANGFUSE_INIT_PROJECT_PUBLIC_KEY", "")
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY") or env_map.get("LANGFUSE_INIT_PROJECT_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL") or "http://127.0.0.1:3000"

    forwarder = (
        LangfuseForwarder(public_key=public_key, secret_key=secret_key, base_url=base_url)
        if (public_key and secret_key)
        else None
    )
    evaluator = JsonlEval(args.runs_dir, forwarder=forwarder)

    with (
        use_eval(evaluator),
        evaluator.run(
            args.run_id,
            {"variant": "B_ir", "prompt_version": "p3-smoke", "model": "dummy-local", "repetition": 1},
        ),
    ):
        with evaluator.stage("diagram.author", prompt_version="p3-smoke", session_id=args.run_id):
            with evaluator.llm_call("diagram:generate", "dummy-local", "p3-smoke", role="diagrammer") as obs:
                obs.update(tokens_in=150, tokens_out=85, attempts=1, method="json_schema", latency_ms=12)
            evaluator.score("lint_ok_first_try", True, scope="stage")
            evaluator.score("fix_rounds", 0, scope="stage")
        with evaluator.stage("diagram.render", diagram_type="mermaid") as render_obs:
            render_obs.update(renderer="mmdc", ok=True)
            evaluator.score("acceptance_ok", True, scope="stage")
        evaluator.score("coverage_gaps", 0, scope="trace")
        evaluator.score("qa_ok", True, scope="trace")

    jsonl_path = args.runs_dir / args.run_id / "run.jsonl"
    records = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(f"JSONL written: {jsonl_path} ({len(records)} events)")

    if args.verify_langfuse:
        if not (public_key and secret_key):
            print("ERROR: Langfuse public/secret key missing for verification.")
            return 1
        token = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode("ascii")
        headers = {"Authorization": f"Basic {token}"}
        deadline = time.monotonic() + 30.0
        matched: list[dict] = []
        while time.monotonic() < deadline:
            resp = httpx.get(
                f"{base_url.rstrip('/')}/api/public/v2/observations",
                params={"name": f"run:{args.run_id}", "limit": 10},
                headers=headers,
                timeout=5.0,
            )
            resp.raise_for_status()
            data = resp.json().get("data", [])
            if data:
                matched = data
                break
            time.sleep(1.5)
        if not matched:
            print(f"ERROR: Trace for run:{args.run_id} did not appear in Langfuse within 30s.")
            return 1
        trace_id = matched[0].get("traceId")
        obs_resp = httpx.get(
            f"{base_url.rstrip('/')}/api/public/v2/observations",
            params={"traceId": trace_id, "limit": 50},
            headers=headers,
            timeout=5.0,
        )
        obs_resp.raise_for_status()
        obs_names = sorted(str(o.get("name")) for o in obs_resp.json().get("data", []))
        print(f"Langfuse verified traceId={trace_id} observations={obs_names}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Spike S2 runner: validates the golden set, estimates GATE G3 call counts, and executes variants A/B/C."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from compare_runs import format_markdown_table, summarize_runs  # type: ignore[import-not-found]  # noqa: E402

from ba_agent.config import get_config  # noqa: E402
from ba_agent.mermaid_utils import validate_mermaid  # noqa: E402
from ba_agent.models import ModelGateway  # noqa: E402
from s2.ir import ProcessDiagram, coverage_errors, lint_process_diagram  # type: ignore[import-not-found]  # noqa: E402
from s2.variants import (  # type: ignore[import-not-found]  # noqa: E402
    GoldenCase,
    load_golden_cases,
    run_reviewer_benchmark,
    run_variant_a,
    run_variant_b,
    run_variant_c,
)

DEFAULT_CASES_DIR = REPO_ROOT / "tests" / "golden" / "diagrams" / "cases"
DEFAULT_RUNS_DIR = REPO_ROOT / ".scratch" / "eval" / "s2_runs"


def validate_golden_set(cases: list[GoldenCase]) -> dict[str, Any]:
    """Validate all golden cases and seeded defects deterministically offline."""
    errors: list[str] = []
    seeded_count = 0
    taxonomy_seen: set[str] = set()
    size_counts: dict[str, int] = {}

    for case in cases:
        if case.meta.get("source") not in {"synthetic", "approved"}:
            errors.append(f"{case.case_id}: meta.source must be synthetic or approved")
        sc = str(case.meta.get("size_class") or "unknown")
        size_counts[sc] = size_counts.get(sc, 0) + 1

        lint_errs, _ = lint_process_diagram(case.reference_ir)
        if lint_errs:
            errors.append(f"{case.case_id}: reference_ir lint errors: {lint_errs}")
        cov_errs = coverage_errors(case.reference_ir, case.spec_rows)
        if cov_errs:
            errors.append(f"{case.case_id}: reference_ir coverage errors: {cov_errs}")
        mmd_rep = validate_mermaid(case.baseline_mmd)
        if not mmd_rep.ok:
            errors.append(f"{case.case_id}: baseline.mmd invalid: {mmd_rep.errors}")

        for sf in case.seeded_files:
            seeded_count += 1
            payload = json.loads(sf.read_text(encoding="utf-8"))
            ProcessDiagram.model_validate(payload["diagram_ir"])
            for exp in payload.get("expected") or []:
                taxonomy_seen.add(str(exp.get("type") or ""))

    return {
        "cases": len(cases),
        "seeded": seeded_count,
        "taxonomy_seen": sorted(taxonomy_seen),
        "size_counts": size_counts,
        "errors": errors,
    }


def estimate_calls(cases: list[GoldenCase], *, reps: int = 3) -> dict[str, Any]:
    """Compute min / typical / max LLM call counts for Gate G3 approval."""
    n_cases = len(cases)
    n_seeded = sum(len(c.seeded_files) for c in cases)
    n_clean_rev = max(0, n_cases - n_seeded)  # or 8 clean cases

    # Per run bounds:
    # A_mermaid_text: 1 author + 0..1 repair = 1..2 calls
    # B_ir: 1 author + 0..2 fix rounds = 1..3 calls
    # C_ir_review: 1 author + 0..2 fix rounds + 1..2 review rounds = 2..5 calls
    # Reviewer benchmark: (n_seeded + n_clean_rev) * reps * 1 call
    a_runs = n_cases * reps
    b_runs = n_cases * reps
    c_runs = n_cases * reps
    rev_runs = (n_seeded + n_clean_rev) * reps

    a_min, a_typ, a_max = a_runs * 1, round(a_runs * 1.25), a_runs * 2
    b_min, b_typ, b_max = b_runs * 1, round(b_runs * 1.3), b_runs * 3
    c_min, c_typ, c_max = c_runs * 2, round(c_runs * 2.8), c_runs * 5
    r_min, r_typ, r_max = rev_runs, rev_runs, rev_runs

    return {
        "cases": n_cases,
        "seeded": n_seeded,
        "clean_reviewer_cases": n_clean_rev,
        "repetitions": reps,
        "author_variants_runs": a_runs + b_runs + c_runs,
        "reviewer_benchmark_runs": rev_runs,
        "calls": {
            "A_mermaid_text": {"min": a_min, "typical": a_typ, "max": a_max},
            "B_ir": {"min": b_min, "typical": b_typ, "max": b_max},
            "C_ir_review": {"min": c_min, "typical": c_typ, "max": c_max},
            "C_reviewer_benchmark": {"min": r_min, "typical": r_typ, "max": r_max},
            "total": {
                "min": a_min + b_min + c_min + r_min,
                "typical": a_typ + b_typ + c_typ + r_typ,
                "max": a_max + b_max + c_max + r_max,
            },
        },
    }


def _probe_servers() -> dict[str, str]:
    cfg = get_config()
    out: dict[str, str] = {"active_provider": cfg.provider}
    for name, url in [("strata", cfg.strata.base_url), ("lmstudio", cfg.lmstudio.base_url)]:
        try:
            resp = httpx.get(f"{url.rstrip('/')}/models", timeout=2.0)
            out[name] = f"UP (HTTP {resp.status_code})"
        except Exception as exc:  # noqa: BLE001 - readiness probe only
            out[name] = f"DOWN ({type(exc).__name__})"
    return out


def _is_run_done(runs_dir: Path, run_id: str) -> bool:
    path = runs_dir / run_id / "run.jsonl"
    if not path.is_file():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            if json.loads(line).get("event") == "run_end":
                return True
        except json.JSONDecodeError:
            continue
    return False


def build_threshold_report(runs_dir: Path) -> str:
    """Compute raw counts and rates against pre-registered thresholds in ``thresholds.md``."""
    summary = summarize_runs(runs_dir)
    if not summary:
        return "_No runs found._"

    lines: list[str] = ["## Threshold Scorecard (Raw Counts)"]
    a_info = summary.get("A_mermaid_text")
    b_info = summary.get("B_ir")
    c_info = summary.get("C_ir_review")
    rs_info = summary.get("C_reviewer_seeded")
    rc_info = summary.get("C_reviewer_clean")

    if a_info and b_info:
        a_l1 = a_info["bool_scores"].get("lint_ok_le_1_round", {})
        b_l1 = b_info["bool_scores"].get("lint_ok_le_1_round", {})
        a_cov = a_info["num_scores"].get("coverage_gaps", {})
        b_cov = b_info["num_scores"].get("coverage_gaps", {})
        lines.append(
            f"- `B_ir` lint-clean <=1 round: {b_l1.get('passed', 0)}/{b_l1.get('total', 0)} "
            f"({b_l1.get('rate', 0.0) * 100:.1f}%) vs `A_mermaid_text` "
            f"{a_l1.get('passed', 0)}/{a_l1.get('total', 0)} ({a_l1.get('rate', 0.0) * 100:.1f}%)"
        )
        lines.append(
            f"- `B_ir` coverage gaps: sum={int(b_cov.get('sum', 0))} (mean={b_cov.get('mean', 0.0):.2f}, "
            f"n={b_cov.get('count', 0)}) vs `A_mermaid_text` "
            f"sum={int(a_cov.get('sum', 0))} (mean={a_cov.get('mean', 0.0):.2f}, n={a_cov.get('count', 0)})"
        )
    if c_info:
        app = c_info["bool_scores"].get("approved", {})
        lines.append(
            f"- `C_ir_review` approved: {app.get('passed', 0)}/{app.get('total', 0)} "
            f"({app.get('rate', 0.0) * 100:.1f}%), LLM calls={c_info['llm_calls']}, "
            f"mean_latency_ms={c_info['mean_latency_ms']}"
        )
    if rs_info:
        caught = rs_info["num_scores"].get("seeded_defects_caught", {})
        passed = int(caught.get("sum", 0))
        total = int(caught.get("count", 0))
        rate = (passed / total * 100.0) if total else 0.0
        lines.append(f"- `C_reviewer_seeded` catch rate: {passed}/{total} ({rate:.1f}%, threshold >= 70%)")
    if rc_info:
        fps = rc_info["num_scores"].get("false_positives", {})
        lines.append(
            f"- `C_reviewer_clean` false positives: sum={int(fps.get('sum', 0))} across {int(fps.get('count', 0))} "
            f"clean diagrams (mean={fps.get('mean', 0.0):.2f}/diagram, threshold <= 0.50)"
        )
    total_calls = sum(v.get("llm_calls", 0) for v in summary.values())
    lines.append(f"- Total LLM calls logged: {total_calls}")
    return "\n".join(lines)


async def _execute_all(
    cases: list[GoldenCase],
    *,
    variants: list[str],
    reps: int,
    runs_dir: Path,
    model_override: str | None,
    base_url: str | None = None,
    resume: bool = False,
    use_langfuse: bool = False,
) -> None:
    os.environ["BA_EVAL_ENABLED"] = "1"
    os.environ["BA_EVAL_DIR"] = str(runs_dir)
    if not use_langfuse:
        os.environ.pop("LANGFUSE_PUBLIC_KEY", None)
        os.environ.pop("LANGFUSE_SECRET_KEY", None)

    cfg = get_config().model_copy(deep=True)
    if base_url:
        cfg.provider = "strata"
        cfg.strata.base_url = base_url.rstrip("/")
        cfg.strata.default_model = model_override or cfg.strata.default_model

    gateway = ModelGateway(cfg)
    scheduled: list[tuple[str, GoldenCase, int, Path | None, str]] = []
    for rep in range(1, reps + 1):
        for case in cases:
            if "A" in variants:
                scheduled.append(("A", case, rep, None, f"A__{case.case_id}__r{rep}"))
            if "B" in variants:
                scheduled.append(("B", case, rep, None, f"B__{case.case_id}__r{rep}"))
            if "C" in variants:
                scheduled.append(("C", case, rep, None, f"C__{case.case_id}__r{rep}"))
            if "REV" in variants:
                if case.seeded_files:
                    for sf in case.seeded_files:
                        scheduled.append(("REV", case, rep, sf, f"C_rev__{case.case_id}__seeded_{sf.stem}__r{rep}"))
                else:
                    scheduled.append(("REV", case, rep, None, f"C_rev__{case.case_id}__clean__r{rep}"))

    total = len(scheduled)
    try:
        for idx, (var, case, rep, seeded_file, run_id) in enumerate(scheduled, start=1):
            if resume and _is_run_done(runs_dir, run_id):
                print(f"[{idx}/{total}] SKIP (done) {run_id}", flush=True)
                continue
            if var == "A":
                res = await run_variant_a(gateway, case, repetition=rep, model_override=model_override)
            elif var == "B":
                res = await run_variant_b(gateway, case, repetition=rep, model_override=model_override)
            elif var == "C":
                res = await run_variant_c(gateway, case, repetition=rep, model_override=model_override)
            else:
                res = await run_reviewer_benchmark(
                    gateway, case, seeded_file=seeded_file, repetition=rep, model_override=model_override
                )
            print(f"[{idx}/{total}] DONE {run_id} -> {json.dumps(res, ensure_ascii=False)[:140]}", flush=True)
    finally:
        await gateway.aclose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Spike S2 golden-set benchmark runner.")
    parser.add_argument("--cases-dir", type=Path, default=DEFAULT_CASES_DIR)
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--variants", default="A,B,C,REV")
    parser.add_argument("--cases", default=None, help="Optional comma-separated case_id filter.")
    parser.add_argument("--model", default=None)
    parser.add_argument("--base-url", default=None, help="Override OpenAI-compatible base URL in memory.")
    parser.add_argument("--resume", action="store_true", help="Skip run_ids that already have a completed run_end.")
    parser.add_argument("--use-langfuse", action="store_true", help="Keep Langfuse env vars enabled (default off).")
    parser.add_argument("--summarize-only", action="store_true", help="Summarize existing JSONL runs and exit.")
    parser.add_argument("--dry-run", action="store_true", help="Validate golden set and print Gate G3 estimate only.")
    parser.add_argument("--execute", action="store_true", help="Run live LLM calls (requires --confirm-llm-calls).")
    parser.add_argument(
        "--confirm-llm-calls",
        action="store_true",
        help="Explicit Gate G3 safety guard confirming LLM spend/calls.",
    )
    args = parser.parse_args()

    if args.summarize_only:
        print(format_markdown_table(summarize_runs(args.runs_dir)))
        print()
        print(build_threshold_report(args.runs_dir))
        return 0

    cases = load_golden_cases(args.cases_dir)
    if args.cases:
        allowed = {c.strip() for c in args.cases.split(",") if c.strip()}
        cases = [c for c in cases if c.case_id in allowed]

    validation = validate_golden_set(cases)
    if validation["errors"]:
        print("VALIDATION ERRORS:", file=sys.stderr)
        for err in validation["errors"]:
            print(f"  - {err}", file=sys.stderr)
        return 1

    est = estimate_calls(cases, reps=args.reps)
    if args.dry_run or not args.execute:
        servers = _probe_servers()
        report = {"validation": validation, "estimate": est, "servers": servers}
        print(json.dumps(report, indent=2))
        return 0

    if not args.confirm_llm_calls:
        print("ERROR: Refusing live LLM execution without --confirm-llm-calls (Gate G3 guard).", file=sys.stderr)
        return 2

    variants = [v.strip().upper() for v in args.variants.split(",") if v.strip()]
    asyncio.run(
        _execute_all(
            cases,
            variants=variants,
            reps=args.reps,
            runs_dir=args.runs_dir,
            model_override=args.model,
            base_url=args.base_url,
            resume=args.resume,
            use_langfuse=args.use_langfuse,
        )
    )
    print(format_markdown_table(summarize_runs(args.runs_dir)))
    print()
    print(build_threshold_report(args.runs_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

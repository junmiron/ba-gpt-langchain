#!/usr/bin/env python3
"""Aggregate local ``*/run.jsonl`` evaluation logs into a per-variant comparison table.

Offline counterpart to Langfuse (Design Section 15.5 / Spike Plan Section 5.4). Works with zero
containers or network services.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def load_run_files(runs_dir: Path) -> list[Path]:
    """Return sorted ``run.jsonl`` files under *runs_dir*."""
    if not runs_dir.exists():
        return []
    return sorted(runs_dir.rglob("run.jsonl"))


def summarize_runs(runs_dir: Path) -> dict[str, dict[str, Any]]:
    """Parse ``run.jsonl`` logs under *runs_dir* and return per-variant aggregates."""
    by_variant: dict[str, dict[str, Any]] = {}

    for run_file in load_run_files(runs_dir):
        events: list[dict[str, Any]] = []
        for raw in run_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line:
                continue
            events.append(json.loads(line))
        if not events:
            continue

        variant = "default"
        run_ok = True
        latency_ms: float | None = None
        llm_calls = 0
        bool_scores: dict[str, list[bool]] = defaultdict(list)
        num_scores: dict[str, list[float]] = defaultdict(list)

        for ev in events:
            kind = ev.get("event")
            if kind == "run_start":
                meta = ev.get("meta") or {}
                variant = str(meta.get("variant") or "default")
            elif kind == "run_end":
                run_ok = bool(ev.get("ok", True))
                if isinstance(ev.get("latency_ms"), (int, float)):
                    latency_ms = float(ev["latency_ms"])
            elif kind == "llm_call":
                llm_calls += 1
                attrs = ev.get("attrs") or {}
                for tk in ("tokens_in", "tokens_out"):
                    val = attrs.get(tk)
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        num_scores[tk].append(float(val))
            elif kind == "score":
                name = str(ev.get("name") or "")
                val = ev.get("value")
                if not name:
                    continue
                if isinstance(val, bool):
                    bool_scores[name].append(val)
                elif isinstance(val, (int, float)):
                    num_scores[name].append(float(val))

        bucket = by_variant.setdefault(
            variant,
            {
                "runs": 0,
                "ok_runs": 0,
                "llm_calls": 0,
                "latencies_ms": [],
                "bool_scores": defaultdict(list),
                "num_scores": defaultdict(list),
            },
        )
        bucket["runs"] += 1
        if run_ok:
            bucket["ok_runs"] += 1
        bucket["llm_calls"] += llm_calls
        if latency_ms is not None:
            bucket["latencies_ms"].append(latency_ms)
        for name, vals in bool_scores.items():
            bucket["bool_scores"][name].extend(vals)
        for name, vals in num_scores.items():
            bucket["num_scores"][name].extend(vals)

    summary: dict[str, dict[str, Any]] = {}
    for variant in sorted(by_variant):
        b = by_variant[variant]
        latencies = b["latencies_ms"]
        bool_out = {
            k: {
                "passed": sum(1 for v in vals if v),
                "total": len(vals),
                "rate": round(sum(1 for v in vals if v) / len(vals), 4) if vals else 0.0,
            }
            for k, vals in sorted(b["bool_scores"].items())
        }
        num_out = {
            k: {
                "mean": round(sum(vals) / len(vals), 4) if vals else 0.0,
                "sum": round(sum(vals), 4),
                "count": len(vals),
            }
            for k, vals in sorted(b["num_scores"].items())
        }
        summary[variant] = {
            "runs": b["runs"],
            "ok_runs": b["ok_runs"],
            "llm_calls": b["llm_calls"],
            "mean_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "bool_scores": bool_out,
            "num_scores": num_out,
        }
    return summary


def format_markdown_table(summary: dict[str, dict[str, Any]]) -> str:
    """Render *summary* as a compact Markdown comparison table."""
    if not summary:
        return "_No run.jsonl files found._"

    bool_keys = sorted({k for v in summary.values() for k in v["bool_scores"]})
    num_keys = sorted({k for v in summary.values() for k in v["num_scores"]})
    headers = ["variant", "runs", "ok_runs", "llm_calls", "mean_latency_ms", *bool_keys, *num_keys]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] + ["---:"] * (len(headers) - 1)) + " |",
    ]
    for variant, info in summary.items():
        row = [
            variant,
            str(info["runs"]),
            str(info["ok_runs"]),
            str(info["llm_calls"]),
            f"{info['mean_latency_ms']:.1f}" if info["mean_latency_ms"] is not None else "—",
        ]
        for k in bool_keys:
            stat = info["bool_scores"].get(k)
            row.append(f"{stat['passed']}/{stat['total']} ({stat['rate'] * 100:.0f}%)" if stat else "—")
        for k in num_keys:
            stat = info["num_scores"].get(k)
            row.append(f"{stat['mean']:.2f} (n={stat['count']})" if stat else "—")
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare JSONL evaluation runs across variants.")
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=Path(".scratch/eval/runs"),
        help="Directory containing <run_id>/run.jsonl files (default: .scratch/eval/runs)",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON summary instead of Markdown.")
    args = parser.parse_args()

    summary = summarize_runs(args.runs_dir)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(format_markdown_table(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

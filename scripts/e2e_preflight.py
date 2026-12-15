#!/usr/bin/env python3
"""Preflight gate for live E2E legs — the arm checklist, enforced instead of prose.

The canonical policy (`docs/e2e_policy_20261205.md`, action item "Write
scripts/e2e_preflight.py") and the runbook (`docs/e2e_runbook.md`, "Arm checklist")
name what must be true before a leg launches. This script checks each item against
a staged leg root and exits non-zero when any requirement is unmet, so a broken arm
fails here instead of mid-leg:

1. The leg root exists.
2. The config is parseable YAML; every `paths:` entry (state_dir, outputs_dir,
   logs_dir, prompts_dir) is absolute and lives under the leg root — the runbook's
   "config absolute paths: repointed to the leg root".
3. The leg's prompts copy is diff-identical to the repo's `prompts/` — same file
   set, same bytes (policy: "not just present"; TemplateNotFound kills a leg with
   an empty dir, and a partial copy fails later anyway).
4. `launch_record.txt` carries the config sha256, the launched tree's git SHA, and
   the named question / trigger / pending-entry citations (runbook items).
5. The gateway probe runs fresh (GET `{base_url}/models`) and its cmd + stdout are
   saved to the leg root; `--skip-probe` verifies a saved probe exists instead
   (the re-run case).
6. `.scratch/reports/e2e/` exists (created if missing); any existing driver log carries the
   PID suffix the harness opens at launch (`e2e_driver_<ts>_<pid>.log`).
7. The working tree is clean at the leg's git toplevel (or a pinned worktree).
8. The leg's PDF engine resolves to Typst — `BA_TYPST_BIN` (an existing file) →
   `typst` on PATH → the tree's `vendor/typst/`; the arm fails when the engine would
   resolve to ReportLab (owner rule 2026-12-15; add-preflight-pdf-engine-gate).

Usage (git-bash, from the repo root):

    .venv/Scripts/python scripts/e2e_preflight.py --leg-root .scratch/reports/e2e/<run-id>
    .venv/Scripts/python scripts/e2e_preflight.py --leg-root <dir> \
        [--config <yaml>] [--base-url URL] [--skip-probe]

`--config` defaults to `$BA_CONFIG`, then `<leg-root>/config.yaml`. The probe's
base URL defaults to the config's active provider section (`provider` key, then
`<provider>.base_url`; `api_key` sent as a bearer token when set); `--base-url`
overrides. Exit 0 only when every check passes. The script writes only into the
leg root (probe artifacts) and `.scratch/reports/e2e/` (created if missing). Standalone by
design: it never imports `ba_agent`, so the gate cannot inherit app config state.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import httpx
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DRIVER_LOG_RE = re.compile(r"e2e_driver_.+_\d+\.log$")
PATH_KEYS = ("state_dir", "outputs_dir", "logs_dir", "prompts_dir")

Results = list[tuple[str, bool, str]]


def git(args: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout.strip()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_map(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): sha256_file(p) for p in sorted(root.rglob("*")) if p.is_file()}


def resolve_pdf_engine(
    repo_root: Path,
    env: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] | None = None,
) -> tuple[str | None, str]:
    """Resolve the leg's PDF engine exactly the way `ba_agent.artifacts.typst.find_typst` does.

    The script never imports the app (standalone by design — see the module docstring),
    so the resolution order is mirrored here: `BA_TYPST_BIN` when it names an existing
    file, then `typst` on `PATH`, then a binary under `<repo_root>/vendor/typst/`.
    Returns `("typst", detail)` or `(None, detail)`. Owner rule 2026-12-15
    (add-preflight-pdf-engine-gate): legs must run Typst, so a ReportLab resolution
    fails the arm instead of launching.
    """
    env = os.environ if env is None else env
    which = shutil.which if which is None else which
    notes: list[str] = []
    override = (env.get("BA_TYPST_BIN") or "").strip()
    if override:
        if Path(override).is_file():
            return "typst", f"BA_TYPST_BIN -> {override}"
        notes.append(f"BA_TYPST_BIN set but not a file: {override}")
    on_path = which("typst")
    if on_path:
        detail = f"typst on PATH -> {on_path}"
        return "typst", f"{notes[0]} (skipped); {detail}" if notes else detail
    vendor = repo_root / "vendor" / "typst"
    if vendor.is_dir():
        for pattern in ("typst*.exe", "typst"):
            for candidate in sorted(vendor.rglob(pattern)):
                if candidate.is_file():
                    detail = f"vendored binary -> {candidate}"
                    return "typst", f"{notes[0]} (skipped); {detail}" if notes else detail
    return None, "; ".join(
        [
            *notes,
            "no Typst binary resolves: BA_TYPST_BIN unset or not a file, `typst` not on"
            " PATH, nothing under vendor/typst/ — set BA_TYPST_BIN to the main checkout's"
            " vendored binary (vendor/typst/<platform>/typst.exe) at arm time"
            " (owner rule 2026-12-15: legs run Typst)",
        ]
    )


def report(results: Results) -> int:
    for name, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name} -- {detail}")
    failed = sum(1 for _, ok, _ in results if not ok)
    total = len(results)
    if failed:
        print(f"PREFLIGHT: {total - failed}/{total} checks pass -- DO NOT LAUNCH")
        return 1
    print(f"PREFLIGHT: {total}/{total} checks pass -- arm is launchable")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E2E leg preflight -- the runbook arm checklist, enforced.")
    parser.add_argument("--leg-root", required=True, type=Path, help="staged leg root directory")
    parser.add_argument(
        "--config", type=Path, default=None, help="arm config YAML (default: $BA_CONFIG, then <leg-root>/config.yaml)"
    )
    parser.add_argument(
        "--base-url", default=None, help="gateway base URL override (default: config's active provider section)"
    )
    parser.add_argument(
        "--skip-probe", action="store_true", help="verify a saved probe artifact instead of running a fresh one"
    )
    args = parser.parse_args(argv)

    results: Results = []

    def record(name: str, ok: bool, detail: str) -> bool:
        results.append((name, ok, detail))
        return ok

    leg_root = args.leg_root.resolve()

    # 1 -- leg root exists.
    if not record("leg root", leg_root.is_dir(), str(leg_root) if leg_root.is_dir() else f"missing: {leg_root}"):
        return report(results)

    # 2 -- config parses; its sha feeds check 4.
    cfg_path = args.config
    if cfg_path is None:
        env_cfg = os.environ.get("BA_CONFIG")
        cfg_path = Path(env_cfg) if env_cfg else leg_root / "config.yaml"
    cfg_path = Path(cfg_path).resolve()
    cfg_data: object = {}
    cfg_sha = ""
    if not cfg_path.is_file():
        record("config", False, f"missing: {cfg_path}")
    else:
        try:
            loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            cfg_sha = sha256_file(cfg_path)
            record("config", True, f"{cfg_path.name} parsed, sha256 {cfg_sha[:16]}...")
            cfg_data = loaded if isinstance(loaded, dict) else {}
        except (yaml.YAMLError, OSError) as exc:
            record("config", False, f"unparseable: {exc}")

    # 2b -- every paths: entry absolute and under the leg root.
    if cfg_data:
        paths = cfg_data.get("paths")
        paths = paths if isinstance(paths, dict) else {}
        bad: list[str] = []
        for key in PATH_KEYS:
            value = paths.get(key)
            if value is None:
                bad.append(f"{key} absent (a relative default would write into the repo)")
                continue
            entry = Path(str(value))
            if not entry.is_absolute():
                bad.append(f"{key} is relative: {value}")
            elif not entry.resolve().is_relative_to(leg_root):
                bad.append(f"{key} escapes the leg root: {entry}")
        record("config paths", not bad, "; ".join(bad) if bad else "all four absolute and under the leg root")

    # 3 -- prompts copy diff-identical to the repo's.
    prompts_dst_value = (cfg_data.get("paths") or {}).get("prompts_dir") if isinstance(cfg_data, dict) else None
    prompts_dst = Path(str(prompts_dst_value)) if prompts_dst_value else leg_root / "prompts"
    prompts_src = REPO_ROOT / "prompts"
    if not prompts_src.is_dir():
        record("prompts copy", False, f"repo prompts/ missing: {prompts_src}")
    elif not prompts_dst.is_dir():
        record("prompts copy", False, f"leg prompts dir missing: {prompts_dst}")
    else:
        src_map, dst_map = file_map(prompts_src), file_map(prompts_dst)
        problems: list[str] = []
        missing = sorted(set(src_map) - set(dst_map))
        extra = sorted(set(dst_map) - set(src_map))
        differing = sorted(name for name in set(src_map) & set(dst_map) if src_map[name] != dst_map[name])
        if missing:
            problems.append(f"missing: {', '.join(missing)}")
        if extra:
            problems.append(f"extra: {', '.join(extra)}")
        if differing:
            problems.append(f"byte-differing: {', '.join(differing)}")
        detail = "; ".join(problems) if problems else f"{len(src_map)} file(s), diff-identical to repo prompts/"
        record("prompts copy", not problems, f"{prompts_dst} -- {detail}")

    # 4 -- launch record carries the required fields.
    tree_cwd = REPO_ROOT
    toplevel_rc, toplevel = git(["rev-parse", "--show-toplevel"], leg_root)
    if toplevel_rc == 0:
        tree_cwd = Path(toplevel)
    tree_rc, tree_sha = git(["rev-parse", "HEAD"], tree_cwd)
    record_path = leg_root / "launch_record.txt"
    if not record_path.is_file():
        record("launch record", False, f"missing: {record_path}")
    else:
        text = record_path.read_text(encoding="utf-8", errors="replace").lower()
        needs: list[str] = []
        if cfg_sha and cfg_sha not in text:
            needs.append("config sha256")
        if tree_rc == 0 and tree_sha and tree_sha not in text:
            needs.append(f"launched tree git SHA ({tree_sha[:12]}...)")
        for word in ("question", "trigger", "pending"):
            if word not in text:
                needs.append(f"a mention of {word!r}")
        record(
            "launch record", not needs, "all required fields present" if not needs else f"missing: {'; '.join(needs)}"
        )

    # 5 -- gateway probe: fresh run, or a saved artifact on re-runs.
    base_url = args.base_url
    api_key = ""
    if base_url is None and cfg_data:
        provider = str(cfg_data.get("provider", "strata")).strip().lower()
        section = cfg_data.get(provider)
        section = section if isinstance(section, dict) else {}
        base_url = section.get("base_url")
        api_key = str(section.get("api_key") or "")
    if not base_url:
        record("gateway probe", False, "no base_url (config provider section missing; pass --base-url)")
    elif args.skip_probe:
        saved = sorted(leg_root.glob("gateway_probe_*.stdout.txt"))
        ok = bool(saved) and saved[-1].stat().st_size > 0
        record(
            "gateway probe", ok, f"--skip-probe: saved probe {'found ' + saved[-1].name if ok else 'missing or empty'}"
        )
    else:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        cmd_line = f"GET {base_url}/models (httpx, timeout 10s)"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        try:
            with httpx.Client(base_url=str(base_url), timeout=10.0) as client:
                response = client.get("/models", headers=headers)
            ok = response.status_code == 200
            body = response.text
        except httpx.HTTPError as exc:
            ok, body = False, f"<probe error: {exc}>"
        (leg_root / f"gateway_probe_{stamp}.cmd.txt").write_text(cmd_line + "\n", encoding="utf-8")
        (leg_root / f"gateway_probe_{stamp}.stdout.txt").write_text(body, encoding="utf-8")
        record("gateway probe", bool(ok), f"{base_url}/models -- saved gateway_probe_{stamp}.cmd.txt/.stdout.txt")

    # 6 -- .scratch/reports/e2e/ present; driver logs carry the PID suffix.
    e2e_dir = REPO_ROOT / ".scratch" / "reports" / "e2e"
    e2e_dir.mkdir(parents=True, exist_ok=True)
    logs = sorted(e2e_dir.glob("e2e_driver_*.log"))
    bad_logs = [p.name for p in logs if not DRIVER_LOG_RE.match(p.name)]
    if bad_logs:
        detail = f"driver log(s) without the PID suffix: {', '.join(bad_logs)}"
    elif logs:
        detail = f"{len(logs)} driver log(s), all PID-suffixed"
    else:
        detail = "none yet -- the harness opens e2e_driver_<ts>_<pid>.log at launch"
    record("e2e reports dir + driver log", not bad_logs, f".scratch/reports/e2e/ present; {detail}")

    # 7 -- clean tree at the leg's git toplevel.
    status_rc, porcelain = git(["status", "--porcelain"], tree_cwd)
    if status_rc != 0:
        record("clean tree", False, f"git status failed in {tree_cwd}")
    else:
        lines = [line for line in porcelain.splitlines() if line.strip()]
        where = str(tree_cwd) + ("" if tree_cwd == REPO_ROOT else " (pinned worktree)")
        record("clean tree", not lines, f"{len(lines)} change(s) at {where}" if lines else f"clean at {where}")

    # 8 -- the leg's PDF engine resolves to Typst (owner rule 2026-12-15: legs run
    # Typst; BA_TYPST_BIN is set to the main checkout's vendored binary at arm time).
    engine, engine_detail = resolve_pdf_engine(REPO_ROOT)
    record("pdf engine (must be Typst)", engine == "typst", engine_detail)

    return report(results)


if __name__ == "__main__":
    sys.exit(main())

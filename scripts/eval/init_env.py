#!/usr/bin/env python3
"""Generate cryptographic secrets and headless init settings for local Langfuse.

Writes ``.scratch/eval/.env`` (never overwriting an existing ``.env`` unless ``--force`` is passed).
Matches Langfuse's recommended key formats without spaces around ``=``.
"""

from __future__ import annotations

import argparse
import secrets
from pathlib import Path


def build_env_text() -> str:
    minio_secret = secrets.token_hex(16)
    lines = [
        f"SALT={secrets.token_hex(32)}",
        f"ENCRYPTION_KEY={secrets.token_hex(32)}",
        f"NEXTAUTH_SECRET={secrets.token_hex(32)}",
        "NEXTAUTH_URL=http://127.0.0.1:3000",
        "TELEMETRY_ENABLED=false",
        f"POSTGRES_PASSWORD={secrets.token_hex(16)}",
        f"CLICKHOUSE_PASSWORD={secrets.token_hex(16)}",
        f"REDIS_AUTH={secrets.token_hex(16)}",
        f"MINIO_ROOT_PASSWORD={minio_secret}",
        # Headless bootstrap: creates local org/project/keys cleanly on first boot.
        "LANGFUSE_INIT_ORG_ID=ba-eval-org",
        "LANGFUSE_INIT_ORG_NAME=BA-Eval",
        "LANGFUSE_INIT_PROJECT_ID=ba-eval-proj",
        "LANGFUSE_INIT_PROJECT_NAME=ba-langchain-eval",
        f"LANGFUSE_INIT_PROJECT_PUBLIC_KEY=pk-lf-{secrets.token_hex(16)}",
        f"LANGFUSE_INIT_PROJECT_SECRET_KEY=sk-lf-{secrets.token_hex(16)}",
        "LANGFUSE_INIT_USER_EMAIL=eval@localhost.localdomain",
        "LANGFUSE_INIT_USER_NAME=EvalRunner",
        f"LANGFUSE_INIT_USER_PASSWORD={secrets.token_hex(16)}",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Create local .scratch/eval/.env for Langfuse Docker Compose.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(".scratch/eval/.env"),
        help="Destination env file (default: .scratch/eval/.env)",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite an existing env file.")
    args = parser.parse_args()

    if args.out.exists() and not args.force:
        print(f"{args.out} already exists — refusing to overwrite (pass --force to regenerate).")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build_env_text(), encoding="utf-8")
    print(f"Wrote local Langfuse secrets to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

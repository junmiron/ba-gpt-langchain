"""Prompt templates live in ``prompts/*.md.j2`` (Jinja2) so they are editable without touching code.

This fixes the v1 duplication problem: prompts existed both in ``agents_config.yaml`` and inline in
``app2.py``, already out of sync. Here there is exactly one file per model step, versioned with the code.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from .config import get_config
from .prompt_context import PROMPT_CONTRACTS


class PromptContextError(ValueError):
    """A prompt was rendered with a context that does not match its contract."""


@lru_cache(maxsize=1)
def _env() -> Environment:
    prompts_dir = _prompts_dir()
    return Environment(
        loader=FileSystemLoader(str(prompts_dir)),
        undefined=StrictUndefined,
        autoescape=select_autoescape(default_for_string=False, default=False),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=False,
    )


def _prompts_dir() -> Path:
    cfg = get_config()
    directory = Path(cfg.paths.prompts_dir)
    if not directory.is_absolute():
        directory = cfg.root / directory
    if not directory.exists():  # dev checkout: templates live in the repo-root ``prompts/`` folder
        directory = Path(__file__).resolve().parents[2] / "prompts"
    return directory


def template_identity(name: str) -> dict[str, str]:
    """Which template file a role actually ran on, and its hash.

    The E2E harness can stage an alternative stakeholder persona over `human.md.j2`, and until now the only trace of
    that was a sidecar `persona_hash.txt` written by the script. Two legs that answered differently were otherwise
    indistinguishable in `metadata.json`, which is where every comparison starts. Recording the resolved path and the
    hash of the file that was in force makes the persona a measured property of the run instead of a claim about it.
    """
    path = _prompts_dir() / f"{name}.md.j2"
    if not path.exists():
        return {"name": name, "path": "", "sha256": ""}
    return {"name": name, "path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:16]}


def render(name: str, **context) -> tuple[str, str]:
    """Render ``<name>`` into ``(system_prompt, user_prompt)``.

    The context is validated against the template's contract first (see :mod:`ba_agent.prompt_context`),
    so a misspelled or missing variable fails fast and offline instead of mid-interview.

    Templates may be split with a literal line ``---USER---`` so both halves stay in one readable file.
    A template without the marker is entirely the system prompt and the user part is empty: callers such as
    the chat agent supply the user message themselves, and a generic fallback would discard the persona.
    """
    contract = PROMPT_CONTRACTS.get(name)
    if contract is not None:
        try:
            context = contract(**context).model_dump()
        except Exception as exc:
            raise PromptContextError(f"prompt '{name}' context is invalid: {exc}") from exc
    template = _env().get_template(f"{name}.md.j2")
    text = template.render(**context).strip()
    if "---USER---" in text:
        system_part, _, user_part = text.partition("---USER---")
        return system_part.strip(), user_part.strip()
    return text, ""

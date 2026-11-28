"""Canonical gap counters over one or more finished run bundles — offline, no model calls.

Judged by numbers, one place: the TBD and open-question counters every baseline report quotes. The
confirmation-session change (`openspec/changes/add-reviewer-confirmation-session`) that first needed them was
retired (design D3, option A — one review loop), and the change's own measurement scripts were deleted with it;
what survives is the counting itself, because the ceilings the interview owes are still judged on these views
and one bundle was caught disagreeing with itself (103 / 135 / 152 "TBDs").

Views per bundle (JSON to stdout, or ``--json <path>``):

* ``word_boundary_tbd``   — case-sensitive ``\\bTBD\\b`` over the shipped ``functional_specification.md``.
* ``product_tbd_placeholders`` — the product's own ``_TBD_RE`` (``spec.py``) recomputed over the shipped
  markdown, with ``metadata.spec_stats.tbd_placeholders`` kept beside it as ``product_tbd_meta``:
  the metadata snapshot was taken over the assembled document at lint time and can differ from what
  finally shipped. Both numbers are legitimate; the canonical one is the recomputation.
* ``lint_snapshot_tbd``   — the count quoted inside the ``too_many_tbd`` lint finding, when present.
* ``ledger_open_register`` — ``spec_stats.registers.OPEN``: ledger ``open_question`` rows at assembly.
* ``open_issues_meta``    — ``metadata.open_issues`` length: unanswered lint blockers, a different
  register than the ledger rows despite the similar name. Never averaged with the others.
* ``rendered_open_items`` — numbered list items under the ``Open Questions`` section of the shipped
  markdown (the three-source merged, deduped view the sponsor actually reads).
* ``questions_asked_meta`` / ``interview_jsonl_lines`` — question views from metadata and
  ``interview.jsonl``. Per-class question views (queued / refused / duplicate-dropped / drained, and
  the interview/confirmation split) exist only for runs made after the change lands; absent here.

Autogen-era bundles (TFM_BA_GPT sample sessions) only carry the markdown, so the text views still
compute and the metadata views come back ``null`` — that is the point of separating them.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ba_agent.spec import _TBD_RE  # noqa: E402  the product's own TBD grammar — do not re-declare it

_WORD_TBD = re.compile(r"\bTBD\b")  # case-sensitive by definition; ``case_variant_tbd`` reports the rest
_LOWER_TBD = re.compile(r"\btbd\b", re.I)
_SECTION_RE = re.compile(r"^##\s+\d+\.\s+Open Questions.*$", re.M)
_NUM_ITEM_RE = re.compile(r"^\s*\d+\.\s+\S", re.M)
_TOO_MANY_TBD_RE = re.compile(r"(\d+)\s+'TBD' placeholders")


def _spec_md(bundle: Path) -> Path | None:
    md = bundle / "functional_specification.md"
    if md.exists():
        return md
    # TFM_BA_GPT sample sessions keep the same file name; accept a loose glob for hand-picked files.
    hits = sorted(bundle.glob("*functional*specification*.md"))
    return hits[0] if hits else None


def _rendered_open_items(md_text: str) -> int | None:
    match = _SECTION_RE.search(md_text)
    if match is None:
        return None
    nxt = _SECTION_RE.search(md_text, match.end())
    # The section ends at the next "## N." heading; appendices keep the "Appendix" wording.
    body = md_text[match.end() : nxt.start() if nxt else len(md_text)]
    body = re.split(r"^##\s", body, maxsplit=1, flags=re.M)[0]
    return len(_NUM_ITEM_RE.findall(body))


def _lint_snapshot_tbd(lint_report: list[Any]) -> int | None:
    for finding in lint_report:
        text = finding if isinstance(finding, str) else json.dumps(finding)
        if "too_many_tbd" in text:
            hit = _TOO_MANY_TBD_RE.search(text)
            if hit:
                return int(hit.group(1))
    return None


def counters_for(bundle: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"bundle": str(bundle)}
    md = _spec_md(bundle)
    if md is not None:
        text = md.read_text(encoding="utf-8", errors="replace")
        out["word_boundary_tbd"] = len(_WORD_TBD.findall(text))
        out["case_variant_tbd"] = len(_LOWER_TBD.findall(text)) - len(_WORD_TBD.findall(text))
        out["product_tbd_recomputed"] = len(_TBD_RE.findall(text))
        out["rendered_open_items"] = _rendered_open_items(text)
    else:
        out.update(
            {
                "word_boundary_tbd": None,
                "case_variant_tbd": None,
                "product_tbd_recomputed": None,
                "rendered_open_items": None,
            }
        )

    meta_path = bundle / "metadata.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        spec_stats = meta.get("spec_stats") or {}
        out["product_tbd_meta"] = spec_stats.get("tbd_placeholders")
        out["ledger_open_register"] = (spec_stats.get("registers") or {}).get("OPEN")
        out["open_issues_meta"] = len(meta.get("open_issues") or [])
        out["lint_snapshot_tbd"] = _lint_snapshot_tbd(meta.get("lint_report") or [])
        out["questions_asked_meta"] = meta.get("questions_asked")
        out["registers"] = spec_stats.get("registers")
    else:
        out.update(
            {
                "product_tbd_meta": None,
                "ledger_open_register": None,
                "open_issues_meta": None,
                "lint_snapshot_tbd": None,
                "questions_asked_meta": None,
                "registers": None,
            }
        )

    jsonl = bundle / "interview.jsonl"
    if jsonl.exists():
        out["interview_jsonl_lines"] = sum(1 for line in jsonl.read_text(encoding="utf-8").splitlines() if line.strip())
    else:
        out["interview_jsonl_lines"] = None
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "Canonical gap counters.")
    parser.add_argument("bundles", nargs="+", type=Path, help="run output bundles (dirs or files)")
    parser.add_argument("--json", type=Path, default=None, help="write the report here instead of stdout")
    args = parser.parse_args(argv)

    report = [counters_for(b) for b in args.bundles]
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.json:
        args.json.write_text(payload + "\n", encoding="utf-8")
        print(f"wrote {args.json} ({len(report)} bundle(s))")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

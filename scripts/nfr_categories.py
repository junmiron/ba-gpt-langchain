"""Extract the numbered non-functional categories from the pinned corpus and write the checklist.

Why a script and not a hand-written list: the checklist is the measuring stick for coverage floors, so a hand-typed one
could quietly shrink the stick. Every category it emits carries the PDF and page it came from, and the script refuses
to write when it has found fewer categories than the sources print, which is the failure mode a hand-edit reintroduces.

    uv run python scripts/nfr_categories.py            # writes corpus/nfr_categories.yaml
    uv run python scripts/nfr_categories.py --print     # prints what it found, writes nothing

Two things the PDF text does that the extraction has to survive: category titles sometimes wrap across lines
("3. Disaster" / "Recovery"), and the documents number their sub-clauses too, so a line beginning with a digit is not
evidence of a category.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
CORPUS_DIR = ROOT / "corpus"
OUT_PATH = CORPUS_DIR / "nfr_categories.yaml"

# The NFR family in the pinned corpus. Hard-coded rather than taken from the manifest's `documents` list because a
# checklist is not a document, and reading the manifest here would invite the checklist to be indexed later.
SOURCE_PDFS = (
    "NFRs - Catalogue.doc.pdf",
    "NFRs Checklist.doc.pdf",
    "NFRs - RFP Catalogue.doc.pdf",
)

# The phase-2 design claims the catalogue prints at least 11 numbered categories ("ending in Data Management"); it
# actually prints 19. A capture below the claim means the extraction broke, not that the corpus shrank.
DESIGN_CLAIM_MINIMUM = 11

_NUMBERED = re.compile(r"^\s*(\d{1,2})[.)]?\s+(?P<title>\S.*?)\s*:?\s*$")
_MAX_TITLE_TOKENS = 4
_MAX_TITLE_CHARS = 40
_CONNECTORS = {"&", "and", "of", "the", "a", "an"}
# A numbered line in these documents is either a category or a requirement clause. Clauses are sentences, and a
# sentence of four words or fewer still carries a function word; category titles do not.
_FUNCTION_WORDS = {
    "the",
    "a",
    "an",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "can",
    "must",
    "shall",
    "will",
    "not",
    "to",
    "of",
    "on",
    "in",
    "for",
    "with",
    "by",
    "or",
    "its",
    "it",
    "this",
    "that",
    "they",
    "from",
    "as",
    "at",
    "no",
    "any",
}


def _logical_lines(text: str) -> list[str]:
    """Join category headings that the PDF writer wrapped onto a second line."""
    raw = [line.strip() for line in text.splitlines() if line.strip()]
    out: list[str] = []
    index = 0
    while index < len(raw):
        line = raw[index]
        match = _NUMBERED.match(line)
        if match:
            title_tokens = match.group("title").split()
            nxt = raw[index + 1] if index + 1 < len(raw) else ""
            continuation = (
                bool(nxt.split())
                and len(nxt.split()) <= 3
                and all(
                    (token.isalpha() and token[0].isupper() and not token.isupper())
                    or token.strip(",.;:()").lower() in _CONNECTORS
                    for token in nxt.split()
                )
            )  # an ALL-CAPS or hyphen-tailed fragment is page furniture, not the rest of a title
            ends_open = len(title_tokens) == 1 or title_tokens[-1] in _CONNECTORS or title_tokens[-1].endswith("-")
            if continuation and ends_open:
                line = f"{line} {nxt}"
                index += 1
        out.append(line)
        index += 1
    return out


def _is_category_title(title: str) -> bool:
    """True for a short phrase with no sentence machinery in it; the numbered prose between categories is a sentence.

    The reference catalogue numbers both its categories ("17. Security") and the sub-clauses under them ("The User can
    attempt to ..."). Case is not the discriminator - the checklist prints "Data integrity" - function words are.
    """
    tokens = title.split()
    if not 1 <= len(tokens) <= _MAX_TITLE_TOKENS or len(title) > _MAX_TITLE_CHARS:
        return False
    if title.endswith((".", ",", ";", ":")):
        return False
    return not any(token.strip(",.;:()").lower() in _FUNCTION_WORDS for token in tokens)


def _run_in(pdf: Path) -> dict[str, Any]:
    """The contiguous 1..N category run in one PDF, plus any printed category the run could not read."""
    records: list[tuple[int, str, int]] = []
    for page_no, page in enumerate(PdfReader(str(pdf)).pages, start=1):
        for line in _logical_lines(page.extract_text() or ""):
            match = _NUMBERED.match(line)
            if match:
                records.append((int(match.group(1)), match.group("title").strip(), page_no))

    accepted: list[dict[str, Any]] = []
    expected = 1
    for number, title, page_no in records:
        if number == expected and _is_category_title(title):
            accepted.append({"number": expected, "title": title, "page": page_no})
            expected += 1

    # The run stopped at `expected`. If the document prints that number in a shape a reader would call a heading, the
    # extractor lost a category — and a short checklist silently passes every coverage floor forever.
    dropped: list[str] = []
    short = [t for n, t, _ in records if n == expected and len(t.split()) <= 6 and not t.endswith((".", ",", ";", ":"))]
    if short:
        dropped.append(f"category {expected} is printed but not captured: {short[:4]!r}")
    return {"captured": len(accepted), "categories": accepted, "dropped": dropped, "stopped_at": expected}


def extract() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return (checklist categories, per-source report); refuse to continue when a source lost a category."""
    runs: list[tuple[str, dict[str, Any]]] = []
    per_source: dict[str, Any] = {}
    problems: list[str] = []
    for name in SOURCE_PDFS:
        pdf = CORPUS_DIR / "pdf" / name
        if not pdf.exists():
            problems.append(f"{name}: missing from the pinned corpus")
            continue
        report = _run_in(pdf)
        runs.append((name, report))
        per_source[name] = {
            "captured": report["captured"],
            "stopped_at": report["stopped_at"],
            "titles": [item["title"] for item in report["categories"]],
        }
        if report["dropped"]:
            problems.extend(f"{name}: {line}" for line in report["dropped"])
        if report["captured"] < DESIGN_CLAIM_MINIMUM:
            problems.append(
                f"{name}: only {report['captured']} categories captured, below the {DESIGN_CLAIM_MINIMUM} the "
                "phase-2 design says the catalogue prints"
            )
    if problems:
        raise SystemExit("refusing to write:\n  " + "\n  ".join(problems))
    if not runs:
        raise SystemExit("refusing to write: no NFR source found in the pinned corpus")

    # One document defines the list; the others only add evidence. Unioning every document instead would let two
    # catalogues that carve the same subject differently ("Performance & Capacity" vs "Performance" + "Capacity")
    # count as three categories, which inflates the denominator every coverage floor is measured against.
    base_name, base_report = max(runs, key=lambda pair: pair[1]["captured"])
    merged: dict[str, dict[str, Any]] = {}
    for item in base_report["categories"]:
        merged[_key(item["title"])] = {
            "number": item["number"],
            "title": item["title"],
            "sources": [{"pdf": base_name, "page": item["page"]}],
        }
    aliases: list[dict[str, Any]] = []
    for name, report in runs:
        if name == base_name:
            continue
        for item in report["categories"]:
            entry = merged.get(_key(item["title"]))
            if entry is None:
                aliases.append({"title": item["title"], "number": item["number"], "pdf": name})
                continue
            entry["sources"].append({"pdf": name, "page": item["page"]})
    per_source["_checklist_from"] = base_name
    per_source["_aliases_not_in_checklist"] = aliases
    if len(merged) < base_report["captured"]:
        raise SystemExit(
            f"refusing to write: {len(merged)} categories survived the merge, {base_name} printed "
            f"{base_report['captured']}"
        )
    categories = [merged[key] for key in sorted(merged, key=lambda k: merged[k]["number"])]
    return categories, per_source


def _key(title: str) -> str:
    return title.lower().replace(" & ", " and ").replace("-", " ").strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--print", dest="echo", action="store_true", help="print the findings without writing")
    args = parser.parse_args(argv)
    categories, per_source = extract()
    print(f"categories found: {len(categories)}  (checklist taken from {per_source['_checklist_from']})")
    for name, report in per_source.items():
        if name.startswith("_"):
            continue
        print(f"  {name}: {report['captured']} captured, run stopped at {report['stopped_at']}")
    for item in categories:
        pages = "; ".join(f"{s['pdf']} p{s['page']}" for s in item["sources"])
        print(f"  {item['number']:>2}. {item['title']}  [{pages}]")
    for alias in per_source["_aliases_not_in_checklist"]:
        print(f"  alias not counted: {alias['number']}. {alias['title']} ({alias['pdf']})")
    if args.echo:
        return 0
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# The category checklist the coverage floors measure against.",
        "# Generated by scripts/nfr_categories.py from the pinned NFR family; do not hand-edit. Rerunning the script",
        "# is the only supported change, and it refuses to write if a printed category is missed.",
        f"generated: {json.dumps(stamp)}",
        f"extracted_from: {json.dumps([name for name in per_source if not name.startswith('_')])}",
        f"checklist_from: {json.dumps(per_source['_checklist_from'])}",
        f"count: {len(categories)}",
        f"aliases_not_counted: {json.dumps(per_source['_aliases_not_in_checklist'])}",
        "categories:",
    ]
    for item in categories:
        lines.append(f"  - number: {item['number']}")
        lines.append(f"    title: {json.dumps(item['title'])}")
        lines.append("    sources:")
        for src in item["sources"]:
            lines.append(f"      - pdf: {json.dumps(src['pdf'])}")
            lines.append(f"        page: {src['page']}")
    OUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT_PATH.relative_to(ROOT)} ({len(categories)} categories)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

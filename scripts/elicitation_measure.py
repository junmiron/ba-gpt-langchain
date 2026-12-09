"""Measure what a finished run actually elicited — offline, from the bundle alone.

Phase 2 measured four live runs and published a table (docs/baseline/08-transplant-b-live-corpus-runs.md §3).
This is the instrument that table should have come from, so that phase 3's arms and phase 2's arms are scored by the
same code. It makes no model calls and writes nothing into the bundles.

Two id counts, deliberately separate:

* ``ids_printed`` — every numbered identifier that appears in ``functional_specification.md``;
* ``ids_owned`` — rows a ledger row actually owns (``metadata.json`` -> ``spec_stats.registers``).

They differ, and the difference matters: the corpus-off control printed 9 and owned 4, and its own lint raises
``drafted_identifiers_invented`` for the other five. Coverage floors count owned rows.

Corpus-influence is reported as **exclusive vocabulary**: a term in the pinned corpus's chunks that is absent from the
BA reference prose (``--reference``, default the AutoGen sample_session baseline), absent from every other corpus-free
arm's answers and document, absent from every arm's questions and brief; an answer is credited only with at least
``--min-terms`` (default 3) distinct such terms. **It is a diagnostic, not a gate.** Three attempts to make it a pass
condition were each falsified on phase-2 data: token overlap against an index scored a corpus-free run at 88.9 %;
leave-one-out exclusivity without a BA reference scored the corpus-free control at 55.6 %; with the BA reference every
arm scores 0 % while the eligible set still fills with ordinary English (``abilities``, ``accordance``). Grounding is
therefore gated by the injection telemetry the product itself records (``metrics["knowledge"]``), and this column is
kept because it is cheap and because a phase-3 arm that cannot beat 0 % here has not imported corpus vocabulary at all.

Usage::

    python scripts/elicitation_measure.py outputs/ba-…130147-cb396b outputs/ba-…154032-29d2b4 … \
        --corpus-db <path to a state db holding the pinned corpus> \
        --json docs/baseline/09-elicitation-and-coverage.json

``--corpus-db`` is any SQLite file with ``kb_chunks`` populated by the product's own chunker (a phase-2 arm's state
db works). Without it the script reports the register/coverage columns only.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ba_agent.knowledge import tokenize  # noqa: E402  the product's own tokenizer

ID_RE = re.compile(r"\b(FR|NFR|INT|KPI)-\d{3}\b")
KINDS = ("FR", "NFR", "INT", "KPI")
# Terms this generic are corpus-adjacent in every BA document; they cannot evidence retrieval.
GENERIC_HINT_MIN_DOCS = 0.5


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def printed_ids(document: str) -> dict[str, int]:
    """Distinct numbered identifiers printed in the rendered document, by kind.

    Distinct, not occurrences: the same FR-007 named in a requirement row and again in the traceability table is one
    printed id. Counting occurrences instead inflates the control from 30 to 265 and means nothing.
    """
    seen = {match.group(0) for match in ID_RE.finditer(document)}
    out: dict[str, int] = {}
    for identifier in seen:
        kind = identifier.split("-")[0]
        out[kind] = out.get(kind, 0) + 1
    return dict(sorted(out.items()))


def bundle_metrics(bundle: Path) -> dict[str, Any]:
    meta = _read_json(bundle / "metadata.json")
    spec_stats = meta.get("spec_stats") or {}
    registers = spec_stats.get("registers") or {}
    document = ""
    for name in ("functional_specification.md", "deliverable.md"):
        candidate = bundle / name
        if candidate.exists():
            document = candidate.read_text(encoding="utf-8", errors="replace")
            break
    answers = [
        str(row.get("answer") or "")
        for row in (
            json.loads(line)
            for line in (bundle / "interview.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    ]
    lint_blockers = [s for s in meta.get("lint_report") or [] if s.startswith("[blocker")]
    corpus = (meta.get("metrics") or {}).get("corpus")
    return {
        "bundle": bundle.name,
        "session_id": meta.get("session_id"),
        "status": meta.get("status"),
        "brief_chars": len(str(meta.get("brief") or "")),
        "questions_asked": int(meta.get("questions_asked") or len(answers)),
        "answers_in_transcript": len(answers),
        "answer_chars_mean": round(sum(len(a) for a in answers) / len(answers)) if answers else 0,
        "ledger_entries": int(meta.get("ledger_entries") or 0),
        "ids_printed": dict(sorted(printed_ids(document).items())),
        "ids_printed_total": sum(printed_ids(document).values()),
        "ids_owned": {k: int(registers.get(k, 0)) for k in KINDS if registers.get(k, 0)},
        "ids_owned_total": sum(int(registers.get(k, 0) or 0) for k in KINDS),
        "rows_with_acceptance": int(spec_stats.get("with_acceptance") or 0),
        "claims_by_provenance": spec_stats.get("claims_by_provenance") or {},
        "tbd_placeholders": int(spec_stats.get("tbd_placeholders") or 0),
        "sections_present": len(spec_stats.get("sections_present") or []),
        "lint_blockers": len(lint_blockers),
        "lint_findings": len(meta.get("lint_report") or []),
        "invented_id_findings": [s for s in lint_blockers if "drafted_identifiers_invented" in s],
        "corpus_metric": corpus,
        "corpus_free": not corpus or not corpus.get("indexed"),
        "answers": answers,
        "questions": [
            str(row.get("question") or "")
            for row in (
                json.loads(line)
                for line in (bundle / "interview.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
        ],
        "brief": str(meta.get("brief") or ""),
    }


def nfr_categories_covered(document: str, checklist: Path | None) -> dict[str, Any] | None:
    """How many NFR catalogue titles the rendered document *mentions* — a reading ruler, not the coverage floor.

    The checklist is manifest data (corpus/nfr_categories.yaml, task 4.3), not a document, so it is never a term source
    for the citation metric — it is only a ruler for this column. Returns None with a reason until it exists. The
    coverage floors count ledger rows per category (`spec.nfr_category_census`); read those from
    `scripts/floor_reachability.py`, not from this column.
    """
    if checklist is None or not checklist.exists():
        return {"named_in_document": None, "total": None, "reason": "no NFR category checklist yet (task 4.3)"}
    # The checklist is YAML (`categories: [- number, title, sources[...]]`), so scraping every line that contains a
    # colon counted 167 keys — `page`, `pdf`, `number` — as category names, and the denominator in the committed
    # pair artifact read 167 for that reason. Read the titles the way the engine does (`workflow._coverage_kwargs`),
    # so this ruler has the 19 titles the floors measure against.
    import yaml

    try:
        data = yaml.safe_load(checklist.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        data = {}
    entries = data.get("categories") if isinstance(data, dict) else None
    names = [str(e["title"]) for e in entries or [] if isinstance(e, dict) and e.get("title")]
    if not names:
        return {"named_in_document": None, "total": None, "reason": "checklist has no `categories:` titles"}
    low = document.lower()
    hit = [n for n in names if n.lower() in low]
    #: Label matters. This counts the catalogue titles the rendered document *mentions*, which is a reading ruler,
    #: not the coverage floor. The floors count **ledger rows** per category (`spec.nfr_category_census`, replayed by
    #: `scripts/floor_reachability.py`); on the 2026-12-01 oracle pair this column reads 19/19 on both arms while the
    #: ledger census reads 12/19 and 7/19 — an FSD template names every category somewhere in its headings and
    #: glossary. Never quote this as coverage.
    return {
        "named_in_document": len(hit),
        "total": len(names),
        "categories": hit,
        "note": "titles mentioned in the document, NOT the coverage floor (ledger census: floor_reachability.py)",
    }


def reference_terms(paths: list[Path]) -> tuple[set[str], list[str]]:
    """Terms used by domain prose that was written without the pinned corpus."""
    terms: set[str] = set()
    used: list[str] = []
    for path in paths:
        if not path.exists():
            continue
        files = (
            sorted([p for p in path.rglob("*") if p.suffix in {".md", ".jsonl", ".txt"}]) if path.is_dir() else [path]
        )
        for file in files:
            try:
                text = file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            terms.update(tokenize(text))
            used.append(str(file.relative_to(path)) if path.is_dir() else file.name)
    return terms, used


def corpus_terms(db: Path) -> set[str]:
    """Terms the pinned corpus can offer, tokenised as the retriever tokenises.

    A term qualifies only when it is not purely numeric and appears in at least two chunks. The corpus is full of
    numbering (``001``, ``07``) and a single stray token is not evidence of anything; both were measured to inflate
    the citation rate to 88 % on an arm whose answers never saw the corpus.
    """
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        chunks = [row[0] for row in con.execute("select text from kb_chunks")]
    finally:
        con.close()
    df: Counter[str] = Counter()
    for text in chunks:
        df.update(set(tokenize(text)))
    return {t for t, n in df.items() if n >= 2 and not t.isdigit() and len(t) >= 4}


def exclusive_terms(
    arms: dict[str, dict[str, Any]],
    corpus: set[str],
    scored: str,
    reference: set[str],
) -> dict[str, Any]:
    """Terms eligible as evidence when scoring arm ``scored`` — computed WITHOUT that arm's own text.

    Leave-one-out is what makes the falsification mean anything. If the rule forbade the scored arm's own answers, a
    corpus-free arm would score 0 by construction and the check would prove nothing. So for arm A the eligible set is
    the corpus terms absent from: ``reference``, every *other* corpus-free arm's answers and rendered documents, every
    arm's questions, and every arm's brief. A term the interviewer already asked with cannot evidence an answer's
    grounding, so questions are always excluded, including A's own. The scored arm's own document is never forbidden:
    that would be circular.

    ``reference`` is domain prose written WITHOUT the pinned corpus (the AutoGen sample_session baseline). Run prose
    alone is not enough: measured against three other runs only, the eligible set filled with ordinary English
    (``above``, ``according``, ``accuracy``, ``accountable``) and the corpus-free control scored 55.6 % on it. A term
    that good BA prose already uses cannot evidence corpus grounding.
    """
    forbidden: set[str] = set(reference)
    for name, arm in arms.items():
        if name != scored and arm["corpus_free"]:
            for answer in arm["answers"]:
                forbidden.update(tokenize(answer))
            forbidden.update(tokenize(arm.get("document", "")))
        forbidden.update(tokenize(arm["brief"]))
        for question in arm.get("questions", []):
            forbidden.update(tokenize(question))
    exclusive = {t for t in corpus if t not in forbidden}
    return {
        "scored": scored,
        "corpus_terms": len(corpus),
        "reference_terms": len(reference),
        "forbidden_terms": len(forbidden),
        "exclusive_terms": len(exclusive),
        "sample": sorted(exclusive)[:40],
        "exclusive": exclusive,
    }


def citation_rate(arm: dict[str, Any], exclusive: set[str], min_terms: int) -> dict[str, Any]:
    hits = 0
    per_answer = []
    for answer in arm["answers"]:
        carried = {t for t in tokenize(answer) if t in exclusive}
        per_answer.append(len(carried))
        if len(carried) >= min_terms:
            hits += 1
    total = len(arm["answers"])
    return {
        "answers": total,
        "credited": hits,
        "rate": round(100.0 * hits / total, 1) if total else 0.0,
        "distinct_terms_per_answer": per_answer,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure elicitation and coverage outcomes of finished run bundles, offline."
    )
    parser.add_argument("bundles", nargs="+", type=Path, help="run bundles under outputs/")
    parser.add_argument("--corpus-db", type=Path, help="state db whose kb_chunks hold the pinned corpus")
    parser.add_argument("--min-terms", type=int, default=3, help="distinct exclusive terms an answer must carry")
    parser.add_argument(
        "--reference",
        type=Path,
        action="append",
        default=[Path("D:/Code/Ba_gpt/TFM_BA_GPT/examples/sample_session")],
        help=(
            "directory of domain prose written without the pinned corpus, used to disqualify generic BA vocabulary "
            "from the citation metric (repeatable)"
        ),
    )
    parser.add_argument(
        "--nfr-checklist",
        type=Path,
        default=ROOT / "corpus" / "nfr_categories.yaml",
        help="NFR category checklist to score the document against",
    )
    parser.add_argument("--json", type=Path, help="write the full measurement here")
    args = parser.parse_args(argv)

    arms: dict[str, dict[str, Any]] = {}
    documents: dict[str, str] = {}
    for bundle in args.bundles:
        arm = bundle_metrics(bundle)
        for name in ("functional_specification.md", "deliverable.md"):
            candidate = bundle / name
            if candidate.exists():
                documents[bundle.name] = candidate.read_text(encoding="utf-8", errors="replace")
                break
        arm["document"] = documents.get(bundle.name, "")
        arm["nfr_categories"] = nfr_categories_covered(arm["document"], args.nfr_checklist)
        arms[bundle.name] = arm

    rows = [
        (
            name,
            arm["ids_printed_total"],
            arm["ids_owned_total"],
            arm["questions_asked"],
            arm["answer_chars_mean"],
            arm["ledger_entries"],
            arm["rows_with_acceptance"],
            f"{arm['nfr_categories']['named_in_document']}/{arm['nfr_categories']['total']}"
            if arm["nfr_categories"].get("named_in_document") is not None
            else "n/a",
            arm["lint_blockers"],
            "corpus-free" if arm["corpus_free"] else f"indexed {arm['corpus_metric'].get('indexed')}",
        )
        for name, arm in arms.items()
    ]
    header = (
        "bundle",
        "ids printed",
        "ids owned",
        "questions",
        "mean answer",
        "ledger",
        "with acceptance",
        "cats named in doc",
        "blockers",
        "corpus",
    )
    widths = [max(len(str(r[i])) for r in [header, *rows]) for i in range(len(header))]
    line = "  ".join(str(v).ljust(widths[i]) for i, v in enumerate(header))
    print(line)
    print("-" * len(line))
    for r in rows:
        print("  ".join(str(v).ljust(widths[i]) for i, v in enumerate(r)))

    print("\nids printed by kind | ids owned by kind")
    for name, arm in arms.items():
        print(f"  {name}: {arm['ids_printed']} | {arm['ids_owned']}")
        for finding in arm["invented_id_findings"]:
            print(f"    lint: {finding}")
    print("\nclaims by provenance")
    for name, arm in arms.items():
        print(f"  {name}: {arm['claims_by_provenance']}")

    payload: dict[str, Any] = {
        "arms": {
            name: {k: v for k, v in arm.items() if k not in ("answers", "questions", "brief", "document")}
            for name, arm in arms.items()
        },
    }

    if args.corpus_db:
        corpus = corpus_terms(args.corpus_db)
        reference, ref_files = reference_terms(args.reference)
        print(f"\ncorpus terms in the index: {len(corpus)}")
        print(f"reference terms from BA prose without the corpus: {len(reference)} ({len(ref_files)} files)")
        print(f"citation: answers carrying >= {args.min_terms} distinct exclusive corpus terms (leave-one-out)")
        for name, arm in arms.items():
            info = exclusive_terms(arms, corpus, scored=name, reference=reference)
            rate = citation_rate(arm, set(info["exclusive"]), args.min_terms)
            payload["arms"][name]["citation"] = rate
            payload["arms"][name]["term_set"] = {k: v for k, v in info.items() if k != "exclusive"}
            dist = rate["distinct_terms_per_answer"]
            gradient = " ".join(f">={n}:{sum(1 for x in dist if x >= n)}" for n in (1, 2, args.min_terms))
            print(
                f"  {name}: credited {rate['credited']}/{rate['answers']} = {rate['rate']} %"
                f"  | distinct terms per answer mean {round(sum(dist) / len(dist), 2) if dist else 0}"
                f" max {max(dist) if dist else 0}  | {gradient}  | eligible terms {info['exclusive_terms']}"
            )
            print("    eligible sample: " + ", ".join(info["sample"][:24]))

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

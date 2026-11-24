"""Fetch the pinned reference corpus's web sources into checked-in text.

Part of OpenSpec change `add-cpu-embedding-corpus-phase` (tasks 1.2, 2.1, 2.2). The pinned corpus is 12 PDFs
(vendored under `corpus/pdf/`) plus the web links the reference project lists in `corpus/links-source.txt`.
Web pages are fetched with the product's own fetcher, cleaned by `extract_main_content`, and written as
`corpus/web/<slug>.md` with a provenance header, so a run never depends on the network and a human can read
what the retriever will see.

    python scripts/corpus_fetch.py [--links corpus/links-source.txt] [--out corpus/web] [--timeout 25] [--json OUT]

Each URL is reported with `chars`, `newlines`, `chunks` at the configured chunk size and `max_chunk`. A source
that cleans to one chunk while being much larger than the chunk size is reported as `truncated` — that is the
defect this script exists to make impossible, and `corpus_manifest.py` refuses to ship it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ba_agent.config import load_config
from ba_agent.knowledge import chunk_text, fetch_url

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slug_for(url: str) -> str:
    host = re.sub(r"^www\.", "", url.split("/")[2])
    #: Lowercase before stripping: the character class is lowercase, so an un-lowered path segment lost its
    #: capital letters instead of becoming separators (``Resources/Articles`` -> ``esources-rticles``).
    tail = _SLUG_RE.sub("-", url.split(host, 1)[-1].lower()).strip("-")
    return f"{_SLUG_RE.sub('-', host.split('.')[0])}-{tail}"[:90] or slug_fallback(url)


def slug_fallback(url: str) -> str:
    return "source-" + str(abs(hash(url)) % 10**8)


async def fetch_one(url: str, chunk_size: int, overlap: int, timeout: float) -> dict:
    record = {"url": url, "status": "ok", "chars": 0, "newlines": 0, "chunks": 0, "max_chunk": 0, "title": ""}
    try:
        # fetch_url already cleans HTML through extract_main_content and returns (url, text) for non-HTML bodies.
        title, text = await fetch_url(url, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - one unreachable link must not stop the corpus
        record.update(status="fetch_failed", error=f"{type(exc).__name__}: {exc}"[:220])
        return record
    chunks = chunk_text(text, chunk_size, overlap)
    record.update(
        title=(title or "")[:120],
        chars=len(text),
        newlines=text.count("\n"),
        chunks=len(chunks),
        max_chunk=max((len(c) for c in chunks), default=0),
    )
    if len(chunks) == 1 and len(text) > 3 * chunk_size:
        record.update(status="truncated", discarded_chars=len(text) - len(chunks[0]))
        return record
    if len(text) < 400:
        record.update(status="too_short")
        return record
    record["text"] = text
    return record


def recover_from_baseline_index(url: str, chroma_db: Path) -> str:
    """Recover a page's cleaned text from the reference project's Chroma index.

    Two of the ten pinned links cannot be fetched from this network (one needs JavaScript, one returns 403), but
    the reference project indexed them in 2026 and its `chroma:document` rows still hold the cleaned text. Reading
    it back is honest only if it is labelled, so the record carries `origin: baseline_index`.
    """
    import sqlite3

    con = sqlite3.connect(f"file:{chroma_db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            """
            SELECT i.int_value, d.string_value
            FROM embedding_metadata d
            JOIN embedding_metadata s ON s.id = d.id AND s.key = 'source'
            LEFT JOIN embedding_metadata i ON i.id = d.id AND i.key = 'chunk_index'
            WHERE d.key = 'chroma:document' AND s.string_value = ?
            ORDER BY i.int_value
            """,
            (url,),
        ).fetchall()
    finally:
        con.close()
    return "\n\n".join(text.strip() for _, text in rows if text and text.strip())


def write_source(out_dir: Path, record: dict, fetched_at: str) -> Path:
    path = out_dir / f"{slug_for(record['url'])}.md"
    header = (
        f"source_url: {record['url']}\n"
        f"title: {record.get('title', '')}\n"
        f"fetched_at: {fetched_at}\n"
        f"chars: {record['chars']}\n"
        f"chunks: {record['chunks']}\n"
    )
    path.write_text(f"---\n{header}---\n\n{record['text']}\n", encoding="utf-8")
    return path


async def run(args: argparse.Namespace) -> int:
    config = load_config()
    links_file = Path(args.links)
    urls = [line.strip() for line in links_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    urls = [u for u in urls if u.startswith("http")]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(UTC).isoformat(timespec="seconds")
    chunk_size, overlap = config.knowledge.chunk_size, config.knowledge.chunk_overlap

    results: list[dict] = []
    for url in urls:
        record = await fetch_one(url, chunk_size, overlap, timeout=args.timeout)
        if record["status"] != "ok" and args.baseline_index:
            text = recover_from_baseline_index(url, Path(args.baseline_index))
            if text:
                chunks = chunk_text(text, chunk_size, overlap)
                record.update(
                    status="ok",
                    origin="baseline_index",
                    recovered_from=str(args.baseline_index),
                    title=record.get("title") or "",
                    chars=len(text),
                    newlines=text.count("\n"),
                    chunks=len(chunks),
                    max_chunk=max((len(c) for c in chunks), default=0),
                    text=text,
                )
                record.pop("error", None)
        if "text" in record:
            record["path"] = str(write_source(out_dir, record, fetched_at))
        report = {k: v for k, v in record.items() if k != "text"}
        results.append(report)
        print(json.dumps(report, ensure_ascii=False))
    ok = sum(1 for r in results if r["status"] == "ok")
    summary = {
        "links": len(urls),
        "ok": ok,
        "failed": len(urls) - ok,
        "chunk_size": chunk_size,
        "chunk_overlap": overlap,
        "fetched_at": fetched_at,
        "results": results,
    }
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    #: The manifest refuses a listed link that has no text *and* no recorded reason, so failures are written down
    #: next to the corpus instead of living only in a log nobody reads.
    reasons = {r["url"]: r.get("error") or r["status"] for r in results if r["status"] != "ok"}
    (out_dir.parent / "links-unavailable.json").write_text(
        json.dumps(reasons, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"SUMMARY {ok}/{len(urls)} web sources cleaned into {out_dir} (chunk_size={chunk_size}, overlap={overlap})",
        file=sys.stderr,
    )
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--links", default="corpus/links-source.txt")
    parser.add_argument("--out", default="corpus/web")
    parser.add_argument("--timeout", type=float, default=25.0)
    parser.add_argument("--json", default="", help="write the full fetch report here")
    parser.add_argument(
        "--baseline-index",
        default="",
        help="chroma.sqlite3 of the reference project: fill links that cannot be fetched from here",
    )
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())

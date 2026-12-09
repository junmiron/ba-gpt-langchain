"""Build (and check) the pinned corpus manifest.

Part of OpenSpec change `add-cpu-embedding-corpus-phase` (task 1.3, and the gate half of 2.2). The manifest is what
lets a run say "the reference corpus is loaded" instead of hoping: every source carries its sha256 (of its
canonical bytes — CRLF folded for text), size, title,
chunk count and embedding state, and indexing refuses a listed source whose bytes drifted from the recorded hash.

    python scripts/corpus_manifest.py build [--out corpus/manifest.json]
    python scripts/corpus_manifest.py check [--out corpus/manifest.json]   # exit 1 on drift, gap or truncation

`check` enforces the two rules this change exists for: a source that cleans to one chunk while being several times
the chunk size is refused, and every link listed in `corpus/links-source.txt` must be present or explicitly recorded
as unavailable with a reason.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ba_agent.config import load_config
from ba_agent.knowledge import chunk_text, load_file, load_pdf_file, manifest_relative

ROOT = Path(__file__).resolve().parents[1]
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def _sha256(path: Path) -> str:
    """sha256 of the file's canonical bytes: CRLF folded to LF unless the file is binary.

    The corpus ships through git. With ``core.autocrlf`` a Windows checkout holds CRLF text
    while every other checkout (CI runners, POSIX clones) holds the LF index bytes — hashing
    raw worktree bytes pinned the authoring lane and made CI red (run 48352419042: 9 drift
    problems, each computed hash equal to the index blob's LF form). Fold CRLF for text (no
    NUL byte anywhere — git's own binary signal) so one manifest hash holds on every lane;
    binary sources (the PDFs) hash raw — their checkouts are byte-stable.
    """
    data = path.read_bytes()
    if b"\x00" not in data:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _front_matter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    match = _FRONT_MATTER.match(text)
    if not match:
        return {}
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def _clean_body(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    return _FRONT_MATTER.sub("", text, count=1).strip()


def build(out_path: Path, corpus_dir: Path) -> int:
    config = load_config()
    chunk_size, overlap = config.knowledge.chunk_size, config.knowledge.chunk_overlap
    sources: list[dict] = []
    problems: list[str] = []

    for path in sorted((corpus_dir / "pdf").glob("*.pdf")):
        text = load_pdf_file(path)
        chunks = chunk_text(text, chunk_size, overlap)
        if len(chunks) == 1 and len(text) > 3 * chunk_size:
            problems.append(f"{path.name}: {len(text)} chars collapsed to 1 chunk")
        sources.append(
            {
                "kind": "pdf",
                "path": path.relative_to(ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": _sha256(path),
                "title": path.stem,
                "text_chars": len(text),
                "chunks": len(chunks),
                "max_chunk_chars": max((len(c) for c in chunks), default=0),
                "embedded": False,
            }
        )

    for path in sorted((corpus_dir / "web").glob("*.md")):
        fields = _front_matter(path)
        # Chunk the file exactly as the product will read it (`load_file`, front matter included). This used to
        # count chunks over the front-matter-stripped body, and the manifest then promised 586 chunks for a
        # corpus the index turns into 594 — a contract that disagreed with the thing it describes.
        body = load_file(path)
        chunks = chunk_text(body, chunk_size, overlap)
        if len(chunks) == 1 and len(body) > 3 * chunk_size:
            problems.append(f"{path.name}: {len(body)} chars collapsed to 1 chunk")
        sources.append(
            {
                "kind": "web",
                "path": path.relative_to(ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": _sha256(path),
                "source_url": fields.get("source_url", ""),
                "title": fields.get("title", ""),
                "fetched_at": fields.get("fetched_at", ""),
                "origin": fields.get("origin", "live_fetch"),
                "text_chars": len(body),
                "chunks": len(chunks),
                "max_chunk_chars": max((len(c) for c in chunks), default=0),
                "embedded": False,
            }
        )

    # Every listed link must be in the corpus or explicitly unavailable; that is what makes drift visible.
    listed = [
        line.strip()
        for line in (corpus_dir / "links-source.txt").read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("http")
    ]
    have = {s.get("source_url") for s in sources if s["kind"] == "web"}
    missing = [u for u in listed if u not in have]
    report_path = corpus_dir / "links-unavailable.json"
    unavailable: dict[str, str] = {}
    if report_path.exists():
        unavailable = json.loads(report_path.read_text(encoding="utf-8"))
    for url in missing:
        reason = unavailable.get(url, "")
        if not reason:
            problems.append(f"listed link has no corpus text and no recorded reason: {url}")
            continue
        sources.append({"kind": "web", "source_url": url, "status": "unavailable", "reason": reason})

    # A checklist is the stick the coverage floors measure with, not content to retrieve. It is listed so its absence
    # is visible to the corpus gate, and kept out of `sources`, which is the list the indexer walks: indexing it would
    # move the 21 sources / 594 chunks every retrieval number in docs/baseline/ is measured against.
    # Discovery is the configured checklist path (`knowledge.nfr_checklist`, the same file the engine reads in
    # `workflow.py`), not a `*.yaml` glob: corpus/ legitimately holds other YAML the product owns by name —
    # `nfr_category_needles.yaml`, the census's evidence file (`spec.py` NEEDLE_FILE) — and a blanket "every corpus
    # YAML must be a checklist" rule broke the build the day that file joined.
    checklists: list[dict] = []
    path = corpus_dir / Path(config.knowledge.nfr_checklist).name
    if not path.is_file():
        problems.append(
            f"no category checklist at {config.knowledge.nfr_checklist}: "
            "regenerate with `python scripts/nfr_categories.py`"
        )
    else:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        categories = data.get("categories") if isinstance(data, dict) else None
        if not isinstance(categories, list) or not categories:
            problems.append(f"{path.name}: the corpus checklist must carry a non-empty `categories:` list")
        else:
            count = int(data.get("count") or len(categories))
            if count != len(categories):
                problems.append(f"{path.name}: count={count} disagrees with {len(categories)} listed categories")
            checklists.append(
                {
                    "kind": "checklist",
                    # Forward slashes like every other path in this manifest (see `manifest_relative` in
                    # `ba_agent.knowledge`): the corpus gate resolves them through `AppConfig.root` on
                    # whatever machine runs the interview, so no path entry may be OS-specific.
                    "path": path.relative_to(ROOT).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                    "count": count,
                    "generated": str(data.get("generated") or ""),
                }
            )

    manifest = {
        "generated_by": "scripts/corpus_manifest.py",
        "chunk_size": chunk_size,
        "chunk_overlap": overlap,
        "links_listed": len(listed),
        "sources": sources,
        "checklists": checklists,
        "totals": {
            "documents": len([s for s in sources if s.get("status") != "unavailable"]),
            "unavailable_links": len([s for s in sources if s.get("status") == "unavailable"]),
            "chunks": sum(s.get("chunks", 0) for s in sources),
            "text_chars": sum(s.get("text_chars", 0) for s in sources),
            "embedded_chunks": sum(s.get("chunks", 0) for s in sources if s.get("embedded")),
        },
    }
    out_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"wrote {out_path}: {manifest['totals']['documents']} documents, "
        f"{manifest['totals']['chunks']} chunks, {manifest['totals']['text_chars']} chars, "
        f"{manifest['totals']['unavailable_links']} unavailable links"
    )
    for problem in problems:
        print(f"PROBLEM {problem}", file=sys.stderr)
    return 1 if problems else 0


def check(out_path: Path, corpus_dir: Path) -> int:
    if not out_path.exists():
        print(f"missing manifest: {out_path}", file=sys.stderr)
        return 1
    manifest = json.loads(out_path.read_text(encoding="utf-8"))
    problems: list[str] = []
    for source in manifest.get("sources", []):
        if source.get("status") == "unavailable":
            continue
        path = ROOT / manifest_relative(source["path"])
        if not path.exists():
            problems.append(f"listed source is gone: {source['path']}")
            continue
        digest = _sha256(path)
        if digest != source["sha256"]:
            problems.append(f"drift: {source['path']} sha256 {digest[:12]} != manifest {source['sha256'][:12]}")
        if source.get("chunks", 0) == 1 and source.get("text_chars", 0) > 3 * manifest.get("chunk_size", 900):
            problems.append(f"truncation: {source['path']} is {source['text_chars']} chars in one chunk")
    checklists = list(manifest.get("checklists", []))
    if not checklists:
        problems.append("the manifest lists no category checklist, so the coverage floors have nothing to measure with")
    for entry in checklists:
        path = ROOT / manifest_relative(str(entry.get("path", "")))
        if not path.is_file():
            problems.append(
                f"category checklist is gone: {entry.get('path')} — regenerate with `python scripts/nfr_categories.py`"
            )
            continue
        digest = _sha256(path)
        if digest != entry.get("sha256"):
            problems.append(
                f"drift: {entry['path']} sha256 {digest[:12]} != manifest {str(entry.get('sha256'))[:12]}"
                " — a checklist that was hand-edited is not the checklist the floors were sized against"
            )
    for problem in problems:
        print(f"PROBLEM {problem}", file=sys.stderr)
    print(
        f"checked {len(manifest.get('sources', []))} source(s), {len(checklists)} checklist(s), "
        f"{manifest.get('totals', {}).get('chunks', 0)} chunk(s): {len(problems)} problem(s)"
    )
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", choices=("build", "check"))
    parser.add_argument("--out", default=str(ROOT / "corpus" / "manifest.json"))
    parser.add_argument("--corpus-dir", default=str(ROOT / "corpus"))
    args = parser.parse_args(argv)
    if args.command == "build":
        return build(Path(args.out), Path(args.corpus_dir))
    return check(Path(args.out), Path(args.corpus_dir))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

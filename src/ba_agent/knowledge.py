"""Knowledge base: ingest → chunk → embed (LM Studio) → hybrid retrieval (vector + BM25).

Differences from v1's ``rag_helpers.py``:

* content-hash dedup — re-indexing a folder never duplicates chunks;
* no ``torch``/sentence-transformers download — embeddings come from LM Studio, and if that model is not
  loaded the store still works in BM25-only mode (and says so);
* hybrid retrieval with Reciprocal Rank Fusion, which measurably beats cosine alone for BA vocabulary
  ("NFR", "RACI", "SLA" are exact-token queries).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import re
import sqlite3
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from lxml import html as lxml_html

from .config import AppConfig, get_config
from .embeddings import LocalOnnxEmbedder, resolve_embedder
from .models import ModelGateway
from .store import Store, StoreClosedError, sha256_text

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".csv", ".json", ".yaml", ".yml"}
PDF_SUFFIXES = {".pdf"}
DOCX_SUFFIXES = {".docx", ".doc"}

#: Extensions accepted by uploads (anything else is rejected before its bytes are written to disk).
ALLOWED_UPLOAD_SUFFIXES = TEXT_SUFFIXES | PDF_SUFFIXES | DOCX_SUFFIXES
#: Hard cap for one uploaded file (the HTTP layer enforces the same limit on the whole request body).
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
#: `kb_docs.source` value for the pinned corpus, so it can be counted, replaced and audited as a set.
CORPUS_SOURCE = "corpus"
#: Setting that holds the sha256 of `corpus/manifest.json` last time it was indexed.
CORPUS_MANIFEST_SETTING = "corpus_manifest_sha256"
#: Source kinds the corpus gate indexes. The manifest also lists the link list itself and the
#: unavailable-link record; those are bookkeeping, and indexing them once put 22 chunks of JSON into the
#: search index.
CORPUS_INDEXED_KINDS = frozenset({"pdf", "web", "text"})
#: Hard cap for one fetched web page body.
MAX_FETCH_BYTES = 10 * 1024 * 1024
MAX_REDIRECTS = 5


def manifest_relative(raw: str) -> str:
    """A manifest path as a root-relative POSIX string.

    The builder writes forward slashes on every OS, but manifests authored before that fix carry
    Windows backslash separators, and on POSIX a backslash is a filename character rather than a
    separator — joined as-is, every source reads as missing. Every consumer that joins a manifest
    path with a root goes through this one seam (product gate, `corpus_manifest.py check`, tests).
    """
    return raw.replace("\\", "/")


# --------------------------------------------------------------------------- chunking

_HEADING_RE = re.compile(r"^(#{1,6}\s.+|\d+(\.\d+)*\s+[A-Z].{2,80})$", re.M)
_HEADING_SPLIT_RE = re.compile(r"\n(?=#{1,6}\s)")
_PARAGRAPH_RE = re.compile(r"\n\s*\n+")
_SENTENCE_RE = re.compile(r"(?<=[.!?。])\s+|\n")


def _heading_chunks(text: str, chunk_size: int, overlap: int) -> list[str] | None:
    """Heading-aware chunking via ``langchain-text-splitters``.

    A chunk never straddles two sections, and every piece of an oversized section repeats that section's
    heading — which is what makes a BM25 or vector hit useful on its own. Returns None when the optional
    dependency is missing, so callers fall back to the paragraph packer.
    """
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter
    except ImportError:  # pragma: no cover - optional dependency
        return None

    chunks: list[str] = []
    sections = [section.strip() for section in _HEADING_SPLIT_RE.split(text) if section.strip()]
    #: No heading structure and a document several times the chunk size: packing the whole thing under one
    #: "heading" would ship one truncated chunk and drop the rest, so defer to the paragraph packer.
    if len(sections) <= 1 and len(text) > 3 * chunk_size:
        return None
    for section in sections:
        if len(section) <= chunk_size:
            chunks.append(section)
            continue
        heading, _, body = section.partition("\n")
        if not body.strip():
            #: A single long line is not a heading with an empty body — the old code kept `heading[:chunk_size]`
            #: and silently discarded everything past the cut.
            pieces = _paragraph_chunks(section, chunk_size, overlap)
            chunks.extend(pieces or [heading[:chunk_size]])
            continue
        # Budget the body so heading + piece still fits in chunk_size: a retrieved chunk must be
        # self-describing without overflowing the window it was sized for.
        body_splitter = RecursiveCharacterTextSplitter(
            chunk_size=max(120, chunk_size - len(heading) - 1),
            chunk_overlap=min(overlap, max(0, chunk_size - len(heading) - 1) // 3),
            separators=["\n\n", "\n", " ", ""],
        )
        for piece in body_splitter.split_text(body):
            piece = piece.strip()
            if piece:
                chunks.append(f"{heading}\n{piece}")
    #: Same rule from the other direction: if structure-based packing still collapsed a long document into a
    #: single chunk, the document was mis-parsed — fall back rather than index a truncated fragment.
    if len(chunks) == 1 and len(text) > 3 * chunk_size:
        return None
    return chunks or None


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 140, *, heading_aware: bool = True) -> list[str]:
    """Structure-aware splitter.

    Heading-aware (default): one chunk per section, oversized sections split with the heading repeated.
    Falls back to paragraphs → sentences → hard cut with sentence-boundary overlap when
    ``langchain-text-splitters`` is unavailable or ``heading_aware`` is off.
    """
    text = re.sub(r"\r\n?", "\n", text or "").strip()
    if not text:
        return []
    if heading_aware:
        chunks = _heading_chunks(text, chunk_size, overlap)
        if chunks:
            return chunks
    return _paragraph_chunks(text, chunk_size, overlap)


def _paragraph_chunks(text: str, chunk_size: int, overlap: int) -> list[str]:
    #: Clamp, not just validate: this function is also reached from programmatically built configs, and a
    #: zero/negative chunk_size makes the sentence-splitting loop below run forever.
    chunk_size = max(50, int(chunk_size))
    overlap = max(0, min(int(overlap), chunk_size - 1))

    blocks: list[str] = []
    for paragraph in _PARAGRAPH_RE.split(text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= chunk_size:
            blocks.append(paragraph)
            continue
        # Long paragraph → sentence packing.
        current = ""
        for sentence in _SENTENCE_RE.split(paragraph):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(current) + len(sentence) + 1 <= chunk_size:
                current = f"{current} {sentence}".strip()
            else:
                if current:
                    blocks.append(current)
                while len(sentence) > chunk_size:
                    blocks.append(sentence[:chunk_size])
                    sentence = sentence[chunk_size:]
                current = sentence
        if current:
            blocks.append(current)

    chunks: list[str] = []
    buffer = ""
    for block in blocks:
        candidate = f"{buffer}\n\n{block}".strip() if buffer else block
        if len(candidate) <= chunk_size:
            buffer = candidate
            continue
        if buffer:
            chunks.append(buffer)
        tail = _overlap_tail(buffer, overlap)
        #: The overlap is a courtesy, not a licence to overrun the configured size: a tail plus a full
        #: block can exceed chunk_size, and the old code just let it, so chunks drifted upward.
        if tail and len(tail) + len(block) + 2 <= chunk_size:
            buffer = f"{tail}\n\n{block}".strip()
        else:
            buffer = block
    if buffer:
        chunks.append(buffer)

    # Drop degenerate duplicates produced by the overlap.
    deduped: list[str] = []
    for chunk in chunks:
        cleaned = re.sub(r"\n{3,}", "\n\n", chunk).strip()
        if len(cleaned) < 40 and deduped:
            continue
        if cleaned and cleaned not in deduped[-2:]:
            deduped.append(cleaned)
    return deduped


def _overlap_tail(text: str, overlap: int) -> str:
    if not text or overlap <= 0:
        return ""
    tail = text[-overlap:]
    sentences = [s for s in re.split(r"(?<=[.!?。])\s+", tail) if s.strip()]
    return " ".join(sentences).strip() if sentences else tail.strip()


# --------------------------------------------------------------------------- loaders


def load_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def load_pdf_file(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages[:200]:  # keep memory bounded on monster PDFs
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - one unreadable PDF page must not abort the whole document
            continue
    return "\n\n".join(pages).strip()


def load_docx_file(path: Path) -> str:
    import docx

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text and p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def load_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in PDF_SUFFIXES:
        return load_pdf_file(path)
    if suffix in DOCX_SUFFIXES:
        return load_docx_file(path)
    return load_text_file(path)


_STRIP_TAGS = (
    "script",
    "style",
    "noscript",
    "svg",
    "canvas",
    "iframe",
    "form",
    "button",
    "input",
    "select",
    "textarea",
    "nav",
    "header",
    "footer",
    "aside",
)


def extract_main_content(html: str, url: str = "") -> tuple[str, str]:
    """Return ``(title, text)`` for the main content of a web page — no readability dependency."""
    document = lxml_html.fromstring(html)
    title_nodes = document.xpath("//h1/text()") or document.xpath("//title/text()")
    title = (title_nodes[0] or "").strip() if title_nodes else url

    for tag in _STRIP_TAGS:
        for node in document.iter(tag):
            node.getparent().remove(node) if node.getparent() is not None else None

    # (kind, length, node) — semantic containers win as long as they are not tiny. The node is kept because
    # chunking needs the block structure; joined text has none, and that is what made a 21 KB page index as
    # one 900-character chunk.
    candidates: list[tuple[str, int, object]] = []
    for kind, xpath in (
        ("article", "//article"),
        ("main", "//main"),
        ("content", "//*[contains(@class,'content') or contains(@id,'content')]"),
        ("body", "//body"),
    ):
        for node in document.xpath(xpath):
            length = len(" ".join(t.strip() for t in node.itertext() if t and t.strip()))
            if length > 200:
                candidates.append((kind, length, node))
    if not candidates:
        text = " ".join(t.strip() for t in document.itertext() if t and t.strip())
        return title, re.sub(r"\s{2,}", " ", text).strip()

    biggest = max(length for _, length, _ in candidates)
    semantic = [item for item in candidates if item[0] != "body" and item[1] >= 0.35 * biggest]
    chosen = max(semantic or candidates, key=lambda item: item[1])
    return title, _blocks_of(chosen[2])


def _blocks_of(container) -> str:
    """Re-emit the chosen container as blank-line-separated blocks, headings as ``##`` lines.

    ``itertext`` joined with single spaces (the old behaviour) produced a document with **zero** newlines,
    and heading-aware chunking then returned one truncated 900-character chunk for a 21,512-character page —
    96 % of a source silently discarded before a retriever ever saw it. Block order is preserved; a block
    swallowed by the block before it (nested ``li``/``p``) is dropped so text is not duplicated.
    """
    blocks: list[str] = []
    for element in container.iter(
        "p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "dt", "dd", "caption", "summary"
    ):
        text = " ".join(t.strip() for t in element.itertext() if t and t.strip())
        if not text:
            continue
        if element.tag[:1] == "h" and element.tag[1:2].isdigit():
            text = f"{'#' * min(6, int(element.tag[1]))} {text}"
        if blocks and text in blocks[-1]:
            continue
        blocks.append(text)
    if not blocks:
        text = " ".join(t.strip() for t in container.itertext() if t and t.strip())
        return re.sub(r"\s{2,}", " ", text).strip()
    #: Collapse whitespace inside a block, never across blocks.
    return "\n\n".join(re.sub(r"\s{2,}", " ", b).strip() for b in blocks).strip()


class UnsafeURLError(ValueError):
    """Raised when a URL would reach a non-public host or uses a non-http scheme (SSRF guard)."""


class SingleChunkDocumentError(ValueError):
    """A document whose cleaned text collapsed into a single chunk.

    One chunk for thousands of characters means the chunker found no structure to cut on — the shape
    `scripts/corpus_fetch.py` produced for every fetched page before the block-preserving rewrite (a
    2,700-5,700-character article reduced to one 900-character block). Storing it is worse than refusing
    it: the document looks searchable in `status()`, its text is unreachable below the first window, and the
    corpus contract in `corpus/manifest.json` — which refuses the same shape at authoring time, at
    `3 * chunk_size` — silently stops matching what the index holds. Same factor at both ends on purpose:
    a rule the runtime enforces more loosely than the builder can never fire.
    """


def _is_public_ip(address: str) -> bool:
    import ipaddress

    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])  # drop IPv6 zone ids
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified
    )


def _resolve_host(host: str) -> list[str]:
    import socket

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"host '{host}' does not resolve: {exc}") from exc
    return [str(info[4][0]) for info in infos]


def check_fetch_url(url: str, resolver: Callable[[str], list[str]] = _resolve_host) -> None:
    """Reject anything that is not a plain http(s) URL to a public host. Raises :class:`UnsafeURLError`.

    Every resolved address must be public, so a name that maps to both a public and a private address is refused.
    """
    from urllib.parse import urlsplit

    parts = urlsplit(url or "")
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError(f"only http and https URLs can be fetched (got '{parts.scheme or 'none'}')")
    host = (parts.hostname or "").strip().rstrip(".").lower()
    if not host:
        raise UnsafeURLError("URL has no host")
    if host == "localhost" or host.endswith(".localhost"):
        raise UnsafeURLError(f"host '{host}' is loopback")
    addresses = [host] if _looks_like_ip(host) else resolver(host)
    if not addresses:
        raise UnsafeURLError(f"host '{host}' has no addresses")
    for address in addresses:
        if not _is_public_ip(address):
            raise UnsafeURLError(f"host '{host}' resolves to a non-public address ({address})")


def _looks_like_ip(host: str) -> bool:
    import ipaddress

    try:
        ipaddress.ip_address(host.split("%", 1)[0])
        return True
    except ValueError:
        return False


async def fetch_url(
    url: str,
    timeout: float = 30.0,
    *,
    max_bytes: int = MAX_FETCH_BYTES,
    resolver: Callable[[str], list[str]] = _resolve_host,
) -> tuple[str, str]:
    """Fetch a public web page and return ``(title, text)``.

    SSRF guard: the initial URL and every redirect target are checked by :func:`check_fetch_url`, and the body is
    streamed with a hard size cap so an oversized response is never fully read into memory.
    """
    current = url
    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=False, headers={"User-Agent": "ba-agent/0.1 (+local research tool)"}
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            check_fetch_url(current, resolver)
            async with client.stream("GET", current) as response:
                if response.is_redirect:
                    location = response.headers.get("location", "")
                    if not location:
                        raise UnsafeURLError("redirect without a Location header")
                    current = str(response.url.join(location))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise UnsafeURLError(f"response larger than {max_bytes // (1024 * 1024)} MB")
                encoding = response.encoding or "utf-8"
                text = bytes(body).decode(encoding, errors="replace")
                break
        else:
            raise UnsafeURLError(f"more than {MAX_REDIRECTS} redirects")

    if "html" not in content_type and "<html" not in text[:500].lower():
        return url, text.strip()
    return extract_main_content(text, url)


# --------------------------------------------------------------------------- retrieval


@dataclass
class Retrieved:
    text: str
    source: str
    title: str = ""
    score: float = 0.0
    vector_score: float | None = None
    bm25_score: float | None = None
    chunk_id: int = -1
    #: Set when the hit came from the no-model substring fallback rather than from either real leg.
    fallback: bool = False

    @property
    def leg(self) -> str:
        """Which retrieval leg produced this hit: `both`, `vector`, `lexical`, or `fallback`.

        Fusion hides this otherwise — `score` is a reciprocal-rank sum where 0.0167 against 0.0326 says
        nothing about provenance — and the fusion decision in design WP9 depends on telling a dense-only win
        from a lexical one. `retriever.py` already ships both scores; this names the combination once instead
        of re-deriving it at every caller."""
        if self.fallback:
            return "fallback"
        if self.vector_score is not None and self.bm25_score is not None:
            return "both"
        if self.vector_score is not None:
            return "vector"
        if self.bm25_score is not None:
            return "lexical"
        return "none"

    def citation(self) -> str:
        label = self.title or self.source
        return f"[{label} · score {self.score:.3f}]\n{self.text}"


@dataclass
class _IndexEntry:
    chunk_id: int
    text: str
    source: str
    title: str
    tokens: list[str] = field(default_factory=list)
    vector: list[float] | None = None


_TOKEN_RE = re.compile(r"[a-z0-9à-öø-ÿ_]+", re.I)


def _candidate_depth(k: int) -> int:
    """How far down each leg reciprocal-rank fusion is allowed to look for candidates to fuse.

    ``k * 4`` was a guess. The audit (`scripts/corpus_audit.py`) fuses the full length of each leg and scored
    recall@6 0.857 against the product's 0.786 on the same corpus with the same weights, and the candidate
    window is the only structural difference: a chunk ranked 30th by cosine and 2nd by BM25 is a good hit that a
    24-deep window never sees. Widening it to `max(60, k * 10)` moved the product's own recall@6 to 0.857 and its
    MRR from 0.530 to 0.548 (measured by the same audit; `corpus/audit-summary-900.json`). The window costs a sort
    over the index, not a model call.
    """
    return max(60, k * 10)


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "") if len(t) > 1]


def fit_blocks(blocks: list[str], max_chars: int) -> str:
    """Join citation blocks up to *max_chars*, cutting the last one rather than dropping it.

    Returning "" when the single best chunk is longer than the budget is the failure mode: the role
    sees no context and the run reads as "the knowledge base matched nothing".
    """
    budget = max(0, int(max_chars))
    if budget == 0 or not blocks:
        return ""
    separator = "\n\n---\n\n"
    used = 0
    kept: list[str] = []
    for block in blocks:
        room = budget - used - (len(separator) if kept else 0)
        if room <= 0:
            break
        if len(block) > room:
            kept.append(block[:room])
            break
        kept.append(block)
        used += len(separator) + len(block)
    return separator.join(kept)


class KnowledgeService:
    def __init__(self, store: Store, gateway: ModelGateway, config: AppConfig | None = None) -> None:
        self.store = store
        self.gateway = gateway
        self.config = config or get_config()
        self._entries: list[_IndexEntry] | None = None
        self._bm25: Any | None = None
        self._matrix: Any = None  # normalised vectors, row i -> self._vector_rows[i] entry index
        self._vector_rows: list[int] = []
        # Set when an embedding call was attempted and failed, so the status panel can say why vector
        # search is off instead of guessing.
        self._embed_note: str | None = None
        # Which producer the vectors come from — local ONNX on CPU, the gateway, or neither — resolved once,
        # with the reason a None answer was chosen. A missing producer never silently becomes another one.
        self._embedder, self._embed_choice = resolve_embedder(self.config, gateway)
        # Set when a retrieval call could not run at all (a closed store, an unreadable index) as opposed to
        # "the index answered nothing". The distinction is the whole point: an empty block with no reason
        # recorded is indistinguishable from a corpus that genuinely has nothing to say (tasks.md 2.5).
        self._retrieval_refusal: str | None = None
        # The pinned corpus is indexed once per process, lazily: the report is cached so `search()` can assert
        # the guarantee without re-hashing the manifest on every retrieval.
        self._corpus_ensured = False
        self._corpus_report: dict[str, Any] = {}

    # -- indexing -----------------------------------------------------------

    async def index_directory(self, directory: str | Path | None = None) -> dict[str, Any]:
        cfg = self.config.knowledge
        base = Path(directory or cfg.docs_dir)
        if not base.is_absolute():
            base = self.config.root / base
        result: dict[str, Any] = {"scanned": 0, "indexed": 0, "skipped": 0, "failed": [], "embedded": False}
        if not base.exists():
            return result

        known = self.store.kb_hashes()
        for path in sorted(p for p in base.rglob("*") if p.is_file()):
            suffix = path.suffix.lower()
            if suffix not in TEXT_SUFFIXES | PDF_SUFFIXES | DOCX_SUFFIXES:
                continue
            result["scanned"] += 1
            key = f"file::{path}"
            try:
                raw = load_file(path)
            except Exception as exc:  # noqa: BLE001 — one bad file must not stop the index
                result["failed"].append(f"{path.name}: {type(exc).__name__}: {exc}")
                continue
            digest = sha256_text(raw)
            if known.get(key) == digest:
                result["skipped"] += 1
                continue
            try:
                outcome = await self._store_document(
                    source="file", uri=str(path), title=path.name, text=raw, key_digest=digest
                )
            except SingleChunkDocumentError as exc:
                result["failed"].append(f"{path.name}: single-chunk document: {exc}")
                continue
            result["indexed"] += 1
            result["embedded"] = result["embedded"] or outcome
        self.invalidate()
        return result

    async def index_urls(self, urls: Sequence[str]) -> dict[str, Any]:
        result: dict[str, Any] = {"scanned": len(urls), "indexed": 0, "skipped": 0, "failed": [], "embedded": False}
        known = self.store.kb_hashes()
        for url in urls:
            key = f"url::{url}"
            try:
                title, text = await fetch_url(url)
            except Exception as exc:  # noqa: BLE001
                result["failed"].append(f"{url}: {type(exc).__name__}: {exc}")
                continue
            digest = sha256_text(text)
            if known.get(key) == digest:
                result["skipped"] += 1
                continue
            try:
                outcome = await self._store_document(
                    source="url", uri=url, title=title or url, text=text, key_digest=digest
                )
            except SingleChunkDocumentError as exc:
                result["failed"].append(f"{url}: single-chunk document: {exc}")
                continue
            result["indexed"] += 1
            result["embedded"] = result["embedded"] or outcome
        self.invalidate()
        return result

    async def index_upload(self, filename: str, data: bytes) -> dict[str, Any]:
        """Validate, dedupe by content hash, then store one uploaded file in the knowledge folder."""
        if len(data) > MAX_UPLOAD_BYTES:
            return {"ok": False, "error": f"file larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB"}
        suffix = Path(filename or "").suffix.lower()
        if suffix not in ALLOWED_UPLOAD_SUFFIXES:
            allowed = ", ".join(sorted(ALLOWED_UPLOAD_SUFFIXES))
            return {"ok": False, "error": f"file type '{suffix or 'none'}' is not allowed (allowed: {allowed})"}

        # Dedup on the content, before anything is written: the same bytes uploaded twice (under any name) must
        # not create a second knowledge-base entry. Digest on the raw bytes so it is cheap and format-agnostic.
        digest = hashlib.sha256(data).hexdigest()
        existing = self.store.kb_find_doc_by_digest(digest)
        if existing is not None:
            return {
                "ok": True,
                "duplicate": True,
                "path": existing.get("uri", ""),
                "embedded": None,
                "existing_title": existing.get("title", ""),
            }

        target_dir = self.config.root / self.config.knowledge.docs_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name) or "upload.txt"
        path = target_dir / safe_name
        counter = 1
        while path.exists():
            path = target_dir / f"{Path(safe_name).stem}_{counter}{path.suffix}"
            counter += 1
        path.write_bytes(data)

        try:
            raw = load_file(path)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "path": str(path)}
        try:
            outcome = await self._store_document(
                source="file", uri=str(path), title=safe_name, text=raw, key_digest=digest
            )
        except SingleChunkDocumentError as exc:
            return {"ok": False, "error": f"single-chunk document: {exc}", "path": str(path)}
        self.invalidate()
        return {"ok": True, "path": str(path), "embedded": outcome}

    # -- pinned corpus -------------------------------------------------------

    async def ensure_pinned_corpus(self, *, force: bool = False) -> dict[str, Any]:
        """Index the corpus the design pins, when it is not already in the index.

        The pinned corpus is not optional user content: it is the material the interviewer is supposed to
        reason over, so it has to be present in every project (design WP1). The manifest is the list rather
        than a directory scan, because `index_directory("corpus")` also swallowed `manifest.json`,
        `links-unavailable.json` and `links-source.txt` — 22 chunks of bookkeeping became searchable
        documents. Idempotency is the manifest's own digest plus the chunk count it promises: an unchanged
        corpus costs one file hash, and editing a source without re-running `corpus_manifest.py build` leaves
        the digest stale, so the corpus is re-indexed rather than quietly kept.

        The cheap start-up paths call this so the ~20 s of CPU embedding lands before the interview, not
        inside the first retrieval; `search()` also calls it once as the guarantee that an interview can
        never run against an empty pinned corpus.
        """
        if self._corpus_ensured and not force:
            return self._corpus_report
        manifest_path = self.config.root / self.config.knowledge.corpus_manifest
        if not manifest_path.is_file():
            self._corpus_ensured = True
            self._corpus_report = {
                "ok": False,
                "indexed": 0,
                "skipped": 0,
                "reason": f"no corpus manifest at {manifest_path}: the pinned corpus is not installed",
            }
            return self._corpus_report

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        # A checklist is measured with, not retrieved: it sits in the manifest under `checklists` so its absence is
        # visible to this gate, and outside `sources` so the indexer never turns the stick into 19 more chunks.
        checklists = [entry for entry in manifest.get("checklists", []) if entry.get("path")]
        missing_checklists = [
            str(entry["path"])
            for entry in checklists
            if not (self.config.root / manifest_relative(str(entry["path"]))).is_file()
        ]
        # The digest identifies the *text*; the chunking settings identify how that text was cut. Idempotency
        # keyed on the digest alone would keep a stale index after `chunk_size` changed — the manifest digest
        # would match, the promised chunk count would still be satisfied by the old, differently-sized chunks,
        # and the retrieval the audit measures would not be the retrieval the config describes.
        knowledge = self.config.knowledge
        signature = (
            f"{digest}|chunk_size={knowledge.chunk_size}|overlap={knowledge.chunk_overlap}"
            f"|heading_aware={knowledge.heading_aware}"
        )
        entries = [
            entry
            for entry in manifest.get("sources", [])
            if str(entry.get("kind")) in CORPUS_INDEXED_KINDS and entry.get("path")
        ]
        recorded = [entry for entry in manifest.get("sources", []) if not entry.get("path")]
        promised = sum(int(entry.get("chunks") or 0) for entry in entries)
        stored = [doc for doc in self.store.kb_docs() if doc.get("source") == CORPUS_SOURCE]
        if (
            not force
            and self.store.get_setting(CORPUS_MANIFEST_SETTING) == signature
            and sum(int(doc.get("chunks") or 0) for doc in stored) >= promised
        ):
            self._corpus_ensured = True
            self._corpus_report = {
                "ok": True,
                "indexed": 0,
                "skipped": len(entries),
                "chunks": promised,
                "promised_chunks": promised,
                "manifest_chunk_size": manifest.get("chunk_size"),
                "chunking_signature": signature,
                "recorded_unavailable": len(recorded),
                "checklists": len(checklists),
                "missing_checklists": missing_checklists,
                "reason": "manifest digest unchanged and already indexed",
            }
            return self._corpus_report

        outcomes: list[dict[str, Any]] = []
        for entry in entries:
            relative = manifest_relative(str(entry.get("path", "")))
            path = self.config.root / relative
            if not path.is_file():
                outcomes.append({"path": relative, "ok": False, "error": "listed in the manifest, missing on disk"})
                continue
            try:
                raw = load_file(path)
            except Exception as exc:  # noqa: BLE001 - one unreadable source must not lose the whole corpus
                outcomes.append({"path": relative, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
                continue
            try:
                embedded = await self._store_document(
                    source=CORPUS_SOURCE,
                    uri=relative,
                    title=str(entry.get("title") or path.name),
                    text=raw,
                    key_digest=hashlib.sha256(path.read_bytes()).hexdigest(),
                )
            except SingleChunkDocumentError as exc:
                outcomes.append({"path": relative, "ok": False, "error": f"single-chunk document: {exc}"})
                continue
            outcomes.append({"path": relative, "ok": True, "embedded": embedded, "chars": len(raw)})

        self.store.set_setting(CORPUS_MANIFEST_SETTING, signature)
        self.invalidate()
        self._corpus_ensured = True
        # Counted from the rows the gate just wrote, not from `_store_document`'s return (a bool): the
        # difference between this number and `promised_chunks` is the finding the manifest exists to make
        # visible — an index that quietly holds fewer chunks than the contract promised has lost text.
        written = sum(int(doc.get("chunks") or 0) for doc in self.store.kb_docs() if doc.get("source") == CORPUS_SOURCE)
        self._corpus_report = {
            "ok": all(outcome["ok"] for outcome in outcomes) if outcomes else False,
            "indexed": sum(1 for outcome in outcomes if outcome["ok"]),
            "skipped": 0,
            "chunks": written,
            "promised_chunks": promised,
            "manifest_chunk_size": manifest.get("chunk_size"),
            "chunking_signature": signature,
            "recorded_unavailable": len(recorded),
            "checklists": len(checklists),
            "missing_checklists": missing_checklists,
            "failed": [outcome for outcome in outcomes if not outcome["ok"]],
            "manifest": str(manifest_path),
        }
        return self._corpus_report

    def last_corpus_report(self) -> dict[str, Any]:
        """The pinned-corpus gate's own report from this process (empty before the gate has run).

        Public because the workflow records it in the session metrics, so a shipped bundle says what the
        corpus guarantee saw at run time instead of leaving the reader to infer it from the index.
        """
        return dict(self._corpus_report)

    async def corpus_block_reason(self) -> str | None:
        """Why an interview must not start (design WP1), or None when it may.

        The rule is about the *index*, not about the vectors. ``local-embed`` is an optional extra, so a corpus
        indexed with BM25 only is a degrade this product reports and keeps working; halting an interview because
        a 0.52 GB ONNX model is not installed would forbid a legitimate configuration. What is not legitimate is
        an interview planning while the pinned corpus sits on disk un-indexed: that is the measured state of the
        live runs before this phase (1 document, 281 bytes, 0 embedded - docs/baseline/03-corpus-and-quality-gap.md),
        where 26 questions were asked against almost nothing and the FSD read as thin because the interviewer had
        nothing to ask about.

        A chunk count that disagrees with the manifest promise also blocks, but only when the manifest was
        authored at the configured ``chunk_size``: the same condition that turns the audit's FINDING into a NOTE,
        because a promise made at a different chunk size is not comparable with this index.

        A checklist the manifest lists and the disk does not hold blocks too (task 4.4). The checklist is not corpus
        content — it is the stick the coverage floors count categories against, and with the stick missing the census
        falls back to the topic stand-in and every floor reads as met.
        """
        # The gate runs whether or not the rule is enforced: `require_corpus: false` turns the halt off, it does
        # not make the corpus optional content, and the metrics a bundle carries should still say what was indexed.
        report = await self.ensure_pinned_corpus()
        if not self.config.knowledge.require_corpus:
            return None
        promised = int(report.get("promised_chunks") or 0)
        written = int(report.get("chunks") or 0)
        comparable = report.get("manifest_chunk_size") == self.config.knowledge.chunk_size
        missing_checklists = [str(item) for item in report.get("missing_checklists") or []]
        if report.get("ok") and not missing_checklists and not (comparable and promised and written != promised):
            return None

        parts = ["the pinned corpus is not in the knowledge index, so the interview would plan against nothing"]
        parts.append(f"indexed corpus sources: {report.get('indexed', 0)}")
        if missing_checklists:
            parts.append(
                f"the manifest lists a category checklist that is not on disk: {', '.join(missing_checklists)}"
            )
        if report.get("reason"):
            parts.append(f"reason: {report['reason']}")
        failed = report.get("failed") or []
        if failed:
            shown = "; ".join(str(item.get("error") or item.get("path") or item) for item in failed[:3])
            parts.append(f"failed corpus sources: {len(failed)} ({shown})")
        if comparable and promised and written != promised:
            parts.append(f"index holds {written} corpus chunks against the manifest's promised {promised}")
        parts.append(
            "repair: run `ba-agent index`, which re-indexes the corpus from corpus/manifest.json (rebuild that "
            "manifest with `python scripts/corpus_manifest.py build` after changing corpus/; regenerate a missing "
            "category checklist with `python scripts/nfr_categories.py`); to run without the "
            "corpus on purpose, set knowledge.require_corpus: false in config.yaml"
        )
        return "; ".join(parts)

    def _embedding_tag(self) -> str:
        """`provider:model` — the identity of a vector space. Two tags in one index makes cosine meaningless."""
        return f"{getattr(self._embedder, 'provider', 'none')}:{getattr(self._embedder, 'model', '') or ''}"

    def _enforce_single_embedding_model(self) -> None:
        """Switching the embedding model empties the index instead of mixing vector spaces.

        Run after the producer has actually loaded, because a requested id can be substituted (an
        unsupported id falls back to the measured next-best model) and the tag has to name the model whose
        weights are in the BLOBs, not the one the config asked for. Cleared documents come back on the next
        index pass: their content hashes are gone with them, so `index_directory` re-adds and re-embeds them.
        """
        if self._embedder is None:
            return
        tag = self._embedding_tag()
        try:
            previous = self.store.get_setting("embedding_model")
            if previous and previous != tag and self.store.kb_docs():
                for doc in self.store.kb_docs():
                    self.store.kb_delete_doc(str(doc["id"]))
                self._embed_note = (
                    f"embedding model changed ({previous} → {tag}): the index was cleared and must be rebuilt"
                )
            self.store.set_setting("embedding_model", tag)
        except StoreClosedError as exc:
            # The store closed under us (shutdown racing an in-flight embedding). Record it and do nothing
            # else: the tag stays unwritten so the next process still sees the old, honest value, and no
            # document is deleted on a connection that can no longer answer for it.
            self._retrieval_refusal = f"embedding model tag '{tag}' not recorded: {exc}"
            self._embed_note = self._retrieval_refusal

    async def _embed(self, chunks: Sequence[str]) -> list[list[float]] | None:
        """Encode *chunks* through the resolved producer, or explain why nothing was encoded."""
        if self._embedder is None:
            self._embed_note = self._embed_choice
            return None
        if isinstance(self._embedder, LocalOnnxEmbedder):
            # ONNX inference is CPU-bound: keep it off the event loop that serves the interview and the UI.
            vectors = await asyncio.to_thread(self._embedder.embed, list(chunks))
        else:
            vectors = await self._embedder.embed(list(chunks))
        self._enforce_single_embedding_model()
        return list(vectors) if vectors else None

    async def _store_document(self, *, source: str, uri: str, title: str, text: str, key_digest: str) -> bool:
        cfg = self.config.knowledge
        chunks = chunk_text(text, cfg.chunk_size, cfg.chunk_overlap, heading_aware=cfg.heading_aware)
        if len(chunks) == 1 and len(text) > 3 * cfg.chunk_size:
            raise SingleChunkDocumentError(
                f"{len(text)} characters chunked into 1 section "
                f"(threshold 3 * chunk_size = {3 * cfg.chunk_size}): "
                "the text would be searchable as its own first window and unreachable below it"
            )
        doc_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{source}::{uri}").hex
        try:
            vectors = await self._embed(chunks) if chunks else None
        except Exception as exc:  # noqa: BLE001 - embeddings are optional; retrieval degrades to BM25
            vectors = None
            self._embed_note = f"{getattr(self._embedder, 'model', '') or self._embed_choice}: {exc}"
        embedded = vectors is not None and len(vectors) == len(chunks)
        if chunks and not embedded:
            # Remember *why* — the status panel needs to distinguish "no embeddings available" from
            # "embeddings configured but the call failed", and silently degrading to BM25 is a bug
            # users can only find by reading the reason.
            self._embed_note = self._embed_note or (
                getattr(self.gateway, "embed_error", None) or f"{self._embed_choice} returned no vectors"
            )
        payload: list[tuple[str, dict[str, Any], list[float] | None]] = []
        for index, chunk in enumerate(chunks):
            meta = {"source": source, "uri": uri, "title": title, "chunk_index": index}
            payload.append((chunk, meta, vectors[index] if embedded and vectors is not None else None))
        # The parent row must exist first: kb_chunks has a foreign key onto kb_docs.
        self.store.kb_upsert_doc(
            doc_id=doc_id,
            source=source,
            uri=uri,
            sha256=key_digest,
            title=title,
            size_bytes=len(text.encode("utf-8", errors="replace")),
            chunks=len(chunks),
            embedded=embedded,
        )
        self.store.kb_replace_chunks(doc_id, payload)
        return embedded

    def invalidate(self) -> None:
        self._entries = None
        self._bm25 = None
        self._matrix = None

    # -- retrieval ----------------------------------------------------------

    def _load_index(self) -> list[_IndexEntry]:
        if self._entries is not None:
            return self._entries
        try:
            rows = self.store.kb_all_chunks()
        except (StoreClosedError, sqlite3.ProgrammingError) as exc:
            # No cache is written, so a later call against a live store can still build the index.
            self._retrieval_refusal = f"index unreadable: {exc}"
            return []
        entries = [
            _IndexEntry(
                chunk_id=int(row["id"]),
                text=row["text"],
                source=row.get("uri") or row.get("source") or "",
                title=row.get("title") or "",
                tokens=tokenize(f"{row.get('title') or ''} {row['text']}"),
                vector=row["vector"] or None,
            )
            for row in rows
        ]
        self._entries = entries
        if entries:
            try:
                from rank_bm25 import BM25Okapi

                self._bm25 = BM25Okapi([entry.tokens for entry in entries])
            except Exception:  # noqa: BLE001 - BM25 is optional: retrieval falls back to substring scoring
                self._bm25 = None
            # Rows are built only from chunks that actually carry a vector, with a row -> entry map, so a
            # half-embedded index still gets vector search instead of silently losing it. Mixing an empty
            # row into np.asarray raises on inhomogeneous shapes, which used to drop _matrix to None and
            # make "vector search unavailable" a lie about a perfectly usable partial index.
            embedded = [(i, entry.vector) for i, entry in enumerate(entries) if entry.vector]
            if embedded:
                try:
                    import numpy as np

                    vectors = [vector for _, vector in embedded]
                    if len({len(vector) for vector in vectors}) == 1:
                        matrix = np.asarray(vectors, dtype="float32")
                        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
                        norms[norms == 0] = 1.0
                        self._matrix = matrix / norms
                        self._vector_rows = [i for i, _ in embedded]
                except Exception:  # noqa: BLE001 - vector search is optional: BM25-only mode still works
                    self._matrix = None
                    self._vector_rows = []
        return entries

    @property
    def has_vectors(self) -> bool:
        self._load_index()
        return self._matrix is not None

    async def search(self, query: str, k: int | None = None) -> list[Retrieved]:
        """Hybrid retrieval: embeddings + BM25 + substring fallback.

        The query goes through the *resolved producer*, not the gateway: with the CPU path active the gateway
        has no embedding model, and calling it here used to leave `query_vector` None — 600 stored vectors and
        a lexical-only search, which is the quiet half of the failure this change exists to fix.
        """
        self._retrieval_refusal = None
        try:
            await self.ensure_pinned_corpus()
            # Load first: `_matrix` and `_bm25` are caches, and after an `invalidate()` they are stale-None until
            # something reads the index. Deciding on them before that meant the very first search after indexing
            # skipped the dense leg while `status()` — which does load — kept reporting `active`.
            self._load_index()
            query_vector = None
            if self._matrix is not None:
                vectors = await self._embed([query])
                query_vector = vectors[0] if vectors else None
        except (StoreClosedError, sqlite3.ProgrammingError) as exc:
            # tasks.md 2.5: a store that closed under the run is a recorded outcome, not a traceback.
            # `answer_context` counts it and `status()` names it, so an empty block is never mistaken for
            # "the corpus had nothing to say".
            self._retrieval_refusal = f"retrieval refused: {exc}"
            return []
        return self.rank(query, k, query_vector=query_vector)

    def search_sync(self, query: str, k: int | None = None) -> list[Retrieved]:
        """Keyword-only retrieval, for the synchronous ``BaseRetriever`` interface (no embedding call)."""
        return self.rank(query, k, query_vector=None)

    def rank(self, query: str, k: int | None = None, *, query_vector: list[float] | None = None) -> list[Retrieved]:
        cfg = self.config.knowledge
        k = k or cfg.top_k
        entries = self._load_index()
        if not entries or not (query or "").strip():
            return []

        fused: dict[int, float] = {}
        vector_scores: dict[int, float] = {}
        bm25_scores: dict[int, float] = {}

        # 1) cosine similarity over cached embeddings; rows are the vectorised subset, so map back to
        # the entry index before fusing with the other signals.
        if self._matrix is not None and query_vector and len(query_vector) == self._matrix.shape[1]:
            import numpy as np

            q = np.asarray(query_vector, dtype="float32")
            norm = float(np.linalg.norm(q)) or 1.0
            scores = (self._matrix @ (q / norm)).tolist()
            ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)[: _candidate_depth(k)]
            # The vector leg is gated on cosine, not on `min_score`: reciprocal-rank fusion puts the top hit
            # near 1/(60+rank), so a 0.05 floor on the fused scale let every unrelated chunk through. Older
            # configs that only set `min_score` keep working through it as an alias.
            floor = cfg.min_cosine if cfg.min_cosine > 0 else cfg.min_score
            for position, (row, score) in enumerate(ranked):
                if score <= floor:
                    continue
                index = self._vector_rows[row]
                vector_scores[index] = float(score)
                if cfg.fusion_weight_dense > 0:
                    fused[index] = fused.get(index, 0.0) + cfg.fusion_weight_dense / (60 + position)

        # 2) BM25 keyword search
        if self._bm25 is not None:
            query_tokens = set(tokenize(query))
            scores = self._bm25.get_scores(tokenize(query))
            ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)[: _candidate_depth(k)]
            for rank, (index, score) in enumerate(ranked):
                # Admissibility is term overlap, not `score > 0`. rank_bm25 repairs a negative idf with
                # `epsilon * average_idf`, and on a small index the average is itself negative, so a chunk
                # that genuinely matches the query can score below zero and the lexical leg would answer
                # nothing (measured on a one-document index: four shared terms score -0.549). The ordering
                # still comes from the score; only the gate is overlap.
                if not query_tokens or not (query_tokens & set(entries[index].tokens[:400])):
                    continue
                bm25_scores[index] = float(score)
                if cfg.fusion_weight_lexical > 0:
                    fused[index] = fused.get(index, 0.0) + cfg.fusion_weight_lexical / (60 + rank)

        # 3) last resort: naive substring scoring so retrieval still works with no model at all
        fallback_indices: set[int] = set()
        if not fused:
            tokens = set(tokenize(query))
            for index, entry in enumerate(entries):
                overlap = len(tokens & set(entry.tokens[:400]))
                if overlap:
                    score = overlap / max(1.0, math.sqrt(len(entry.tokens)))
                    bm25_scores[index] = score
                    fused[index] = score
                    fallback_indices.add(index)

        ordered = sorted(fused.items(), key=lambda item: item[1], reverse=True)[:k]
        results = []
        for index, score in ordered:
            entry = entries[index]
            results.append(
                Retrieved(
                    text=entry.text,
                    source=entry.source,
                    title=entry.title,
                    score=float(score),
                    vector_score=vector_scores.get(index),
                    bm25_score=bm25_scores.get(index),
                    chunk_id=entry.chunk_id,
                    fallback=index in fallback_indices,
                )
            )
        return results

    async def context_block(self, query: str, k: int | None = None, max_chars: int = 3000) -> str:
        """Prompt-ready block with citations; empty string only when nothing matches at all."""
        results = await self.search(query, k=k)
        if not results:
            return ""
        return fit_blocks([item.citation() for item in results], max_chars)

    async def answer_context(self, state: Any, query: str, *, kind: str, max_chars: int) -> str:
        """Retrieved block for a prompt that supplies facts or hunts holes, counted as it is rendered.

        Phase 3 (WP2/WP4) put the corpus in front of the witness, the gap analyst and the critic, not only the
        drafter; phase 2 measured what that was worth by proxy and the proxy failed (docs/baseline/08 §5, and the
        three falsifications in the phase-3 design). So the product reports it itself: ``metrics["knowledge_<kind>_
        queries"]`` counts the prompts that asked, ``..._chars`` the characters actually rendered into them, and
        ``..._empty`` the times the index answered nothing. A run that claims corpus-grounded answers with
        ``..._chars`` at zero for ``witness`` is claiming a block that was never sent. ``..._refused`` separates
        the two ways a block can be empty: it counts retrieval that could not run at all (closed store,
        unreadable index), whose reason is reported by ``status()["retrieval_refusal"]`` rather than swallowed
        as a traceback.
        """
        block = await self.context_block(query, max_chars=max_chars)
        prefix = f"knowledge_{kind}"
        refusal = self._retrieval_refusal
        counts = {
            "queries": 1,
            "chars": len(block),
            "empty": 0 if block else 1,
            # Distinct from `empty`: an empty block because the store closed under the run is a defect, an
            # empty block because nothing matched is a retrieval result. Counting only `empty` made the two
            # indistinguishable, which is how the closed-store crash went unnoticed (tasks.md 2.5).
            "refused": 1 if refusal else 0,
        }
        for suffix, value in counts.items():
            key = f"{prefix}_{suffix}"
            state.metrics[key] = float(state.metrics.get(key, 0.0)) + float(value)
        return block

    def status(self) -> dict[str, Any]:
        # `status()` is the panel that has to stay answerable when the store goes away under the process —
        # raising here would hide the very reason a run produced no retrieval.
        try:
            entries = self._load_index()
            docs = self.store.kb_docs()
        except (StoreClosedError, sqlite3.ProgrammingError) as exc:
            self._retrieval_refusal = f"status unreadable: {exc}"
            entries, docs = [], []
        vectorised = sum(1 for entry in entries if entry.vector)
        return {
            "documents": [
                {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in doc.items()} for doc in docs
            ],
            # A separate integer: callers (and the UI) must not have to infer a count from the list,
            # and "documents" is the list itself.
            "document_count": len(docs),
            "chunks": len(entries),
            "vector_search": self._matrix is not None,
            "bm25": self._bm25 is not None,
            "embedding_model": self.config.active_profile.embedding_model,
            # Which producer was resolved (and why, when it is none): `auto->local_onnx:nomic-ai/...`,
            # `gateway:text-embedding-...`, or the reason for BM25-only.
            "embedding_provider": self._embed_choice,
            "embedding_model_tag": self._embedding_tag() if self._embedder is not None else None,
            # Why retrieval could not run at all on the last call (closed store, unreadable index). None means
            # the last retrieval executed; an empty result block with this set is a defect, not a corpus fact.
            "retrieval_refusal": self._retrieval_refusal,
            # An embedding model can be configured and still produce no vectors: it was never loaded,
            # the provider serves no /embeddings endpoint, or the chunks were indexed before it was
            # chosen. Saying "no embedding model" in that case would be a lie, so the reason is explicit.
            "vector_search_reason": (
                "active"
                if self._matrix is not None
                else self._embed_choice
                if self._embedder is None
                else "no embedding model configured for this provider"
                if not self.config.active_profile.embedding_model
                else f"{self._embed_note or self.config.active_profile.embedding_model} — only "
                f"{vectorised} of {len(entries)} chunk(s) vectorised; re-index once embeddings work"
            ),
        }

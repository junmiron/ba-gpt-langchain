"""The pinned corpus is always on — and it is the manifest list, not whatever sits in the folder.

Design WP1: the 12 PDFs and 9 cleaned web documents are what the interviewer is expected to reason over, so
they have to be retrievable in every project. Two failure modes are tested here: the corpus quietly absent
(a fresh state database, an interview running against BM25 over nothing), and the corpus gate indexing the
folder instead of the list (which put `manifest.json`, `links-unavailable.json` and `links-source.txt` into
the search index as 22 chunks of bookkeeping).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

import ba_agent.knowledge as knowledge_module
from ba_agent.config import AppConfig
from ba_agent.events import EventType
from ba_agent.knowledge import CORPUS_SOURCE, KnowledgeService
from ba_agent.schemas import SessionState
from ba_agent.store import Store

REPO = Path(__file__).resolve().parents[1]
BOOKKEEPING = ("manifest.json", "links-unavailable.json", "links-source.txt")


class NoEmbeddings:
    """The suite never encodes: these tests are about which documents exist, not about vectors."""

    async def embed(self, texts):
        return None


def _corpus_knowledge(tmp_path: Path, root: Path = REPO) -> KnowledgeService:
    config = AppConfig(root=root)
    config.paths.state_dir = str(tmp_path)
    config.knowledge.embedding_provider = "off"
    return KnowledgeService(Store(tmp_path / "kb.db"), NoEmbeddings(), config)  # type: ignore[arg-type]


def _manifest() -> dict:
    return json.loads((REPO / "corpus" / "manifest.json").read_text(encoding="utf-8"))


def _corpus_docs(knowledge: KnowledgeService) -> dict[str, int]:
    return {
        str(doc["uri"]): int(doc["chunks"] or 0) for doc in knowledge.store.kb_docs() if doc["source"] == CORPUS_SOURCE
    }


def test_the_gate_indexes_the_manifest_list_not_the_folder(tmp_path: Path) -> None:
    knowledge = _corpus_knowledge(tmp_path)
    report = asyncio.run(knowledge.ensure_pinned_corpus())

    assert report["ok"], report
    assert report["indexed"] == 21, report
    manifest = _manifest()
    listed = {entry["path"] for entry in manifest["sources"] if entry.get("path")}
    assert listed and len(listed) == 21
    assert set(_corpus_docs(knowledge)) == listed, "the index must hold exactly the manifest's sources"
    for name in BOOKKEEPING:
        assert not any(uri.endswith(name) for uri in _corpus_docs(knowledge)), f"{name} is bookkeeping, not a source"
    assert sum(_corpus_docs(knowledge).values()) == manifest["totals"]["chunks"], (
        "the manifest's chunk count must equal what the product chunks (the builder once counted the "
        "front-matter-stripped body and disagreed with the index by 8 chunks)"
    )
    assert report["recorded_unavailable"] == 1, "the one 403 link is recorded, not indexed"


def test_the_gate_is_idempotent_and_a_forced_rebuild_does_not_duplicate(tmp_path: Path) -> None:
    first = _corpus_knowledge(tmp_path)
    report = asyncio.run(first.ensure_pinned_corpus())
    assert report["indexed"] == 21, report

    # A new process over the same database: the point is that the second start-up costs one file hash, not
    # 21 PDF extractions. (One instance caches its own report, which is a different guarantee.)
    second = _corpus_knowledge(tmp_path)
    again = asyncio.run(second.ensure_pinned_corpus())
    assert again["indexed"] == 0 and again["skipped"] == 21, again
    assert "unchanged" in again["reason"], again

    forced = asyncio.run(second.ensure_pinned_corpus(force=True))
    assert forced["indexed"] == 21, forced
    docs = _corpus_docs(second)
    assert len(docs) == 21, "re-indexing the same uri must replace, not append"
    assert sum(docs.values()) == _manifest()["totals"]["chunks"]


def test_a_chunking_change_reindexes_instead_of_keeping_the_old_chunks(tmp_path: Path) -> None:
    """Idempotency must key on how the text was cut, not only on what the text is.

    Keyed on the manifest digest alone, a `chunk_size` change would keep the previous index: the digest
    matches and the promised chunk count is already satisfied by differently-sized chunks, so the
    retrieval a session runs would not be the retrieval `config.yaml` describes. This is not hypothetical —
    the chunk-size sweep in `scripts/corpus_audit.py` reuses one state directory per size and would have
    measured 900-character chunks three times over.

    Two services over one database, because the gate caches its report per process: the second instance is
    the "process started with a different chunk_size" case. The promise stays 594 (it was authored at
    `chunk_size` 900) while `chunks` grows — that difference is the audit's `NOTE` path, not a failure here.
    """
    first = asyncio.run(_corpus_knowledge(tmp_path).ensure_pinned_corpus())
    assert first["ok"], first
    assert first["indexed"] == 21 and first["chunks"] == 594, first

    second_service = _corpus_knowledge(tmp_path)
    second_service.config.knowledge.chunk_size = 500
    second_service.config.knowledge.chunk_overlap = 80
    second = asyncio.run(second_service.ensure_pinned_corpus())
    assert second["indexed"] == 21, f"a smaller chunk_size kept the old index: {second}"
    assert second["chunks"] > 594, second
    assert second["promised_chunks"] == 594, second
    assert "chunk_size=500" in second["chunking_signature"], second
    assert "chunk_size=900" in first["chunking_signature"], first
    assert sum(_corpus_docs(second_service).values()) == second["chunks"]


def test_a_missing_manifest_is_reported_rather_than_passing_as_an_empty_corpus(tmp_path: Path) -> None:
    knowledge = _corpus_knowledge(tmp_path, root=tmp_path)  # a root with no corpus/ directory
    report = asyncio.run(knowledge.ensure_pinned_corpus())
    assert not report["ok"], report
    assert "no corpus manifest" in report["reason"], report
    assert report["indexed"] == 0


def test_search_never_ranks_against_a_project_with_no_pinned_corpus(tmp_path: Path) -> None:
    """`search()` calls the gate itself, so a session cannot retrieve over an empty knowledge base."""
    knowledge = _corpus_knowledge(tmp_path)
    hits = asyncio.run(knowledge.search("what questions should an analyst ask to elicit requirements", k=6))
    assert hits, "search returned nothing without the gate being called first"
    # `Retrieved.source` carries the chunk's *uri*, not the `kb_docs.source` tag (`_load_index` prefers the uri
    # so citations stay addressable), so the pinned corpus is identified by path here.
    assert any(hit.source.replace("\\", "/").startswith("corpus/") for hit in hits), (
        f"no pinned-corpus document in the top hits: {[hit.source[:50] for hit in hits]}"
    )


def test_the_indexer_refuses_a_document_that_chunked_to_one_block(tmp_path: Path, monkeypatch) -> None:
    """2.3 — the single-chunk rule lives in the indexer, not only in ``corpus_manifest.py``.

    With today's chunker the collapse is normally impossible: `_heading_chunks` already defers to the
    paragraph packer at the same ``3 * chunk_size`` factor. And the historical defect this phase fixed — a
    2,700-5,700-character page that reached the chunker as 904 characters — was *under* that threshold, so it
    was caught by the manifest's authoring ratio, not here. What this rule protects is the fallback path: if a
    chunker change reintroduces the collapse, the document is refused with a named reason instead of being
    stored as a hit that cannot reach the text. Forcing the collapse through ``chunk_text`` is how a backstop
    gets tested.
    """
    config = AppConfig(root=tmp_path)
    config.paths.state_dir = str(tmp_path)
    config.knowledge.embedding_provider = "off"
    knowledge = KnowledgeService(Store(tmp_path / "kb.db"), NoEmbeddings(), config)  # type: ignore[arg-type]

    docs = tmp_path / "docs"
    docs.mkdir()
    body = "x" * 4000  # four times the window, one section
    (docs / "flat.md").write_text(body, encoding="utf-8")
    monkeypatch.setattr(knowledge_module, "chunk_text", lambda *args, **kwargs: [body])

    result = asyncio.run(knowledge.index_directory(docs))
    assert result["indexed"] == 0, result
    assert result["failed"] and "single-chunk document" in result["failed"][0], result
    assert "flat.md" in result["failed"][0], result
    assert not knowledge.store.kb_docs(), "a refused document must not sit in the index"


# --- WP1 precondition: an interview does not start without its corpus -------------------------------------

BRIEF = "A landlord with eight units wants one place for leases, rent ledgers and pass-through utility charges."


def _corpusless_services(tmp_path: Path, **knowledge_overrides):
    """A services object whose root has no corpus at all — the state a fresh checkout with a deleted
    `corpus/` directory, or a unit test that never got the fixture's mini corpus, would be in."""
    from ba_agent.services import Services

    cfg = AppConfig(root=tmp_path / "no-corpus")
    cfg.lmstudio.embedding_model = None
    cfg.strata.default_model = "fake-model"  # keep the fail-fast model gate offline (shipped default is strata)
    cfg.ensure_dirs()
    (tmp_path / "no-corpus" / "data").mkdir(exist_ok=True)
    services = Services.create(cfg)
    for key, value in knowledge_overrides.items():
        setattr(services.config.knowledge, key, value)
    return services


def test_the_workflow_halts_instead_of_planning_against_an_empty_corpus(tmp_path: Path) -> None:
    """The refusal has to happen before the first model call, and it has to say what to run.

    Before this rule the run asked 26 questions over a 281-byte knowledge base and produced a 30-requirement
    FSD that looked like a thin document rather than an empty retrieval (docs/baseline/03-*). A halt that only
    said "corpus missing" would send the user to search the README, so the message names the repair command.
    """
    from ba_agent.workflow import WorkflowEngine

    services = _corpusless_services(tmp_path)
    events: list[tuple] = []

    async def emit(event_type, payload=None) -> None:
        events.append((event_type, payload or {}))

    state = services.store.create_session(brief=BRIEF)
    asyncio.run(WorkflowEngine(services).advance(state, emit=emit))

    assert "pinned corpus is not in the knowledge index" in (state.error or ""), state.error
    assert "not installed" in state.error, state.error
    assert "ba-agent index" in state.error, state.error
    assert not state.questions, "the refusal must ask no question"
    assert not state.plan, "and must not plan"
    assert any(kind is EventType.WARNING for kind, _ in events), [str(kind) for kind, _ in events]
    corpus_metric = state.metrics.get("corpus")
    assert corpus_metric and corpus_metric["blocked"] is True and corpus_metric["required"] is True, corpus_metric


def test_a_corpusless_run_with_the_escape_hatch_proceeds_and_records_the_choice(
    tmp_path: Path, fake_gateway_cls
) -> None:
    """`knowledge.require_corpus: false` is an opt-out an operator can see in `config.yaml`, not a code change.

    It stays honest because the gate still reports the missing corpus: the session's metrics carry
    `required: false` next to the gate's reason, so a bundle shipped without the corpus says so.
    """
    from ba_agent.workflow import WorkflowEngine

    services = _corpusless_services(tmp_path, require_corpus=False)
    services.gateway = fake_gateway_cls()  # the gate runs first, so nothing here touches a model
    assert asyncio.run(services.knowledge.corpus_block_reason()) is None
    report = services.knowledge.last_corpus_report()
    assert report["ok"] is False and "not installed" in report["reason"], report

    async def emit(event_type, payload=None) -> None:
        del event_type, payload

    state = services.store.create_session(brief=BRIEF)
    asyncio.run(WorkflowEngine(services).advance(state, emit=emit))
    corpus_metric = state.metrics.get("corpus")
    assert corpus_metric and corpus_metric["required"] is False and corpus_metric["blocked"] is False, corpus_metric
    assert "not installed" in (corpus_metric["reason"] or ""), corpus_metric


def test_the_run_records_which_census_universe_it_measured(services) -> None:
    """QA-OBS-2b (task 4.2): a count dispute about the census universe was unresolvable from a
    shipped bundle because the checklist identity was never recorded. It now rides in metrics,
    and the file's own header must agree with its entries."""

    import yaml

    from ba_agent.config import PROJECT_ROOT
    from ba_agent.workflow import WorkflowEngine

    engine = WorkflowEngine(services)
    absent = engine._checklist_identity()
    assert absent == {"file": services.config.knowledge.nfr_checklist, "present": False}, absent

    # A checklist that IS present: the identity records exactly those bytes.
    path = services.config.root / services.config.knowledge.nfr_checklist
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        'generated: "2026-12-04T00:00:00Z"\ncount: 2\ncategories:\n'
        '  - number: 1\n    title: "Availability"\n  - number: 2\n    title: "Backup"\n',
        encoding="utf-8",
    )
    identity = engine._checklist_identity()
    assert identity["present"] and identity["count"] == 2 and identity["generated"], identity
    assert identity["sha256_16"] == hashlib.sha256(path.read_bytes()).hexdigest()[:16]

    # And the SHIPPED universe must be internally consistent - the count dispute QA-OBS-2b
    # could not be settled because nobody had pinned this.
    shipped = PROJECT_ROOT / "corpus" / "nfr_categories.yaml"
    data = yaml.safe_load(shipped.read_text(encoding="utf-8"))
    assert data["count"] == len(data["categories"]), (
        f"corpus header says {data['count']}, the file holds {len(data['categories'])} categories - "
        "rerun scripts/nfr_categories.py"
    )


def test_a_corpus_without_vectors_is_a_degrade_and_not_a_halt(services) -> None:
    """BM25-only over the real corpus is allowed; an empty index is not.

    `local-embed` is an optional extra, so halting here would forbid a legitimate install. The suite's config
    resolves `auto` to no producer (conftest `_no_cpu_onnx_in_tests`), which makes this fixture the ordinary
    case for the rule: the corpus gate passes, the vector leg reports itself off through `status()`.
    """
    assert asyncio.run(services.knowledge.corpus_block_reason()) is None
    report = services.knowledge.last_corpus_report()
    assert report["ok"] is True and report["chunks"] == report["promised_chunks"] and report["chunks"] > 0, report
    status = services.knowledge.status()
    assert status["document_count"] >= 1, status
    assert status["vector_search"] is False and status["vector_search_reason"] != "active", status


# --- a closed store is a recorded outcome, not a traceback (tasks.md 2.5) -------------------------------


def test_retrieval_on_a_closed_store_is_counted_as_a_refusal(tmp_path: Path) -> None:
    """Phase 3 put three more prompt sites on `answer_context`, so a shutdown racing an in-flight retrieval is
    now a run-level failure mode. It has to land in the counters: what hid it in the WP1 chunk-size sweep was
    `sqlite3.ProgrammingError: Cannot operate on a closed database`, which killed two of three legs mid-run
    while the third passed on the same state dirs.
    """
    knowledge = _corpus_knowledge(tmp_path, root=tmp_path)
    knowledge.store.close()
    state = SessionState(session_id="closed-store")

    block = asyncio.run(knowledge.answer_context(state, "billing ledger", kind="witness", max_chars=400))

    assert block == ""
    assert state.metrics["knowledge_witness_queries"] == 1
    assert state.metrics["knowledge_witness_empty"] == 1
    assert state.metrics["knowledge_witness_refused"] == 1, (
        "a store that closed must not be counted the same way as a corpus that had nothing to say"
    )
    reason = knowledge.status()["retrieval_refusal"]
    assert reason and "closed" in reason, reason


def test_search_on_a_closed_store_answers_empty_rather_than_raising(tmp_path: Path) -> None:
    knowledge = _corpus_knowledge(tmp_path, root=tmp_path)
    knowledge.store.close()

    assert asyncio.run(knowledge.search("billing ledger")) == []
    assert knowledge.search_sync("billing ledger") == []


def test_the_embedding_guard_refuses_on_a_closed_store(tmp_path: Path) -> None:
    """`_enforce_single_embedding_model` clears the whole index when the model tag changes (it measured 245k
    chunks on this box). Half-clearing through a closed connection and then raising is the worst outcome, so
    the guard records the refusal and writes nothing.
    """

    class StubProducer:
        provider = "local_onnx"
        model = "nomic-ai/nomic-embed-text-v1.5"

    knowledge = _corpus_knowledge(tmp_path, root=tmp_path)
    store = knowledge.store
    store.kb_upsert_doc(
        doc_id="d1",
        source=CORPUS_SOURCE,
        uri="corpus/mini.md",
        sha256="deadbeef",
        title="mini",
        size_bytes=10,
        chunks=1,
        embedded=False,
    )
    store.set_setting("embedding_model", "gateway:text-embedding-3-small")
    knowledge._embedder = StubProducer()  # type: ignore[assignment]
    store.close()

    knowledge._enforce_single_embedding_model()  # must not raise

    assert knowledge._embed_note and "not recorded" in knowledge._embed_note, knowledge._embed_note
    assert knowledge._retrieval_refusal and "not recorded" in knowledge._retrieval_refusal


def test_closing_the_store_twice_is_not_an_error(tmp_path: Path) -> None:
    """The lifespan closes the store and a test teardown may close it again; the second call used to be the
    one that produced the ProgrammingError."""
    store = Store(tmp_path / "twice.db")
    store.close()
    store.close()
    assert not store.is_open


# --- The category checklist is measured with, never retrieved (task 4.4) -------------------------------------


def _script(name: str):
    """Import one of the repo's scripts the way `test_units.py` does, so the gate is tested at its real entry point."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_corpus_still_holds_21_sources_and_the_checklist_is_not_one_of_them(tmp_path: Path) -> None:
    """The checklist joined the manifest and must not have joined the index.

    Indexing it would add 19 chunks of category names to the retrieval surface every number in docs/baseline/07 was
    measured against, and a checklist that can be retrieved is a checklist the writer can paraphrase into coverage.
    """
    knowledge = _corpus_knowledge(tmp_path)
    report = asyncio.run(knowledge.ensure_pinned_corpus())
    assert report["ok"] and report["indexed"] == 21 and report["chunks"] == 594, report
    assert report["checklists"] == 1 and report["missing_checklists"] == [], report
    uris = {str(uri).replace("\\", "/") for uri in _corpus_docs(knowledge)}
    assert not any(uri.endswith("nfr_categories.yaml") for uri in uris), uris
    assert asyncio.run(knowledge.corpus_block_reason()) is None


def test_a_renamed_checklist_makes_the_precondition_refuse(tmp_path: Path) -> None:
    """The gate promises the stick the coverage floors count with; without it every floor reads as met."""
    from ba_agent.knowledge import chunk_text

    root = tmp_path / "root"
    corpus = root / "corpus"
    corpus.mkdir(parents=True)
    body = ("Availability of the platform is reviewed every quarter against a stated target. " * 90).strip()
    (corpus / "one.md").write_text(body, encoding="utf-8")
    (corpus / "manifest.json").write_text(
        json.dumps(
            {
                "generated_by": "test",
                "chunk_size": 900,
                "chunk_overlap": 140,
                "links_listed": 0,
                "sources": [
                    {
                        "kind": "text",
                        "path": "corpus/one.md",
                        "title": "one",
                        "sha256": "0" * 64,
                        "text_chars": len(body),
                        "chunks": len(chunk_text(body, 900, 140)),
                    }
                ],
                "checklists": [
                    {"kind": "checklist", "path": "corpus/nfr_categories.yaml", "sha256": "0" * 64, "count": 19}
                ],
                "totals": {"documents": 1, "chunks": len(chunk_text(body, 900, 140))},
            }
        ),
        encoding="utf-8",
    )

    knowledge = _corpus_knowledge(tmp_path, root=root)
    knowledge.config.knowledge.chunk_size = 900
    knowledge.config.knowledge.chunk_overlap = 140
    report = asyncio.run(knowledge.ensure_pinned_corpus())
    assert report["ok"], report
    assert report["missing_checklists"] == ["corpus/nfr_categories.yaml"], report

    reason = asyncio.run(knowledge.corpus_block_reason())
    assert reason is not None and "corpus/nfr_categories.yaml" in reason, reason
    assert "scripts/nfr_categories.py" in reason, reason


def test_every_committed_manifest_path_is_posix() -> None:
    """One path shape in the committed artifact — the builder writes forward slashes on every OS.

    The manifest is generated on a Windows workstation and read by the gate on whatever OS runs the
    interview; backslash-separated paths are filename characters, not separators, on POSIX, which is
    how a mixed-shape manifest made every source read as missing on Linux (fix-ci-portability).
    """
    manifest = _manifest()
    paths = [entry["path"] for entry in manifest["sources"] if entry.get("path")]
    paths += [entry["path"] for entry in manifest.get("checklists", []) if entry.get("path")]
    assert paths, "the manifest lists no paths at all"
    assert all("\\" not in path for path in paths), [path for path in paths if "\\" in path]


def test_a_legacy_backslash_manifest_still_resolves(tmp_path: Path, monkeypatch) -> None:
    """A manifest written with Windows separators reads the same files everywhere.

    Pre-fix builds stored `corpus\\one.md`; on POSIX that is one filename containing backslashes, so
    the gate saw every source as missing. Both consumers of manifest paths — the product gate and
    the script's `check` — resolve through `manifest_relative()`, and this pins both halves.
    """
    from ba_agent.knowledge import chunk_text

    root = tmp_path / "root"
    corpus = root / "corpus"
    corpus.mkdir(parents=True)
    body = ("Availability of the platform is reviewed every quarter against a stated target. " * 90).strip()
    (corpus / "one.md").write_text(body, encoding="utf-8")
    checklist = corpus / "nfr_categories.yaml"
    # Bytes, not write_text: on a CRLF worktree write_text stores the fixture's \n as \r\n, and the raw
    # hash recorded below must BE the canonical one the checker folds to (fix-ci-portability, group 8).
    checklist.write_bytes(
        b'generated: "2026-12-09T00:00:00Z"\ncount: 1\ncategories:\n  - number: 1\n    title: "Availability"\n'
    )
    chunks = len(chunk_text(body, 900, 140))
    manifest = {
        "generated_by": "test",
        "chunk_size": 900,
        "chunk_overlap": 140,
        "links_listed": 0,
        "sources": [
            {
                "kind": "text",
                "path": "corpus\\one.md",  # legacy Windows separators
                "title": "one",
                "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                "text_chars": len(body),
                "chunks": chunks,
            }
        ],
        "checklists": [
            {
                "kind": "checklist",
                "path": "corpus/nfr_categories.yaml",
                "sha256": hashlib.sha256(checklist.read_bytes()).hexdigest(),
                "count": 1,
            }
        ],
        "totals": {"documents": 1, "chunks": chunks},
    }
    (corpus / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    knowledge = _corpus_knowledge(tmp_path, root=root)
    knowledge.config.knowledge.chunk_size = 900
    knowledge.config.knowledge.chunk_overlap = 140
    report = asyncio.run(knowledge.ensure_pinned_corpus())
    assert report["ok"], report
    assert report["indexed"] == 1 and report["missing_checklists"] == [], report
    # The normalized shape rides into the index: the uri is POSIX, not the manifest's legacy form.
    assert set(_corpus_docs(knowledge)) == {"corpus/one.md"}

    # The script's checker reads the same legacy manifest: no false "gone" or drift reports.
    module = _script("corpus_manifest")
    monkeypatch.setattr(module, "ROOT", root)
    scratch = tmp_path / "legacy-manifest.json"
    scratch.write_text(json.dumps(manifest), encoding="utf-8")
    assert module.check(scratch, corpus) == 0


def test_the_manifest_checker_refuses_a_checklist_that_is_not_on_disk(tmp_path: Path) -> None:
    module = _script("corpus_manifest")
    manifest = _manifest()

    moved = dict(manifest)
    moved["checklists"] = [dict(manifest["checklists"][0], path="corpus/nfr_categories-renamed.yaml")]
    scratch = tmp_path / "manifest.json"
    scratch.write_text(json.dumps(moved), encoding="utf-8")
    assert module.check(scratch, REPO / "corpus") == 1, "a renamed checklist must be reported as gone"

    stripped = dict(manifest)
    stripped.pop("checklists")
    scratch.write_text(json.dumps(stripped), encoding="utf-8")
    assert module.check(scratch, REPO / "corpus") == 1, "a manifest with no checklist has nothing to measure with"


@pytest.mark.asyncio
async def test_interview_plan_records_ask_side_retrieval_counters(services):
    """A4.1: plan/question retrieval goes through answer_context(kind='interview') and is counted."""
    from ba_agent.roles.interview import make_plan, next_question

    state = services.store.create_session(brief="Rent portal for a small landlord with 8 units.")
    plan = await make_plan(services, state)
    assert plan.subjects
    state.plan = plan
    from ba_agent.schemas import SubjectState

    state.subjects = [SubjectState(name=s.name, why=s.why, priority=s.priority) for s in plan.subjects]
    # counters recorded under interview kind
    assert state.metrics.get("knowledge_interview_queries", 0) >= 1
    assert "knowledge_interview_chars" in state.metrics
    assert "knowledge_interview_empty" in state.metrics
    # distinct from gap/critic counters (not touched)
    assert state.metrics.get("knowledge_gap_queries", 0) == 0
    assert state.metrics.get("knowledge_critic_queries", 0) == 0

    # next_question also counts
    await next_question(services, state, state.subjects[0].name)
    assert state.metrics.get("knowledge_interview_queries", 0) >= 2

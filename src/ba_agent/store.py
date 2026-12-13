"""SQLite persistence — the reason a run survives a crash, a restart or a closed browser tab.

Everything the workflow needs to resume lives here: ``sessions.state_json`` (phase machine),
``qa_pairs``, ``ledger`` is embedded in state (it is small and always needed together with it),
``events`` (append-only, doubles as the SSE replay log) and ``artifacts``. The knowledge base has its
own tables so re-indexing can be incremental and deduplicated by content hash.

Writes are short (sub-millisecond) and serialised with a lock; heavy work never happens here.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from .events import EventType, now_iso
from .i18n import WORKFLOW_STRINGS, Language
from .schemas import ArtifactRef, LedgerItem, Phase, QAPair, SessionState
from .versioning import VersionRecorder, VersionRow

log = logging.getLogger(__name__)

#: Version of the layout described by :data:`SCHEMA`. Bump it and add an entry to :data:`MIGRATIONS` for any change.
SCHEMA_VERSION = 4


def _migrate_v2(conn: sqlite3.Connection) -> None:
    """v1 -> v2: the lessons table (Phase 3 cross-session feedback loop)."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS lessons (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
            kind        TEXT NOT NULL DEFAULT 'gap',
            text        TEXT NOT NULL,
            created_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_lessons_created ON lessons(created_at DESC);
        """
    )


def _has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """Whether ``table`` already has ``column``.

    A database created by the *current* build is built from :data:`SCHEMA`, which already carries these
    columns, and a fresh database is stamped as v1 before the migrations run. So every migration must be
    written to tolerate a table that is already up to date.
    """
    return any(row[1] == column for row in conn.execute(f"PRAGMA table_info({table})").fetchall())


def _migrate_v3(conn: sqlite3.Connection) -> None:
    """v2 -> v3: lesson frequency.

    A lesson seen in ten runs is worth more than one seen once, and the plan prompt should rank by that.
    Repeats are collapsed into a single row carrying a counter, so the store cannot grow without bound and
    "how often has this happened" becomes answerable.
    """
    if not _has_column(conn, "lessons", "seen_count"):
        conn.execute("ALTER TABLE lessons ADD COLUMN seen_count INTEGER NOT NULL DEFAULT 1")
    if not _has_column(conn, "lessons", "updated_at"):
        conn.execute("ALTER TABLE lessons ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")

    conn.executescript(
        """
        UPDATE lessons SET updated_at = created_at WHERE updated_at = '';
        UPDATE lessons
        SET seen_count = (SELECT COUNT(*) FROM lessons l WHERE l.kind = lessons.kind AND l.text = lessons.text)
        WHERE id = (SELECT MAX(id) FROM lessons l2 WHERE l2.kind = lessons.kind AND l2.text = lessons.text);
        DELETE FROM lessons
        WHERE id NOT IN (SELECT MAX(id) FROM lessons GROUP BY kind, text);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_lessons_unique ON lessons(kind, text);
        CREATE INDEX IF NOT EXISTS idx_lessons_rank ON lessons(seen_count DESC, updated_at DESC);
        """
    )


#: The v4 DDL, shared by both creation paths: the fresh-database :data:`SCHEMA` script and the
#: upgrade path :func:`_migrate_v4`. ``IF NOT EXISTS`` on both statements keeps every path
#: idempotent (the :func:`_has_column` discipline), and tests rebuild older layouts by removing
#: this exact block from :data:`SCHEMA`.
_DOCUMENT_VERSIONS_DDL = """
CREATE TABLE IF NOT EXISTS document_versions (
    session_id     TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    seq            INTEGER NOT NULL,          -- per-session monotonic identity
    boundary       TEXT NOT NULL,             -- review_round|final_gate|remediation|publish|deliver|post_edit
    kind           TEXT NOT NULL,             -- critic_seen|stored|shipped|rebuilt
    version_label  TEXT NOT NULL,             -- cosmetic '1.N' display stamp (spec.py document_version)
    sha256         TEXT NOT NULL,             -- hash of recorded bytes
    bytes          INTEGER NOT NULL,
    markdown       TEXT NOT NULL,             -- authoritative bytes (hash-only rows rejected — Alternative D)
    sealed         INTEGER NOT NULL DEFAULT 0,
    source         TEXT,                      -- human|simulated (seal rows only)
    approved_at    TEXT,                      -- ISO timestamp (seal rows only)
    notes          TEXT,                      -- (seal rows only)
    created_at     TEXT NOT NULL,
    PRIMARY KEY (session_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_document_versions_session
    ON document_versions (session_id, seq);
"""

#: The consistency-report DDL (OpenSpec change ``add-consistency-check-review``, design D4/D6).
#: Append-only, one report per ``(session_id, report_id)`` — the primary key makes a recomputation
#: for an unchanged ``(base, target, version)`` triple an insert-or-ignore no-op, like the version
#: lineage dedupe. ``target_seq`` is a composite FK onto the ``document_versions`` PK: the report
#: and the deliver row it describes insert in one transaction, so the FK target always exists at
#: insert time. Deliberately shipped with **no** ``SCHEMA_VERSION`` bump and no ``MIGRATIONS``
#: entry: the DDL goes into the idempotent :data:`SCHEMA` script that ``Store.__init__`` runs on
#: every open, the one-way ratchet compares version stamps only (it stays 4), so old builds open
#: the database unchanged and never query the table. Reports are derived data; losing them on
#: rollback is harmless (owner decision 2026-12-10).
_CONSISTENCY_REPORTS_DDL = """
CREATE TABLE IF NOT EXISTS consistency_reports (
    session_id    TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    report_id     TEXT NOT NULL,
    mode          TEXT NOT NULL,                -- post_edit | final_gate | deep_review
    target_seq    INTEGER NOT NULL,
    target_sha256 TEXT NOT NULL,
    base_seq      INTEGER,                      -- NULL when degraded (no baseline row)
    base_sha256   TEXT,
    report_json   TEXT NOT NULL,                -- full ChangedSectionsReport + findings
    created_at    TEXT NOT NULL,
    PRIMARY KEY (session_id, report_id),
    FOREIGN KEY (session_id, target_seq) REFERENCES document_versions(session_id, seq) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_consistency_reports_target
    ON consistency_reports (session_id, target_seq);
"""


@dataclass
class ConsistencyReportRow:
    """One append-only ``consistency_reports`` row, built by the Mode 3 report hook.

    ``target_seq`` stays ``None`` until :meth:`Store.save_state_and_version` allocates it inside
    the save transaction (the deliver row's ``seq``) — the report and the version row it
    describes land together, never separately. ``report_json`` carries the full
    :class:`~ba_agent.schemas.ChangedSectionsReport` dump including findings.
    """

    report_id: str
    mode: str
    target_sha256: str
    report_json: str
    base_seq: int | None = None
    base_sha256: str | None = None
    created_at: str = field(default_factory=now_iso)
    target_seq: int | None = None


def _consistency_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    """A ``consistency_reports`` row as a dict with ``report_json`` parsed into ``report``.

    The raw JSON string is replaced by the parsed dump (the owner read surface wants the report,
    not its encoding); a corrupt ``report_json`` degrades to ``report=None`` with a logged
    warning — the row still reads, so the owner sees the report existed.
    """
    item = dict(row)
    raw = item.pop("report_json", None)
    try:
        item["report"] = json.loads(raw) if raw else None
    except (ValueError, TypeError):
        log.warning("corrupt consistency report_json for %s/%s", item.get("session_id"), item.get("report_id"))
        item["report"] = None
    return item


def _consistency_event_summary(report_row: ConsistencyReportRow) -> dict[str, Any]:
    """The additive ``consistency`` block on the ``version`` event (design D5).

    ``{report_id, mode, changed_count, findings_count, status}`` parsed from ``report_json`` —
    the summary rides the registered ``version`` event; no new ``EventType`` member is added, so
    the stream-list registration and the reflection test are untouched.
    """
    try:
        report = json.loads(report_row.report_json) if report_row.report_json else {}
    except (ValueError, TypeError):
        report = {}
    findings = report.get("findings") or []
    return {
        "report_id": report_row.report_id,
        "mode": report_row.mode,
        "changed_count": int(report.get("changed_count") or 0),
        "findings_count": len(findings) if isinstance(findings, list) else 0,
        "status": str(report.get("status") or ""),
    }


def _migrate_v4(conn: sqlite3.Connection) -> None:
    """v3 -> v4: the document version record (OpenSpec change ``add-document-versioning``).

    The table is created by both paths — this migration for older databases and the
    :data:`SCHEMA` script for fresh ones — from the shared :data:`_DOCUMENT_VERSIONS_DDL`, so
    re-migration is a no-op. The mandatory pre-upgrade backup is written by
    :meth:`Store._backup_for_v4_upgrade` *before* any DDL can run; see that method for the
    WAL-safety rationale (design fix F3).
    """
    conn.executescript(_DOCUMENT_VERSIONS_DDL)


#: ``version -> upgrade`` for databases created by an older build. Each callable upgrades the schema from
#: ``version - 1`` to ``version`` and runs inside the migration transaction.
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {
    2: _migrate_v2,
    3: _migrate_v3,
    4: _migrate_v4,
}

#: Default cap on persisted events per session; older events are trimmed on every state save.
DEFAULT_EVENT_RETENTION = 5000

#: Suffix of the mandatory pre-v4 backup, appended to the database path (``ba_agent.db`` ->
#: ``ba_agent.db.pre-v4.bak``; ``state/`` is gitignored wholesale). Rollback is a manual
#: restore of this file — the v3 -> v4 step is one-way because an old build refuses a v4
#: store by design (the ratchet).
PRE_V4_BACKUP_SUFFIX = ".pre-v4.bak"

#: Metadata columns of ``document_versions`` — everything except ``markdown`` (the
#: metadata-first read contract, design fix F7): bytes are fetched per ``seq`` with
#: :meth:`Store.get_version`.
_VERSION_METADATA_COLUMNS = (
    "session_id, seq, boundary, kind, version_label, sha256, bytes, sealed, source, approved_at, notes, created_at"
)

SCHEMA = (
    """
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL DEFAULT '',
    brief       TEXT NOT NULL DEFAULT '',
    phase       TEXT NOT NULL DEFAULT 'intake',
    status      TEXT NOT NULL DEFAULT 'idle',
    awaiting    TEXT NOT NULL DEFAULT 'none',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    state_json  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS qa_pairs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    q_index     INTEGER NOT NULL,
    subject     TEXT NOT NULL DEFAULT '',
    question    TEXT NOT NULL,
    answer      TEXT,
    skipped     INTEGER NOT NULL DEFAULT 0,
    na          INTEGER NOT NULL DEFAULT 0,
    rationale   TEXT NOT NULL DEFAULT '',
    round       INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_qa_session ON qa_pairs(session_id, q_index);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    ts          TEXT NOT NULL,
    type        TEXT NOT NULL,
    role        TEXT NOT NULL DEFAULT '',
    step        TEXT NOT NULL DEFAULT '',
    payload     TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id, id);

CREATE TABLE IF NOT EXISTS lessons (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT 'gap',
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    seen_count  INTEGER NOT NULL DEFAULT 1,
    updated_at  TEXT NOT NULL DEFAULT '',
    UNIQUE (kind, text)
);
CREATE TABLE IF NOT EXISTS artifacts (
    name        TEXT NOT NULL,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT 'file',
    path        TEXT NOT NULL DEFAULT '',
    bytes       INTEGER NOT NULL DEFAULT 0,
    sha256      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    PRIMARY KEY (session_id, name)
);
"""
    + _DOCUMENT_VERSIONS_DDL
    + _CONSISTENCY_REPORTS_DDL
    + """

CREATE TABLE IF NOT EXISTS kb_docs (
    id          TEXT PRIMARY KEY,
    source      TEXT NOT NULL,
    uri         TEXT NOT NULL DEFAULT '',
    sha256      TEXT NOT NULL,
    title       TEXT NOT NULL DEFAULT '',
    bytes       INTEGER NOT NULL DEFAULT 0,
    chunks      INTEGER NOT NULL DEFAULT 0,
    embedded    INTEGER NOT NULL DEFAULT 0,
    indexed_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kb_chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id      TEXT NOT NULL REFERENCES kb_docs(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    text        TEXT NOT NULL,
    meta        TEXT NOT NULL DEFAULT '{}',
    embedding   BLOB,
    dim         INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON kb_chunks(doc_id);

CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL
);
"""
)


def new_session_id() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"ba-{stamp}-{uuid.uuid4().hex[:6]}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


class StoreClosedError(RuntimeError):
    """The store was closed while something still wanted to read or write it.

    Typed on purpose: `sqlite3.ProgrammingError: Cannot operate on a closed database` escapes the retrieval
    path as a traceback the caller cannot name, so a run that merely lost its store cannot record the fact
    (openspec tasks.md 2.5).
    """


class ReSealCode(StrEnum):
    """The closed set of explicit re-seal refusal codes — one code per distinguishable refusal.

    The values are the pinned contract strings (re-seal design Decision 12): the CLI prints them
    in its stable stderr token and a future REST endpoint maps them to HTTP status/body. The enum
    is closed and compared against :data:`RE_SEAL_PRECONDITION_CODES` by the enum-honesty test
    (design test (k)), so the matrix cannot gain or lose a row without the enum following.
    """

    NO_SUCH_SESSION = "no_such_session"
    NOT_DONE = "not_done"
    NEVER_SEALED = "never_sealed"
    NO_DRIFT = "no_drift"
    NOT_REBUILT = "not_rebuilt"
    REOPEN_PENDING = "reopen_pending"
    BUSY = "busy"
    BYTE_MISMATCH = "byte_mismatch"


class ReSealRefused(ValueError):
    """A re-seal precondition refused the act (re-seal design Decision 12).

    ``code`` is the closed matrix-row enum; ``detail`` is human-readable and free — callers and
    tests branch on ``code``, never on ``detail``. A ``ValueError`` subclass, so every existing
    ``except ValueError`` caller keeps catching re-seal refusals (the ``edit_ledger`` precedent
    is extended, not broken).
    """

    def __init__(self, code: ReSealCode, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"re-seal refused [{code.value}]: {detail}")


#: The re-seal transaction's busy timeout in milliseconds (re-seal design Decisions 1/9): a 10x
#: shortening of the sqlite3 driver's 5-second default — store transactions are milliseconds-scale,
#: so 500 ms covers a colliding writer with wide margin while keeping the CLI's retryable wait
#: under half a second. Set for the transaction's duration and restored after (the connection is
#: shared with the engine's saves; the store RLock serializes the set/restore in-process).
RE_SEAL_BUSY_TIMEOUT_MS = 500

#: The re-seal precondition matrix pinned in code (design :132-145): ``(matrix row, refusal
#: code)`` in evaluation order. Row 7 (session-not-busy) is entry-level asymmetry with no store
#: read, listed so the enum-honesty test sees all eight rows. The primitive's checks raise the
#: codes in this order; the test compares :class:`ReSealCode` against this table, so a matrix row
#: added or dropped without the enum following fails the suite.
RE_SEAL_PRECONDITION_CODES: tuple[tuple[int, ReSealCode], ...] = (
    (1, ReSealCode.NO_SUCH_SESSION),
    (2, ReSealCode.NOT_DONE),
    (3, ReSealCode.NEVER_SEALED),
    (4, ReSealCode.NO_DRIFT),
    (5, ReSealCode.NOT_REBUILT),
    (6, ReSealCode.REOPEN_PENDING),
    (7, ReSealCode.BUSY),
    (8, ReSealCode.BYTE_MISMATCH),
)


def _insert_event(
    conn: sqlite3.Connection,
    session_id: str,
    event_type: str,
    payload: dict[str, Any] | None,
    *,
    role: str = "",
    step: str = "",
    ts: str | None = None,
) -> int:
    """Insert one event row WITHOUT committing — the caller owns the transaction.

    The no-commit half of :meth:`Store.log_event` (re-seal design Decision 3): the re-seal append
    inserts its act-record inside an open ``BEGIN IMMEDIATE`` transaction, where a connection-wide
    commit would land the outer transaction early and silently break atomicity. Mirrors
    ``log_event``'s insert + ``lastrowid`` return exactly.
    """
    cur = conn.execute(
        "INSERT INTO events (session_id,ts,type,role,step,payload) VALUES (?,?,?,?,?,?)",
        (
            session_id,
            ts if ts is not None else now_iso(),
            event_type,
            role,
            step,
            json.dumps(payload or {}, ensure_ascii=False, default=str),
        ),
    )
    return int(cur.lastrowid or 0)


def seal_act_type(notes: str | None) -> str:
    """The seal act type encoded in a sealed row's structured ``notes`` payload.

    The pinned encoding is a JSON object ``{"seal_act": "<value>"}`` (values ``gate`` /
    ``re-seal``, room reserved for Model B; re-seal design Decision 6 — the spec delta carries the
    extension rule). Tolerant read: a missing, malformed, or free-text notes payload (rows sealed
    before the convention existed) reads as ``"(unknown)"`` — never a guess, never an error.
    """
    if not notes:
        return "(unknown)"
    try:
        payload = json.loads(notes)
    except (ValueError, TypeError):
        return "(unknown)"
    if not isinstance(payload, dict):
        return "(unknown)"
    act = payload.get("seal_act")
    return act if isinstance(act, str) and act else "(unknown)"


class Store:
    def __init__(self, db_path: Path | str, event_retention: int = DEFAULT_EVENT_RETENTION) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.event_retention = max(100, int(event_retention))
        self._lock = threading.RLock()
        self._closed = False
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            # The pre-v4 backup runs before ANY DDL — including the SCHEMA script — so a failed
            # backup aborts the migration with the database untouched (design fix F3).
            self._backup_for_v4_upgrade()
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)
            self._conn.commit()
            self._migrate()

    def close(self) -> None:
        """Idempotent: a second `close()` must not raise `sqlite3.ProgrammingError`."""
        with self._lock:
            if self._closed:
                return
            self._conn.close()
            self._closed = True

    @property
    def is_open(self) -> bool:
        return not self._closed

    def _require_open(self) -> None:
        """Guard the knowledge/settings surface so a closed store is a named condition, not a traceback.

        `KnowledgeService` keeps its own reference to the Store, and the FastAPI lifespan closes it
        (`SessionManager.aclose`, src/ba_agent/runtime.py:752) while an embedding or retrieval task can still
        be in flight. Without this the failure is `ProgrammingError: Cannot operate on a closed database`,
        which no caller can name and therefore no run can record as an outcome.
        """
        if self._closed:
            raise StoreClosedError(f"store is closed ({self.db_path})")

    def _backup_for_v4_upgrade(self) -> None:
        """Write the pre-v4 backup before any DDL can touch an older store. Caller holds ``self._lock``.

        Two rules keep the rollback trustworthy (design fix F3):

        - The copy goes through the sqlite3 online-backup API, never a file copy: this store's
          own connection is open in WAL mode while the migration ladder runs, and a plain copy
          can miss un-checkpointed frames.
        - It runs before the first DDL — including the :data:`SCHEMA` script — so a failed
          backup aborts the migration with the database untouched.

        A fresh database (no tables yet) has nothing to lose and gets no backup; neither does
        a database already at schema version 4 or beyond. The literal ``4`` is deliberate:
        this backup guards the one-way v3 -> v4 step, so it stays correct if
        ``SCHEMA_VERSION`` grows.
        """
        tables = self._conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
        if not tables:
            return  # fresh database — nothing to lose
        stamped = self._conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='schema_version'"
        ).fetchone()[0]
        current = 0
        if stamped:
            current = int(self._conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] or 0)
        if current >= 4:
            return  # already at or beyond v4 — nothing to back up for
        try:
            target = sqlite3.connect(f"{self.db_path}{PRE_V4_BACKUP_SUFFIX}")
            try:
                self._conn.backup(target)
            finally:
                target.close()
        except Exception as exc:  # any backup failure must abort the migration, loudly
            self._conn.close()
            raise RuntimeError(
                f"pre-v4 backup of {self.db_path} failed ({type(exc).__name__}: {exc}); "
                "aborting the migration — no DDL has touched the database"
            ) from exc

    # -- schema -------------------------------------------------------------

    @property
    def schema_version(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
        return int(row[0] or 0)

    def _migrate(self) -> None:
        """Bring the database up to :data:`SCHEMA_VERSION`. Caller holds ``self._lock``.

        Databases created before versioning existed have the v1 layout (``SCHEMA`` is idempotent), so they are
        stamped as v1 and then upgraded like any other.
        """
        self._conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
        current = int(self._conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] or 0)
        if current == 0:
            self._conn.execute("INSERT INTO schema_version (version) VALUES (1)")
            current = 1
        if current > SCHEMA_VERSION:
            self._conn.commit()
            raise RuntimeError(
                f"{self.db_path} has schema version {current}, newer than this build "
                f"({SCHEMA_VERSION}); refusing to open it"
            )
        for version in range(current + 1, SCHEMA_VERSION + 1):
            upgrade = MIGRATIONS.get(version)
            if upgrade is None:
                raise RuntimeError(f"no migration registered for schema version {version}")
            upgrade(self._conn)
            self._conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
            log.info("migrated %s to schema version %d", self.db_path.name, version)
        self._conn.commit()

    # -- sessions -----------------------------------------------------------

    def create_session(
        self,
        brief: str,
        title: str = "",
        model_overrides: dict[str, str] | None = None,
        transcript: str = "",
        transcript_source: str = "",
        language: Language = "en",
    ) -> SessionState:
        """Create a session.

        `transcript` is an optional elicitation record (meeting notes / a prior interview) that the engine
        triages into the ledger instead of re-asking the stakeholder. It rides in state_json, so Phase 3
        transcript ingestion needs no schema migration.

        `language` selects the session's user-facing output language ("en" | "es"); it rides in state_json
        like the rest of the state, so no schema migration is needed (design D2).
        """
        transcript = (transcript or "").strip()
        seed = brief.strip() or transcript
        # Default titles follow the session language (design add-spanish-support §2); the catalog values
        # are plain strings, `str()` only satisfies the shared `str | tuple` annotation.
        strings = WORKFLOW_STRINGS[language]
        state = SessionState(
            session_id=new_session_id(),
            title=title or (seed.splitlines()[0][:80] if seed else str(strings["untitled_interview"])),
            brief=brief.strip(),
            model_overrides=dict(model_overrides or {}),
            transcript=transcript,
            transcript_source=transcript_source or (str(strings["uploaded_transcript"]) if transcript else ""),
            language=language,
        )
        with self._lock:
            self._conn.execute(
                "INSERT INTO sessions (id,title,brief,phase,status,awaiting,created_at,updated_at,state_json)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    state.session_id,
                    state.title,
                    state.brief,
                    state.phase.value,
                    state.status.value,
                    state.awaiting.value,
                    state.created_at,
                    state.updated_at,
                    state.model_dump_json(),
                ),
            )
            self._conn.commit()
        return state

    def load_state(self, session_id: str) -> SessionState | None:
        with self._lock:
            row = self._conn.execute("SELECT state_json FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        try:
            return SessionState.model_validate(json.loads(row["state_json"]))
        except Exception as exc:  # noqa: BLE001 — surfaced as a persisted warning, never silently dropped
            message = f"stored state for session {session_id} failed validation and could not be loaded: {exc}"
            log.warning(message)
            self.log_event(
                session_id,
                EventType.WARNING,
                {"message": message, "source": "store.load_state", "error": f"{type(exc).__name__}: {exc}"},
            )
            return None

    def save_state(self, state: SessionState) -> None:
        state.touch()
        payload = state.model_dump_json()
        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET title=?, brief=?, phase=?, status=?, awaiting=?, updated_at=?, state_json=?"
                " WHERE id=?",
                (
                    state.title,
                    state.brief,
                    state.phase.value,
                    state.status.value,
                    state.awaiting.value,
                    state.updated_at,
                    payload,
                    state.session_id,
                ),
            )
            self._conn.commit()
        self.trim_events(state.session_id, keep=self.event_retention)

    def list_sessions(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        """One page of sessions, newest first. Pair with :meth:`count_sessions` for pagination.

        The `language` column is read out of state_json (`json_extract`), not a table column — zero
        schema-version bumps (design D2). Legacy rows without the field coalesce to "en".
        """
        with self._lock:
            rows = self._conn.execute(
                "SELECT id,title,brief,phase,status,awaiting,created_at,updated_at,"
                " COALESCE(json_extract(state_json, '$.language'), 'en') AS language"
                " FROM sessions ORDER BY updated_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [dict(row) for row in rows]

    def count_sessions(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])

    def session_ids_with_status(self, status: str) -> list[str]:
        """Every session in *status*, regardless of how many sessions exist (used on startup recovery)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id FROM sessions WHERE status = ? ORDER BY created_at", (status,)
            ).fetchall()
        return [str(row["id"]) for row in rows]

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            self._conn.commit()
        return cur.rowcount > 0

    def rename_session(self, session_id: str, title: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE sessions SET title=? WHERE id=?", (title, session_id))
            self._conn.commit()

    # -- Q&A ----------------------------------------------------------------

    def add_qa(self, pair: QAPair) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO qa_pairs (session_id,q_index,subject,question,answer,skipped,na,rationale,round,created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    pair.session_id,
                    pair.q_index,
                    pair.subject,
                    pair.question,
                    pair.answer,
                    int(pair.skipped),
                    int(pair.not_applicable),
                    pair.rationale,
                    pair.round,
                    pair.created_at,
                ),
            )
            self._conn.commit()

    def update_qa_answer(
        self, session_id: str, q_index: int, answer: str | None, skipped: bool = False, not_applicable: bool = False
    ) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE qa_pairs SET answer=?, skipped=?, na=? WHERE session_id=? AND q_index=?",
                (answer, int(skipped), int(not_applicable), session_id, q_index),
            )
            self._conn.commit()

    def list_qa(self, session_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM qa_pairs WHERE session_id=? ORDER BY q_index", (session_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    # -- events -------------------------------------------------------------

    def log_event(
        self, session_id: str, event_type: str, payload: dict[str, Any] | None = None, *, role: str = "", step: str = ""
    ) -> int:
        with self._lock:
            event_id = _insert_event(self._conn, session_id, event_type, payload, role=role, step=step)
            self._conn.commit()
        return event_id

    def get_events(self, session_id: str, after_id: int = 0, limit: int = 2000) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE session_id=? AND id>? ORDER BY id LIMIT ?",
                (session_id, after_id, limit),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            try:
                item["payload"] = json.loads(item.get("payload") or "{}")
            except Exception:  # noqa: BLE001 - corrupt event payload -> empty payload, keep the event
                item["payload"] = {}
            out.append(item)
        return out

    def trim_events(self, session_id: str, keep: int = DEFAULT_EVENT_RETENTION) -> int:
        """Delete all but the newest *keep* events of a session. Returns the number of rows removed.

        Uses the ``(session_id, id)`` index: the cutoff is the id of the ``keep``-th newest row, so the delete
        is a range scan and a no-op (NULL cutoff) while the session is still under the cap.
        """
        keep = max(1, int(keep))
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM events WHERE session_id=? AND id <= ("
                "  SELECT id FROM events WHERE session_id=? ORDER BY id DESC LIMIT 1 OFFSET ?)",
                (session_id, session_id, keep),
            )
            self._conn.commit()
        return int(cur.rowcount or 0)

    # -- artifacts ----------------------------------------------------------

    def add_artifact(self, session_id: str, artifact: ArtifactRef) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO artifacts (session_id,name,kind,path,bytes,sha256,created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    session_id,
                    artifact.name,
                    artifact.kind,
                    artifact.path,
                    artifact.bytes,
                    artifact.sha256,
                    artifact.created_at,
                ),
            )
            self._conn.commit()

    def list_artifacts(self, session_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM artifacts WHERE session_id=? ORDER BY name", (session_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    # -- document versions --------------------------------------------------

    def save_state_and_version(
        self,
        state: SessionState,
        version_row: VersionRow | None,
        report_row: ConsistencyReportRow | None = None,
    ) -> None:
        """Save the state blob and one document-version row in a single transaction.

        Recording boundaries call this so the row and the state it describes land together;
        ``version_row=None`` behaves exactly like :meth:`save_state`. The per-session ``seq``
        is allocated inside the transaction (``max(seq)+1``), never by the recorder. A
        recorded row also emits the additive ``version`` event; a ``None`` row emits nothing.

        ``report_row`` (OpenSpec change ``add-consistency-check-review``, design D6) is the
        optional consistency report that rides in the SAME transaction: after the version-row
        insert allocates ``seq``, the report inserts with ``target_seq=<allocated seq>``, so
        the report and the deliver row commit atomically — a mid-transaction failure leaves
        neither. The ``version`` event then carries the additive ``consistency`` summary
        (report id, changed count, findings count, status) parsed from ``report_json`` — no
        new event type (design D5). A report row without a version row has no ``target_seq``
        to reference and is refused.
        """
        if report_row is not None and version_row is None:
            raise ValueError("a consistency report_row requires the version_row it describes (target_seq)")
        state.touch()
        payload = state.model_dump_json()
        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET title=?, brief=?, phase=?, status=?, awaiting=?, updated_at=?, state_json=?"
                " WHERE id=?",
                (
                    state.title,
                    state.brief,
                    state.phase.value,
                    state.status.value,
                    state.awaiting.value,
                    state.updated_at,
                    payload,
                    state.session_id,
                ),
            )
            if version_row is not None:
                seq = int(
                    self._conn.execute(
                        "SELECT COALESCE(MAX(seq), 0) + 1 FROM document_versions WHERE session_id=?",
                        (state.session_id,),
                    ).fetchone()[0]
                )
                self._conn.execute(
                    "INSERT INTO document_versions"
                    " (session_id,seq,boundary,kind,version_label,sha256,bytes,markdown,"
                    " sealed,source,approved_at,notes,created_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        state.session_id,
                        seq,
                        version_row.boundary,
                        version_row.kind,
                        version_row.version_label,
                        version_row.sha256,
                        version_row.bytes,
                        version_row.markdown,
                        int(version_row.sealed),
                        version_row.source,
                        version_row.approved_at,
                        version_row.notes,
                        version_row.created_at,
                    ),
                )
                version_row.seq = seq
                if report_row is not None:
                    report_row.target_seq = seq
                    self._conn.execute(
                        "INSERT OR IGNORE INTO consistency_reports"
                        " (session_id,report_id,mode,target_seq,target_sha256,base_seq,base_sha256,"
                        " report_json,created_at)"
                        " VALUES (?,?,?,?,?,?,?,?,?)",
                        (
                            state.session_id,
                            report_row.report_id,
                            report_row.mode,
                            seq,
                            report_row.target_sha256,
                            report_row.base_seq,
                            report_row.base_sha256,
                            report_row.report_json,
                            report_row.created_at,
                        ),
                    )
            self._conn.commit()
        if version_row is not None:
            event_payload: dict[str, Any] = {
                "seq": version_row.seq,
                "boundary": version_row.boundary,
                "kind": version_row.kind,
                "sha256": version_row.sha256,
                "bytes": version_row.bytes,
                "sealed": bool(version_row.sealed),
                **({"source": version_row.source} if version_row.source else {}),
            }
            if report_row is not None:
                event_payload["consistency"] = _consistency_event_summary(report_row)
            self.log_event(state.session_id, EventType.VERSION, event_payload)
        self.trim_events(state.session_id, keep=self.event_retention)

    def list_versions(self, session_id: str) -> list[dict[str, Any]]:
        """Metadata rows only (no ``markdown``), oldest first — the metadata-first read contract
        (design fix F7). Bytes are fetched per ``seq`` with :meth:`get_version`; a 20-version
        timeline must not carry megabytes of markdown to answer "what happened".
        """
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {_VERSION_METADATA_COLUMNS} FROM document_versions WHERE session_id=? ORDER BY seq",
                (session_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_version(self, session_id: str, seq: int) -> dict[str, Any] | None:
        """The full row including the markdown bytes, or ``None`` when the session has no such ``seq``."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM document_versions WHERE session_id=? AND seq=?", (session_id, int(seq))
            ).fetchone()
        return dict(row) if row else None

    def current_seal(self, session_id: str) -> dict[str, Any] | None:
        """The newest sealed row's metadata, or ``None`` when the session never sealed.

        Seals are append-only and never superseded in place, so the newest sealed row is the
        standing one; earlier seals stay historically true in the table.
        """
        with self._lock:
            row = self._conn.execute(
                f"SELECT {_VERSION_METADATA_COLUMNS} FROM document_versions"
                " WHERE session_id=? AND sealed=1 ORDER BY seq DESC LIMIT 1",
                (session_id,),
            ).fetchone()
        return dict(row) if row else None

    def document_is_current(self, session_id: str) -> bool | None:
        """``True`` current, ``False`` changed-after-sign-off, ``None`` unsealed — never mutated.

        The any-row rule (delta spec): current iff no ``kind IN ('shipped', 'rebuilt')`` row
        with a sha different from the sealed row's exists *after* the sealed row's ``seq``. A
        revert to the sealed sha still reports drift, because the audit question is "was
        anything different shipped after the seal?". With no sealed row at all the answer is
        ``None`` (unsealed) — neither current nor stale. ``critic_seen``/``stored`` rows never
        flip it: they record engine-held text, not shipped bytes.
        """
        with self._lock:
            seal = self._conn.execute(
                "SELECT seq, sha256 FROM document_versions WHERE session_id=? AND sealed=1 ORDER BY seq DESC LIMIT 1",
                (session_id,),
            ).fetchone()
            if seal is None:
                return None
            drift = self._conn.execute(
                "SELECT 1 FROM document_versions"
                " WHERE session_id=? AND kind IN ('shipped', 'rebuilt') AND seq > ? AND sha256 != ?"
                " LIMIT 1",
                (session_id, int(seal["seq"]), str(seal["sha256"])),
            ).fetchone()
        return drift is None

    def reopen_deliverables_since(self, session_id: str, since_ts: str | None) -> bool:
        """Whether a ``reopen_deliverables: true`` LEDGER edit is logged after ``since_ts``.

        The durable marker the deliver-time kind derivation scans (design fix F5, change task
        2.4): a post-delivery ledger edit that reopens a finished session logs this flag, and the
        next deliver pass must tag its row ``rebuilt`` rather than ``shipped``. Window-scoped and
        per-session — one indexed read of the session's LEDGER log (``idx_events_session``).
        ``since_ts`` ``None`` scans the whole log (no deliver row has been recorded yet).

        A later edit inside the window logging ``reopen_deliverables: false`` does NOT clear the
        marker: the scan looks for *any* true in the window, so a second edit cannot shadow the
        reopen that already happened.
        """
        with self._lock:
            if since_ts is None:
                rows = self._conn.execute(
                    "SELECT payload FROM events WHERE session_id=? AND type='ledger' ORDER BY id",
                    (session_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT payload FROM events WHERE session_id=? AND type='ledger' AND ts>? ORDER BY id",
                    (session_id, since_ts),
                ).fetchall()
        for row in rows:
            try:
                payload = json.loads(row[0]) if row[0] else {}
            except (ValueError, TypeError):
                continue
            if payload.get("reopen_deliverables") is True:
                return True
        return False

    # -- explicit re-seal ------------------------------------------------------

    def re_seal(self, state: SessionState, deliverable_path: Path) -> tuple[int, str, int]:
        """Append one owner-sealed ``deliver``/``shipped`` row over the latest ``rebuilt`` row.

        The explicit re-seal primitive (re-seal design Decision 1) — the ONE shared store method
        both entry points call: a ROW-ONLY append in a single ``BEGIN IMMEDIATE`` transaction
        (new load-bearing machinery — the write lock at transaction start closes the check-then-act
        window for the CLI's cross-process path) that reads every precondition (matrix rows 1-6,
        8) inside the transaction, builds the row through :meth:`VersionRecorder.record` so every
        seal guard runs, and inserts the sealed row plus its act-record atomically. Returns
        ``(seq, sha256, act_record_id)`` — the confirmation contract the runtime and CLI print.

        No state write, no ``state.touch()``: the ``sessions`` row is untouched. A refused
        precondition raises :class:`ReSealRefused` AFTER the transaction opened — rolled back,
        nothing stamped, nothing half-recorded (test (i)'s invariant). A concurrent writer that
        outlasts :data:`RE_SEAL_BUSY_TIMEOUT_MS` refuses ``busy`` retryably (CUJ 3). The
        post-commit ``version`` event is best-effort notification (Decision 11): its failure is
        caught and warned, never fatal — the ``sealed=1`` row is the durable record and the event
        payload is reconstructable from it, so a missed event loses nothing.
        """
        session_id = state.session_id
        with self._lock:
            previous_timeout = int(self._conn.execute("PRAGMA busy_timeout").fetchone()[0])
            self._conn.execute(f"PRAGMA busy_timeout={RE_SEAL_BUSY_TIMEOUT_MS}")
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                try:
                    # Row 1 — the session exists. The primitive re-reads inside the transaction:
                    # that is the CLI path's enforcement (the runtime entry adds its own pre-lock check).
                    if self._conn.execute("SELECT 1 FROM sessions WHERE id=?", (session_id,)).fetchone() is None:
                        raise ReSealRefused(ReSealCode.NO_SUCH_SESSION, "no such session")
                    # Row 2 — phase is DONE (the matrix's under-transaction store read).
                    phase = str(
                        self._conn.execute("SELECT phase FROM sessions WHERE id=?", (session_id,)).fetchone()[0]
                    )
                    if phase != Phase.DONE.value:
                        raise ReSealRefused(
                            ReSealCode.NOT_DONE, "session is not finished; re-seal applies to a DONE session"
                        )
                    # Row 3 — a current seal exists; first-time sealing belongs to the FINAL gate.
                    seal = self.current_seal(session_id)
                    if seal is None:
                        raise ReSealRefused(
                            ReSealCode.NEVER_SEALED,
                            "session was never sealed; first-time sealing belongs to the FINAL gate",
                        )
                    # Row 4 — drift exists (``document_is_current() is False``). The gate doubles as
                    # the idempotency/retry guard: a second re-seal with no intervening rebuild
                    # refuses HERE — row 4 fires before row 5 could matter (design :145).
                    if self.document_is_current(session_id) is not False:
                        raise ReSealRefused(ReSealCode.NO_DRIFT, "document is current; nothing to re-seal")
                    # Row 5 — the max-seq row is a ``rebuilt`` row: re-seal applies over a rebuild.
                    latest = self.list_versions(session_id)[-1]  # oldest-first; row 3 guarantees a row
                    if str(latest["kind"]) != "rebuilt":
                        raise ReSealRefused(
                            ReSealCode.NOT_REBUILT,
                            "latest version row is not a rebuild; re-seal applies over a rebuilt row",
                        )
                    # Row 6 — no reopen marker pending beyond the latest rebuilt row (defensive;
                    # fail-closed). The cutoff mirrors deliver_boundary's durable-marker scan.
                    if self.reopen_deliverables_since(session_id, str(latest["created_at"])):
                        raise ReSealRefused(
                            ReSealCode.REOPEN_PENDING, "a reopen is pending; complete the rebuild first"
                        )
                    # Row 8 — byte provenance: the on-disk deliverable sha equals the rebuilt row's.
                    # Fail-closed: an unreadable file proves nothing either. The check protects the
                    # post-sign-off audit promise (``ba export`` can rewrite the bundle unrecorded).
                    rebuilt = self._conn.execute(
                        "SELECT seq, sha256, markdown FROM document_versions WHERE session_id=? AND seq=?",
                        (session_id, int(latest["seq"])),
                    ).fetchone()
                    if rebuilt is None:  # pragma: no cover — the row was listed inside this transaction
                        raise RuntimeError("the rebuilt row listed above vanished inside its own transaction")
                    try:
                        disk_sha = hashlib.sha256(deliverable_path.read_bytes()).hexdigest()
                    except OSError:
                        disk_sha = None
                    if disk_sha != str(rebuilt["sha256"]):
                        raise ReSealRefused(
                            ReSealCode.BYTE_MISMATCH,
                            "on-disk deliverable sha does not match the rebuilt row; "
                            "refusing to seal unverifiable bytes",
                        )
                    # Build through the recorder so every seal guard runs (boundary/kind 1:1, sealed
                    # requires source+approved_at, version_label). The sealed insert is never deduped:
                    # the append is gated by drift, not sha equality (Decision 8) — a revert to the
                    # sealed sha is still a legitimate re-seal.
                    row = VersionRecorder(self).record(
                        state,
                        "deliver",
                        "shipped",
                        str(rebuilt["markdown"]),
                        sha256=str(rebuilt["sha256"]),
                        sealed=True,
                        source="human",  # the owner act honestly reads as human (Decision 7)
                        approved_at=now_iso(),
                        notes=json.dumps({"seal_act": "re-seal"}, ensure_ascii=False),
                    )
                    if row is None:  # pragma: no cover — a sealed insert is never deduped (Decision 8)
                        raise RuntimeError("a sealed re-seal row was deduped — unreachable by construction")
                    # The sealed row: ``seq = max(seq)+1`` allocated inside the transaction, insert
                    # shape per ``save_state_and_version`` (Decision 1 reuses the pattern, not the
                    # transaction shape).
                    seq = int(
                        self._conn.execute(
                            "SELECT COALESCE(MAX(seq), 0) + 1 FROM document_versions WHERE session_id=?",
                            (session_id,),
                        ).fetchone()[0]
                    )
                    self._conn.execute(
                        "INSERT INTO document_versions"
                        " (session_id,seq,boundary,kind,version_label,sha256,bytes,markdown,"
                        " sealed,source,approved_at,notes,created_at)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            session_id,
                            seq,
                            row.boundary,
                            row.kind,
                            row.version_label,
                            row.sha256,
                            row.bytes,
                            row.markdown,
                            int(row.sealed),
                            row.source,
                            row.approved_at,
                            row.notes,
                            row.created_at,
                        ),
                    )
                    # The act-record (Decision 3): EventType.LOG + payload discriminator — the repo's
                    # established signal pattern; the sealed row stays the never-trimmed durable
                    # record. Seven pinned fields, inserted in-transaction (no-commit helper) so a
                    # committed seal is never without its notification.
                    act_record_id = _insert_event(
                        self._conn,
                        session_id,
                        EventType.LOG,
                        {
                            "event": "re-seal",
                            "message": f"re-sealed v{int(seal['seq'])} → v{seq}",
                            "actor": "owner",
                            "pre_seq": int(seal["seq"]),
                            "pre_sha256": str(seal["sha256"]),
                            "post_seq": seq,
                            "post_sha256": row.sha256,
                        },
                    )
                    self._conn.commit()
                except BaseException:
                    # A refusal or a mid-transaction failure rolls the whole act back: an
                    # unrolled-back refusal would leave an open write transaction holding the
                    # cross-process write lock. Nothing stamped, nothing half-recorded.
                    self._conn.rollback()
                    raise
            except sqlite3.OperationalError as exc:
                # Row 7 (session-not-busy) is the entry-level asymmetry: the database signal IS
                # cross-process — a concurrent writer's SQLITE_BUSY. Expiry refuses retryably.
                if "locked" in str(exc).lower():
                    raise ReSealRefused(
                        ReSealCode.BUSY,
                        f"session is busy; retry after the in-flight run settles (waited {RE_SEAL_BUSY_TIMEOUT_MS} ms)",
                    ) from exc
                raise
            finally:
                # The timeout was set for the transaction's duration only: the connection is shared
                # with the engine's saves, and a connection-wide change would alter the engine's
                # write-wait beyond this act (the store RLock serializes the set/restore).
                self._conn.execute(f"PRAGMA busy_timeout={previous_timeout}")
        # Post-commit version event (Decision 11): the payload shape is identical to the automatic
        # event (save_state_and_version's tail), so the event is reconstructable from the row and a
        # missed event loses nothing. Caught and warned, never fatal — a propagated telemetry
        # failure would report a landed act as failed (the CLI catches only ReSealRefused).
        try:
            self.log_event(
                session_id,
                EventType.VERSION,
                {
                    "seq": seq,
                    "boundary": row.boundary,
                    "kind": row.kind,
                    "sha256": row.sha256,
                    "bytes": row.bytes,
                    "sealed": bool(row.sealed),
                    "source": row.source,
                },
            )
        except Exception:  # noqa: BLE001 — telemetry only; the sealed row already committed
            log.warning("re-seal v%d committed for session %s, but its version event failed to log", seq, session_id)
        return seq, row.sha256, act_record_id

    # -- consistency reports --------------------------------------------------

    def get_consistency_report(self, session_id: str, report_id: str) -> dict[str, Any] | None:
        """One stored report by ``report_id``, or ``None`` when the session has no such report.

        Read-only (the owner read surface, change task 4.1/4.2): the row with ``report_json``
        parsed into a ``report`` key — the full :class:`~ba_agent.schemas.ChangedSectionsReport`
        dump including findings. A corrupt ``report_json`` degrades to ``report=None`` with a
        logged warning; the row itself is still returned so the owner sees the report existed.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM consistency_reports WHERE session_id=? AND report_id=?",
                (session_id, report_id),
            ).fetchone()
        return _consistency_row_to_dict(row) if row else None

    def list_consistency_reports(self, session_id: str) -> list[dict[str, Any]]:
        """Every report of a session, newest first — the CLI list surface. Read-only.

        ``created_at`` carries millisecond resolution, so two reports built in the same millisecond
        tie on it; ``rowid DESC`` (insertion order) is the honest "newest" tiebreak. ``report_id``
        is a content hash (design D6), not a time order, so it must not decide recency.
        """
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM consistency_reports WHERE session_id=? ORDER BY created_at DESC, rowid DESC",
                (session_id,),
            ).fetchall()
        return [_consistency_row_to_dict(row) for row in rows]

    def find_consistency_report_by_target(self, session_id: str, target_seq: int) -> dict[str, Any] | None:
        """The report stored for the version row ``target_seq``, or ``None``.

        The dedupe-outcome lookup (change task 3.2, design D8): when a rebuild's bytes are
        lineage-deduped no new row exists to attach a report to, so the hook checks whether a
        report already stands for the dedupe-target row before choosing between the
        ``consistency_report_recorded`` and ``consistency_no_change`` signals.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM consistency_reports WHERE session_id=? AND target_seq=? ORDER BY created_at DESC",
                (session_id, int(target_seq)),
            ).fetchone()
        return _consistency_row_to_dict(row) if row else None

    # -- lessons ------------------------------------------------------------

    def add_lesson(self, session_id: str, kind: str, text: str) -> int:
        """Record one reusable lesson from a finished run (a recurring gap, a critic finding, a stakeholder
        correction).

        A repeated lesson updates the existing row's counter rather than adding a duplicate, so the store
        stays small and "how often has this happened" is answerable. Empty text is ignored so callers can be
        casual about it. Returns the row id, or 0 for empty text.
        """
        text = (text or "").strip()
        if not text:
            return 0
        ts = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT INTO lessons (session_id, kind, text, created_at, seen_count, updated_at)
                VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT (kind, text) DO UPDATE
                SET seen_count = lessons.seen_count + 1,
                    session_id = excluded.session_id,
                    updated_at = excluded.updated_at
                """,
                (session_id, kind, text, ts, ts),
            )
            self._conn.commit()
            return int(cursor.lastrowid or 0)

    def list_lessons(
        self,
        limit: int = 20,
        kinds: Sequence[str] | None = None,
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Lessons, ranked by how often they have recurred, then by recency.

        Rows are already unique per (kind, text), so no dedup happens here. `session_id` narrows the query to
        the run that last reinforced each lesson — useful for a UI panel that wants "what did this run learn".
        """
        clauses: list[str] = []
        params: list[Any] = []
        if kinds:
            clauses.append("kind IN (" + ",".join("?" for _ in kinds) + ")")
            params.extend(kinds)
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM lessons {where} ORDER BY seen_count DESC, updated_at DESC LIMIT ?",
                (*params, max(1, limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    def count_lessons(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) AS n FROM lessons").fetchone()["n"])

    # -- knowledge base -----------------------------------------------------

    def kb_hashes(self) -> dict[str, str]:
        """``source key → sha256`` used to decide what needs (re-)indexing."""
        self._require_open()
        with self._lock:
            rows = self._conn.execute("SELECT source, uri, sha256 FROM kb_docs").fetchall()
        return {f"{row['source']}::{row['uri']}": row["sha256"] for row in rows}

    def kb_upsert_doc(
        self,
        *,
        doc_id: str,
        source: str,
        uri: str,
        sha256: str,
        title: str,
        size_bytes: int,
        chunks: int,
        embedded: bool,
    ) -> None:
        self._require_open()
        ts = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO kb_docs (id,source,uri,sha256,title,bytes,chunks,embedded,indexed_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (doc_id, source, uri, sha256, title, size_bytes, chunks, int(embedded), ts),
            )
            self._conn.commit()

    def kb_replace_chunks(self, doc_id: str, chunks: Sequence[tuple[str, dict[str, Any], list[float] | None]]) -> None:
        self._require_open()
        with self._lock:
            self._conn.execute("DELETE FROM kb_chunks WHERE doc_id=?", (doc_id,))
            rows = []
            for index, (text, meta, embedding) in enumerate(chunks):
                blob = sqlite3.Binary(_pack_vector(embedding)) if embedding else None
                rows.append(
                    (
                        doc_id,
                        index,
                        text,
                        json.dumps(meta, ensure_ascii=False),
                        blob,
                        len(embedding) if embedding else 0,
                    )
                )
            self._conn.executemany(
                "INSERT INTO kb_chunks (doc_id,chunk_index,text,meta,embedding,dim) VALUES (?,?,?,?,?,?)", rows
            )
            self._conn.commit()

    def kb_find_doc_by_digest(self, sha256: str) -> dict[str, Any] | None:
        """The already-indexed document whose content hash is *sha256*, if any (upload dedup)."""
        self._require_open()
        with self._lock:
            row = self._conn.execute(
                "SELECT id, source, uri, title FROM kb_docs WHERE sha256=? LIMIT 1", (sha256,)
            ).fetchone()
        return dict(row) if row else None

    def kb_delete_doc(self, doc_id: str) -> None:
        self._require_open()
        with self._lock:
            self._conn.execute("DELETE FROM kb_docs WHERE id=?", (doc_id,))
            self._conn.commit()

    def kb_all_chunks(self) -> list[dict[str, Any]]:
        self._require_open()
        with self._lock:
            rows = self._conn.execute(
                "SELECT c.id, c.doc_id, c.chunk_index, c.text, c.meta, c.embedding, d.title, d.uri, d.source"
                " FROM kb_chunks c JOIN kb_docs d ON d.id = c.doc_id ORDER BY c.id"
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["vector"] = _unpack_vector(item.pop("embedding"))
            try:
                item["meta"] = json.loads(item.get("meta") or "{}")
            except Exception:  # noqa: BLE001 - corrupt chunk metadata -> empty metadata, keep the chunk
                item["meta"] = {}
            out.append(item)
        return out

    def kb_docs(self) -> list[dict[str, Any]]:
        self._require_open()
        with self._lock:
            rows = self._conn.execute("SELECT * FROM kb_docs ORDER BY indexed_at DESC").fetchall()
        return [dict(row) for row in rows]

    # -- settings -----------------------------------------------------------

    def get_setting(self, key: str, default: Any = None) -> Any:
        self._require_open()
        with self._lock:
            row = self._conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except Exception:  # noqa: BLE001 - settings are stored as JSON but legacy values may be plain text
            return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        self._require_open()
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)",
                (key, json.dumps(value, ensure_ascii=False, default=str)),
            )
            self._conn.commit()


# --------------------------------------------------------------------------- vectors


def _pack_vector(vector: Iterable[float] | None) -> bytes:
    if not vector:
        return b""
    import struct

    values = [float(v) for v in vector]
    return struct.pack(f"<{len(values)}f", *values)


def _unpack_vector(blob: Any) -> list[float]:
    if not blob:
        return []
    import struct

    data = bytes(blob)
    count = len(data) // 4
    return list(struct.unpack(f"<{count}f", data[: count * 4]))


def ledger_from_items(items: Iterable[LedgerItem]) -> list[dict[str, Any]]:
    return [item.model_dump() for item in items]

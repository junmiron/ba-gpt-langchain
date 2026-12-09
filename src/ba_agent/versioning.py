"""Document version recording — the passive observer behind the ``document_versions`` table.

The recorder snapshots the specification bytes the engine already holds at each defined
boundary (design: *store-first, passive-observer recorder*). It never re-assembles the
document — story-id minting makes a second assembly pass trivially different from cache —
and it never allocates ``seq``: :meth:`ba_agent.store.Store.save_state_and_version` owns
the transaction that lands a row together with the state it describes.

Lineage and seal rules (delta spec ``document-versioning``):

- ``kind`` is the byte lineage. Dedup compares a boundary's bytes against the latest row of
  the *same* lineage only (``critic_seen`` against ``critic_seen``, ``stored`` against
  ``stored``, ``shipped`` against ``shipped``, ``rebuilt`` against ``rebuilt``), and a
  seal-bearing insert is never deduped whatever its bytes — a deduped seal would strand the
  session ``unsealed``.
- The seal pins shipped bytes: ``source``/``approved_at``/``notes`` ride on the sealed row
  itself. Rows are append-only; a seal is never edited, superseded or erased in place.
- Sha provenance: the four pre-deliver boundaries hash the recorded markdown
  (``hashlib.sha256(markdown.encode("utf-8"))``); ``deliver``/``post_edit`` carry
  ``WrittenArtifact.sha256`` — the hash of the bytes actually written.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .events import now_iso
from .spec import document_version

if TYPE_CHECKING:
    from .schemas import SessionState
    from .store import Store

#: The six engine boundaries that record (design: *Engine call sites*).
BOUNDARIES: tuple[str, ...] = (
    "review_round",
    "final_gate",
    "remediation",
    "publish",
    "deliver",
    "post_edit",
)

#: The byte-lineage kinds. ``shipped`` and ``rebuilt`` are separate lineages for dedup even
#: though one code path (``_step_deliver``) produces them; the durable reopen-marker scan
#: picks the pair (change task 2.4).
KINDS: tuple[str, ...] = ("critic_seen", "stored", "shipped", "rebuilt")

#: The 1:1 boundary -> kind mapping, pinned by ``tests/test_document_versions.py`` (design
#: fix F4). The reopen path through ``_step_deliver`` records ``post_edit``/``rebuilt``; the
#: FINAL-gate accept path records ``deliver``/``shipped``.
BOUNDARY_KIND: dict[str, str] = {
    "review_round": "critic_seen",
    "final_gate": "stored",
    "remediation": "stored",
    "publish": "stored",
    "deliver": "shipped",
    "post_edit": "rebuilt",
}


@dataclass
class SealIntent:
    """A FINAL-gate accept waiting for its deliver pass.

    The carrier is a per-session dict on the engine keyed by ``session_id`` — never a bare
    attribute (one engine instance serves every session; two sessions' accepts could
    interleave and cross-stamp ``source``, exactly the laundering G6 prevents) and never a
    ``SessionState`` field (a crashed run must lose the intent rather than re-stamp a seal
    the gate never completed). ``_step_deliver`` pops it under that session's key after
    ``write_deliverables`` returns the shipped sha; the reject path sets nothing. Orphaned
    entries are in-memory only and bounded.
    """

    source: str  # "human" | "simulated"
    approved_at: str  # ISO timestamp of the accept
    notes: str = ""


@dataclass
class VersionRow:
    """One recorded boundary.

    ``seq`` stays ``None`` until :meth:`ba_agent.store.Store.save_state_and_version`
    allocates it under the store lock (``max(seq)+1`` per session) — identity is ``seq``,
    and the ``version_label`` ``1.N`` stamp is a cosmetic display column only.
    """

    session_id: str
    boundary: str
    kind: str
    version_label: str
    sha256: str
    bytes: int
    markdown: str
    created_at: str = field(default_factory=now_iso)
    sealed: bool = False
    source: str | None = None
    approved_at: str | None = None
    notes: str | None = None
    seq: int | None = None


class VersionRecorder:
    """Builds :class:`VersionRow`s at engine boundaries; the store persists them.

    The recorder is a passive observer: it never calls ``assemble_spec`` and never writes to
    the store itself — :meth:`record` returns the row (or ``None`` when lineage dedup says
    the bytes already stand) and the caller saves it with ``save_state_and_version``.
    """

    def __init__(self, store: Store) -> None:
        self._store = store

    def record(
        self,
        state: SessionState,
        boundary: str,
        kind: str,
        markdown: str,
        sha256: str | None = None,
        sealed: bool = False,
        source: str | None = None,
        approved_at: str | None = None,
        notes: str | None = None,
    ) -> VersionRow | None:
        """Return the row to save, or ``None`` when lineage dedup says the bytes already stand.

        ``sha256`` overrides the hash of the recorded markdown: ``deliver``/``post_edit``
        pass ``WrittenArtifact.sha256``, the hash of the bytes actually written. A
        seal-bearing insert is never deduped whatever its bytes.
        """
        if boundary not in BOUNDARY_KIND:
            raise ValueError(f"unknown version boundary {boundary!r}; expected one of {sorted(BOUNDARY_KIND)}")
        expected = BOUNDARY_KIND[boundary]
        if kind != expected:
            raise ValueError(f"boundary {boundary!r} records kind {expected!r}, not {kind!r} (the 1:1 mapping)")
        if sealed and not (source and approved_at):
            raise ValueError("a seal-bearing insert requires source and approved_at")
        data = markdown.encode("utf-8")
        digest = sha256 if sha256 is not None else hashlib.sha256(data).hexdigest()
        if not sealed and self._latest_lineage_sha(state.session_id, kind) == digest:
            return None
        return VersionRow(
            session_id=state.session_id,
            boundary=boundary,
            kind=kind,
            version_label=document_version(state),
            sha256=digest,
            bytes=len(data),
            markdown=markdown,
            sealed=sealed,
            source=source,
            approved_at=approved_at,
            notes=notes,
        )

    def deliver_boundary(self, state: SessionState) -> tuple[str, str]:
        """Derive ``(boundary, kind)`` for a deliver pass — the durable reopen-marker scan.

        A post-delivery ledger edit reopens a finished session and re-enters ``_step_deliver``.
        The kind is NOT an in-process flag (a crashed run must not re-stamp ``shipped`` over a
        rebuild — design fix F5): it is derived from the durable LEDGER log. A
        ``reopen_deliverables: true`` marker whose ``ts`` is newer than the most recent recorded
        ``deliver``/``post_edit`` row's ``created_at`` (the whole log when no deliver row exists
        yet) tags the pass ``post_edit``/``rebuilt``; otherwise ``deliver``/``shipped``. A later
        edit inside the window logging ``reopen_deliverables: false`` cannot shadow the reopen.
        """
        cutoff: str | None = None
        for row in self._store.list_versions(state.session_id):
            if row["boundary"] in ("deliver", "post_edit"):
                cutoff = str(row["created_at"])  # oldest-first: the last match is the newest
        if self._store.reopen_deliverables_since(state.session_id, cutoff):
            return "post_edit", "rebuilt"
        return "deliver", "shipped"

    def staleness(self, session_id: str) -> str:
        """``current`` / ``stale`` / ``unsealed`` — a thin wrapper over
        :meth:`ba_agent.store.Store.document_is_current`; the predicate itself lives in the
        store.
        """
        current = self._store.document_is_current(session_id)
        if current is None:
            return "unsealed"
        return "current" if current else "stale"

    def _latest_lineage_sha(self, session_id: str, kind: str) -> str | None:
        """Sha of the newest recorded row of *kind*, or ``None`` when the lineage is empty."""
        for row in reversed(self._store.list_versions(session_id)):
            if row["kind"] == kind:
                return str(row["sha256"])
        return None

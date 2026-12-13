"""Deterministic consistency review — the change-impact diff, detectors and report builder.

Slice 1 of OpenSpec change ``add-consistency-check-review`` (design decisions D1-D12): pure
functions only — no model calls, no ``SessionState`` writes, no engine-state surface. The Mode 3
hook in :meth:`ba_agent.workflow.WorkflowEngine._step_deliver` uses this module to turn a
post-sign-off rebuild into a persisted ``ChangedSectionsReport``:

- **One byte lineage (D2).** The diff compares shipped-vs-shipped bytes for Mode 3; Mode 2's
  final-gate advisory (OpenSpec change ``add-mode2-final-gate-advisory``) is assembled-vs-
  assembled, baselining stored rows only. Export transforms re-mint register ids (measured
  290,863 B assembled vs 272,218 B shipped for the same content), so a cross-lineage diff would
  report spurious whole-document changes — :func:`diff_section_bodies` refuses mixed lineages.
- **Same-kind baseline (D3).** :func:`select_baseline_row` returns exactly the row
  :meth:`ba_agent.versioning.VersionRecorder.record` dedupes against (the latest row of the
  recorded pass's kind, else the latest deliver/post_edit row of the shipped family), so
  "deduped ⇒ no change vs baseline" is exact.
- **Cover-page normalization (D9).** A section that differs only in the cover date / status line
  is marked ``cover_date_only`` and excluded from the headline count — mark, not exclude.
- **Tolerant finding kinds (D10).** Slice-1 producers emit ``section_changed``,
  ``ledger_field_conflict`` and ``duplicate_agreement`` only; the reserved kinds stay reserved
  and unknown values load unchanged.

The report identity is canonical (D6): ``report_id =
sha256(report_schema_version | mode | base_seq | base_sha256 | target_seq | target_sha256)``, so
a recomputation for an unchanged triple is an insert-or-ignore no-op in the store.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from .events import EventType
from .i18n import COVER_LABELS, SECTION_ES, Language
from .schemas import (
    ChangedSectionsReport,
    ConsistencyFinding,
    ConsistencySectionDiff,
    ConsistencyStatement,
    utcnow,
)
from .spec import (
    SECTION_BY_ID,
    document_version,
    near_duplicate_rows,
    section_id_for_title,
)

if TYPE_CHECKING:  # pragma: no cover - typing only, keeps the import graph acyclic
    from .schemas import LedgerItem, SessionState
    from .store import Store

#: Bumped when diff/detector logic changes: old reports stay readable (the kind enum is
#: tolerant) and a recomputation under new logic gets a new ``report_id`` (design D6).
REPORT_SCHEMA_VERSION = 1

#: The byte lineages a report may compare within. Mode 3 is shipped-vs-shipped; Mode 2's
#: final-gate advisory (OpenSpec change ``add-mode2-final-gate-advisory``) is assembled-vs-
#: assembled. Mixed lineages are refused, never diffed (D2).
LINEAGES: tuple[str, ...] = ("assembled", "shipped")

#: The slice-1 producer kinds (D10). Reserved kinds (``numeric_conflict``, ``date_conflict``,
#: ``enum_conflict``, ``owner_conflict``, ``baseline_conflict``, ``semantic_contradiction``,
#: ``missing_trace``) are emitted only when a producer lands; the model's ``kind`` stays a
#: tolerant string so unknown values load unchanged.
PRODUCER_KINDS: tuple[str, ...] = ("section_changed", "ledger_field_conflict", "duplicate_agreement")

#: Sections are the template's ``## <title>`` headings (assemble_spec renders them); the heading
#: text maps to a section id, and any h2 that matches no template section (the title page's
#: ``## Functional Specification Document``) joins the ``title`` bucket.
_H2_RE = re.compile(r"^## (.*)$")


def _label_alternation(key: str) -> str:
    """Catalog labels for one cover key in every language, regex-escaped and alternated."""
    return "|".join(re.escape(labels[key]) for labels in COVER_LABELS.values())


#: The cover-page volatile fields (D9, rule 6): the cover-date row's ISO ``YYYY-MM-DD`` token
#: and the status row's value, both rendered by ``cover_fields``/``render_title`` as
#: ``| **Date** | … |`` / ``| **Status** | … |``. Normalization replaces only those two values;
#: any other difference (author, version label, any other line) forces ``cover_date_only`` false.
#: The labels are derived from the i18n catalog for every language (design D7), so a Spanish cover
#: (``| **Fecha** |`` / ``| **Estado** |``) normalizes exactly like the English one; the alternation
#: is bilingual because a document is written in one language and the marker must not depend on
#: which side of a diff it appears on.
_COVER_DATE_RE = re.compile(
    rf"(?m)^(\|\s*\*\*(?:{_label_alternation('date')})\*\*\s*\|\s*)\d{{4}}-\d{{2}}-\d{{2}}(\s*\|.*)$"
)
_COVER_STATUS_RE = re.compile(rf"(?m)^(\|\s*\*\*(?:{_label_alternation('status')})\*\*\s*\|\s*).*?(\s*\|)$")

#: Display name of the untitled title-page bucket. ``SECTION_ES["title"]`` is intentionally empty
#: (the title page carries no numbered section title), so the Spanish display name lives here;
#: ``RENDERER_STRINGS["es"]["cover_kind"]`` is the heading printed on the page, not the bucket name.
_TITLE_PAGE_DISPLAY: dict[Language, str] = {"en": "Title page", "es": "Portada"}

#: The excerpt length for finding statements — a pointer into the section, not the whole body.
_EXCERPT_LIMIT = 200


# --------------------------------------------------------------------------- splitting


def _section_title(section_id: str, language: Language = "en") -> str:
    """A display title for a section id; the untitled title page reads as "Title page"/"Portada".

    Spanish display titles come from :data:`ba_agent.i18n.SECTION_ES` (design D3: the template stays
    the single English source of truth; the catalog localizes at render time). An id the catalog does
    not know falls back to the English template title, then to the bare id.
    """
    if section_id == "title":
        return _TITLE_PAGE_DISPLAY.get(language, _TITLE_PAGE_DISPLAY["en"])
    if language == "es":
        es_entry = SECTION_ES.get(section_id)
        if es_entry is not None and es_entry[0]:
            return es_entry[0]
    section = SECTION_BY_ID.get(section_id)
    if section is not None and section.title:
        return section.title
    return section_id


def split_document(markdown: str, *, language: Language = "en") -> list[tuple[str, str]]:
    """Split an assembled/shipped document into ordered ``(section_id, raw_text)`` blocks.

    Raw text keeps every line (heading included, terminators preserved) so an unchanged
    document concatenates byte-identically per section — the hashes the diff compares are the
    bytes themselves, and a whole-file line diff is never the primary signal (rule 1).
    """
    blocks: list[tuple[str, str]] = []
    current_id = "title"
    current: list[str] = []
    for line in markdown.splitlines(keepends=True):
        match = _H2_RE.match(line.rstrip("\r\n"))
        if match:
            blocks.append((current_id, "".join(current)))
            current = [line]
            current_id = section_id_for_title(match.group(1), language=language) or "title"
        else:
            current.append(line)
    blocks.append((current_id, "".join(current)))
    return blocks


def _sections_by_id(markdown: str, *, language: Language = "en") -> dict[str, str]:
    """Section id -> concatenated raw block text, in document order (same-id blocks merge)."""
    merged: dict[str, str] = {}
    for section_id, text in split_document(markdown, language=language):
        merged[section_id] = merged.get(section_id, "") + text
    return merged


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize_cover(body: str) -> str:
    """The body with the two cover-page volatile values replaced by placeholders (D9)."""
    normalized = _COVER_DATE_RE.sub(r"\1<cover-date>\2", body)
    return _COVER_STATUS_RE.sub(r"\1<status>\2", normalized)


def _excerpt(text: str, limit: int = _EXCERPT_LIMIT) -> str:
    """The first non-empty line of a section body, truncated — a pointer, not the content."""
    for line in (text or "").splitlines():
        stripped = line.strip().lstrip("#").strip()
        if stripped:
            return stripped[:limit]
    return ""


# --------------------------------------------------------------------------- the diff


def diff_section_bodies(
    before: str,
    after: str,
    *,
    before_lineage: str = "shipped",
    after_lineage: str = "shipped",
    language: Language = "en",
) -> list[ConsistencySectionDiff]:
    """Section-level change set between two documents of one byte lineage (task 2.1).

    Pure and deterministic — no model calls. Byte-identical input yields an empty change set:
    unchanged sections are not listed, so a no-op rebuild reports nothing (spec scenario "A
    byte-identical rebuild reports no content change"). A mixed lineage is refused with
    ``ValueError`` (D2): assembled bytes and shipped bytes of the same content differ by the
    export transforms' register-id re-minting, and diffing them would report spurious
    whole-document changes.

    For each section present on either side the entry carries the raw body hashes and a
    ``change_kind`` (``added``/``removed``/``modified``); a modified section whose bodies are
    byte-equal after cover-page normalization is marked ``cover_date_only`` (rule 6 — any other
    difference forces the marker false). Cover normalization applies to the title section only;
    body sections never carry the marker.
    """
    if before_lineage not in LINEAGES or after_lineage not in LINEAGES:
        raise ValueError(f"unknown lineage: {before_lineage!r}/{after_lineage!r}; expected one of {LINEAGES}")
    if before_lineage != after_lineage:
        raise ValueError(
            f"cross-lineage diff refused ({before_lineage} vs {after_lineage}): a report never compares "
            "assembled (pre-transform) against shipped (post-transform) bytes (design D2)"
        )
    before_sections = _sections_by_id(before, language=language)
    after_sections = _sections_by_id(after, language=language)
    diffs: list[ConsistencySectionDiff] = []
    ordered = list(before_sections) + [sid for sid in after_sections if sid not in before_sections]
    for section_id in ordered:
        old = before_sections.get(section_id)
        new = after_sections.get(section_id)
        if old is None:
            diffs.append(
                ConsistencySectionDiff(
                    section_id=section_id,
                    title=_section_title(section_id, language),
                    change_kind="added",
                    after_sha256=_sha(new or ""),
                )
            )
            continue
        if new is None:
            diffs.append(
                ConsistencySectionDiff(
                    section_id=section_id,
                    title=_section_title(section_id, language),
                    change_kind="removed",
                    before_sha256=_sha(old),
                )
            )
            continue
        if old == new:
            continue  # unchanged sections are not listed — byte-identical input stays empty
        cover_only = section_id == "title" and _normalize_cover(old) == _normalize_cover(new)
        diffs.append(
            ConsistencySectionDiff(
                section_id=section_id,
                title=_section_title(section_id, language),
                change_kind="modified",
                before_sha256=_sha(old),
                after_sha256=_sha(new),
                cover_date_only=cover_only,
            )
        )
    return diffs


# --------------------------------------------------------------------------- baseline


def select_baseline_row(
    store: Store,
    session_id: str,
    *,
    kind: str = "rebuilt",
) -> dict[str, Any] | None:
    """The report baseline for a pass of ``kind`` (task 2.2, design D3, rule 4).

    The latest prior row of the same kind — exactly the row :meth:`VersionRecorder.record`
    dedupes against (``_latest_lineage_sha`` filters per-kind) — else the latest prior
    ``deliver``/``post_edit`` row of the shipped family (the owner's last-seen state), else
    ``None`` (the degraded path). Called before the pass's row is saved, so "excluding the row
    just recorded" is automatic. Metadata only: bytes come from ``Store.get_version`` per seq.
    """
    rows = store.list_versions(session_id)
    for row in reversed(rows):
        if row["kind"] == kind:
            return row
    for row in reversed(rows):
        if row["boundary"] in ("deliver", "post_edit") and row["kind"] in ("shipped", "rebuilt"):
            return row
    return None


def select_stored_baseline_row(store: Store, session_id: str) -> dict[str, Any] | None:
    """The Mode 2 baseline: the latest prior ``stored`` row — with NO shipped-family fallback.

    ``select_baseline_row``'s fallback returns deliver/post_edit rows when no ``stored`` row
    exists — cross-lineage, and the lineage rule refuses it (design D2 of OpenSpec change
    ``add-mode2-final-gate-advisory``): diffing shipped bytes against assembled bytes is the
    spurious whole-document change. Mode 2 compares assembled-vs-assembled, so the baseline is
    exactly the row the recorder dedupes the gate against (stored-vs-stored); when none exists —
    the first gate round — the caller signals no-baseline instead of diffing.
    """
    rows = store.list_versions(session_id)
    for row in reversed(rows):
        if row["kind"] == "stored":
            return row
    return None


def next_version_seq(store: Store, session_id: str) -> int:
    """The ``seq`` the next recorded row will be allocated (``max(seq)+1``; 1 when empty).

    The report identity needs the target seq before the save allocates it (D6); the engine
    calls this under the session lock, so no insert can land in between.
    """
    rows = store.list_versions(session_id)
    return int(rows[-1]["seq"]) + 1 if rows else 1


# --------------------------------------------------------------------------- identities


def _normalized_text(text: str) -> str:
    return " ".join((text or "").split())


def make_report_id(
    *,
    mode: str = "post_edit",
    base_seq: int | None = None,
    base_sha256: str | None = None,
    target_seq: int | None = None,
    target_sha256: str = "",
    report_schema_version: int = REPORT_SCHEMA_VERSION,
) -> str:
    """The canonical report identity (D6): ``sha256(schema | mode | base | target)``.

    A degraded report (no baseline) hashes its empty base parts; a recomputation for an
    unchanged triple is an insert-or-ignore no-op against the store's primary key.
    """
    parts = "|".join(
        [
            str(report_schema_version),
            mode,
            "" if base_seq is None else str(base_seq),
            base_sha256 or "",
            "" if target_seq is None else str(target_seq),
            target_sha256 or "",
        ]
    )
    return hashlib.sha256(parts.encode("utf-8")).hexdigest()


def make_finding_id(
    session_id: str,
    base_sha256: str | None,
    target_sha256: str,
    kind: str,
    anchor_a: str,
    anchor_b: str,
    statement_a: str,
    statement_b: str,
) -> str:
    """The deterministic finding id (data contract): the pair's stable identity.

    Same id => the same signal for the same pair; a rerun supersedes only when base/target
    changed (the hash covers both), so status merging stays possible downstream.
    """
    parts = "|".join(
        [
            session_id,
            base_sha256 or "",
            target_sha256 or "",
            kind,
            anchor_a or "",
            anchor_b or "",
            _normalized_text(statement_a),
            _normalized_text(statement_b),
        ]
    )
    return hashlib.sha256(parts.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- detectors


def detect_section_changed(
    headline: Sequence[ConsistencySectionDiff],
    *,
    session_id: str,
    base_sha256: str | None,
    target_sha256: str,
    before_sections: dict[str, str],
    after_sections: dict[str, str],
) -> list[ConsistencyFinding]:
    """One ``section_changed`` finding per headline changed section (D10).

    Cover-page-only sections carry no finding — the bytes differ but the content does not, and
    the headline count already excludes them. The statements point at the section (anchor =
    section id) with a body excerpt; the full bodies live in the version rows.
    """
    findings: list[ConsistencyFinding] = []
    for diff in headline:
        before_text = _excerpt(before_sections.get(diff.section_id, ""))
        after_text = _excerpt(after_sections.get(diff.section_id, ""))
        findings.append(
            ConsistencyFinding(
                id=make_finding_id(
                    session_id,
                    base_sha256,
                    target_sha256,
                    "section_changed",
                    diff.section_id,
                    diff.section_id,
                    before_text,
                    after_text,
                ),
                kind="section_changed",
                severity="info",
                audience="user",
                statement_a=ConsistencyStatement(
                    section_id=diff.section_id,
                    anchor=diff.section_id,
                    text=before_text,
                    version_sha256=base_sha256,
                ),
                statement_b=ConsistencyStatement(
                    section_id=diff.section_id,
                    anchor=diff.section_id,
                    text=after_text,
                    version_sha256=target_sha256,
                ),
                detector="deterministic:section_diff",
                source_mode="post_edit",
            )
        )
    return findings


def _display_value(value: Any) -> str:
    """A JSON-safe rendering of a ledger field value for a finding statement."""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)) or value is None:
        return json.dumps(value, ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False, default=str)


def detect_ledger_field_conflict(
    edited_rows: Sequence[dict[str, Any]],
    *,
    session_id: str,
    base_sha256: str | None,
    target_sha256: str,
    ledger: Sequence[LedgerItem],
) -> list[ConsistencyFinding]:
    """One ``ledger_field_conflict`` finding per edited row field that actually changed (D10).

    Input is the edit context from the durable LEDGER log (``collect_edited_rows``): rows carry
    the item id and the field-level before/after diff the edit applied. A field whose value did
    not change produces no finding (conservative); an id no longer in the ledger anchors on the
    item id alone. ``duplicate_agreement`` is a different signal — this one discloses the
    owner's own post-sign-off field change against the delivered bytes.
    """
    by_id = {item.id: item for item in ledger}
    findings: list[ConsistencyFinding] = []
    for row in edited_rows:
        item_id = str(row.get("id") or "")
        if not item_id:
            continue
        item = by_id.get(item_id)
        section_id = item.target if item is not None else ""
        for change in row.get("fields") or []:
            field = str(change.get("field") or "")
            before, after = change.get("before"), change.get("after")
            if not field or before == after:
                continue
            text_a = f"{field}: {_display_value(before)}"
            text_b = f"{field}: {_display_value(after)}"
            findings.append(
                ConsistencyFinding(
                    id=make_finding_id(
                        session_id,
                        base_sha256,
                        target_sha256,
                        "ledger_field_conflict",
                        f"{item_id}.{field}",
                        item_id,
                        text_a,
                        text_b,
                    ),
                    kind="ledger_field_conflict",
                    severity="warning",
                    audience="user",
                    statement_a=ConsistencyStatement(
                        section_id=section_id, anchor=item_id, text=text_a, version_sha256=base_sha256
                    ),
                    statement_b=ConsistencyStatement(
                        section_id=section_id, anchor=item_id, text=text_b, version_sha256=target_sha256
                    ),
                    detector="deterministic:ledger_field_conflict",
                    source_mode="post_edit",
                )
            )
    return findings


def detect_duplicate_agreement(
    state: SessionState,
    *,
    session_id: str,
    base_sha256: str | None,
    target_sha256: str,
) -> list[ConsistencyFinding]:
    """Carry-over signal from the near-duplicate lint (D10, alternative D).

    Register rows that state the same commitment under different ids are an overlap signal,
    never a contradiction — the kind stays ``duplicate_agreement`` and is never auto-promoted.
    The pairs come from :func:`ba_agent.spec.near_duplicate_rows` over the current ledger, so
    the signal is deterministic and carries into every report the session produces.
    """
    pairs = near_duplicate_rows(state.requirements())
    by_id = {item.id: item for item in state.ledger}
    findings: list[ConsistencyFinding] = []
    for first_id, second_id, _score in pairs:
        first, second = by_id.get(first_id), by_id.get(second_id)
        if first is None or second is None:
            continue
        text_a = f"{first.title} — {first.body}".strip(" —")
        text_b = f"{second.title} — {second.body}".strip(" —")
        findings.append(
            ConsistencyFinding(
                id=make_finding_id(
                    session_id,
                    base_sha256,
                    target_sha256,
                    "duplicate_agreement",
                    first_id,
                    second_id,
                    text_a,
                    text_b,
                ),
                kind="duplicate_agreement",
                severity="info",
                audience="user",
                statement_a=ConsistencyStatement(
                    section_id=first.target, anchor=first_id, text=first.title, version_sha256=target_sha256
                ),
                statement_b=ConsistencyStatement(
                    section_id=second.target, anchor=second_id, text=second.title, version_sha256=target_sha256
                ),
                detector="deterministic:near_duplicate_rows",
                source_mode="post_edit",
            )
        )
    return findings


def collect_edited_rows(store: Store, session_id: str, *, since: str | None = None) -> list[dict[str, Any]]:
    """The field-level edit context from the durable LEDGER log (design M2 resolution).

    ``runtime._apply_ledger_edit`` logs every edit with an additive ``fields`` diff (field,
    before, after) on the existing LEDGER ``edited`` event — no new event type, no state field.
    Events without one (logged before that payload key existed) are skipped: unknown => no
    finding (conservative). ``since`` filters to edits logged after an ISO timestamp — the
    baseline row's ``created_at`` — so a report discloses the edits its cascade has not already
    baked into the baseline (both timestamps are UTC ISO and compare lexicographically).
    """
    rows: list[dict[str, Any]] = []
    for event in store.get_events(session_id):
        if event.get("type") != EventType.LEDGER:
            continue
        payload = event.get("payload") or {}
        if payload.get("event") != "edited":
            continue
        if since is not None and str(event.get("ts") or "") <= since:
            continue
        fields = payload.get("fields")
        if not fields:
            continue
        rows.append({"id": str(payload.get("id") or ""), "title": str(payload.get("title") or ""), "fields": fields})
    return rows


# --------------------------------------------------------------------------- the report


def build_consistency_report(
    *,
    session_id: str,
    state: SessionState,
    mode: str = "post_edit",
    baseline: dict[str, Any] | None,
    base_markdown: str | None,
    target_markdown: str,
    target_sha256: str,
    target_seq: int,
    seal_ref: dict[str, Any] | None = None,
    edit_rows: Sequence[dict[str, Any]] | None = None,
    language: Language | None = None,
) -> ChangedSectionsReport:
    """Assemble the change-impact report for one recorded pass (Mode 3 post-edit rebuild, Mode 2
    final-gate advisory; tasks 2.1-2.4, 3.x and add-mode2-final-gate-advisory 2.2).

    Both sides are one byte lineage (D2): Mode 3 compares shipped bytes, Mode 2 assembled bytes —
    the baseline row's stored markdown against the bytes just recorded. With no baseline the
    report degrades (rule 3, Mode 3): ``degraded``, ``status="degraded"``,
    ``incomplete_reason="no_baseline"``, and the known dirty sections stand in as ``unknown``
    changes — the cover-date exclusion never applies to them. Mode 2 never degrades: its hook
    signals no-baseline instead of calling here (D2 — a first assembly has nothing to advise).
    """
    base_dict: dict[str, Any] | None = None
    base_seq: int | None = None
    base_sha: str | None = None
    if baseline is not None:
        base_seq = int(baseline["seq"])
        base_sha = str(baseline["sha256"])
        base_dict = {
            "row_seq": base_seq,
            "sha256": base_sha,
            "boundary": baseline.get("boundary"),
            "kind": baseline.get("kind"),
            "version_label": baseline.get("version_label"),
        }
    target_dict: dict[str, Any] = {
        "sha256": target_sha256,
        # "version_row": the report persists with the deliver row, so the row exists when the
        # report is written (F8) — the target is a recorded row, not in-flight assembled bytes.
        "source": "version_row",
        "version_label": document_version(state),
    }
    lang = language or state.language  # D2: state-derived unless the caller pins it
    report_id = make_report_id(
        mode=mode, base_seq=base_seq, base_sha256=base_sha, target_seq=target_seq, target_sha256=target_sha256
    )
    if base_markdown is None:
        dirty = list(dict.fromkeys(state.dirty_sections))  # deduped, order preserved (rule 3)
        return ChangedSectionsReport(
            report_schema_version=REPORT_SCHEMA_VERSION,
            report_id=report_id,
            mode=mode,
            base=None,
            target=target_dict,
            seal_ref=seal_ref,
            degraded=True,
            status="degraded",
            incomplete_reason="no_baseline",
            sections=[
                ConsistencySectionDiff(section_id=sid, title=_section_title(sid, lang), change_kind="unknown")
                for sid in dirty
            ],
            changed_section_ids=dirty,
            changed_count=len(dirty),
            findings=[],
            created_at=utcnow(),
        )
    before_sections = _sections_by_id(base_markdown, language=lang)
    after_sections = _sections_by_id(target_markdown, language=lang)
    diffs = diff_section_bodies(base_markdown, target_markdown, language=lang)
    headline = [
        diff for diff in diffs if diff.change_kind in ("added", "removed", "modified") and not diff.cover_date_only
    ]
    changed_ids = [diff.section_id for diff in headline]
    findings = detect_section_changed(
        headline,
        session_id=session_id,
        base_sha256=base_sha,
        target_sha256=target_sha256,
        before_sections=before_sections,
        after_sections=after_sections,
    )
    findings.extend(
        detect_ledger_field_conflict(
            edit_rows or [],
            session_id=session_id,
            base_sha256=base_sha,
            target_sha256=target_sha256,
            ledger=state.ledger,
        )
    )
    findings.extend(
        detect_duplicate_agreement(state, session_id=session_id, base_sha256=base_sha, target_sha256=target_sha256)
    )
    return ChangedSectionsReport(
        report_schema_version=REPORT_SCHEMA_VERSION,
        report_id=report_id,
        mode=mode,
        base=base_dict,
        target=target_dict,
        seal_ref=seal_ref,
        degraded=False,
        status="complete",
        sections=diffs,
        changed_section_ids=changed_ids,
        changed_count=len(changed_ids),
        findings=findings,
        created_at=utcnow(),
    )

"""The deterministic workflow engine — the heart of the rewrite.

v1 let an LLM decide who speaks next and regex-matched its prose (``READY`` / ``QUESTION:`` / ``NEEDS_INFO`` /
``[ASSIGNMENT]``). Here **the code owns every transition**; models only produce content. Consequences:

* no magic tokens anywhere in prompts or parsing;
* every loop has a budget, so a run cannot stall (v1 used ``MaxMessageTermination(100000000)``);
* the engine stops at human-in-the-loop points and resumes from SQLite — restart the server mid-interview and it
  picks up exactly where it paused;
* escalation is real logic: a *user-dependent* gap goes back to the interview, an *internally fixable* one re-runs
  only the affected section.

Phases::

    intake → interview ⇄ clarify → summary → approval → draft → review ⇄ fix → diagram → deliver → done

``refine`` — the optional idea-refiner brainstorm (change ``add-idea-refiner-dialogue``) — is reached from
``intake`` only when ``refiner.mode`` is on and the session is not a transcript, and hands off to ``interview``.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any, Literal, cast

import yaml

from . import idea_refiner
from .c4_ir import C4Diagram, c4_sha256
from .consistency import (
    build_consistency_report,
    collect_edited_rows,
    next_version_seq,
    select_baseline_row,
    select_stored_baseline_row,
)
from .context import answered_pairs, known_facts_lines, render_summary_markdown
from .eval_harness import get_eval
from .events import Emitter, EventType, now_iso, null_emitter
from .export import write_deliverables
from .i18n import (
    COVERAGE_LABELS_LOCALE,
    DEFER_CONFIRM_PATTERNS,
    NFR_CATEGORY_ES,
    UNDECIDED_PATTERNS,
    WORKFLOW_STRINGS,
    Language,
)
from .idea_brief import (
    Claim,
    FieldName,
    IdeaBrief,
    IdeaBriefWire,
    Lens,
    bound_text,
    brief_to_wire,
    readiness,
    wire_to_brief,
)
from .mermaid_utils import clean_mermaid, validate_mermaid
from .models import no_model_message
from .process_ir import ProcessDiagram, canonical_json, coverage_errors, ir_sha256, lint_process_diagram
from .prompts import render
from .roles import analysis, interview, writing
from .roles import diagram as diagram_roles
from .roles import final_pass as final_pass_role
from .roles import review as review_role
from .schemas import (
    ALLOWED_TRANSITIONS,
    ApprovalResult,
    ArtifactRef,
    AwaitKind,
    Issue,
    LedgerItem,
    Phase,
    ProbeDecision,
    QAPair,
    QuestionKind,
    QuestionPurpose,
    QuestionState,
    RunStatus,
    SessionState,
    SourceChannel,
    SubjectState,
    open_gap_note,
    question_is_duplicate,
    utcnow,
)
from .services import Services, session_model
from .spec import (
    COVERAGE_SECTIONS,
    LLM_SECTIONS,
    SECTION_BY_ID,
    LintFinding,
    assemble_spec,
    coverage_gap_lines,
    coverage_shortfalls,
    deterministic_gaps,
    lint_spec,
    nfr_category_census,
    section_for_gap_text,
    section_id_for_title,
    section_title,
    spec_stats,
)
from .store import ConsistencyReportRow
from .versioning import SealIntent, VersionRecorder, VersionRow

#: Floor on engine iterations inside one ``advance`` call. The real ceiling is derived from the
#: configured budgets by :meth:`WorkflowEngine._step_budget` — a fixed number silently truncates a
#: run whose budgets legitimately need more steps, and a truncated run is reported as "running" with
#: no task scheduled, which the UI cannot resume.
MAX_STEPS_PER_ADVANCE = 40


class WorkflowHalt(Exception):
    """Raised by a step to stop the run with a user-visible reason."""


StepHandler = Callable[[SessionState, Emitter], Awaitable[None]]

#: What a draft step can actually re-write: the 10 `LLM_SECTIONS` plus the two writers that are not entries of
#: `SPEC_TEMPLATE`. Anything else on `dirty_sections` would send REVIEW -> DRAFT -> REVIEW forever with nothing
#: for the draft to regenerate: `process_flow`, `title` and `user_stories` are code-rendered (`kind="static"`),
#: and the registers the code owns are not the writer's to re-draft.
REGENERABLE_SECTIONS = frozenset({s.id for s in LLM_SECTIONS} | {"use_cases", "glossary"})


#: Answers a simulated stakeholder is expected to produce as prose. A local model that has been asked to
#: "answer as a JSON object" by a previous turn, or that likes quoting its own reply, returns the sentence
#: wrapped in quotes or a fenced block; stripping the wrapper is not the same as inventing an answer, and
#: leaving it in would put a code fence in front of a ledger row.
_FENCED_RE = re.compile(r"^```(?:\w+)?\s*(.*?)\s*```$", re.S)

#: The refiner's always-available "skip / good enough, continue" signal (design Decision 5), en+es.
#: Matched against a refiner dialogue *answer*; a hit ends the question loop and goes straight to the
#: hypothesis gate. Deliberately narrow (no bare "continue") so an ordinary answer is not read as a skip.
_REFINER_SKIP_RE = re.compile(
    r"\b(skip|saltar|good enough|that'?s enough|listo|suficiente|basta)\b",
    re.IGNORECASE,
)
#: A short affirmation to the hypothesis gate (design Decision 6). Anything that is *not* a bare
#: affirmation is treated as a correction and replaces the summary text.
_REFINER_CONFIRM_RE = re.compile(
    r"^\s*(yes|yeah|yep|correct|right|exact(ly)?|that'?s right|listo|correcto|exacto|s[ií]|ok|okay|confirm)\b",
    re.IGNORECASE,
)
#: The refine-anyway control (harden-idea-refiner task 5.2, design Decision 5): a stakeholder turn
#: carrying one of these phrases while the auto-mode readiness notice is pending re-enters the
#: refiner. The phrases and the i18n notice text land as a reviewed pair (the spanish-support
#: parity test pins them together). The regex arms are not narrow relative to open-ended answers
#: ("let me refine" / "quiero refinar" are ordinary conversational phrases); the real bound is the
#: pending-marker gate at the capture site — capture fires only while the readiness-notice marker
#: is pending, and the marker is one-shot (consumed at the re-entry handoff), so the capture window
#: is interview-long by design and answers outside it are unaffected.
_REFINE_ANYWAY_RE = re.compile(
    r"\b(refine\s+anyway|let\s+me\s+refine|refinar\s+de\s+todos\s+modos|quiero\s+refinar)\b",
    re.IGNORECASE,
)


def _plain_answer(text: str | None) -> str:
    """What the stakeholder lane said, with any quoting or fencing wrapper removed. Empty stays empty."""
    value = " ".join((text or "").split())
    if not value:
        return ""
    fenced = _FENCED_RE.match(value)
    if fenced:
        value = fenced.group(1)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'“":
        value = value[1:-1]
    return value.strip()


#: What counts as an answer that moved the interview forward (design Pillar 4). `merge_triage` can add
#: `open_question` rows and one-word facts, and treating those as coverage is how a 16-question interview
#: closed every subject while producing 9 requirement-family rows (docs/baseline/09 §2): an entry saying
#: "nothing is decided yet" is a fact about the interview, not about the project.
SUBSTANTIVE_KINDS = ("requirement", "decision", "constraint", "risk", "assumption")
# Design C7: both answer analyzers are bilingual tables compiled once per language. The
# undecided phrases keep a subject open; the defer patterns mark a confirmation reply as
# deferred (accepted=False, no `confirmed` restamp). English patterns are the pre-i18n
# literals verbatim, so an `en` session behaves exactly as it did before.
_UNDECIDED_RE: dict[Language, re.Pattern[str]] = {
    lang: re.compile(pattern, re.IGNORECASE) for lang, pattern in UNDECIDED_PATTERNS.items()
}
_DEFER_CONFIRM_RE: dict[Language, re.Pattern[str]] = {
    lang: re.compile(pattern, re.IGNORECASE) for lang, pattern in DEFER_CONFIRM_PATTERNS.items()
}


def _workflow_text(language: Language, key: str) -> str:
    """``WORKFLOW_STRINGS[language][key]`` narrowed to ``str``.

    The catalog types every value ``str | tuple[str, str]`` so the option table can ride
    the same dict; the text keys the engine reads are always ``str``. A tuple here would
    be a catalog bug — the first element is the honest fallback for the type checker,
    never a rendering path.
    """
    value = WORKFLOW_STRINGS[language][key]
    return value if isinstance(value, str) else value[0]


def _landed(rows: list[LedgerItem], *, language: Language = "en") -> bool:
    """True when the answer put something the document can use into the ledger."""
    for item in rows:
        if item.kind in SUBSTANTIVE_KINDS:
            return True
        if item.kind == "fact":
            body = " ".join((item.body or "").split())
            if len(body) >= 40 and not _UNDECIDED_RE[language].search(body):
                return True
    return False


def _ledger_footprint(state: SessionState) -> tuple[int, int]:
    """What the ledger holds right now: rows, and the acceptance criteria hanging off them.

    Rows alone would misread a restatement. `merge_triage` folds a near-duplicate into the row it repeats
    (`LedgerItem.absorb`), which adds a criterion without adding a row — counting only new rows would call that
    genuine refinement an empty answer and press the subject again.
    """
    return len(state.ledger), sum(len(item.acceptance) for item in state.ledger)


#: Register-id tokens inside an observation body ("KPI-071", "DAT-018"). Two observations that
#: cite DIFFERENT ids are distinct findings, never near-duplicates (R6 rule, openspec
#: fix-deliverable-table-integrity): the cited id is the whole content of the observation.
_CITED_IDS_RE = re.compile(r"\b[A-Z]{2,5}-\d{1,4}\b")


def _booking_near_duplicate(text: str, existing: list[str]) -> bool:
    """True when *text* repeats an already-booked open question, unless they cite different ids.

    R6 moved near-duplicate suppression from render time (where it silently dropped
    OPEN-009/012/020 from the shipped register of ba-20261204-181552-1ee5a4) to booking time,
    where the decision is auditable. A ratio of 0.85 mirrors the render-side fuzzy threshold
    without importing the interview dedupe.
    """
    import difflib

    norm = re.sub(r"\s+", " ", (text or "").strip()).lower()
    mine = set(_CITED_IDS_RE.findall(text or ""))
    for body in existing:
        bnorm = re.sub(r"\s+", " ", (body or "").strip()).lower()
        if not bnorm:
            continue
        if mine ^ set(_CITED_IDS_RE.findall(body or "")):
            continue  # different cited registers: always distinct
        if norm == bnorm or difflib.SequenceMatcher(None, norm, bnorm).ratio() >= 0.85:
            return True
    return False


class WorkflowEngine:
    def __init__(self, services: Services) -> None:
        self.services = services
        self.config = services.config
        #: The generated category checklist, parsed on first use (see `_coverage_kwargs`).
        self._nfr_categories: list[str] | None = None
        #: The document-version recorder — a passive observer; the store persists what it builds.
        self._recorder = VersionRecorder(services.store)
        #: FINAL-gate accepts waiting for their deliver pass, keyed by ``session_id`` (change task
        #: 2.3). A per-session dict, never a bare attribute (one engine instance serves every
        #: session) and never a ``SessionState`` field (a crashed run must lose the intent rather
        #: than re-stamp a seal the gate never completed). Orphaned entries are in-memory only.
        self._seal_intents: dict[str, SealIntent] = {}

    # ------------------------------------------------------------------ public API

    def _goto(self, state: SessionState, target: Phase) -> None:
        """Move the engine along the phase graph instead of writing `state.phase` by hand.

        Eleven places used to write the phase directly, and an edge that made no sense only surfaced later,
        as a session parked in a phase with no handler or as a step that ran twice. Writing the phase here
        means the graph in `schemas.ALLOWED_TRANSITIONS` is checked on every move. An edge that is not in the
        graph is recorded and applied anyway — a run in progress is not aborted over an engine bug the
        user cannot see, and `metrics["illegal_transitions"]` reaches metadata.json, where a benchmark
        diff can blame it.
        """
        current = state.phase
        if target is current:
            return
        if target not in ALLOWED_TRANSITIONS.get(current, frozenset()):
            note = f"{current.value}->{target.value}"
            seen = state.metrics.setdefault("illegal_transitions", [])
            if isinstance(seen, list) and note not in seen:
                seen.append(note)
        state.phase = target

    def _mark_dirty(self, state: SessionState, question: QuestionState) -> None:
        """Name the section an answer was about, so one draft step can fix everything the batch touched.

        Review questions are raised against a section, and their `subject` is that section's title, so the
        id is recoverable here. A subject that is not a section ("Open items", an interview subject name)
        marks nothing — the interview path re-drafts through its own routing, and guessing a section from
        prose is how the old confirmation pass produced 40 rows with `target=''`.
        """
        section_id = section_id_for_title(question.subject)
        if section_id and section_id not in state.dirty_sections:
            state.dirty_sections.append(section_id)

    async def advance(self, state: SessionState, *, emit: Emitter = null_emitter) -> SessionState:
        """Run steps until the workflow needs the human, finishes, or hits the step budget."""
        handlers: dict[Phase, StepHandler] = {
            Phase.INTAKE: self._step_plan,
            Phase.REFINE: self._step_refine,
            Phase.INTERVIEW: self._step_interview,
            Phase.CLARIFY: self._step_clarify,
            Phase.SUMMARY: self._step_summary,
            Phase.APPROVAL: self._step_approval_wait,
            Phase.DRAFT: self._step_draft,
            Phase.REVIEW: self._step_review,
            Phase.DIAGRAM: self._step_diagram,
            Phase.FINAL: self._step_final,
            Phase.DELIVER: self._step_deliver,
        }

        # Fail fast and legibly when there is nothing to call. Without this the engine grinds through every step
        # on fallbacks and ships a hollow document; with it, the run stops where it can be resumed.
        if (
            state.phase is not Phase.DONE
            and state.awaiting not in (AwaitKind.ANSWER, AwaitKind.APPROVAL)
            and not await self.services.gateway.resolve_model(None)
        ):
            message = no_model_message(self.config.provider)
            state.error = message
            state.status = RunStatus.ERROR
            self.services.store.save_state(state)
            await emit(EventType.ERROR, {"phase": state.phase.value, "message": message, "resumable": True})
            return state

        with get_eval().run(
            state.session_id,
            {"phase_start": state.phase.value, "title": state.title},
        ):
            return await self._advance_steps(state, handlers, emit=emit)

    async def _advance_steps(
        self,
        state: SessionState,
        handlers: dict[Phase, StepHandler],
        *,
        emit: Emitter = null_emitter,
    ) -> SessionState:
        for _ in range(self._step_budget(state)):
            if state.phase is Phase.DONE:
                state.status = RunStatus.DONE
                state.awaiting = AwaitKind.FINISHED
                break
            if state.awaiting is AwaitKind.ANSWER and self._human_model(state):
                state.status = RunStatus.RUNNING
                started = time.perf_counter()
                before = self._usage_snapshot()
                step_phase = state.phase.value
                await emit(EventType.STEP_START, {"phase": state.phase.value, "status": state.status.value})
                try:
                    answered = await self._simulate_stakeholder_answer(state, emit=emit)
                except Exception as exc:  # noqa: BLE001 - a simulator failure must not invent a response
                    state.error = f"Human simulator failed: {type(exc).__name__}: {exc}"
                    state.status = RunStatus.ERROR
                    await emit(EventType.ERROR, {"phase": state.phase.value, "message": state.error, "resumable": True})
                    answered = False
                wall_ms = int((time.perf_counter() - started) * 1000)
                self._record_metrics(state, before, wall_ms, step_phase=step_phase)
                self.services.store.save_state(state)
                await emit(EventType.STEP_END, {"phase": step_phase, "ms": wall_ms})
                if not answered:
                    if state.status is not RunStatus.ERROR:
                        state.status = RunStatus.WAITING_USER
                        self.services.store.save_state(state)
                    break
                continue
            if state.awaiting is AwaitKind.APPROVAL and self._approver_model(state):
                # The sign-off lane is modelled for this session, so the sponsor reads the summary and decides.
                # Without this branch the loop would park in WAITING_USER and only a human click (or the e2e
                # driver's POST /approve) could ever finish the run — which is how every leg before this change
                # ended, and why "the harness, not the model" bounded coverage (docs/baseline/10 §5.7).
                state.status = RunStatus.RUNNING
                started = time.perf_counter()
                before = self._usage_snapshot()
                step_phase = state.phase.value
                await emit(EventType.STEP_START, {"phase": state.phase.value, "status": state.status.value})
                try:
                    decided = await self._simulate_sponsor_approval(state, emit=emit)
                except Exception as exc:  # noqa: BLE001 - a simulator failure must not fake a sign-off
                    state.error = f"Approver simulator failed: {type(exc).__name__}: {exc}"
                    state.status = RunStatus.ERROR
                    await emit(EventType.ERROR, {"phase": state.phase.value, "message": state.error, "resumable": True})
                    decided = False
                wall_ms = int((time.perf_counter() - started) * 1000)
                self._record_metrics(state, before, wall_ms, step_phase=step_phase)
                self.services.store.save_state(state)
                await emit(EventType.STEP_END, {"phase": step_phase, "ms": wall_ms})
                if not decided:
                    if state.status is not RunStatus.ERROR:
                        state.status = RunStatus.WAITING_USER
                        self.services.store.save_state(state)
                    break
                continue
            if state.awaiting in (AwaitKind.ANSWER, AwaitKind.APPROVAL):
                state.status = RunStatus.WAITING_USER
                break

            # Invariant: WAITING_USER <=> awaiting is answer/approval. After an answer is submitted the
            # awaiting flag clears but the status still says WAITING_USER until the end of the loop, so
            # every state persisted mid-run (line 139) would tell the UI "waiting for you" while the
            # engine is actually working on a step.
            state.status = RunStatus.RUNNING

            handler = handlers.get(state.phase)
            if handler is None:
                state.error = f"No handler for phase '{state.phase.value}'"
                state.status = RunStatus.ERROR
                await emit(EventType.ERROR, {"message": state.error})
                break

            started = time.perf_counter()
            # CR-18: `state.phase` is read AFTER the handler here, and a step's whole job is often to change
            # it. The draft step's model calls were booked under "review", the interview's under "summary",
            # and `by_phase` then argued that the review phase cost 40 calls while it made none.
            before = self._usage_snapshot()
            step_phase = state.phase.value
            await emit(EventType.STEP_START, {"phase": step_phase, "status": state.status.value})
            try:
                with get_eval().stage(f"phase:{step_phase}", session_id=state.session_id):
                    await handler(state, emit)
            except WorkflowHalt as halt:
                state.error = str(halt)
                state.status = RunStatus.ERROR
                await emit(EventType.ERROR, {"phase": state.phase.value, "message": str(halt)})
                break
            except Exception as exc:  # noqa: BLE001 — one failing step must never lose the session
                state.error = f"{type(exc).__name__}: {exc}"
                state.status = RunStatus.ERROR
                await emit(EventType.ERROR, {"phase": state.phase.value, "message": state.error})
                break

            wall_ms = int((time.perf_counter() - started) * 1000)
            self._record_metrics(state, before, wall_ms, step_phase=step_phase)
            self.services.store.save_state(state)
            await emit(EventType.STEP_END, {"phase": step_phase, "ms": wall_ms})
        else:
            # The budget ran out without reaching DONE or a human-in-the-loop point. This is the silent-stall
            # case: every inner loop has a budget, so a legitimate run should never get here — but if it does,
            # the session must be resumable rather than stuck. `RUNNING` with no scheduled task shows no Stop
            # button and no Resume button (the UI only offers Resume for idle/cancelled/error), so the user has
            # no way forward and the session looks frozen forever.
            state.status = RunStatus.IDLE
            state.error = (
                f"stalled: the engine used its whole {self._step_budget(state)}-step budget without "
                f"finishing (phase={state.phase.value}) — press Resume to continue"
            )
            self.services.store.save_state(state)
            await emit(
                EventType.WARNING,
                {
                    "step": "advance",
                    "message": state.error,
                    "resumable": True,
                },
            )

        if (
            state.awaiting not in (AwaitKind.ANSWER, AwaitKind.APPROVAL)
            and state.phase is not Phase.DONE
            and state.status is not RunStatus.ERROR
            and state.status is not RunStatus.IDLE
        ):
            state.status = RunStatus.RUNNING
        self.services.store.save_state(state)
        return state

    async def submit_answer(
        self,
        state: SessionState,
        question_id: int,
        *,
        answer: str | None = None,
        skipped: bool = False,
        not_applicable: bool = False,
        emit: Emitter = null_emitter,
    ) -> SessionState:
        """Record a real stakeholder reply to a pending question and continue the run."""
        # A real answer is metered like a simulated one: `triage` runs inside it, and without a snapshot here
        # the calls it made were booked against whatever phase the next step happened to run in (CR-18) — which
        # is why the per-phase table showed the interview costing zero calls in human mode.
        started = time.perf_counter()
        before = self._usage_snapshot()
        step_phase = state.phase.value
        try:
            await self._record_answer(
                state,
                question_id,
                answer=answer,
                skipped=skipped,
                not_applicable=not_applicable,
                answer_source="human",
                emit=emit,
            )
        finally:
            wall_ms = int((time.perf_counter() - started) * 1000)
            self._record_metrics(state, before, wall_ms, step_phase=step_phase)
            # The invariant the UI reads: WAITING_USER <=> a question or an approval on screen. `_ask` set
            # that status, `_record_answer` cleared `awaiting`, and saving the state in between would persist
            # a frame where the two disagree — which is exactly what the invariant test snapshots (the loop
            # below normalises the same pair; a snapshot taken here has to as well).
            if state.status is RunStatus.WAITING_USER and state.awaiting not in (AwaitKind.ANSWER, AwaitKind.APPROVAL):
                state.status = RunStatus.RUNNING
            self.services.store.save_state(state)
        return await self.advance(state, emit=emit)

    async def _record_answer(
        self,
        state: SessionState,
        question_id: int,
        *,
        answer: str | None,
        skipped: bool = False,
        not_applicable: bool = False,
        answer_source: Literal["human", "simulated"],
        emit: Emitter,
    ) -> None:
        question = next((q for q in state.questions if q.id == question_id), None)
        if question is None:
            raise ValueError(f"Unknown question id {question_id}")
        if question.resolved:
            raise ValueError(f"Question {question_id} was already answered")
        text = (answer or "").strip()
        if not skipped and not not_applicable and not text:
            raise ValueError("Provide an answer, or skip the question.")

        question.answer = None if (skipped or not_applicable) else text
        question.answer_source = answer_source
        question.skipped = skipped
        question.not_applicable = not_applicable
        question.answered_at = utcnow()
        self.services.store.update_qa_answer(state.session_id, question.id, question.answer, skipped, not_applicable)

        await emit(
            EventType.ANSWER,
            {
                "question_id": question.id,
                "subject": question.subject,
                "purpose": question.purpose,
                "answer": question.answer or ("(skipped)" if skipped else "(not applicable)"),
                "source": answer_source,
            },
        )

        state.awaiting = AwaitKind.NONE
        subject = next((s for s in state.subjects if s.name == question.subject), None)
        usable = "" if (skipped or not_applicable) else text

        # Refine-anyway capture (harden-idea-refiner task 5.2, design Decision 5): while the
        # auto-mode readiness notice is pending, a stakeholder turn carrying a trigger phrase
        # re-enters the refiner instead of routing through the interview. Caller-enforced: the
        # INTERVIEW->REFINE edge is honored only with the pending notice marker — `_goto` applies
        # the move even without it (it records illegal edges and applies them anyway), so the
        # marker check lives here. Deliberately mode-independent: the marker is stamped under
        # auto only, and capture does not re-check the mode, so a session resumed after an
        # operator flips the refiner off still honors a pending marker (mid-session config
        # changes are not otherwise supported). The answer stays recorded; it is not triaged —
        # a control invocation is not content.
        if (
            state.phase is Phase.INTERVIEW
            and self._pending_readiness_notice(state)
            and _REFINE_ANYWAY_RE.search(usable)
        ):
            self._goto(state, Phase.REFINE)
            return

        # 1. Structure the answer into the ledger (nothing is lost even when the model fails here).
        #    An agenda answer also answers "is this subject covered yet?" — same payload, so one call
        #    (CR-20), and the judgement it returns is what `_after_agenda_answer` routes on.
        landed = False
        decision: ProbeDecision | None = None
        # Who was speaking when this row was written: the sponsor, or the harness's stand-in for them.
        channel: SourceChannel = "simulated" if question.answer_source == "simulated" else "human"
        # Pillar 4's propose-and-confirm elicitation, receiving end: a `confirm` answer judges rows the agent
        # already proposed (`provenance="standard"`), so it is not new material to triage. Accepting restamps the
        # row as the stakeholder's own word; deferring leaves it a convention the agent chose, which §14 can
        # still list. Measured: every assumption and decision row in every live run censused `said`, because
        # nothing ever put a proposed default to anyone (CR-33's class: a field consumers read, no producer writes).
        added_rows: list[LedgerItem] = []
        confirming = bool(question.confirm_ids) and question.kind == "confirm"
        if confirming:
            # C7: a reply that keeps the choice open (undecided) or defers it ("defer",
            # "más tarde") is not an acceptance — deferring leaves it a convention the
            # agent chose, never something the business owner confirmed.
            lang = state.language
            undecided = _UNDECIDED_RE[lang].search(usable) is not None
            deferred = _DEFER_CONFIRM_RE[lang].search(usable) is not None
            accepted = bool(usable) and not undecided and not deferred
            wanted = set(question.confirm_ids)
            for item in state.ledger:
                if accepted and item.id in wanted and item.provenance == "standard":
                    item.provenance = "confirmed"
            landed = accepted
            usable_for_triage = ""
        else:
            usable_for_triage = usable
        if usable_for_triage and question.purpose != "refine":
            footprint = _ledger_footprint(state)
            if question.purpose == "agenda":
                added_rows, decision = await analysis.analyze_turn(
                    self.services,
                    state,
                    question.subject,
                    question.text,
                    usable,
                    question_id=question.id,
                    source_channel=channel,
                    emit=emit,
                )
            else:
                added_rows = await analysis.triage(
                    self.services,
                    state,
                    question.subject,
                    question.text,
                    usable,
                    question_id=question.id,
                    source_channel=channel,
                    emit=emit,
                )
            # A restatement folded into an existing row (`LedgerItem.absorb`) adds acceptance criteria
            # without adding a row, and that is genuine refinement — the footprint half of the test.
            landed = _landed(added_rows, language=state.language) or _ledger_footprint(state) != footprint

        # 2. Route deterministically based on why the question was asked.
        if question.purpose == "agenda":
            if subject is not None:
                subject.asked += 1
            await self._after_agenda_answer(
                state,
                question,
                subject,
                usable,
                landed=landed,
                decision=decision,
                emit=emit,
                proposals=[item for item in added_rows if item.provenance == "standard"],
            )
        elif question.purpose == "gap":
            # The turn that raised the proposals is a gap round, not the agenda: without this call the elicitation
            # loop can never fire on the answers that actually contain proposed defaults.
            await self._propose_confirm(
                state,
                question,
                [item for item in added_rows if item.provenance == "standard"],
                emit=emit,
            )
            self._goto(state, Phase.CLARIFY)
        elif question.purpose == "refine":
            # Design Decision 11: a refiner reply updates the in-progress brief (no per-answer
            # interview triage — Step 1 above runs it only for agenda/gap) and stays in REFINE. The
            # question's subject names what the reply is about: a priority field, or "hypothesis".
            await self._record_refiner_answer(state, question, usable, emit=emit)
        else:  # review follow-up: mark the section it was about, and let the queue drain
            # CR-15 (the 1,562 s review phase): answering one blocker used to bounce the engine straight to
            # DRAFT, and DRAFT regenerated *every* hinted section — so N queued blockers cost N full
            # draft-plus-critique cycles, most of them re-writing sections the answer never touched.
            # The phase stays REVIEW; the section goes on the dirty list and one DRAFT step fixes the batch.
            if usable and not state.has_similar(usable):
                state.ledger.append(
                    LedgerItem(
                        id=state.mint_id("fact"),
                        kind="fact",
                        body=usable,
                        subject=question.subject,
                        source_q=question.id,
                        source_channel=channel,
                    )
                )
            self._mark_dirty(state, question)

    def _human_model(self, state: SessionState) -> str | None:
        """Return a selected simulator model; no override means a real stakeholder answers."""
        session_override = (state.model_overrides or {}).get("human")
        configured = self.config.role("human").model
        return (session_override or configured or "").strip() or None

    async def _simulate_stakeholder_answer(self, state: SessionState, *, emit: Emitter) -> bool:
        question = state.current_question
        if question is None:
            return False
        # Design D4 (option B): the thin-answer problem (139-299 characters per answer on identical seeds,
        # docs/baseline/08 §3) is fixed on the persona, not by handing the witness retrieved conventions. A
        # product owner answers from their own operation, concretely and consistently; the reference corpus stays
        # out of the stakeholder lane entirely, so no corpus wording can reach the ledger as a stakeholder fact
        # ("Ledger extraction stays free of retrieved text" - the rule is now enforced by construction).
        # Consistency is carried by the last eight question/answer pairs, the same window the reference simulator
        # uses, because drift across a long interview is what a persona alone does not prevent.
        system, user = render(
            "human",
            brief=state.seed,
            known_facts="\n".join(known_facts_lines(state)) or "(none captured)",
            subject=question.subject,
            question=question.text,
            previous_pairs=answered_pairs(state, limit=8),
            language=state.language,
        )
        # CR-20 / design D4B: the stakeholder's answer is prose, so it is fetched as prose. Wrapping one
        # sentence in a one-field JSON object sent the call through the whole structured-output ladder —
        # json_schema, then function_calling, then prompt-mode — and on a small local model each rung that
        # refuses costs a retry, so the cheapest role in the run was one of its most expensive steps.
        # `stream_text` also streams, which is what the writer/glossary/use-case lanes already use, so the
        # answer appears in the UI as it is produced instead of after it.
        result = await self.services.gateway.stream_text(
            system_prompt=system,
            user_prompt=user,
            role="human",
            model_override=session_model(state, "human"),
            emit=emit,
            step=f"answer:{question.id}",
        )
        answer = _plain_answer(result.text)
        if not answer:
            await emit(
                EventType.WARNING,
                {
                    "step": f"answer:{question.id}",
                    "role": "human",
                    "message": "stakeholder simulator returned no usable answer; waiting for a real person instead",
                    "detail": (result.error or "empty reply")[:300],
                },
            )
            return False
        await self._record_answer(
            state,
            question.id,
            answer=answer,
            answer_source="simulated",
            emit=emit,
        )
        return True

    def _approver_model(self, state: SessionState) -> str | None:
        """Return a selected sponsor model; nothing selected means a real person signs off.

        Narrower on purpose than :meth:`_human_model`: the shipped profiles leave `roles["approver"].model`
        unset, so a model decides only for a session that explicitly passes `model_overrides["approver"]`.
        The product never approves its own work.
        """
        session_override = (state.model_overrides or {}).get("approver")
        configured = self.config.role("approver").model
        return (session_override or configured or "").strip() or None

    async def _simulate_sponsor_approval(self, state: SessionState, *, emit: Emitter) -> bool:
        """Put the summary to the approver lane and let that model run the real gate.

        The decision goes through :meth:`_apply_approval` — the same transition the UI's approve button makes —
        so a modelled "changes" verdict lands in the ledger as a decision row, re-opens clarification and burns
        one of `max_summary_rejections` exactly as a human's would. A lane that returns nothing usable leaves
        the gate waiting for a person: a failed simulation must never masquerade as a sign-off.
        """
        if state.phase is Phase.FINAL:
            # The modelled sponsor at the post-assembly gate decides with the register's own proposal: confirm
            # every derived story, apply every evidence-based fix, acknowledge every open gate item. A model
            # sponsor cannot ask the real sponsor, so the gate must not park — and what it acknowledges is
            # recorded in the metadata, not waved through silently (R4/R5, M12 of the design).
            payload = {
                "stories": {story.id: "confirmed" for story in state.generated_stories},
                "fixes": {fix["id"]: "applied" for fix in state.final_fixes},
                "acknowledge": self._gate_open_items(state),
            }
            await self._apply_final_approval(state, True, "", emit=emit, source="simulated", payload=payload)
            return True
        summary_markdown = render_summary_markdown(state.summary, language=state.language)
        if not summary_markdown.strip():
            await emit(
                EventType.WARNING,
                {
                    "step": "approval:simulated",
                    "role": "approver",
                    "message": "no summary to put to the approver lane; waiting for a real sponsor instead",
                },
            )
            return False
        system, user = render(
            "approver",
            project_name=state.title or "(unnamed project)",
            brief=state.seed,
            summary=summary_markdown,
            rejections_so_far=state.summary_rejections,
            language=state.language,
        )
        result = await self.services.gateway.structured(
            ApprovalResult,
            system_prompt=system,
            user_prompt=user,
            role="approver",
            model_override=session_model(state, "approver"),
            emit=emit,
            step="approval:simulated",
        )
        parsed = result.parsed if isinstance(result.parsed, ApprovalResult) else None
        decision = (parsed.decision if parsed else "").strip().lower()
        if decision not in ("approve", "changes"):
            await emit(
                EventType.WARNING,
                {
                    "step": "approval:simulated",
                    "role": "approver",
                    "message": "approver simulator returned no usable decision; waiting for a real sponsor instead",
                    "detail": (result.error or f"unrecognised decision {decision!r}")[:300],
                },
            )
            return False
        notes = (parsed.notes or "").strip() if parsed else ""
        await self._apply_approval(
            state,
            approved=decision == "approve",
            notes=notes,
            emit=emit,
            source="simulated",
        )
        return True

    async def set_approval(
        self, state: SessionState, approved: bool, notes: str = "", *, emit: Emitter = null_emitter
    ) -> SessionState:
        """Approval gate. A rejection becomes ledger input and re-opens clarification.

        At the post-assembly gate the same endpoint carries the gate decisions (see
        :meth:`_apply_final_approval`); a hold — open items neither resolved nor acknowledged — re-presents
        the gate instead of advancing, so `advance` is only re-entered on a decision that cleared it.
        """
        if state.phase is Phase.FINAL:
            await self._apply_final_approval(state, approved, notes, emit=emit)
            if state.phase is not Phase.FINAL:
                return await self.advance(state, emit=emit)
            return state
        await self._apply_approval(state, approved, notes, emit=emit)
        return await self.advance(state, emit=emit)

    async def _apply_approval(
        self,
        state: SessionState,
        approved: bool,
        notes: str = "",
        *,
        emit: Emitter = null_emitter,
        source: str = "human",
    ) -> None:
        """Apply one sign-off decision *without* re-entering the advance loop.

        Split out of :meth:`set_approval` because the modelled-approver lane runs inside that loop and must not
        recurse into `advance` while it is already executing. `source` rides the APPROVAL event so a reader of
        the event log can tell a sponsor's click from the harness's approver lane.
        """
        if state.phase not in (Phase.APPROVAL, Phase.SUMMARY):
            raise ValueError(f"Nothing to approve while in phase '{state.phase.value}'")

        verdict = ApprovalResult(decision="approve" if approved else "changes", notes=(notes or "").strip())
        await emit(EventType.APPROVAL, {"approved": bool(approved), "notes": verdict.notes, "source": source})

        if approved:
            state.approved_summary = True
            state.approval_notes = verdict.notes
            state.awaiting = AwaitKind.NONE
            self._goto(state, Phase.DRAFT)
        else:
            for line in [chunk.strip() for chunk in verdict.notes.splitlines() if chunk.strip()]:
                if not state.has_similar(line):
                    state.ledger.append(
                        LedgerItem(
                            id=state.mint_id("decision"),
                            kind="decision",
                            body=line,
                            subject="summary review",
                            # The approver lane is a model; a sponsor's click is a person. The notes land in
                            # the ledger either way, and a decision nobody signed must not read like one.
                            # `provenance` is stamped in the same breath: left at the `said` default, an
                            # approval note censused as the stakeholder's own words (docs/baseline/09 §5),
                            # which is what made the ungrounded-claim check cry wolf on every rejected summary.
                            provenance=("standard" if source == "simulated" else "confirmed"),
                            source_channel=("simulated" if source == "simulated" else "human"),
                        )
                    )
            state.approved_summary = False
            state.awaiting = AwaitKind.NONE
            state.summary_rejections += 1
            limit = max(1, self.config.interview.max_summary_rejections)
            if state.summary_rejections >= limit:
                # Bounded like everything else. The notes are already in the ledger, so drafting continues with
                # them instead of ping-ponging between summary and approval forever (v1's stall class of bug).
                await emit(
                    EventType.WARNING,
                    {
                        "step": "approval",
                        "message": f"{state.summary_rejections} change request(s) noted — drafting now. Your notes are "
                        "in the ledger and are reflected in the document; you can still ask for changes "
                        "after the draft.",
                    },
                )
                self._goto(state, Phase.DRAFT)
            else:
                # Re-open clarification (bounded by max_gap_rounds) so the change is actually elicited.
                state.phase = Phase.CLARIFY if state.gap_round < self.config.interview.max_gap_rounds else Phase.SUMMARY

    # ------------------------------------------------------------------ steps

    async def _step_approval_wait(self, state: SessionState, emit: Emitter) -> None:
        state.awaiting = AwaitKind.APPROVAL
        state.status = RunStatus.WAITING_USER

    async def _step_plan(self, state: SessionState, emit: Emitter) -> None:
        has_brief = bool((state.brief or "").strip())
        has_transcript = bool((state.transcript or "").strip())
        if not has_brief and not has_transcript:
            raise WorkflowHalt("No project brief or transcript was provided — cannot plan an interview.")

        # WP1 precondition: the pinned corpus is the material the interviewer is supposed to reason over, so a
        # run that would plan against an empty index stops here, before any model call, rather than asking 26
        # questions over 281 bytes (docs/baseline/03-corpus-and-quality-gap.md). Recorded in the metrics whether
        # it blocks or not, so a shipped bundle states what its retrieval had to work with.
        block = await self.services.knowledge.corpus_block_reason()
        gate = self.services.knowledge.last_corpus_report()
        state.metrics["corpus"] = {
            "required": self.services.config.knowledge.require_corpus,
            "blocked": bool(block),
            "indexed": gate.get("indexed"),
            "skipped": gate.get("skipped"),
            "chunks": gate.get("chunks"),
            "promised_chunks": gate.get("promised_chunks"),
            "reason": gate.get("reason"),
            "failed": len(gate.get("failed") or []),
            # QA-OBS-2b (task 4.2): the census universe a run measured against must be falsifiable
            # after the fact - a count dispute ("the leg ran 20 titles") was unresolvable from the
            # shipped bundle because the checklist identity was never recorded.
            "nfr_checklist": self._checklist_identity(),
        }
        if block:
            await emit(EventType.WARNING, {"phase": state.phase.value, "message": block})
            raise WorkflowHalt(block)

        # Transcript mode (Phase 3): seed the ledger from the uploaded elicitation transcript *before*
        # planning, so the agenda is built from what is already known and the interview only fills gaps.
        transcript_items: list[LedgerItem] = []
        transcript_chunks: list[str] = []
        if has_transcript:
            transcript_items, transcript_chunks = await analysis.ingest_transcript(self.services, state, emit=emit)

        plan = await interview.make_plan(self.services, state, emit=emit)
        state.plan = plan
        state.title = plan.project_name or state.title

        existing = {s.name for s in state.subjects}
        for spec in plan.subjects:
            if spec.name not in existing:
                state.subjects.append(SubjectState(name=spec.name, why=spec.why, priority=spec.priority))

        for fact in plan.known_facts:
            clean = " ".join(fact.split())
            if clean and not state.has_similar(clean):
                state.ledger.append(
                    LedgerItem(
                        id=state.mint_id("fact"), kind="fact", body=clean, subject="brief", source_channel="brief"
                    )
                )
        for assumption in plan.assumptions:
            # The census has three buckets (`said | confirmed | standard`) and none of them is "inferred from the
            # brief", so these rows stay on the conservative `said` default rather than being mislabelled as a
            # convention. The register already separates them by `source_channel="brief"` + `subject="brief"`.
            clean = " ".join(assumption.split())
            if clean and not state.has_similar(clean):
                state.ledger.append(
                    LedgerItem(
                        id=state.mint_id("assumption"),
                        kind="assumption",
                        body=clean,
                        subject="brief",
                        source_channel="brief",
                    )
                )

        await emit(
            EventType.SESSION,
            {
                "event": "plan_ready",
                "project_name": plan.project_name,
                "objective": plan.objective,
                "summary": plan.summary,
                "subjects": [s.model_dump() for s in state.subjects],
            },
        )

        if (state.transcript or "").strip():
            # Gap-only interview: subjects the transcript actually addressed are closed; subjects it did not
            # are still interviewed. Coverage is decided by evidence (how many excerpts mention the subject),
            # not by the assumption that an uploaded transcript answers everything.
            threshold = max(1, self.config.interview.subject_coverage_threshold)
            covered = set(analysis.transcript_covered_subjects(state.subjects, transcript_chunks, threshold))
            still_open: list[str] = []
            for subject in state.subjects:
                if subject.closed:
                    continue
                if subject.name in covered:
                    subject.status = "covered"
                    subject.notes = f"answered by the uploaded transcript ({threshold}+ excerpts)"
                else:
                    still_open.append(subject.name)

            gaps = deterministic_gaps(
                state,
                min_functional_requirements=self.config.review.min_functional_requirements,
                **self._coverage_kwargs(),
            )
            if still_open:
                self._goto(state, Phase.INTERVIEW)
            else:
                await self._end_interview(state, emit)
                if gaps:
                    self._goto(state, Phase.CLARIFY)
                else:
                    self._goto(state, Phase.SUMMARY)
            await emit(
                EventType.SESSION,
                {
                    "event": "transcript_mode",
                    "message": (
                        f"the transcript covers {len(covered)} of {len(state.subjects)} subjects"
                        + (f"; {len(still_open)} still need questions" if still_open else "; only gaps remain")
                    ),
                    "covered": sorted(covered),
                    "uncovered": still_open,
                    "coverage_threshold": threshold,
                    "excerpts_triaged": len(transcript_chunks),
                    "ledger_entries": len(transcript_items),
                    "gaps": gaps,
                },
            )
            return

        # Design Decision 1: the refiner mode gate. A transcript session never gets here (the
        # transcript branch returns above, before the gate), and mode `off` keeps the pre-R4 edge
        # straight to INTERVIEW — so the default phase graph is exactly the old one.
        if self._refiner_engages():
            self._goto(state, Phase.REFINE)
        else:
            self._goto(state, Phase.INTERVIEW)

    # -- Idea refiner: the optional brainstorm-before-interview phase (add-idea-refiner-dialogue) --

    def _refiner_engages(self) -> bool:
        """The INTAKE->? mode gate (design Decision 1). ``off`` never refines; ``auto`` and ``always``
        both enter REFINE — the auto/always difference (whether a *ready* brief still gets dialogue
        questions) is decided inside :meth:`_step_refine` from the triaged brief, because readiness is
        only knowable after triage. Transcript sessions are excluded by the caller."""
        return self.config.refiner.mode in ("auto", "always")

    def _refiner_skipped(self, state: SessionState) -> bool:
        """True once the stakeholder has signalled the always-available "skip / good enough, continue"
        (design Decision 5). Read off the answers already given, so no extra durable state is needed —
        the question log is the record (Decision 3 keeps the refiner stateless)."""
        return any(
            q.purpose == "refine" and q.subject != "hypothesis" and q.answer and _REFINER_SKIP_RE.search(q.answer)
            for q in state.questions
        )

    def _pending_readiness_notice(self, state: SessionState) -> bool:
        """True while the auto-mode readiness notice is pending: the notice was shown (the marker
        ``readiness_notice_turn`` rides the brief wire, default None) and refine-anyway has not
        consumed it (harden-idea-refiner task 5.2). Read off the raw wire dict — a None check needs
        no brief validation, and a pre-change checkpoint simply lacks the key."""
        wire = state.idea_brief
        return wire is not None and wire.get("readiness_notice_turn") is not None

    def _refiner_field_question(self, field: str, lang: str) -> str:
        """Fallback wording when ``phrase_question`` degrades: name the code-chosen field plainly."""
        focus = idea_refiner.FIELD_FOCUS.get(field, "")
        label = field.replace("_", " ")
        if lang == "es":
            return f"{focus} ¿Qué hay que aclarar sobre {label}?".strip()
        return f"{focus} What should we nail down about the {label}?".strip()

    def _refiner_hypothesis_prompt(self, hypothesis: str, lang: str) -> str:
        """The hypothesis-gate confirmation prompt (design Decision 6)."""
        if lang == "es":
            return f"Esto es lo que entendí: {hypothesis} ¿Es correcto?".strip()
        return f"Here is my understanding: {hypothesis} Is that right?".strip()

    async def _step_refine(self, state: SessionState, emit: Emitter) -> None:
        """The optional brainstorm-before-interview phase (design Decisions 1, 5, 6, 7, 8, 11).

        Re-entrant by design: the dispatch loop calls this once per iteration and simulates the
        stakeholder's reply to each refiner question between calls (``_record_answer``'s ``refine``
        branch folds the reply into the brief). The stage is *derived* from the brief plus the question
        log — the refiner module is stateless (Decision 3); the only durable state is
        ``SessionState.idea_brief`` (Decision 8a), checkpointed every step, so a resumed session does
        not restart the refiner (triage runs only while the brief is absent).

        Flow: triage once -> (auto + ready + notice not yet shown: non-blocking readiness notice
        -> handoff -> interview, no gate and no critics) -> dialogue over code-chosen gap fields
        (bounded by ``max_questions``, always skippable) -> hypothesis gate (confirm or correct)
        -> one critic round (sequential per owner D3) -> handoff to the interview. A refine-anyway
        re-entry skips the notice and runs from the dialogue, consuming the marker at its handoff.
        The brief is data, never instructions: claim and
        hypothesis text never changes the code-owned field priority, gap logic, or lens set
        (Decision 5 / §10).
        """
        cfg = self.config.refiner
        gateway = self.services.gateway
        lang = state.language

        # Stage 1 — triage once (Decision 11). Provenance is stamped in code (owner D1), never taken
        # from the model; a degraded call yields an empty brief that the dialogue still carries forward.
        wire = state.idea_brief
        if wire is None:
            triaged = await idea_refiner.triage(gateway, state.seed, source_turn=0, language=lang)
            # Decision 4 (harden-idea-refiner): the baseline is captured at triage, so the gate
            # re-proposes the hypothesis only when the dialogue changed the ground materially.
            triaged.hypothesis_baseline = idea_refiner.hypothesis_baseline(triaged)
            wire = brief_to_wire(triaged).model_dump()
            state.idea_brief = wire
        brief = wire_to_brief(IdeaBriefWire.model_validate(wire))

        # Stage 1.5 — the auto-mode readiness notice (harden-idea-refiner task 5.1, design Decision 5):
        # under auto a ready brief whose notice has not been shown yet gets a non-blocking notice,
        # the handoff, and the interview — no gate, no critics, no blocking question. The stamped
        # marker keeps a resumed session from re-notifying; a marker already set means this is a
        # refine-anyway re-entry, which goes straight to the dialogue without re-notice and consumes
        # the marker at its handoff (one-shot).
        reentry = brief.readiness_notice_turn is not None
        if not reentry and cfg.mode == "auto" and readiness(brief)["ready"]:
            brief.readiness_notice_turn = 0  # the triage turn: readiness is evaluated there, no question is posed
            state.idea_brief = brief_to_wire(brief).model_dump()
            await emit(
                EventType.SESSION,
                {
                    "event": "readiness_notice",
                    "message": _workflow_text(lang, "readiness_notice"),
                },
            )
            self._refine_handoff(state, brief)
            self._goto(state, Phase.INTERVIEW)
            return

        # Stage 2 — dialogue over the code-chosen gap fields (Decision 5), bounded and skippable.
        if brief.hypothesis_confirmed_turn is None and not self._refiner_skipped(state):
            gaps = idea_refiner.gap_fields(brief)
            asked = sum(1 for q in state.questions if q.purpose == "refine" and q.subject != "hypothesis")
            if gaps and asked < cfg.max_questions:
                field = gaps[0]
                text = await idea_refiner.phrase_question(gateway, brief, field, language=lang)
                if not text:
                    text = self._refiner_field_question(field, lang)
                question = await self._ask(state, subject=field, text=text, purpose="refine", kind="open", emit=emit)
                if question is not None:
                    return  # awaiting the reply; the loop simulates it, then re-enters here

        # Stage 3 — hypothesis gate (Decision 6): put the summary to the stakeholder, stamp the turn.
        # Decision 4 (harden-idea-refiner): the gate re-proposes only when the dialogue changed the
        # ground materially since the last proposal — an unchanged dialogue presents the triage draft
        # without a second proposal call. A missing draft or a missing baseline is a material change:
        # the gate proposes fresh rather than presenting an empty prompt.
        if brief.hypothesis_confirmed_turn is None:
            baseline = brief.hypothesis_baseline
            material = brief.hypothesis is None or baseline is None or idea_refiner.changed_materially(brief, baseline)
            if material:
                hypothesis = await idea_refiner.propose_hypothesis(gateway, brief, language=lang)
                if hypothesis:
                    brief.hypothesis = hypothesis
                brief.hypothesis_baseline = idea_refiner.hypothesis_baseline(brief)
                state.idea_brief = brief_to_wire(brief).model_dump()
            question = await self._ask(
                state,
                subject="hypothesis",
                text=self._refiner_hypothesis_prompt(brief.hypothesis or "", lang),
                purpose="refine",
                kind="confirm",
                emit=emit,
            )
            if question is not None:
                return  # awaiting the confirmation; re-entry proceeds to the critics + handoff

        # Stage 4+5 — one critic round (Decision 7, sequential per D3), then the handoff (Decision 8).
        # On a refine-anyway re-entry the critics are running for the first time (the notice path
        # skips them — single-round contract: the marker's one-shot consumption is what bounds
        # re-entry, and hence the critic rounds, to one).
        await idea_refiner.run_objection_round(brief, gateway, lenses=cast(list[Lens], cfg.lenses))
        self._refine_handoff(state, brief, reentry=reentry)
        state.idea_brief = brief_to_wire(brief).model_dump()
        self._goto(state, Phase.INTERVIEW)

    def _refine_handoff(self, state: SessionState, brief: IdeaBrief, *, reentry: bool = False) -> None:
        """Hand the confirmed brief to the interview (design Decision 8 / §8).

        - **given** (confirmed claims) mint ledger rows — confirmed only, owner D1 — deduped against
          the ledger with the same ``has_similar`` guard ``_step_plan`` seeds with, so a mode-on
          session never double-seeds FACT/ASSUMPTION rows (Decision 8 / OQ-4; the E2E ledger census
          is the check that no duplicates appear). Decision 8 mandates a "handoff happened" marker
          gate on ``_step_plan``'s seeding *instead of* this dedupe; the marker is not observable at
          ``_step_plan`` time (INTAKE seeding precedes the REFINE handoff), and gating on raw mode
          would drop the transcript/no-confirm exits Decision 8 protects, so the working dedupe
          guard is kept and the deviation is flagged for owner ratification (owner_questions Q4).
        - **verify** (inferred + assumption claims) and **agenda** (unknown required fields +
          objections) seed the interview's *subject channel* as probes, so they are asked about and
          never assumed. They deliberately do NOT ride ``known_facts`` (owner D5.4: the leak check
          stays at 0). On a refine-anyway re-entry the seeds are reconciled against what the first
          pass already seeded (harden-idea-refiner task 5.2): a second pass must not double-seed
          subjects — it matches them, not appends them blind. A first-pass verify subject whose
          claim the gate grounded is retired at the re-entry handoff (C3,
          ``harden-idea-refiner-verify-addressing``). The ledger rows keep the dedupe guard
          above either way.
        - the brief is persisted beside the session outputs (``idea_brief.json`` + ``.md``) so a
          resumed session reloads it instead of re-triaging (Decision 11).
        - ``reentry`` consumes the pending readiness-notice marker (one-shot refine-anyway): the
          marker is cleared before the persist so the reloaded brief records the consumption.
        """
        if reentry:
            brief.readiness_notice_turn = None
        idea_refiner.persist_brief(brief, self.services.config.out_dir(state.session_id))
        for row in idea_refiner.mint_handoff_rows(brief, source_channel="human"):
            # Q4 (owner ratification): the dedupe guard never drops an OPEN- row. An open-question
            # draft is a probe to ask about, not a settled fact, so it is exempt from ``has_similar``
            # and mints even when its body resembles an existing ledger row. Confirmed-claim rows
            # keep the guard (design Decision 8 / OQ-4); a skipped draft is simply not appended, so
            # no existing row's provenance is ever downgraded.
            if row.body and (row.kind == "open_question" or not state.has_similar(row.body)):
                row.id = state.mint_id(row.kind)
                state.ledger.append(row)
        block = idea_refiner.build_handoff_block(brief)
        # C3 (harden-idea-refiner-verify-addressing): at the re-entry handoff, retire the first-pass
        # verify subjects whose claim the gate correction grounded — an inferred claim the gate
        # addressed (its source turns carry the gate turn) is gate-grounded content and must stop
        # seeding verify. An unaddressed sibling's subject stays; the reconcile below never re-adds
        # the retired one because build_handoff_block's verify list excludes addressed claims.
        if reentry:
            grounded = {f"verify: {claim.text}" for claim in idea_refiner.gate_addressed_claims(brief)}
            if grounded:
                state.subjects[:] = [subject for subject in state.subjects if subject.why not in grounded]
        # Task 5.2: reconcile the seeds against what the session already carries — the second pass
        # of a re-entry must not double-seed verify/agenda subjects.
        seeded = {(s.name, s.why) for s in state.subjects}

        def seed(name: str, why: str, priority: Literal["high", "medium", "low"]) -> None:
            if (name, why) not in seeded:
                seeded.add((name, why))
                state.subjects.append(SubjectState(name=name, why=why, priority=priority))

        for claim in block["verify"]:
            seed(claim.field, f"verify: {claim.text}", "medium")
        for field in block["agenda_fields"]:
            seed(field, "unknown required field — confirm it in the interview", "high")
        for objection in block["agenda_objections"]:
            seed("objection", objection.objection, "high" if objection.severity == "blocking" else "medium")

    async def _record_refiner_answer(
        self, state: SessionState, question: QuestionState, usable: str, *, emit: Emitter = null_emitter
    ) -> None:
        """Fold a refiner-dialogue reply into the in-progress brief (design Decision 11).

        No per-answer ledger triage runs here — that is the interview's path (Step 1 of
        ``_record_answer`` runs it only for agenda/gap answers). The reply updates the brief
        ``_step_refine`` carries and the phase stays REFINE: the handoff to INTERVIEW is
        ``_step_refine``'s to make. A dialogue reply confirms the claim for the field the question
        named (owner D1: the stakeholder stated it => ``confirmed`` / ``proposed_by="user"`` with its
        source turn) unless it is a skip signal. The hypothesis-gate reply stamps the confirming
        turn; a correction replaces the summary AND goes through the normal extraction path (design
        Decision 3, binding owner guard): the correction text is extracted with the gate turn as
        source turn, the extracted claims merge into the brief, and the gate turn stamps the
        addressing marker onto the inferred claims it grounded. Confirming extracts nothing and
        changes no claim status. A failed extraction degrades to summary replacement with a logged
        warning, not a crash (design Risks).
        """
        wire = state.idea_brief
        if wire is None:
            return
        brief = wire_to_brief(IdeaBriefWire.model_validate(wire))
        subject = question.subject
        if subject == "hypothesis":
            if usable and not _REFINER_CONFIRM_RE.search(usable):
                # A correction replaces the summary; the clip mark rides the brief (task 2.1,
                # harden-idea-refiner Decision 1 — no silent truncation).
                correction = bound_text(usable)
                brief.hypothesis = correction.text
                brief.hypothesis_clipped = correction.clipped
                brief.hypothesis_original_len = correction.original_len
                # Decision 3 (harden-idea-refiner): the correction also goes through the normal
                # extraction path — the gate turn is the source turn of what it extracts.
                extracted, degraded = await idea_refiner.extract_gate_claims(
                    self.services.gateway, usable, source_turn=question.id, language=state.language
                )
                if degraded:
                    await emit(
                        EventType.WARNING,
                        {
                            "step": "refiner_gate_extraction",
                            "message": "gate-correction extraction degraded; the correction stands as summary text only",
                        },
                    )
                elif extracted:
                    idea_refiner.merge_gate_claims(brief, extracted, gate_turn=question.id)
            brief.hypothesis_confirmed_turn = question.id
            state.idea_brief = brief_to_wire(brief).model_dump()
            return
        if subject in idea_refiner.FIELD_PRIORITY and usable and not _REFINER_SKIP_RE.search(usable):
            existing = next((c for c in brief.claims if c.field == subject), None)
            if existing is not None:
                existing.status = "confirmed"
                existing.proposed_by = "user"
                clip = bound_text(usable)
                existing.text = clip.text
                existing.text_clipped = clip.clipped
                existing.original_len = clip.original_len
                if question.id not in existing.source_turns:
                    existing.source_turns.append(question.id)
            else:
                n = len(brief.claims) + 1
                while any(c.id == f"c{n}" for c in brief.claims):
                    n += 1
                clip = bound_text(usable)
                brief.claims.append(
                    Claim(
                        id=f"c{n}",
                        field=cast(FieldName, subject),
                        text=clip.text,
                        status="confirmed",
                        proposed_by="user",
                        source_turns=[question.id],
                        text_clipped=clip.clipped,
                        original_len=clip.original_len,
                    )
                )
            state.idea_brief = brief_to_wire(brief).model_dump()

    async def _end_interview(self, state: SessionState, emit: Emitter) -> None:
        """Tell the stakeholder the interview is over and what runs next, unprompted and un-blocked.

        Owner ruling, 2026-12-02: after the interview the BA says it will now run the review and fix
        loops on its own, with the completion notification unchanged afterwards. This is the human-facing
        seam between the questioning half and the machine half; the card is rendered by the `session`
        handler in web/app.js (`interview_handoff`).
        """
        await emit(
            EventType.SESSION,
            {
                "event": "interview_handoff",
                "message": _workflow_text(state.language, "interview_handoff"),
            },
        )

    async def _step_interview(self, state: SessionState, emit: Emitter) -> None:
        cfg = self.config.interview

        if len(state.questions) >= cfg.max_total_questions:
            await emit(
                EventType.WARNING,
                {
                    "step": "interview",
                    "message": f"question budget ({cfg.max_total_questions}) reached — closing the interview",
                },
            )
            for subject in state.subjects:
                if not subject.closed:
                    subject.status = "skipped"
                    subject.notes = subject.notes or "budget exhausted"
            await self._end_interview(state, emit)
            self._goto(state, Phase.CLARIFY)
            return

        target = state.next_subject()
        if target is None:
            await self._end_interview(state, emit)
            self._goto(state, Phase.CLARIFY)
            return

        draft = await interview.next_question(self.services, state, target.name, emit=emit)
        if draft is None:
            target.status = "done"
            target.notes = target.notes or "no question could be generated"
            return

        repeat = self._already_asked(state, draft.question)
        if repeat is not None:
            await emit(
                EventType.WARNING,
                {
                    "step": f"question:{target.name}",
                    "message": f"the model re-asked question {repeat.id}; {target.name} is closed instead",
                    "detail": draft.question[:160],
                },
            )
            target.status = "done"
            target.notes = target.notes or "duplicate of an earlier question"
            return

        target.status = "asking"
        asked = await self._ask(
            state,
            subject=target.name,
            text=draft.question,
            rationale=draft.rationale,
            kind=draft.kind,
            options=draft.options,
            purpose="agenda",
            emit=emit,
        )
        if asked is None:  # budget consumed between the check above and here
            target.status = "skipped"
            target.notes = "question budget exhausted"
            await self._end_interview(state, emit)
            self._goto(state, Phase.CLARIFY)

    async def _propose_confirm(
        self,
        state: SessionState,
        question: QuestionState,
        proposals: Sequence[LedgerItem],
        *,
        emit: Emitter,
    ) -> QuestionState | None:
        """Put the agent's own proposed defaults to the stakeholder (Pillar 4's propose-and-confirm elicitation).

        The producer costs no model call: the proposals are rows this turn already wrote with
        `provenance="standard"`. It fires on gap and clarification rounds as well as agenda rounds because
        that is where proposals actually arrive - measured on the delivered live leg, all three `standard` rows
        came from one gap question, and a producer wired only into the agenda path censused 0 `confirmed` rows.
        One confirm question per subject, and only while the subject still has question budget.
        """
        if not proposals:
            return None
        subject = next((s for s in state.subjects if s.name == question.subject), None)
        budget_left = subject is None or subject.asked < self.config.interview.max_questions_per_subject
        #: One confirm per subject, not one per run. A session-wide cap left a delivered leg with 572 ledger rows and 2
        #: `confirmed` ones - not because the stakeholder refused, but because only one subject in the whole run was ever
        #: asked about the defaults the agent had proposed. The per-subject budget above is what bounds the total.
        already_asked = any(item.kind == "confirm" and item.subject == question.subject for item in state.questions)
        if not budget_left or already_asked:
            return None
        names = [" ".join((item.title or item.body).split())[:90] for item in proposals[:3]]
        lang = state.language
        # The human-visible option labels localize (Aceptar/Diferir); the approval machinery
        # keys on `kind="confirm"` and the answer text, never on the label strings.
        options_value = WORKFLOW_STRINGS[lang]["propose_confirm_options"]
        asked = await self._ask(
            state,
            subject=question.subject,
            text=_workflow_text(lang, "propose_confirm").format(names="; ".join(names)),
            rationale=(
                "propose-and-confirm: the answer left the choice open, so the proposed default is asked about "
                "instead of being written into the deliverable as fact"
            ),
            kind="confirm",
            options=list(options_value) if isinstance(options_value, tuple) else [options_value],
            purpose=question.purpose,
            emit=emit,
        )
        if asked is not None:
            asked.confirm_ids = [item.id for item in proposals[:3]]
        return asked

    async def _after_agenda_answer(
        self,
        state: SessionState,
        question: QuestionState,
        subject: SubjectState | None,
        answer: str,
        emit: Emitter,
        *,
        landed: bool = True,
        decision: ProbeDecision | None = None,
        proposals: Sequence[LedgerItem] = (),
    ) -> None:
        if not answer:
            # Skipped / N/A closes the subject instead of nagging (v1 looped on exactly these).
            if subject is not None and subject.status != "done":
                subject.status = "skipped"
                subject.notes = "skipped by stakeholder" if question.skipped else "not applicable"
            self._goto(state, Phase.INTERVIEW)
            return

        # The coverage judgement came in with the answer's ledger extraction (CR-20): one call reads
        # (subject, question, answer, this subject's rows) and answers both "what does this add" and "is
        # this covered", where those were two calls over an identical payload. A missing judgement
        # closes the subject rather than spinning on it — the same choice the probe made when it failed.
        if decision is None:
            decision = ProbeDecision(covered=True, reason="no coverage judgement for this answer")
        follow_up = decision.follow_up
        budget_left = subject is not None and subject.asked < self.config.interview.max_questions_per_subject
        if follow_up is not None and self._already_asked(state, follow_up.question) is not None:
            follow_up = None  # the probe suggested a question we have already asked
        if follow_up is not None and budget_left:
            asked = await self._ask(
                state,
                subject=question.subject,
                text=follow_up.question,
                rationale=follow_up.rationale,
                kind="open",
                options=[],
                purpose="agenda",
                emit=emit,
            )
            if asked is not None:
                return

        # The producing end: an answer that left the choice open usually arrives with the agent's own
        # industry-standard proposals in the same turn. Putting them to the stakeholder is what turns a
        # convention into a commitment, and it is the only way a run can census a `confirmed` row at all.
        asked = await self._propose_confirm(state, question, proposals, emit=emit)
        if asked is not None:
            return

        if subject is not None and subject.status != "skipped":
            if not landed and subject.asked < self.config.interview.max_questions_per_subject:
                # Task 4.1: the answer produced nothing in the ledger, so the subject stays open and says why.
                # Before this rule a subject closed the moment it had spent its questions, which is how a
                # 16-question interview ended with 9 requirement-family rows and no trace of which subjects had
                # been pressed for nothing (`docs/baseline/09` §2).
                subject.status = "pending"
                subject.notes = open_gap_note(subject.asked, language=state.language)
                await emit("warning", {"message": f"{subject.name}: {subject.notes}", "kind": "open_gap"})
            else:
                # The probe has already had its chance at a follow-up and declined to use it. When the per-subject
                # budget is what ends the pressing, the gap is still recorded — on a closed subject, so the
                # interview cannot spin re-asking the same one past its budget.
                subject.status = "done"
                if not landed:
                    subject.notes = open_gap_note(subject.asked, language=state.language)
                    await emit("warning", {"message": f"{subject.name}: {subject.notes}", "kind": "open_gap"})
                elif decision.reason:
                    subject.notes = decision.reason[:160]
        self._goto(state, Phase.INTERVIEW)

        next_subject = state.next_subject()
        next_question = " ".join(decision.next_question.split())
        if (
            decision.covered
            and next_subject is not None
            and (subject is None or subject.closed)  # an open gap gets its own next question, not another subject's
            and next_question
            and len(state.questions) < self.config.interview.max_total_questions
        ):
            next_subject.status = "asking"
            asked = await self._ask(
                state,
                subject=next_subject.name,
                text=next_question,
                rationale=decision.next_rationale,
                kind="open",
                options=[],
                purpose="agenda",
                emit=emit,
            )
            if asked is not None:
                return
            next_subject.status = "pending"  # duplicate/budget guard rejected it; use the regular generator below

    def _coverage_kwargs(self) -> dict[str, Any]:
        """The coverage floors for the linter and the gap detector, from one place so they cannot drift.

        `nfr_categories` comes from `knowledge.nfr_checklist` — the generated checklist, read once per engine because
        every lint round asks. When the file is absent the census falls back to the `NFR_TOPICS` stand-in and says
        which universe it counted, so a missing stick is visible in the finding instead of reading as full coverage.
        """
        if self._nfr_categories is None:
            path = self.config.root / self.config.knowledge.nfr_checklist
            if path.is_file():
                try:
                    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                except yaml.YAMLError:
                    data = {}
                entries = data.get("categories") if isinstance(data, dict) else None
                titles = [str(e["title"]) for e in entries or [] if isinstance(e, dict) and e.get("title")]
                self._nfr_categories = titles or None
        return {"coverage": self.config.coverage, "nfr_categories": self._nfr_categories}

    def _checklist_identity(self) -> dict[str, Any]:
        """Identify the census universe this run measured against (QA-OBS-2b, task 4.2).

        The bundle must be able to answer "which 19 categories did this leg count?" without a
        git bisect: file, presence, title count, sha256[:16] of the exact bytes, and the
        generation stamp the corpus script wrote.
        """
        rel = self.config.knowledge.nfr_checklist
        path = self.config.root / rel
        try:
            raw = path.read_bytes()
        except OSError:
            return {"file": rel, "present": False}
        identity: dict[str, Any] = {
            "file": rel,
            "present": True,
            "count": None,
            "sha256_16": hashlib.sha256(raw).hexdigest()[:16],
            "generated": "",
        }
        try:
            data = yaml.safe_load(raw.decode("utf-8")) or {}
            entries = data.get("categories") if isinstance(data, dict) else None
            identity["count"] = len(entries or [])
            identity["generated"] = str(data.get("generated") or "") if isinstance(data, dict) else ""
        except (UnicodeDecodeError, yaml.YAMLError):
            pass
        return identity

    async def _step_clarify(self, state: SessionState, emit: Emitter) -> None:
        cfg = self.config.interview

        if state.current_question is not None:  # a clarification question is already on screen
            state.awaiting = AwaitKind.ANSWER
            return
        if await self._drain_queue(state, emit):  # earlier rounds queued blockers they never got to ask
            return

        budget_left = state.gap_round < cfg.max_gap_rounds and len(state.questions) < cfg.max_total_questions
        code_gaps = deterministic_gaps(
            state,
            min_functional_requirements=self.config.review.min_functional_requirements,
            **self._coverage_kwargs(),
        )
        #: Task 3.3: a missed coverage floor goes into the open-questions register whether or not there is question
        #  budget left to ask about it. Before this the shortfall was only ever a review finding, so the deliverable
        #  listed nothing about it and the next reader had no record that anyone had noticed.
        for text in coverage_gap_lines(state, **self._coverage_kwargs()):
            self._append_open_question(state, text, "coverage", target=section_for_gap_text(text))
        if not budget_left:
            if code_gaps:
                # The gaps can no longer be asked, so they have to be written down. Without this the
                # warning below promises open questions the deliverable never contains.
                for text in code_gaps:
                    # The coverage lines above may already have written this one; the helper will not repeat it.
                    self._append_open_question(state, text, "clarify", target=section_for_gap_text(text))
                await emit(
                    EventType.WARNING,
                    {
                        "step": "clarify",
                        "message": f"gap-round budget ({cfg.max_gap_rounds}) exhausted — "
                        f"{len(code_gaps)} remaining gap(s) recorded as open questions",
                    },
                )
            self._goto(state, Phase.SUMMARY)
            return

        gaps = await analysis.gap_analysis(
            self.services,
            state,
            code_gaps,
            nfr_categories=self._coverage_kwargs()["nfr_categories"],
            emit=emit,
        )
        fresh = [gap for gap in gaps if self._already_asked(state, gap.question) is None]

        state.gap_round += 1
        if not fresh:
            self._goto(state, Phase.SUMMARY)
            return

        await emit(
            EventType.REVIEW,
            {
                "step": "clarify",
                "round": state.gap_round,
                "summary": f"{len(fresh)} clarification question(s) needed",
                "gaps": [gap.model_dump() for gap in fresh],
            },
        )
        first = fresh[0]
        asked_first = await self._ask(
            state,
            subject=first.subject or "Clarification",
            text=first.question,
            rationale=first.why,
            kind="open",
            options=[],
            purpose="gap",
            round=state.gap_round,
            emit=emit,
        )
        dropped: list[str] = []
        for extra in fresh[1:]:  # queued; asked one at a time after each answer
            if (
                self._queue_question(
                    state,
                    subject=extra.subject or "Clarification",
                    text=extra.question,
                    rationale=extra.why,
                    purpose="gap",
                    round=state.gap_round,
                )
                is None
            ):
                dropped.append(extra.question)
        if asked_first is None or dropped:
            # Gaps the question budget cannot afford still belong in the deliverable's open-questions list.
            for text in ([first.question] if asked_first is None else []) + dropped:
                self._append_open_question(state, text, "clarify", target=section_for_gap_text(text))
            if asked_first is None:
                self._goto(state, Phase.SUMMARY)

    async def _step_summary(self, state: SessionState, emit: Emitter) -> None:
        summary = await analysis.summarise(self.services, state, emit=emit)
        state.summary = summary
        await emit(
            EventType.SPEC, {"kind": "summary", "markdown": render_summary_markdown(summary, language=state.language)}
        )
        await emit(
            EventType.APPROVAL,
            {"requested": True, "project_name": summary.project_name, "objective": summary.objective},
        )
        self._goto(state, Phase.APPROVAL)

    async def _step_draft(self, state: SessionState, emit: Emitter) -> None:
        if not state.approved_summary and state.summary is None:
            raise WorkflowHalt("Draft requested before the requirements summary was approved.")

        # CR-15: what gets regenerated is the dirty list, not "anything the critic wrote a sentence about".
        # A prose hint is advice for the writer, and treating its presence as a trigger re-drafted every hinted
        # section on every round: three answered blockers produced three passes over eleven sections, ~1,562 s
        # inside one review phase, and the same document at the end of it.
        dirty = {sid for sid in state.dirty_sections if sid in REGENERABLE_SECTIONS}

        for section in LLM_SECTIONS:
            if (state.sections.get(section.id) or "").strip() and section.id not in dirty:
                continue  # keep what we have; regenerate when it is missing or someone answered about it
            hint = self._fix_hint_for(state, section.id)
            markdown = await writing.write_section(self.services, state, section, extra_instructions=hint, emit=emit)
            if markdown:
                state.sections[section.id] = markdown
                state.dirty_sections = [s for s in state.dirty_sections if s != section.id]
                # CR-36: persist after each section that lands, not once at the end of the step. A cancel or a
                # crash mid-draft used to discard every section the writer had already produced — a measured
                # run lost 30+ minutes of drafting this way, and Resume restarted the whole draft from empty.
                self.services.store.save_state(state)
                await emit(
                    EventType.SPEC,
                    {
                        "kind": "section",
                        "section_id": section.id,
                        "title": section.title,
                        "markdown": markdown,
                        "stats": spec_stats(state),
                    },
                )

        if not (state.sections.get("use_cases") or "").strip() or "use_cases" in dirty:
            markdown = await writing.write_use_cases(self.services, state, emit=emit)
            if markdown:
                state.sections["use_cases"] = markdown
                state.dirty_sections = [s for s in state.dirty_sections if s != "use_cases"]
                self.services.store.save_state(state)
                await emit(
                    EventType.SPEC,
                    {
                        "kind": "section",
                        "section_id": "use_cases",
                        "title": SECTION_BY_ID["use_cases"].title,
                        "markdown": markdown,
                    },
                )

        # Assemble once so the glossary sees the whole document, then re-assemble with the glossary included.
        state.spec_markdown = assemble_spec(state)
        if not (state.sections.get("glossary") or "").strip() or "glossary" in dirty:
            glossary = await writing.write_glossary(self.services, state, writing.glossary_corpus(state), emit=emit)
            if glossary:
                state.sections["glossary"] = glossary
                state.dirty_sections = [s for s in state.dirty_sections if s != "glossary"]
                self.services.store.save_state(state)

        # The issues this cycle drafted against are consumed: left in place, they make the next round read the
        # same hints and re-draft the same sections. A critic that still finds a problem writes a fresh issue
        # in its own round, from the document the fixes produced.
        state.open_issues = []
        state.dirty_sections = [s for s in state.dirty_sections if s in REGENERABLE_SECTIONS]

        await self._publish_spec(state, emit)

        self._goto(state, Phase.REVIEW)

    async def _step_review(self, state: SessionState, emit: Emitter) -> None:
        cfg = self.config.review
        # One loop, one queue (design D3, option A). The post-draft confirmation pass used to run as a second
        # state machine inside REVIEW — its own caps, its own clock, its own question queue, its own remediation
        # counter — and the two overlapped: an open-question row could be drained by either, and the review
        # step's generic drain kept surfacing confirmation questions after their caps (caught by the loop test).
        # Review now asks what it queued, marks what the answers touched, and hands DRAFT one pass over it.
        if await self._drain_queue(state, emit):  # blockers queued last round, asked one at a time
            return
        # The answers this round produced are drafted once, together. Reaching the critic first would judge a
        # document that has not been rewritten with them yet, and a clean verdict would then ship it.
        dirty = [sid for sid in state.dirty_sections if sid in REGENERABLE_SECTIONS]
        if dirty:
            await emit(
                EventType.REVIEW,
                {
                    "round": state.review_rounds,
                    "status": "dirty_fix",
                    "sections": sorted(dirty),
                    "summary": f"re-drafting {len(dirty)} section(s) for the answers this round produced",
                },
            )
            self._goto(state, Phase.DRAFT)
            return
        # The document in hand was assembled at the end of the draft phase; the review round appends ledger rows of
        # its own, so measuring that text would report a row the current ledger already places. Lint and critique
        # the document this ledger would produce — assembly is deterministic, no model call.
        assembled = assemble_spec(state)
        # Recording boundary (change task 2.2): the bytes the critic is about to judge. The
        # glossary-feeder assembly in _step_draft stays unpaired; lineage dedup keeps a repeated
        # identical round quiet.
        review_row = self._recorder.record(state, "review_round", "critic_seen", assembled)
        self.services.store.save_state_and_version(state, review_row)
        findings: list[LintFinding] = lint_spec(
            state,
            min_functional_requirements=cfg.min_functional_requirements,
            document=assembled,
            **self._coverage_kwargs(),
        )
        verdict = await review_role.critique(self.services, state, findings, emit=emit, document=assembled)

        if verdict.degraded:
            # M12: a fully-failed review is a fact the sponsor must see, not a silent fallback. It becomes a
            # gate item that holds the final gate until resolved or acknowledged
            # (docs/designs/2026-11-30-post-leg-defect-fixes.md).
            marker = "review: every critic rung failed — the document was checked by the deterministic linter only"
            if marker not in state.gate_items:
                state.gate_items.append(marker)

        state.lint_report = [finding.line() for finding in findings]
        state.open_issues = verdict.issues
        await emit(
            EventType.REVIEW,
            {
                "round": state.review_rounds + 1,
                "status": verdict.status,
                "summary": verdict.summary,
                "issues": [issue.model_dump() for issue in verdict.issues],
                "lint": state.lint_report,
                "stats": spec_stats(state),
            },
        )

        if verdict.status == "complete":
            self._goto(state, Phase.DIAGRAM)
            return

        blockers = [issue for issue in verdict.issues if issue.severity == "blocker"]
        budget_left = state.review_rounds < cfg.max_review_rounds

        def already_asked(text: str) -> bool:
            return self._already_asked(state, text) is not None

        # 1) Stakeholder-dependent blockers → ask, then re-draft with the answers. A machine diagnostic is only
        #    put in front of a human when it has stakeholder wording: asking "only 1 functional requirement was
        #    captured" gets an answer that cannot fix it, and burns a review round doing so.
        def askable_text(issue: Issue) -> str:
            question = (issue.question_for_user or "").strip()
            if question:
                return question
            return (issue.description or "").strip() if issue.source == "critic" else ""

        # 2) Internally fixable blockers → regenerate only the offending sections (never a code-rendered one).
        internal = [
            i
            for i in verdict.issues
            if i.kind == "internal" and SECTION_BY_ID.get(i.section_id) and SECTION_BY_ID[i.section_id].kind != "static"
        ]

        user_issues = [(issue, askable_text(issue)) for issue in blockers if issue.kind == "user"]
        fresh_user = [(issue, text) for issue, text in user_issues if text and not already_asked(text)]
        if fresh_user and budget_left:
            state.review_rounds += 1
            first, first_text = fresh_user[0]
            asked = await self._ask(
                state,
                subject=section_title(first.section_id, language=state.language),
                text=first_text,
                rationale=first.description,
                kind="open",
                options=[],
                purpose="review",
                round=state.review_rounds,
                emit=emit,
            )
            if asked is None:
                state.review_rounds -= 1
            dropped: list[tuple[str, str]] = []  # (text, section_id) — the section the blocker named
            if asked is None:
                # The ceiling stopped the round's first blocker too. Only the extras used to be written down, which
                # hid the most important one: with the clarify round having spent the last slot, the blocker never
                # reached the register and section 10 shipped without it (task 4.5's fallback is what made this
                # reachable — a gap question now legitimately consumes the slot the blocker would have had).
                dropped.append((first_text, first.section_id))
            for extra, extra_text in fresh_user[1:]:
                if (
                    self._queue_question(
                        state,
                        subject=section_title(extra.section_id, language=state.language),
                        text=extra_text,
                        rationale=extra.description,
                        purpose="review",
                        round=state.review_rounds,
                    )
                    is None
                ):
                    dropped.append((extra_text, extra.section_id))
            # A blocker the budget will not let us ask must not vanish: it is recorded as an open
            # question so it reaches section 10 of the deliverable and the QA report.
            recorded = self._record_unasked_blockers(state, dropped)
            if recorded:
                await emit(
                    EventType.WARNING,
                    {
                        "step": "review",
                        "message": f"question budget ({self.config.interview.max_total_questions}) reached — "
                        f"{len(recorded)} blocker(s) recorded as open questions instead of asked",
                    },
                )
            if asked is not None:
                # `_ask` emitted the question and applied the answer, so this pass made progress: re-critique the
                # document with the new information rather than closing it out.
                return
            # Nothing new to write down and no question asked: the register already carries every unanswered
            # blocker, the ceiling cannot yield another question, and the round counter was rolled back, so the
            # next pass would re-critique an unchanged document for exactly the same verdict. A live run showed
            # what that costs: 1,562 s inside one review phase, ~30 identical warnings, 236 open-question rows
            # with 45 exact duplicates, and no approval. Fall through to the internal fixes, and to shipping.
            await emit(
                EventType.WARNING,
                {
                    "step": "review",
                    "message": f"question ceiling ({self.config.interview.max_total_questions}) spent with "
                    f"{len(fresh_user)} unresolved blocker(s) already in the register — review is closing",
                },
            )

        if internal and budget_left:
            state.review_rounds += 1
            touched = sorted({i.section_id for i in internal})
            for section_id in touched:
                # The previous text stays until the writer replaces it. `pop` before drafting meant a failed or
                # empty writer call left the section blank, and the next round linted a document that had lost a
                # whole section to a repair attempt.
                if section_id not in state.dirty_sections:
                    state.dirty_sections.append(section_id)
            # A regenerated section has not been reviewed since it changed, so its bit in the critic's covered
            # mask is stale evidence: clearing it is what lets the next round spend budget where the fix landed.
            review_role.reset_covered_sections(state, assembled, touched)
            await emit(
                EventType.REVIEW,
                {
                    "round": state.review_rounds,
                    "status": "auto_fix",
                    "sections": touched,
                    "summary": f"regenerating {len(touched)} section(s) from critic feedback",
                },
            )
            self._goto(state, Phase.DRAFT)
            return

        # 3) Out of budget (or nothing actionable) → ship, and report what is still open.
        if not budget_left:
            await emit(
                EventType.WARNING,
                {
                    "step": "review",
                    "message": f"review round budget ({cfg.max_review_rounds}) reached — "
                    f"{len(blockers)} unresolved blocker(s) are listed in the deliverable",
                },
            )
        elif blockers and len(state.questions) >= self.config.interview.max_total_questions:
            await emit(
                EventType.WARNING,
                {
                    "step": "review",
                    "message": f"question ceiling ({self.config.interview.max_total_questions}) reached — "
                    f"{len(blockers)} unresolved blocker(s) are listed in the deliverable, not asked",
                },
            )
        self._goto(state, Phase.DIAGRAM)

    def _append_open_question(self, state: SessionState, text: str, subject: str, target: str = "") -> bool:
        """Add one line to the open-questions register, unless it is already in it.

        Four places write to the register — coverage shortfalls, exhausted gap rounds, dropped gap questions and
        review blockers the question ceiling refused — and each used its own guard. One of them (the dropped gap
        questions) only checked the asked questions, not the ledger, so a shortfall line written earlier was
        written a second time; a live arm carried 236 open-question rows with 45 exact duplicates. The register is
        a set of unanswered questions: the subject says who noticed it, not how many times.
        """

        if not text or self._already_asked(state, text) is not None:
            return False
        if any(item.kind == "open_question" and item.body == text for item in state.ledger):
            return False
        if _booking_near_duplicate(text, [i.body for i in state.ledger if i.kind == "open_question"]):
            # R6: near-duplicate suppression belongs HERE (booking), never at render - and lines
            # citing different register ids are always distinct observations (OPEN-009 vs 012).
            # The refusal is counted in metrics so the suppression is not silent.
            state.metrics["open_question_duplicates_refused"] = (
                int(state.metrics.get("open_question_duplicates_refused") or 0) + 1
            )
            return False
        state.ledger.append(
            LedgerItem(
                id=state.mint_id("open_question"),
                kind="open_question",
                body=text,
                subject=subject,
                target=target,
                source_channel="engine",
            )
        )
        return True

    def _record_unasked_blockers(self, state: SessionState, texts: list[tuple[str, str]]) -> list[str]:
        """Write blockers the question ceiling refused into the open-question register, once each.

        Deduped against both the asked questions and the rows already sitting in the register. The review step
        re-enters, and a register that grows by the same five lines on every pass reads as substance while hiding
        the one fact a reviewer needs: that the same blocker has been unanswered since the first pass. Measured on
        a live run — 236 open-question rows from a session that asked four questions, 45 of them exact duplicates.
        """

        recorded: list[str] = []
        for text, section_id in texts:
            if self._append_open_question(state, text, "review", target=section_id):
                recorded.append(text)
        return recorded

    async def _step_diagram(self, state: SessionState, emit: Emitter) -> None:
        cfg = self.config.diagram
        diagrams = await diagram_roles.generate_diagrams(self.services, state, emit=emit)
        if not diagrams:
            await emit(
                EventType.WARNING,
                {"step": "diagram", "message": "no diagram could be produced — continuing without one"},
            )
            self._post_diagram(state)
            return

        for item in diagrams:
            if isinstance(item.get("ir"), dict):
                if str(item["ir"].get("kind") or "").startswith("c4_"):
                    continue
                if not cfg.semantic_review:
                    continue
                for _round in range(cfg.max_revision_rounds + 1):
                    verdict = await diagram_roles.review_process_ir(self.services, state, item, emit=emit)
                    item["open_findings"] = verdict.get("findings") or []
                    if verdict.get("revised_ir"):
                        ir_obj = ProcessDiagram.model_validate(verdict["revised_ir"])
                        lint_errs, lint_warns = lint_process_diagram(ir_obj)
                        item["ir"] = verdict["revised_ir"]
                        item["ir_json"] = canonical_json(ir_obj)
                        item["code"] = verdict.get("revised_code") or item["code"]
                        item["links"] = [{"step_ref": n.id, "row_id": n.step_ref} for n in ir_obj.nodes if n.step_ref]
                        item["valid"] = not lint_errs
                        item["errors"] = lint_errs + coverage_errors(ir_obj, diagram_roles._ledger_spec_rows(state))
                        item["warnings"] = lint_warns
                        await emit(
                            EventType.DIAGRAM,
                            {
                                "step": "diagram:revise",
                                "title": item["title"],
                                "valid": item["valid"],
                                "code": item["code"],
                            },
                        )
                    if verdict.get("approved"):
                        item["review_status"] = "approved"
                        item["open_findings"] = []
                        break
                    item["review_status"] = "unresolved"
                    if not verdict.get("revised_ir"):
                        break
                continue

            # A diagram the validator already accepts needs no model round: the reviewer's only job there is
            # syntax, which the deterministic repair in generate_diagrams already handled. Measured on the live
            # run, the two `review_diagram` calls cost 2 of 98 model calls and the diagrams still shipped
            # revised — semantic review stays available behind `diagram.semantic_review` (CR-20/CR-03).
            if item.get("valid") and not (item.get("errors") or []) and not self.config.diagram.semantic_review:
                continue
            for _round in range(cfg.max_revision_rounds + 1):
                verdict = await diagram_roles.review_diagram(
                    self.services, state, item, list(item.get("errors") or []), emit=emit
                )
                revised = (verdict.get("revised_code") or "").strip()
                if revised and revised != item["code"]:
                    report = validate_mermaid(revised)
                    item["code"], item["valid"] = report.code, report.ok
                    item["errors"], item["warnings"] = report.errors, report.warnings
                    await emit(
                        EventType.DIAGRAM,
                        {"step": "diagram:revise", "title": item["title"], "valid": report.ok, "code": report.code},
                    )
                if verdict.get("approved") or not revised:
                    break

        # Re-render anything the revision loop touched: the SVG Typst and the HTML frame consume is the one
        # stored in `item["svg"]`, so leaving it at its pre-revision bytes shipped a picture of a diagram the
        # reviewer had already corrected (CR-03).
        for position, item in enumerate(diagrams, start=1):
            if isinstance(item.get("ir"), dict):
                if str(item["ir"].get("kind") or "").startswith("c4_"):
                    current_hash = c4_sha256(C4Diagram.model_validate(item["ir"]))
                else:
                    current_hash = ir_sha256(ProcessDiagram.model_validate(item["ir"]))
            else:
                current_hash = hashlib.sha256(clean_mermaid(item["code"]).encode("utf-8")).hexdigest()
            if (item.get("code_sha256") or "") != current_hash:
                await diagram_roles.render_diagram(self.services, state, item, position=position)
                await emit(
                    EventType.DIAGRAM,
                    {"step": "diagram:render", "title": item["title"], "code": item["code"], "valid": item["valid"]},
                )

        state.diagrams = diagrams
        primary = diagram_roles.primary_diagram(diagrams)
        state.mermaid_code = primary["code"] if primary else ""

        if state.mermaid_code:
            # The comment template carries no date suffix (design D1); export.py renders it the same way.
            comment = _workflow_text(state.language, "mermaid_comment")
            artifact = self._write_text_artifact(
                state,
                "process_diagram.mmd",
                f"{comment.format(title=state.title)}\n{state.mermaid_code}\n",
            )
            if artifact:
                await emit(
                    EventType.ARTIFACT,
                    {
                        "name": artifact.name,
                        "bytes": artifact.bytes,
                        "url": f"/api/artifacts/{state.session_id}/{artifact.name}",
                    },
                )
        if primary and isinstance(primary.get("ir"), dict):
            ir_artifact = self._write_text_artifact(
                state,
                "process_diagram.json",
                json.dumps(primary["ir"], ensure_ascii=False, indent=2) + "\n",
            )
            if ir_artifact:
                await emit(
                    EventType.ARTIFACT,
                    {
                        "name": ir_artifact.name,
                        "bytes": ir_artifact.bytes,
                        "url": f"/api/artifacts/{state.session_id}/{ir_artifact.name}",
                    },
                )
        for position, item in enumerate(diagrams, start=1):
            if item is primary or not isinstance(item.get("ir"), dict):
                continue
            extra_name = (
                "c4_diagram.json" if str(item["ir"].get("kind") or "").startswith("c4_") else f"diagram_{position}.json"
            )
            self._write_text_artifact(
                state,
                extra_name,
                json.dumps(item["ir"], ensure_ascii=False, indent=2) + "\n",
            )

        # The document was assembled during the draft phase, when no diagram existed yet. Section 7 renders
        # from state.diagrams, so re-assemble now: otherwise the Markdown deliverable keeps saying no diagram
        # was produced while the HTML and PDF of the same session embed it.
        await self._publish_spec(state, emit)

        self._post_diagram(state)

    def _post_diagram(self, state: SessionState) -> None:
        """Diagram -> FINAL when the post-assembly gate is on; the legacy path is diagram -> deliver (M5)."""
        self._goto(state, Phase.FINAL if self.config.review.final_gate else Phase.DELIVER)

    async def _step_final(self, state: SessionState, emit: Emitter) -> None:
        """The post-assembly gate (Phase B): fresh lint, one read-only pass, then the sponsor decides.

        R4/R5 of docs/designs/2026-11-30-post-leg-defect-fixes.md. The gate is a state, not a side effect:
        it parks with `awaiting = APPROVAL` and the payload (story decisions, fix register, open gate items)
        in the session snapshot. Applying decisions goes through :meth:`_apply_final_approval` — the same
        transition for the UI's approve button and the modelled-sponsor lane, so a run with no human ever
        parks forever and a run with one cannot skip the gate.
        """
        cfg = self.config.review
        document = state.spec_markdown or ""
        findings = lint_spec(
            state,
            min_functional_requirements=cfg.min_functional_requirements,
            document=document,
            **self._coverage_kwargs(),
        )
        for finding in findings:
            if finding.severity == "blocker" and finding.code in self._R3_GATE_CODES:
                entry = f"lint: {finding.message}"
                if entry not in state.gate_items:
                    state.gate_items.append(entry)

        state.final_fixes = []
        if self.config.final_pass.enabled:
            report, _gate_observations, _succeeded = await final_pass_role.run_final_pass(
                self.services, state, findings, document=document, emit=emit
            )
            if not _succeeded:
                # P4 symmetry with the critic marker (design 2026-11-30, G5: "on call failure the
                # gate proceeds and records final_pass_not_run"). The flag is set only by the call
                # site in roles/final_pass - never by model output (LEG-F3 class; #31 F31-1: the
                # promise existed, the write never did, so a dead final pass read as clean).
                marker = "final: pass not run — the gate proceeds with lint findings and story decisions"
                if marker not in state.gate_items:
                    state.gate_items.append(marker)
            if report is not None:
                state.final_fixes = final_pass_role.fixes_as_dicts(report)
            if _gate_observations:
                # Keep the gate pass's own human-class observations: the loop's record and §14 carry them
                # (review 24, design-critic F4 — an unasked finding must never be a discarded return value).
                state.machine_remediation = {
                    **state.machine_remediation,
                    "observations": list(
                        dict.fromkeys(
                            list(state.machine_remediation.get("observations", [])) + list(_gate_observations)
                        )
                    ),
                }
        # `final_pass.enabled = False` is not a recorded gate item: the pass was never promised, so its
        # absence holds nothing back — the gate still runs on lint findings and story decisions.

        state.final_gate_rounds += 1
        state.awaiting = AwaitKind.APPROVAL
        state.status = RunStatus.WAITING_USER
        await emit(
            EventType.SESSION,
            {
                "event": "final_gate",
                "stories": [
                    {
                        "id": story.id,
                        "role": story.role,
                        "story": story.story,
                        "source_fr": story.source_fr,
                        "proposal": "confirmed",
                    }
                    for story in state.generated_stories
                ],
                "fixes": state.final_fixes,
                "gate_items": self._gate_open_items(state),
                "acknowledged": list(state.gate_acknowledgements),
            },
        )

    #: The lint findings the final gate treats as holding (M6): resolved by a re-lint or acknowledged.
    _R3_GATE_CODES = frozenset({"placeholder_table_row", "kpi_trace_missing"})

    def _gate_open_items(self, state: SessionState) -> list[str]:
        """Gate items that still hold delivery: unresolved and unacknowledged."""
        acknowledged = set(state.gate_acknowledgements)
        return [item for item in state.gate_items if item not in acknowledged]

    def _refresh_gate_items(self, state: SessionState) -> None:
        """Re-lint the reassembled document: an R3 item the applied fixes resolved drops off the gate.

        `gate_items` is the durable record (it lands in metadata); an entry the fresh lint no longer reports
        is no longer holding, unless the sponsor acknowledged it for the record.
        """
        findings = lint_spec(
            state,
            min_functional_requirements=self.config.review.min_functional_requirements,
            document=state.spec_markdown or "",
            **self._coverage_kwargs(),
        )
        live = {
            f"lint: {finding.message}"
            for finding in findings
            if finding.severity == "blocker" and finding.code in self._R3_GATE_CODES
        }
        kept = [
            item
            for item in state.gate_items
            if not item.startswith("lint: ") or item in live or item in state.gate_acknowledgements
        ]
        for entry in live:
            if entry not in kept:
                kept.append(entry)
        state.gate_items = kept

    def _gate_decisions(self, notes: str) -> dict[str, Any]:
        """The approve endpoint's `notes` may carry the gate payload as JSON; a plain note means defaults.

        Defaults are the conservative accept: confirm every derived story, apply every proposed fix,
        acknowledge nothing. A human who wants to discard a story or skip a fix sends the payload; a human
        who just approves has read the register and accepts what it proposes.
        """
        text = (notes or "").strip()
        if not text.startswith("{"):
            return {}
        try:
            payload = json.loads(text)
        except ValueError:
            return {}
        return payload if isinstance(payload, dict) else {}

    async def _apply_final_approval(
        self,
        state: SessionState,
        approved: bool,
        notes: str = "",
        *,
        emit: Emitter = null_emitter,
        source: str = "human",
        payload: dict[str, Any] | None = None,
    ) -> None:
        """The sponsor's decision at the post-assembly gate — the only door out of Phase.FINAL.

        Stories are confirmed or discarded (a discard is the named gap of section 14, R4); proposed ledger
        fixes are applied or skipped (R5 — the only mutation the pass can cause); gate items are
        acknowledged. Delivery holds while an item is neither resolved by the re-lint nor acknowledged (M6).
        """
        if state.phase is not Phase.FINAL:
            raise ValueError(f"Nothing to approve while in phase '{state.phase.value}'")
        decisions = payload if payload is not None else self._gate_decisions(notes)
        raw_stories = decisions.get("stories")
        story_decisions: dict[str, str] = raw_stories if isinstance(raw_stories, dict) else {}
        raw_fixes = decisions.get("fixes")
        fix_decisions: dict[str, str] = raw_fixes if isinstance(raw_fixes, dict) else {}
        acknowledgements = [
            note for note in (decisions.get("acknowledge") or []) if isinstance(note, str) and note.strip()
        ]

        state.final_gate_rounds += 1
        state.story_decisions = {
            story.id: story_decisions.get(story.id) or "confirmed" for story in state.generated_stories
        }
        # R4's quote and M13's label come from these decisions at render time; record the fate of every
        # derived story, not only the ones the sponsor touched.
        state.final_stories = [
            {
                "id": story.id,
                "role": story.role,
                "story": story.story,
                "source_fr": story.source_fr,
                "decision": state.story_decisions[story.id],
            }
            for story in state.generated_stories
        ]
        for note in acknowledgements:
            if note not in state.gate_acknowledgements:
                state.gate_acknowledgements.append(note)

        if not approved:
            # A change request at the final gate is ledger input, like one at the summary gate — the gate
            # re-presents itself so the sponsor decides against the record they now have.
            for line in [chunk.strip() for chunk in (notes or "").splitlines() if chunk.strip()]:
                if not line.startswith("{") and not state.has_similar(line):
                    state.ledger.append(
                        LedgerItem(
                            id=state.mint_id("decision"),
                            kind="decision",
                            body=line,
                            subject="final gate",
                            provenance=("standard" if source == "simulated" else "confirmed"),
                            source_channel=("simulated" if source == "simulated" else "human"),
                        )
                    )
            state.awaiting = AwaitKind.APPROVAL
            state.status = RunStatus.WAITING_USER
            await emit(
                EventType.APPROVAL,
                {"approved": False, "notes": (notes or "")[:300], "source": source, "phase": "final"},
            )
            return

        # Apply the accepted fixes before the hold check: a fix can resolve the blocker it was proposed
        # for, and the gate must not force the sponsor to acknowledge what they just fixed.
        items = {item.id: item for item in state.requirements()}
        applied: list[str] = []
        for fix in state.final_fixes:
            if fix_decisions.get(fix["id"], "applied") != "applied":
                continue
            # R3 (openspec fix-deliverable-table-integrity): a front-matter fix approved at the gate
            # writes the plan field. The gate is the human decision point, so an approved value may
            # replace an existing one; the machine loop keeps the no-overwrite rule.
            if fix["item_id"] == final_pass_role.PLAN_ITEM_ID and fix["field"] in final_pass_role.PLAN_FIELDS:
                if state.plan is not None:
                    setattr(state.plan, fix["field"], fix["value"])
                    applied.append(fix["id"])
                continue
            target = items.get(fix["item_id"])
            if target is None or fix["field"] not in final_pass_role.WRITABLE_FIELDS:
                continue
            setattr(target, fix["field"], fix["value"])
            applied.append(fix["id"])
        state.applied_fixes = applied

        # Reassemble so the deliverable reflects the decisions; the fresh lint then decides what still holds.
        state.spec_markdown = assemble_spec(state)
        # Recording boundary (change task 2.2): the document the gate reassembled from the
        # sponsor's decisions. The reject path above returns before here, so a change request
        # records nothing.
        gate_row = self._recorder.record(state, "final_gate", "stored", state.spec_markdown)
        # Mode 2 advisory (OpenSpec change add-mode2-final-gate-advisory, design D1): the
        # assembled-vs-assembled report at the owner's approval moment, riding the gate row's
        # save. The flag gate mirrors Mode 3's; the advisory never blocks — the hold check below
        # is untouched, and a deduped or baseline-less gate signals instead of silence (D5).
        report_row = None
        if self._consistency_gate_enabled():
            if gate_row is None:
                await self._emit_gate_no_change_signal(state, emit)
            else:
                report_row = self._build_final_gate_report_row(state, gate_row)
                if report_row is None:
                    await self._emit_gate_no_baseline_signal(state, emit)
        self.services.store.save_state_and_version(state, gate_row, report_row=report_row)
        self._refresh_gate_items(state)
        open_items = self._gate_open_items(state)
        if open_items:
            state.error = None
            state.status = RunStatus.WAITING_USER
            state.awaiting = AwaitKind.APPROVAL
            await emit(
                EventType.WARNING,
                {
                    "step": "final:gate",
                    "message": f"the final gate holds: {len(open_items)} item(s) unresolved and unacknowledged",
                    "open_items": open_items,
                },
            )
            return

        # Machine-only remediation (design D3/D4): the hold check above means every human loop has now
        # closed — questions, summary, approval, review, and this gate. The loop fills register fields the
        # record already evidences, re-renders and re-lints, and stops on green, on the cap, on no-progress
        # or on a missing model lane. It never sets `awaiting` and never emits a question.
        await self._remediate(state, emit)
        await self._list_loop_findings(state, emit)

        state.error = None
        state.awaiting = AwaitKind.NONE
        await emit(
            EventType.APPROVAL,
            {
                "approved": True,
                "source": source,
                "phase": "final",
                "stories": state.story_decisions,
                "applied_fixes": applied,
                "acknowledged": list(state.gate_acknowledgements),
            },
        )
        await self._publish_spec(state, emit)
        # The accept stashes its seal intent for this session's deliver pass (change task 2.3):
        # the shipped row is sealed with this provenance. Set only on the accept-and-proceed
        # path — a held gate returned above, and the reject path never reaches here.
        self._seal_intents[state.session_id] = SealIntent(source=source, approved_at=now_iso(), notes=notes or "")
        self._goto(state, Phase.DELIVER)

    async def _list_loop_findings(self, state: SessionState, emit: Emitter) -> None:
        """Findings still open after remediation are listed for sign-off, never asked.

        They join the durable open-question register (rendered in section 14) rather than raw
        `open_issues`, which the next review cycle clears — and the engine channel stamp keeps a machine
        listing distinguishable from a human attestation (A1 rules, design D7).
        """
        lang = state.language
        subject_label = _workflow_text(lang, "machine_remediation_subject")
        listed: list[str] = [
            _workflow_text(lang, "final_gate_finding").format(item=item) for item in self._gate_open_items(state)
        ]
        record = state.machine_remediation
        for conflict in record.get("conflicts", []):
            listed.append(
                _workflow_text(lang, "remediation_conflict").format(
                    item_id=conflict.get("item_id", "?"),
                    field=conflict.get("field", ""),
                    proposed=conflict.get("proposed", ""),
                    recorded=conflict.get("recorded", ""),
                    evidence=conflict.get("evidence", ""),
                )
            )
        for observation in record.get("observations", []):
            listed.append(_workflow_text(lang, "final_pass_observation").format(observation=observation))
        for text in listed:
            if self._append_open_question(state, text, subject_label):
                await emit(
                    EventType.LEDGER,
                    {"action": "open_question", "subject": subject_label, "text": text[:300]},
                )

    async def _remediate(self, state: SessionState, emit: Emitter) -> dict[str, Any]:
        """The machine-only remediation loop — one bounded while-loop inside the FINAL step, never a park.

        Each round re-runs the read-only final pass over the current document and applies only writes inside
        `WRITABLE_FIELDS` (the same guard the gate's fix application uses) whose value differs from what the
        register holds today — that is what *progress* means, and a round without it ends the loop, so 12
        rounds can never be burned restating the same fill. The record of rounds, applied fixes with their
        evidence, and the stop cause lands in `state.machine_remediation` and the event log; §14 and the run
        log say which cause it was (design D4: machine exhaustion, never "the human stopped answering").

        The loop lives inside one engine step, so `_step_budget` needs no term for it: the guard counts
        iterations, and there is exactly one here — the bound that matters is `review.machine_rounds` plus
        the no-progress rule.
        """
        cfg = self.config.review
        items = {item.id: item for item in state.requirements()}
        # The gate's single pass (in `_step_final`) already produced observations; they ride into the loop's
        # record so `_list_loop_findings` lists them for sign-off instead of them being discarded.
        observations_seen: list[str] = list(state.machine_remediation.get("observations", []))
        # A gate fix the sponsor already applied (or skipped) is settled: re-proposing it is not progress.
        seen: set[tuple[str, str]] = {
            (str(fix.get("item_id", "")), str(fix.get("field", ""))) for fix in state.final_fixes
        }
        applied: list[dict[str, str]] = []
        # A proposed fill that clashes with a value the register already holds is a human decision, never a
        # machine overwrite (D7): collected here, listed for sign-off by `_list_loop_findings`.
        conflicts: list[dict[str, str]] = []
        rounds = 0
        stop = "clean_first_pass"
        open_blockers: list = []
        thin_rows: list = []
        while True:
            if not self.config.final_pass.enabled:
                stop = "final_pass_disabled"
                break
            if rounds >= cfg.machine_rounds:
                stop = f"machine_rounds={cfg.machine_rounds}"
                break
            findings = lint_spec(
                state,
                min_functional_requirements=cfg.min_functional_requirements,
                document=state.spec_markdown or "",
                **self._coverage_kwargs(),
            )
            # An acknowledged gate item is the sponsor's decision, not an open blocker (the gate's own hold
            # filter at `_R3_GATE_CODES` respects the same acknowledgement).
            open_blockers = [
                f for f in findings if f.severity == "blocker" and f.line() not in state.gate_acknowledgements
            ]
            # The owner/cadence/baseline class the loop exists for is a *warning* (`metric_row_incomplete`),
            # so warning-only thinness still wakes it — otherwise the owner's "as many loops as the record
            # supports" never starts on a lint-green document (review 24, design-critic F1).
            thin_rows = [f for f in findings if f.code == "metric_row_incomplete"]
            if not open_blockers and not thin_rows and not self._gate_open_items(state):
                stop = "green" if applied else "clean_first_pass"
                break
            rounds += 1
            report, observations, succeeded = await final_pass_role.run_final_pass(
                self.services, state, findings, document=state.spec_markdown or "", emit=emit
            )
            if report is None or not succeeded:
                stop = "no_model_lane"
                break
            observations_seen.extend(observations)
            progress = False
            for fix in report.fixes:
                key = (fix.item_id, fix.field)
                # R3: the front-matter fields join the machine loop's write surface ONLY as
                # item_id="PLAN" writes; a non-empty value still only lists a conflict below.
                is_plan_fix = fix.item_id == final_pass_role.PLAN_ITEM_ID and fix.field in final_pass_role.PLAN_FIELDS
                target = state.plan if is_plan_fix else items.get(fix.item_id)
                # The same write surface the gate applies (roles/final_pass.WRITABLE_FIELDS): the loop
                # fills evidenced register fields, it never rewrites a signed requirement.
                if target is None or key in seen or not (is_plan_fix or fix.field in final_pass_role.WRITABLE_FIELDS):
                    continue
                seen.add(key)
                current = str(getattr(target, fix.field, "") or "")
                if current == str(fix.value):
                    continue  # a restatement is not a fix; counting it would keep the loop spinning
                if current.strip():
                    # Non-empty means somebody (or an earlier pass) already stated a value. The machine does
                    # not silently overwrite the record — the conflict is listed for the human to decide.
                    conflicts.append(
                        {
                            "item_id": fix.item_id,
                            "field": fix.field,
                            "recorded": current[:120],
                            "proposed": fix.value[:120],
                            "evidence": fix.evidence[:200],
                        }
                    )
                    continue
                setattr(target, fix.field, fix.value)
                applied.append(
                    {
                        "id": f"MFIX-{len(applied) + 1:03d}",
                        "item_id": fix.item_id,
                        "field": fix.field,
                        "value": fix.value,
                        "evidence": fix.evidence,
                    }
                )
                progress = True
            # The loop's work has to reach the published document, and the re-lint decides what is still open.
            state.spec_markdown = assemble_spec(state)
            self._refresh_gate_items(state)
            await emit(
                EventType.SESSION,
                {"event": "machine_remediation_round", "round": rounds, "applied": len(applied)},
            )
            if not progress:
                stop = "no_progress"
                break
        state.machine_remediation = {
            "rounds": rounds,
            "applied": applied,
            "conflicts": conflicts,
            "observations": list(dict.fromkeys(observations_seen)),
            "stop": stop,
        }
        # Recording boundary (change task 2.2): the document the remediation loop settled on. A
        # loop that changed nothing dedups against the gate's stored row (same lineage, same sha).
        remediation_row = self._recorder.record(state, "remediation", "stored", state.spec_markdown)
        self.services.store.save_state_and_version(state, remediation_row)
        if stop == "no_model_lane":
            # The remediation lane is an INSTRUMENT: when it dies, disclosure never depends on whether
            # something else happened to stay unresolved (goldfish #32 F32-4 - same class as the critic
            # and final-pass markers; an unremediated document must say the lane never ran, even if the
            # linter entered green and only the warning-class thinness needed it).
            self._append_open_question(
                state,
                "Machine remediation could not run: the remediation lane produced no verdict (cause: no_model_lane).",
                _workflow_text(state.language, "machine_remediation_subject"),
            )
        elif stop not in {"green", "clean_first_pass"} and (open_blockers or thin_rows or self._gate_open_items(state)):
            # D4's honest-exhaustion line: §14 and the run log say which cause ended the loop, so a
            # machine-stopped run is never mistaken for "the human stopped answering".
            self._append_open_question(
                state,
                f"Machine remediation ended without closing every finding (cause: {stop})",
                _workflow_text(state.language, "machine_remediation_subject"),
            )
        await emit(
            EventType.SESSION,
            {"event": "machine_remediation", "rounds": rounds, "applied": len(applied), "stop": stop},
        )
        return state.machine_remediation

    async def _step_deliver(self, state: SessionState, emit: Emitter) -> None:
        # Reassemble when the spec is missing (a post-delivery ledger edit clears it) so the bundle always
        # reflects the corrected ledger rather than a stale or empty document.
        if not (state.spec_markdown or "").strip():
            state.spec_markdown = assemble_spec(state)
            await emit(
                EventType.SPEC, {"kind": "document", "markdown": state.spec_markdown, "stats": spec_stats(state)}
            )

        written = write_deliverables(self.services, state)
        artifacts: list[ArtifactRef] = []
        for item in written:
            ref = item.to_ref()
            artifacts.append(ref)
            self.services.store.add_artifact(state.session_id, ref)
            await emit(
                EventType.ARTIFACT,
                {"name": item.name, "bytes": item.bytes, "url": f"/api/artifacts/{state.session_id}/{item.name}"},
            )

        # Recording boundary (change tasks 2.2/2.3/2.4): the shipped bytes. The kind comes from the
        # durable reopen-marker scan, never an in-process flag; the seal intent (set when this
        # session's FINAL gate accepted) rides on this row. The row carries the bytes actually
        # written (post-transform) so its sha is WrittenArtifact.sha256 and it self-verifies.
        intent = self._seal_intents.pop(state.session_id, None)
        deliver_boundary, deliver_kind = self._recorder.deliver_boundary(state)
        spec_artifact = next((item for item in written if item.name == "functional_specification.md"), None)
        if spec_artifact is not None:
            shipped_markdown = Path(spec_artifact.path).read_bytes().decode("utf-8")
            deliver_row = self._recorder.record(
                state,
                deliver_boundary,
                deliver_kind,
                shipped_markdown,
                sha256=spec_artifact.sha256,
                sealed=intent is not None,
                source=intent.source if intent is not None else None,
                approved_at=intent.approved_at if intent is not None else None,
                notes=intent.notes if intent is not None else None,
            )
            # Mode 3 (feature-flagged, additive — OpenSpec change add-consistency-check-review):
            # the post-edit change-impact report. Only a post_edit/rebuilt pass reports (D11),
            # and the flag gate keeps the flag-off path byte-identical to today. A new row
            # carries its report in the SAME save transaction (D6); a deduped rebuild is never
            # silent — it signals no-change or report-recorded on the registered log event (D8).
            report_row = None
            if deliver_row is None:
                if self._consistency_report_enabled() and deliver_kind == "rebuilt":
                    await self._emit_dedupe_signal(state, spec_artifact.sha256, emit)
            elif self._consistency_report_enabled() and deliver_boundary == "post_edit":
                report_row = self._build_consistency_report_row(state, shipped_markdown, spec_artifact.sha256)
            self.services.store.save_state_and_version(state, deliver_row, report_row=report_row)

        lessons = self._record_lessons(state)
        state.artifacts = artifacts
        self._goto(state, Phase.DONE)
        state.status = RunStatus.DONE
        state.awaiting = AwaitKind.FINISHED

        # Surface PDF QA in the timeline: a deliverable that renders but is structurally broken
        # (no bookmarks, leaked Markdown, missing requirement rows) must be visible, not buried in a
        # sidecar file nobody opens.
        qa_path = self.services.config.out_dir(state.session_id) / "pdf_qa.json"
        if qa_path.exists():
            try:
                report = json.loads(qa_path.read_text(encoding="utf-8"))
                for warning in report.get("warnings", []):
                    await emit(EventType.WARNING, {"source": "pdf_qa", "message": warning})
            except Exception:  # noqa: BLE001 - the QA sidecar is informational, never fatal
                pass

        await emit(
            EventType.SESSION,
            {
                "event": "completed",
                "artifacts": [a.model_dump() for a in artifacts],
                "stats": spec_stats(state),
                "lessons_recorded": lessons,
            },
        )

    # -- Mode 3 consistency report (feature-flagged, OpenSpec add-consistency-check-review) ----

    def _consistency_report_enabled(self) -> bool:
        """The Mode 3 gate: the master switch AND the post-edit mode flag must both be on.

        Defaults are off, so a default config preserves the exact current reopen+rebuild path
        (no report computed, no table write — design Migration Plan).
        """
        cfg = self.config.consistency_check
        return bool(cfg.enabled and cfg.mode3_post_edit)

    def _build_consistency_report_row(self, state: SessionState, shipped_markdown: str, target_sha256: str):
        """The Mode 3 report row for a rebuilt deliver pass (change task 3.1, design D6).

        Compares the shipped bytes just written against the baseline row's shipped bytes — the
        same-kind baseline the recorder dedupes against (D2/D3), never assembled-vs-shipped.
        ``target_seq`` is the seq the save is about to allocate (computed under this session's
        lock, so no insert can land in between) and feeds the canonical report identity. The
        edit context comes from the durable LEDGER log, scoped to edits logged after the
        baseline row: earlier edits are already baked into the baseline's bytes.
        """
        store = self.services.store
        baseline = select_baseline_row(store, state.session_id, kind="rebuilt")
        base_markdown: str | None = None
        if baseline is not None:
            base_row = store.get_version(state.session_id, int(baseline["seq"]))
            base_markdown = base_row["markdown"] if base_row is not None else None
        seal = store.current_seal(state.session_id)
        report = build_consistency_report(
            session_id=state.session_id,
            state=state,
            language=state.language,
            baseline=baseline,
            base_markdown=base_markdown,
            target_markdown=shipped_markdown,
            target_sha256=target_sha256,
            target_seq=next_version_seq(store, state.session_id),
            seal_ref={"seq": seal["seq"], "sha256": seal["sha256"]} if seal is not None else None,
            edit_rows=collect_edited_rows(
                store, state.session_id, since=str(baseline["created_at"]) if baseline is not None else None
            ),
        )
        return ConsistencyReportRow(
            report_id=report.report_id or "",
            mode=report.mode,
            target_sha256=target_sha256,
            report_json=json.dumps(report.model_dump()),
            base_seq=None if baseline is None else int(baseline["seq"]),
            base_sha256=None if baseline is None else str(baseline["sha256"]),
            created_at=report.created_at,
        )

    async def _emit_dedupe_signal(self, state: SessionState, target_sha256: str, emit: Emitter) -> None:
        """The dedupe outcome of a byte-identical rebuild (change task 3.2, design D8).

        ``record()`` returned ``None`` — the shipped bytes equal the latest same-kind row, so
        no row exists to attach a report to. The hook disambiguates so a rebuild is never
        silent: when a report already stands for the dedupe-target row (the crash window —
        row + report committed, session not yet DONE) it emits ``consistency_report_recorded``
        with that report's id; otherwise ``consistency_no_change``. Both ride the registered
        ``log`` event name with a payload discriminator (D5 — no new EventType).
        """
        store = self.services.store
        target_seq: int | None = None
        for row in reversed(store.list_versions(state.session_id)):
            if row["kind"] == "rebuilt":
                target_seq = int(row["seq"])
                break
        baseline = select_baseline_row(store, state.session_id, kind="rebuilt") if target_seq is not None else None
        payload: dict[str, Any] = {
            "session_id": state.session_id,
            "base_seq": None if baseline is None else int(baseline["seq"]),
            "base_sha256": None if baseline is None else str(baseline["sha256"]),
            "target_sha256": target_sha256,
        }
        existing = (
            store.find_consistency_report_by_target(state.session_id, target_seq) if target_seq is not None else None
        )
        if existing is not None:
            payload["event"] = "consistency_report_recorded"
            payload["report_id"] = existing["report_id"]
            payload["message"] = "report already recorded"
        else:
            payload["event"] = "consistency_no_change"
            payload["message"] = (
                f"rebuild identical to v{target_seq}"
                if target_seq is not None
                else "rebuild identical to the standing row"
            )
        await emit(EventType.LOG, payload)

    # -- Mode 2 final-gate advisory (OpenSpec change add-mode2-final-gate-advisory) ----------

    def _consistency_gate_enabled(self) -> bool:
        """The Mode 2 gate: the master switch AND the final-gate flag (design D4).

        Mirrors ``_consistency_report_enabled``: defaults are off, so a default config preserves
        the exact current gate path — no advisory computed, no report stored.
        """
        cfg = self.config.consistency_check
        return bool(cfg.enabled and cfg.mode2_final_gate)

    def _build_final_gate_report_row(self, state: SessionState, gate_row: VersionRow) -> ConsistencyReportRow | None:
        """The Mode 2 advisory row for the final gate (design D1/D2/D3/D6).

        Assembled-vs-assembled: the gate's recorded bytes against the latest prior ``stored``
        row — exactly the row the recorder dedupes the gate against — never the shipped family
        (D2; ``select_stored_baseline_row`` carries no fallback). ``None`` when no baseline
        exists: the hook signals no-baseline instead of storing a report (D2 — a first assembly
        has nothing to advise). ``target_seq`` is the seq the save will allocate, computed under
        the session lock (Mode 3's ``next_version_seq`` pattern).
        """
        store = self.services.store
        baseline = select_stored_baseline_row(store, state.session_id)
        if baseline is None:
            return None
        base_row = store.get_version(state.session_id, int(baseline["seq"]))
        base_markdown: str | None = base_row["markdown"] if base_row is not None else None
        report = build_consistency_report(
            mode="final_gate",
            session_id=state.session_id,
            state=state,
            language=state.language,
            baseline=baseline,
            base_markdown=base_markdown,
            target_markdown=gate_row.markdown,
            target_sha256=gate_row.sha256,
            target_seq=next_version_seq(store, state.session_id),
            edit_rows=collect_edited_rows(store, state.session_id, since=str(baseline["created_at"])),
        )
        return ConsistencyReportRow(
            report_id=report.report_id or "",
            mode=report.mode,
            target_sha256=gate_row.sha256,
            report_json=json.dumps(report.model_dump()),
            base_seq=int(baseline["seq"]),
            base_sha256=str(baseline["sha256"]),
            created_at=report.created_at,
        )

    async def _emit_gate_no_change_signal(self, state: SessionState, emit: Emitter) -> None:
        """The dedupe outcome at the final gate (design D5, the slice-1 D8 pattern): the gate's
        bytes are sha-identical to the latest ``stored`` row, so ``record()`` returned ``None``
        and no row was written — the owner still gets a notice (never silence). The target sha
        equals the baseline's: that is exactly why the recorder deduped.
        """
        baseline = select_stored_baseline_row(self.services.store, state.session_id)
        payload: dict[str, Any] = {
            "event": "consistency_gate_no_change",
            "session_id": state.session_id,
            "base_seq": None if baseline is None else int(baseline["seq"]),
            "base_sha256": None if baseline is None else str(baseline["sha256"]),
            "target_sha256": None if baseline is None else str(baseline["sha256"]),
            "message": (
                f"final gate identical to v{int(baseline['seq'])} — no change recorded"
                if baseline is not None
                else "final gate recorded no change"
            ),
        }
        await emit(EventType.LOG, payload)

    async def _emit_gate_no_baseline_signal(self, state: SessionState, emit: Emitter) -> None:
        """The first-gate-round notice (design D5): the gate recorded, but no prior ``stored``
        row exists to compare against — no report is stored (D2: a first assembly has nothing to
        advise) and the owner still hears from the gate. Never silence.
        """
        payload: dict[str, Any] = {
            "event": "consistency_gate_no_baseline",
            "session_id": state.session_id,
            "target_sha256": hashlib.sha256((state.spec_markdown or "").encode("utf-8")).hexdigest(),
            "message": "first final-gate round — no prior assembled state to compare",
        }
        await emit(EventType.LOG, payload)

    def _record_lessons(self, state: SessionState) -> int:
        """Feed what this run learned back into the store, so the next interview plans around it (Phase 3).

        Only *generalisable* signals are kept: which kinds of subject stakeholders leave unanswered, which
        requirement categories a run tends to miss. Project-specific text (a particular FR id, a particular
        section length) would poison the next plan, so it is deliberately not recorded.
        """
        store = self.services.store
        recorded = 0

        skipped = [s.name for s in state.subjects if s.status == "skipped"]
        if skipped:
            recorded += bool(
                store.add_lesson(
                    state.session_id,
                    "coverage",
                    f"Subjects stakeholders tend to skip: {', '.join(skipped)}",
                )
            )

        gap_subjects = sorted({q.subject for q in state.questions if q.purpose == "gap"})
        if gap_subjects:
            recorded += bool(
                store.add_lesson(
                    state.session_id,
                    "gap",
                    f"Subjects that needed a clarification round after the first answer: {', '.join(gap_subjects)}",
                )
            )

        categories = {r.category.value for r in state.requirements() if r.category}
        missing = [c for c in ("functional", "non_functional") if c not in categories]
        if missing:
            recorded += bool(
                store.add_lesson(
                    state.session_id,
                    "coverage",
                    f"Runs of this kind often end with no {' or '.join(missing)} requirements — "
                    "ask for them explicitly.",
                )
            )

        coverage = self._coverage(state)
        if coverage["percent"] < 100:
            recorded += bool(
                store.add_lesson(
                    state.session_id,
                    "coverage",
                    f"Interview closed at {coverage['percent']}% subject coverage; "
                    f"{coverage['subjects'] - coverage['covered']} subject(s) never got a full answer.",
                )
            )
        return recorded

    # ------------------------------------------------------------------ helpers

    def _step_budget(self, state: SessionState) -> int:
        """How many engine iterations a single ``advance`` is allowed to run.

        Every loop in the engine is budgeted by config, so the number of steps a *legitimate* run
        can take in one advance is knowable: review ping-pongs draft↔review (two steps a round),
        clarify re-enters once per gap round, and diagram re-enters once per revision. A flat
        ceiling below that does not protect against bugs — it truncates the run, and a truncated
        run is reported as "running" with nothing scheduled, which the UI cannot resume.

        Derived from the budgets, floored at the historical constant, and capped so a runaway
        setting cannot make the guard meaningless.
        """
        cfg = self.config
        # Every iteration this loop can consume is counted by what makes it happen, and the review term is the
        # one that used to be wrong. A round is not 2 steps: ask (1) + answer (1) + draft (1) + critique (1),
        # and in simulated mode the answer is itself an engine iteration with its own step — a 3-round review
        # therefore spends ~16 iterations, where `2 * rounds` booked 6 and the guard truncated the run before
        # the last round could close. That truncation is reported as "running with nothing scheduled", which
        # the UI cannot resume: the budget guard itself was the stall it was supposed to prevent.
        review = cfg.review.max_review_rounds * 5
        # A remediation cycle for the answered batch (draft + critique), once per queue drain rather than
        # per answer — see `_step_review`'s dirty branch.
        remediation = cfg.review.max_review_rounds * 2
        clarify = cfg.interview.max_gap_rounds * (1 + cfg.interview.max_gap_questions_per_round)
        diagram = cfg.diagram.max_diagrams * (1 + cfg.diagram.max_revision_rounds)
        # One iteration per question asked (and one more per answer in simulated mode), plus one per subject.
        interview = (
            2 * min(cfg.interview.max_total_questions, len(state.questions) + cfg.interview.max_total_questions)
            + len(state.subjects)
            + 4
        )
        return min(MAX_STEPS_PER_ADVANCE + review + remediation + clarify + diagram + interview, 500)

    def _already_asked(self, state: SessionState, text: str) -> QuestionState | None:
        """The existing question that asks the same thing, or None.

        The interview prompt says "do not repeat", and local models ignore it: a real LM Studio run
        asked Q1 "Will the portal replace email for claim submission and tracking only, or also
        replace manual review and payment steps?" and then Q2 "For scope, does the portal replace
        email for submission/tracking only, or also replace manual review and payment execution?".
        Asking the stakeholder the same thing twice reads as an unserious analyst and wastes a
        question from a budget that is often the run's scarcest resource.

        The already-asked questions are passed as a corpus so the comparison discounts the domain
        vocabulary that recurs in every question of the session.

        Canonical NFR alias grouping (design C5) is reused from ``schemas.question_is_duplicate``:
        the checklist titles passed as ``distinct_subjects`` are folded against the catalog's
        en/es alias table there, so an es question about "Disponibilidad" and one about "Respaldo"
        name disjoint canonical categories and stay unblocked instead of cancelling each other out.
        """
        prior = [existing.text for existing in state.questions]
        subjects = self._coverage_kwargs()["nfr_categories"] or ()
        for existing in state.questions:
            if question_is_duplicate(text, existing.text, prior, distinct_subjects=subjects):
                return existing
        return None

    async def _ask(
        self,
        state: SessionState,
        *,
        subject: str,
        text: str,
        rationale: str = "",
        kind: QuestionKind = "open",
        options: list[str] | None = None,
        purpose: QuestionPurpose = "agenda",
        round: int = 0,
        emit: Emitter = null_emitter,
    ) -> QuestionState | None:
        question = self._queue_question(
            state,
            subject=subject,
            text=text,
            rationale=rationale,
            kind=kind,
            options=options,
            purpose=purpose,
            round=round,
        )
        if question is None:
            return None
        question.emitted = True
        state.awaiting = AwaitKind.ANSWER
        state.status = RunStatus.WAITING_USER
        state.metrics["questions"] = float(len(state.questions))

        await emit(
            EventType.QUESTION,
            {
                "id": question.id,
                "subject": subject,
                "question": question.text,
                "rationale": question.rationale,
                "kind": question.kind,
                "options": question.options,
                "purpose": purpose,
                "round": round,
                "progress": self._coverage(state),
            },
        )
        return question

    async def _drain_queue(self, state: SessionState, emit: Emitter) -> bool:
        """Put the next queued-but-unasked question on screen. True if one was surfaced.

        Review and clarify steps queue several blockers at once and ask them one at a time. Without this
        drain the queued entries stay invisible: they are counted in the question total, block the budget,
        and never reach the stakeholder.
        """
        pending = state.unasked_questions
        if not pending:
            return False
        question = pending[0]
        question.emitted = True
        state.awaiting = AwaitKind.ANSWER
        state.status = RunStatus.WAITING_USER
        state.metrics["questions"] = float(len(state.questions))
        await emit(
            EventType.QUESTION,
            {
                "id": question.id,
                "subject": question.subject,
                "question": question.text,
                "rationale": question.rationale,
                "kind": question.kind,
                "options": question.options,
                "purpose": question.purpose,
                "round": question.round,
                "progress": self._coverage(state),
            },
        )
        return True

    def _queue_question(
        self,
        state: SessionState,
        *,
        subject: str,
        text: str,
        rationale: str = "",
        kind: QuestionKind = "open",
        options: list[str] | None = None,
        purpose: QuestionPurpose = "agenda",
        round: int = 0,
    ) -> QuestionState | None:
        """Record a question, unless the session's question ceiling or the dedup guard refuses it.

        There is one ceiling (`interview.max_total_questions`) and one guard: a re-phrased question is the
        same question. The second class this used to have (`budget_class="confirmation"`) exempted rows
        from both, which is how a live run ended up with 236 open-question rows and 45 exact duplicates
        inside one review phase: sibling register rows share the domain vocabulary, so the fuzzy guard
        "silently dropping real questions" was mostly the guard working, and the exact-only path let
        verbatim duplicates through instead.
        """
        clean_text = " ".join((text or "").split())[:600]
        if len(state.questions) >= self.config.interview.max_total_questions:
            return None
        if self._already_asked(state, text) is not None:
            return None  # a rephrased question is the same question
        question = QuestionState(
            id=self._next_question_id(state),
            subject=subject,
            text=clean_text,
            rationale=" ".join((rationale or "").split())[:300],
            kind=kind if kind in ("open", "closed", "confirm") else "open",
            options=[o for o in (options or []) if o][:6],
            purpose=purpose,
            round=round,
        )
        state.questions.append(question)
        self.services.store.add_qa(
            QAPair(
                session_id=state.session_id,
                q_index=question.id,
                subject=subject,
                question=question.text,
                rationale=question.rationale,
                round=round,
                purpose=purpose,
            )
        )
        return question

    def _next_question_id(self, state: SessionState) -> int:
        state.question_seq += 1
        return state.question_seq

    def _coverage(self, state: SessionState) -> dict:
        total = len(state.subjects) or 1
        closed = sum(1 for s in state.subjects if s.closed)
        return {"subjects": len(state.subjects), "covered": closed, "percent": round(100 * closed / total)}

    def _coverage_hint_for(self, state: SessionState, section_id: str) -> str:
        """The shortfall this section's register is missing, named (task 3.4).

        The writer cannot invent the requirement that was never captured, but it can stop writing prose that implies
        the category was discussed: naming the uncovered categories in the repair hint is what makes section 4 record
        the gap out loud instead of filling the space with generic quality language. The hint goes first, ahead of the
        critic's, because the character budget after it is what truncates.
        """
        coverage = self.config.coverage
        lang = state.language
        pieces: list[str] = []
        for kind, (have, floor) in sorted(coverage_shortfalls(state, coverage=coverage).items()):
            if COVERAGE_SECTIONS[kind] == section_id:
                pieces.append(
                    _workflow_text(lang, "coverage_hint").format(
                        have=have,
                        floor=floor,
                        label=COVERAGE_LABELS_LOCALE[lang][kind],
                        missing=floor - have,
                    )
                )
        if (
            coverage is not None
            and int(coverage.min_nfr_categories) > 0
            and section_id == "non_functional_requirements"
        ):
            touched, untouched = nfr_category_census(state, checklist=self._coverage_kwargs()["nfr_categories"])
            if len(touched) < int(coverage.min_nfr_categories) and untouched:
                # An es session names the uncovered categories the way the catalog does;
                # en keeps the census titles verbatim.
                names = untouched if lang == "en" else [NFR_CATEGORY_ES.get(name, name) for name in untouched]
                pieces.append(
                    _workflow_text(lang, "nfr_coverage_hint").format(
                        touched=len(touched),
                        expected=coverage.min_nfr_categories,
                        names=", ".join(names),
                    )
                )
        return " ".join(pieces)

    def _fix_hint_for(self, state: SessionState, section_id: str) -> str:
        hints = [
            issue.fix_hint or issue.description
            for issue in state.open_issues
            if issue.section_id == section_id and (issue.kind == "internal" or not issue.question_for_user)
        ]
        return " ".join(filter(None, [self._coverage_hint_for(state, section_id), *(h.strip() for h in hints)]))[:600]

    def _write_text_artifact(self, state: SessionState, name: str, content: str) -> ArtifactRef | None:
        try:
            target = self.services.config.out_dir(state.session_id) / name
            data = content.encode("utf-8")
            target.write_bytes(data)
        except OSError:
            return None
        from .store import sha256_text

        ref = ArtifactRef(name=name, kind="file", path=str(target), bytes=len(data), sha256=sha256_text(content))
        self.services.store.add_artifact(state.session_id, ref)
        return ref

    async def _publish_spec(self, state: SessionState, emit: Emitter) -> None:
        """Re-assemble the document from state, tell the UI, and re-write the Markdown artifact.

        Assembly is deterministic (no model call), so it is cheap enough to redo whenever state gains material
        the writer could not have known about — which is how section 7 ends up holding the diagram the diagram
        phase produced after the draft phase assembled the document.
        """
        state.spec_markdown = assemble_spec(state)
        # Recording boundary (change task 2.2): the raw assembled bytes at every publish. Identical
        # publishes dedup against the newest stored row; a diagram landing in section 7 records.
        publish_row = self._recorder.record(state, "publish", "stored", state.spec_markdown)
        self.services.store.save_state_and_version(state, publish_row)
        await emit(EventType.SPEC, {"kind": "document", "markdown": state.spec_markdown, "stats": spec_stats(state)})
        artifact = self._write_text_artifact(state, "functional_specification.md", state.spec_markdown)
        if artifact:
            await emit(
                EventType.ARTIFACT,
                {
                    "name": artifact.name,
                    "bytes": artifact.bytes,
                    "url": f"/api/artifacts/{state.session_id}/{artifact.name}",
                },
            )

    def _usage_snapshot(self) -> dict[str, float]:
        """The gateway's counters, as a plain dict so a step can be metered as a *delta* over them.

        Tuple-shaped snapshots had to be extended by hand every time a counter was added, which is why
        prompt/completion characters and the retry count existed on the gateway but never reached a session:
        a per-session record of what a run cost has to name every counter, not two of them.
        """
        usage = self.services.gateway.usage
        return {
            "calls": float(usage.get("calls", 0)),
            "model_ms": float(self.services.gateway.total_model_ms),
            "failures": float(usage.get("failures", 0)),
            "prompt_chars": float(usage.get("prompt_chars", 0)),
            "completion_chars": float(usage.get("completion_chars", 0)),
            "reasoning_chars": float(usage.get("reasoning_chars", 0)),
            "tokens_in": float(usage.get("tokens_in", 0)),
            "tokens_out": float(usage.get("tokens_out", 0)),
        }

    #: Session counters that mirror the gateway ones. `metrics` is persisted with the session, so a
    #: resumed run keeps its own accounting instead of inheriting the process-wide totals of whoever
    #: else shares the gateway (CR-22: two sessions in one server both reported the sum of both).
    _METRIC_KEYS = (
        "calls",
        "model_seconds",
        "failures",
        "prompt_chars",
        "completion_chars",
        "reasoning_chars",
        "tokens_in",
        "tokens_out",
    )

    def _record_metrics(
        self,
        state: SessionState,
        before: dict[str, float],
        wall_ms: int,
        *,
        step_phase: str,
    ) -> None:
        """Book one step's cost against the phase that ran it.

        `step_phase` is captured before the handler: a step whose job is to change the phase otherwise
        files its own model calls under the phase it is leaving (the draft step's 14 calls were booked
        as "review", and the per-phase table then argued the review phase never called a model at all).
        """
        now = self._usage_snapshot()
        deltas = {
            "calls": max(0.0, now["calls"] - before["calls"]),
            "model_seconds": max(0.0, now["model_ms"] - before["model_ms"]) / 1000.0,
            "failures": max(0.0, now["failures"] - before["failures"]),
            "prompt_chars": max(0.0, now["prompt_chars"] - before["prompt_chars"]),
            "completion_chars": max(0.0, now["completion_chars"] - before["completion_chars"]),
            "reasoning_chars": max(0.0, now["reasoning_chars"] - before["reasoning_chars"]),
            "tokens_in": max(0.0, now["tokens_in"] - before["tokens_in"]),
            "tokens_out": max(0.0, now["tokens_out"] - before["tokens_out"]),
        }
        for key in self._METRIC_KEYS:
            if key == "model_seconds":
                continue
            state.metrics[key] = float(state.metrics.get(key, 0)) + deltas[key]
        state.metrics["model_seconds"] = float(state.metrics.get("model_seconds", 0)) + deltas["model_seconds"]
        state.metrics["wall_seconds"] = float(state.metrics.get("wall_seconds", 0)) + wall_ms / 1000.0

        # Per-phase attribution: "the run took 25 minutes" is not actionable, "interview took 19 of
        # them, 40 model calls, 61k prompt characters, and 3 of those calls retried" is.
        by_phase = state.metrics.setdefault("by_phase", {})
        entry = by_phase.setdefault(
            step_phase,
            {
                "calls": 0.0,
                "model_seconds": 0.0,
                "wall_seconds": 0.0,
                "steps": 0,
                "prompt_chars": 0.0,
                "completion_chars": 0.0,
                "failures": 0.0,
            },
        )
        entry["calls"] += deltas["calls"]
        entry["model_seconds"] += deltas["model_seconds"]
        entry["wall_seconds"] += wall_ms / 1000.0
        entry["steps"] += 1
        entry["prompt_chars"] += deltas["prompt_chars"]
        entry["completion_chars"] += deltas["completion_chars"]
        entry["failures"] += deltas["failures"]

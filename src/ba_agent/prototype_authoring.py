"""On-demand two-stage Prototype IR authoring, bounded fix loop, and flat session bundle writer."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .config import AppConfig
from .eval_harness import get_eval
from .i18n import fold_accents
from .process_ir import FidelityLedgerEntry
from .prototype_ir import (
    ARCHETYPE_SLOTS,
    COVERAGE_REF_PREFIXES,
    MAX_BODY_TEXT_LEN,
    MAX_EDGE_LABEL_LEN,
    MAX_LABEL_LEN,
    SUPPORTING_REF_PREFIXES,
    VALID_REF_PREFIXES,
    Dataset,
    Prototype,
    PrototypeCoverageReport,
    PrototypeLintReport,
    RowClassification,
    RowClassificationBatchWire,
    Screen,
    ScreenPlan,
    ScreenPlanItem,
    ScreenPlanOutlineWire,
    ScreenPlanWire,
    SkinName,
    Stage2ScreenOutput,
    canonical_prototype_json,
    compute_prototype_coverage,
    enforce_user_story_not_non_ui,
    lint_prototype,
    lint_row_classifications,
    lint_screen_plan,
    plan_to_flow_ir,
    prototype_ir_sha256,
    strict_json_schema,
    wire_to_screen,
)
from .prototype_qa import PrototypeQAReport, run_prototype_qa
from .prototype_renderer import DAISYUI_LICENSE, DAISYUI_VERSION, RENDERER_VERSION
from .schemas import SessionState
from .services import Services, session_model

logger = logging.getLogger(__name__)

_SPEC_REF_RE = re.compile(r"\b(?:FR|US|INT|NFR|DAT|KPI)-\d+\b", re.I)
_UC_LINE_RE = re.compile(r"\b(UC-\d+)\b")
_NON_ID_CHARS_RE = re.compile(r"[^a-z0-9_]+")
STAGE1_CLASSIFY_BATCH_SIZE = 60
INITIAL_MAX_TOKENS = 16384
FALLBACK_SERVER_CONTEXT_TOKENS = 65536
MAX_RETRY_OUTPUT_TOKENS = 65536
CONTEXT_SAFETY_MARGIN_TOKENS = 1024
_PROTOTYPE_BUNDLE_FILES: tuple[str, ...] = (
    "prototype.html",
    "prototype_ir.json",
    "prototype_coverage.json",
    "prototype_metadata.json",
)


class PrototypeAuthoringError(RuntimeError):
    """Raised when a persisted session cannot produce or author a valid Prototype IR."""


class PrototypeSpecInput(BaseModel):
    """Normalised specification extract fed to prototype planning and Stage 2 authoring."""

    session_id: str
    title: str
    domain_summary: str
    actors: list[str]
    rows: list[dict[str, str]]
    uc_context: list[str] = Field(default_factory=list)
    sensitive_tokens: list[str] = Field(default_factory=list)
    language: str = "en"


class PrototypeReviewFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Literal["blocker", "major", "minor"]
    screen_id: str
    evidence: str
    problem: str


class PrototypeReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal["approve", "revise"]
    findings: list[PrototypeReviewFinding] = Field(default_factory=list)


class WrittenPrototypeArtifact(BaseModel):
    name: str
    path: str
    bytes: int
    sha256: str


class PrototypeGenerationResult(BaseModel):
    session_id: str
    language: str
    output_dir: str
    written: list[WrittenPrototypeArtifact]
    prototype: Prototype
    coverage: PrototypeCoverageReport
    lint_report: PrototypeLintReport
    qa_report: PrototypeQAReport
    metadata: dict[str, Any]


@runtime_checkable
class StrictJsonCaller(Protocol):
    """Async strict-JSON model caller contract (injectable for offline testing)."""

    async def complete_json(
        self,
        *,
        call_name: str,
        schema_name: str,
        schema: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, str]:
        """Return ``(raw_json_text, model_id)``."""
        ...


class GatewayStrictJsonCaller:
    """Strict ``json_schema`` caller backed by the configured local OpenAI-compatible endpoint."""

    def __init__(
        self,
        services: Services,
        state: SessionState,
        *,
        model_override: str | None = None,
        wall_timeout_s: float | None = None,
    ) -> None:
        self._services = services
        self._state = state
        self._model_override = model_override
        self._wall_timeout_s = wall_timeout_s

    async def complete_json(
        self,
        *,
        call_name: str,
        schema_name: str,
        schema: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, str]:
        gateway = self._services.gateway
        cfg = self._services.config
        override = self._model_override or session_model(self._state, "diagrammer")
        model_id = await gateway.resolve_model(override)
        if not model_id:
            raise PrototypeAuthoringError("no chat model reachable for prototype authoring")

        profile = cfg.active_profile
        base_url = profile.base_url.rstrip("/")
        wall_timeout_s = (
            float(self._wall_timeout_s)
            if self._wall_timeout_s is not None
            else max(float(profile.request_timeout_s), 300.0)
        )
        timeout = httpx.Timeout(wall_timeout_s, connect=profile.connect_timeout_s)
        payload: dict[str, Any] = {
            "model": model_id,
            "temperature": 0.2,
            "max_tokens": INITIAL_MAX_TOKENS,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "strict": True, "schema": schema},
            },
        }
        headers = {"Authorization": f"Bearer {profile.api_key}"}

        async def _post_once(client: httpx.AsyncClient, body: dict[str, Any]) -> tuple[str, str, int, int, int, float]:
            started = time.perf_counter()
            try:
                resp = await asyncio.wait_for(
                    client.post(f"{base_url}/chat/completions", json=body, headers=headers),
                    timeout=wall_timeout_s,
                )
            except TimeoutError as exc:
                logger.warning(
                    "prototype strict JSON call '%s' timed out after %.1fs wall-clock cap on model '%s'",
                    call_name,
                    wall_timeout_s,
                    model_id,
                )
                raise PrototypeAuthoringError(
                    f"prototype strict JSON call '{call_name}' exceeded wall-clock timeout ({wall_timeout_s:.0f}s)"
                ) from exc
            elapsed = time.perf_counter() - started
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage") or {}
            details = usage.get("completion_tokens_details") or {}
            pt_n = int(usage.get("prompt_tokens") or 0)
            ct_n = int(usage.get("completion_tokens") or 0)
            rt_n = int(details.get("reasoning_tokens") or usage.get("reasoning_tokens") or 0)
            choice = (data.get("choices") or [{}])[0]
            fin = str(choice.get("finish_reason") or "").strip().lower()
            txt = (choice.get("message") or {}).get("content") or ""
            return str(txt), fin, pt_n, ct_n, rt_n, elapsed

        with get_eval().llm_call(call_name, model=model_id, prompt_version="prototype-v1") as handle:
            retried_bounded = False
            retry_max_tokens: int | None = None
            server_ctx: int | None = None
            async with gateway._lane(model_id), httpx.AsyncClient(timeout=timeout) as client:
                content, finish_reason, pt, ct, rt, total_elapsed = await _post_once(client, payload)
                if finish_reason == "length":
                    try:
                        info = await gateway.model_info(model_id)
                    except Exception:  # noqa: BLE001
                        info = None
                    server_ctx = info.context_length if info and info.context_length else FALLBACK_SERVER_CONTEXT_TOKENS
                    headroom = server_ctx - pt - CONTEXT_SAFETY_MARGIN_TOKENS
                    candidate_cap = min(headroom, MAX_RETRY_OUTPUT_TOKENS)
                    if candidate_cap > INITIAL_MAX_TOKENS:
                        retried_bounded = True
                        retry_max_tokens = candidate_cap
                        logger.warning(
                            "prototype strict JSON call '%s' hit finish_reason=length on model '%s' "
                            "(prompt=%d, completion=%d, reasoning=%d, server_ctx=%d); "
                            "retrying once with bounded max_tokens=%d and wall_timeout_s=%.0f",
                            call_name,
                            model_id,
                            pt,
                            ct,
                            rt,
                            server_ctx,
                            retry_max_tokens,
                            wall_timeout_s,
                        )
                        retry_payload = {**payload, "max_tokens": retry_max_tokens}
                        content2, finish_reason2, pt2, ct2, rt2, elapsed2 = await _post_once(client, retry_payload)
                        content = content2
                        finish_reason = finish_reason2
                        pt += pt2
                        ct += ct2
                        rt += rt2
                        total_elapsed += elapsed2
                    else:
                        logger.warning(
                            "prototype strict JSON call '%s' hit finish_reason=length on model '%s' "
                            "(prompt=%d, server_ctx=%d, headroom=%d <= initial %d); no bounded retry headroom",
                            call_name,
                            model_id,
                            pt,
                            server_ctx,
                            headroom,
                            INITIAL_MAX_TOKENS,
                        )
            handle.update(
                latency_s=round(total_elapsed, 3),
                prompt_tokens=pt,
                completion_tokens=ct,
                reasoning_tokens=rt,
                output_tokens=max(0, ct - rt),
                finish_reason=finish_reason or None,
                retried_bounded=retried_bounded,
                retry_max_tokens=retry_max_tokens,
                server_ctx=server_ctx,
                wall_timeout_s=wall_timeout_s,
            )
        return str(content), model_id


def resolve_session_language(state: SessionState, override: str | None = None) -> str:
    """Resolve session UI/authoring language, checking explicit fields before legacy extras/metrics."""
    raw = (override or "").strip()
    fields_set: set[str] = getattr(state, "model_fields_set", set())
    if not raw:
        for attr in ("language", "lang"):
            if attr in fields_set:
                candidate = getattr(state, attr, None)
                if isinstance(candidate, str) and candidate.strip():
                    raw = candidate.strip()
                    break
    if not raw and isinstance(state.model_extra, dict):
        for key in ("language", "lang"):
            candidate = state.model_extra.get(key)
            if isinstance(candidate, str) and candidate.strip():
                raw = candidate.strip()
                break
    if not raw and isinstance(state.metrics, dict):
        for key in ("language", "lang"):
            candidate = state.metrics.get(key)
            if isinstance(candidate, str) and candidate.strip():
                raw = candidate.strip()
                break
    if not raw:
        for attr in ("language", "lang"):
            candidate = getattr(state, attr, None)
            if isinstance(candidate, str) and candidate.strip():
                raw = candidate.strip()
                break
    if not raw:
        return "en"
    norm = raw.lower().replace("_", "-")
    return norm if norm else "en"


def _to_actor_id(raw: str) -> str:
    cleaned = _NON_ID_CHARS_RE.sub("_", fold_accents(raw.strip().lower(), mode="before")).strip("_")
    if not cleaned:
        return ""
    if not cleaned[0].isalpha():
        cleaned = f"actor_{cleaned}"
    return cleaned[:40]


def extract_prototype_spec_input(
    state: SessionState,
    *,
    language_override: str | None = None,
) -> PrototypeSpecInput:
    """Extract UI-relevant specification rows, supporting rows, actors, and UC context from *state*."""
    lang = resolve_session_language(state, override=language_override)
    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    actor_candidates: list[str] = []

    for item in state.ledger:
        rid = (item.id or "").strip()
        if not rid or not rid.startswith(VALID_REF_PREFIXES) or rid in seen_ids:
            continue
        seen_ids.add(rid)
        kind = rid.split("-", 1)[0]
        body = (item.body or item.title or "").strip()
        title_part = (item.title or "").strip()
        text = f"{title_part}: {body}" if title_part and body and title_part != body else (body or title_part or rid)
        rows.append({"id": rid, "kind": kind, "text": text})

    for st in state.generated_stories:
        rid = (st.id or "").strip()
        if not rid or rid in seen_ids or state.story_decisions.get(rid) == "discarded":
            continue
        seen_ids.add(rid)
        rows.append({"id": rid, "kind": "US", "text": (st.story or rid).strip()})
        aid = _to_actor_id(st.role)
        if aid and aid not in actor_candidates:
            actor_candidates.append(aid)

    has_coverage_row = any(r["id"].startswith(COVERAGE_REF_PREFIXES) for r in rows)
    if not has_coverage_row:
        raise PrototypeAuthoringError(
            f"session '{state.session_id}' has no FR-, US-, or KPI- rows available for prototype authoring"
        )

    uc_context: list[str] = []
    uc_source = state.sections.get("use_cases", "") or state.spec_markdown or ""
    for line in uc_source.splitlines():
        if _UC_LINE_RE.search(line):
            stripped = line.strip()
            if stripped:
                uc_context.append(stripped[:300])
                if len(uc_context) >= 16:
                    break

    if not actor_candidates:
        actor_candidates = ["primary_user", "operator"]

    sensitive_tokens: list[str] = []
    if state.plan and state.plan.sponsor.strip():
        sensitive_tokens.append(state.plan.sponsor.strip())

    summary = (
        (state.plan.summary if state.plan and state.plan.summary else "")
        or state.seed
        or state.title
        or state.session_id
    )
    title = (
        (state.plan.project_name if state.plan and state.plan.project_name else "") or state.title or state.session_id
    )

    return PrototypeSpecInput(
        session_id=state.session_id,
        title=title[:MAX_LABEL_LEN],
        domain_summary=summary[:1000],
        actors=actor_candidates,
        rows=rows,
        uc_context=uc_context,
        sensitive_tokens=sensitive_tokens,
        language=lang,
    )


# --------------------------------------------------------------------------- Prompt Builders


_NON_UI_RUBRIC_RULE = (
    'Strictly restrict `"non-ui"` ONLY to KPI/SLA metrics, reporting/analytics obligations, '
    "operations/rollout/staffing/training arrangements or milestones, platform/browser boundary constraints, "
    "and background/scheduled/batch/retention jobs with NO user-visible interface effect. "
    "Any row that changes what a user sees or can do — including user roles, permissions, read-only "
    "entitlements, workflow statuses, workflow state rules or transitions (hold, reopen, escalation), "
    "approvals/countersignatures, validations, user-visible reminders/alerts, or user stories (`US-`) "
    'describing user-facing behaviour or controls — MUST be classified as `"ui"` (interactive screen/widget/action) '
    'or `"noted"` (visible rule, permission, state, or disclosure shown as a note on a screen), NEVER `"non-ui"`.'
)


def build_stage1_system_prompt(*, max_screens: int) -> str:
    return f"""You are a UX information architect authoring Stage 1 (`ScreenPlanWire`) of a Prototype IR.
Return strictly valid JSON matching the schema. Obey these rules strictly:
1. `actors` must use only declared actor IDs (`^[a-z][a-z0-9_]{{0,39}}$`), grouped into at most **3 distinct primary UI swimlanes** across `screens` (merge secondary/back-office roles onto the closest primary UI actor so the screen-flow diagram stays <= 737 pt wide).
2. `screens`: design cohesive screens (between 2 and {max_screens} max; never exceed {max_screens}), each with lowercase snake_case `id`, concise human `title` (`<= {MAX_LABEL_LEN}` chars, prefer <= 28 chars), valid `actor` (at most 3 distinct screen `actor` values total), one `archetype` (`list|detail|form|dashboard|wizard|auth|blank`), concise `purpose` (`<= {MAX_BODY_TEXT_LEN}` chars), and `req_refs`.
3. `start_screen` must equal one screen's `id` in `screens`.
4. `flows`: connect `start_screen` so EVERY screen is reachable and non-start screens can transition cleanly. Keep each edge `label <= {MAX_EDGE_LABEL_LEN}` chars.
5. `req_refs` and `row_classifications`:
   - Use ONLY specification row IDs supplied in the prompt. NEVER invent IDs.
   - Add one `RowClassification` entry for EVERY `FR-`, `US-`, and `KPI-` row (`disposition`: `"ui"`, `"noted"`, or `"non-ui"`, with a 1-line `reason` `<= {MAX_BODY_TEXT_LEN}` chars).
   - {_NON_UI_RUBRIC_RULE}
   - Every `FR-`, `US-`, and `KPI-` row classified `"ui"` or `"noted"` MUST appear in at least one screen's `req_refs`.
6. Plain text ONLY (no HTML tags, no `http://`/`https://` URLs).
7. Session language rule: Write ALL human-visible strings (`title`, `purpose`, flow `label`, `reason`) strictly in the session language specified in the prompt; never mix characters from unrelated scripts or languages."""


def build_stage1_user_prompt(spec_input: PrototypeSpecInput) -> str:
    rows_text = "\n".join(f"- {r['id']} [{r['kind']}]: {r['text']}" for r in spec_input.rows)
    uc_block = (
        ("\nUse-Case Planner Context (do NOT cite UC- IDs as req_refs):\n" + "\n".join(spec_input.uc_context))
        if spec_input.uc_context
        else ""
    )
    return (
        f"Prototype Title: {spec_input.title}\n"
        f"Session language: {spec_input.language}\n"
        f"Domain Summary: {spec_input.domain_summary}\n"
        f"Declared Actors (exact IDs): {spec_input.actors}\n\n"
        f"Specification Rows:\n{rows_text}{uc_block}\n\n"
        f"Plan the screens, flows, and complete FR/US/KPI row classifications in session language '{spec_input.language}'."
    )


def build_stage1_fix_prompt(spec_input: PrototypeSpecInput, prior_json: str, errors: list[str]) -> str:
    err_text = "\n".join(f"- {e}" for e in errors)
    return (
        f"{build_stage1_user_prompt(spec_input)}\n\n"
        f"FIX REQUIRED — previous ScreenPlanWire had these exact lint/validation errors:\n{err_text}\n\n"
        "Targeted repair rule for `budget_flow_width` / `budget_flow_nodes`: consolidate screens onto at most 3 distinct "
        "primary `screen.actor` values and keep screen titles concise so the swimlane flow is <= 737 pt wide.\n\n"
        f"Previous ScreenPlanWire JSON:\n{prior_json[:12000]}\n\n"
        f"Fix EVERY error above and return clean ScreenPlanWire JSON strictly in session language '{spec_input.language}'."
    )


def build_stage1_classify_system_prompt() -> str:
    return f"""You are classifying specification rows for a Prototype IR (`RowClassificationBatchWire`).
Return strictly valid JSON containing `row_classifications`:
1. Classify EVERY `FR-`, `US-`, and `KPI-` row ID supplied in this batch once. NEVER omit an ID and NEVER invent IDs.
2. `disposition`: `"ui"` (interactive screen/widget/action), `"noted"` (visible rule, permission, status, or disclosure shown as a note on a screen), or `"non-ui"`.
   {_NON_UI_RUBRIC_RULE}
3. `reason`: concise 1-line rationale (`<= 160` chars, never exceeding `{MAX_BODY_TEXT_LEN}` chars), plain text only (no HTML/URLs).
4. Session language rule: Write every `reason` strictly in the session language specified in the prompt; never mix characters from unrelated scripts."""


def build_stage1_classify_user_prompt(
    spec_input: PrototypeSpecInput,
    batch_rows: list[dict[str, str]],
    *,
    batch_index: int,
    total_batches: int,
) -> str:
    rows_text = "\n".join(f"- {r['id']} [{r['kind']}]: {r['text'][:320]}" for r in batch_rows)
    return (
        f"Prototype Title: {spec_input.title}\n"
        f"Session language: {spec_input.language}\n"
        f"Domain Summary: {spec_input.domain_summary}\n"
        f"Classification Batch: {batch_index} of {total_batches} ({len(batch_rows)} rows)\n\n"
        f"Rows to Classify:\n{rows_text}\n\n"
        f"Return RowClassificationBatchWire JSON with exact coverage of these {len(batch_rows)} IDs "
        f"in session language '{spec_input.language}'."
    )


def build_stage1_classify_fix_prompt(
    spec_input: PrototypeSpecInput,
    batch_rows: list[dict[str, str]],
    *,
    batch_index: int,
    total_batches: int,
    prior_json: str,
    errors: list[str],
) -> str:
    err_text = "\n".join(f"- {e}" for e in errors)
    return (
        f"{build_stage1_classify_user_prompt(spec_input, batch_rows, batch_index=batch_index, total_batches=total_batches)}\n\n"
        f"FIX REQUIRED — previous batch output had these exact errors:\n{err_text}\n\n"
        f"Previous JSON:\n{prior_json[:12000]}\n\n"
        f"Fix EVERY error above and return valid RowClassificationBatchWire JSON in '{spec_input.language}'."
    )


def build_stage1_outline_system_prompt(*, max_screens: int) -> str:
    return f"""You are a UX information architect authoring Stage 1 (`ScreenPlanOutlineWire`) of a Prototype IR.
All `FR-`/`US-`/`KPI-` rows have already been classified; assign every `"ui"` and `"noted"` row supplied below to cohesive screens.
Return strictly valid JSON matching the schema. Obey these rules strictly:
1. `actors`: use only declared actor IDs (`^[a-z][a-z0-9_]{{0,39}}$`), grouped into at most **3 distinct primary UI swimlanes** across `screens` (merge secondary/back-office roles onto the closest primary UI actor so the screen-flow diagram stays <= 737 pt wide).
2. `screens`: design cohesive screens (between 2 and {max_screens} max; never exceed {max_screens}), each with lowercase snake_case `id`, concise `title` (`<= {MAX_LABEL_LEN}` chars, prefer <= 28 chars), valid `actor` (at most 3 distinct screen `actor` values total), one `archetype` (`list|detail|form|dashboard|wizard|auth|blank`), concise `purpose` (`<= {MAX_BODY_TEXT_LEN}` chars), and `req_refs`.
3. `start_screen` must equal one screen's `id` in `screens`.
4. `flows`: connect `start_screen` so EVERY screen is reachable cleanly. Keep each edge `label <= {MAX_EDGE_LABEL_LEN}` chars.
5. Coverage: EVERY `FR-`/`US-`/`KPI-` ID listed under `UI/Noted Rows to Assign` MUST appear in at least one screen's `req_refs`. Supporting IDs (`INT-`/`NFR-`/`DAT-`) may also be referenced where relevant. NEVER invent IDs.
6. Plain text ONLY (no HTML/URLs). Write ALL text strictly in the session language specified in the prompt."""


def build_stage1_outline_user_prompt(
    spec_input: PrototypeSpecInput,
    ui_noted_rows: list[dict[str, str]],
    supporting_ids: list[str],
) -> str:
    rows_text = "\n".join(f"- {r['id']} [{r['disposition']}]: {r['text'][:240]}" for r in ui_noted_rows)
    uc_block = (
        ("\nUse-Case Planner Context (do NOT cite UC- IDs as req_refs):\n" + "\n".join(spec_input.uc_context))
        if spec_input.uc_context
        else ""
    )
    support_block = (
        f"\nSupporting IDs (optional req_refs, already verified): {supporting_ids}" if supporting_ids else ""
    )
    return (
        f"Prototype Title: {spec_input.title}\n"
        f"Session language: {spec_input.language}\n"
        f"Domain Summary: {spec_input.domain_summary}\n"
        f"Declared Actors (exact IDs): {spec_input.actors}\n\n"
        f"UI/Noted Rows to Assign ({len(ui_noted_rows)} required IDs):\n{rows_text}{support_block}{uc_block}\n\n"
        f"Author ScreenPlanOutlineWire JSON assigning every UI/Noted ID above in session language '{spec_input.language}'."
    )


def build_stage1_outline_fix_prompt(
    spec_input: PrototypeSpecInput,
    ui_noted_rows: list[dict[str, str]],
    supporting_ids: list[str],
    prior_json: str,
    errors: list[str],
) -> str:
    err_text = "\n".join(f"- {e}" for e in errors)
    return (
        f"{build_stage1_outline_user_prompt(spec_input, ui_noted_rows, supporting_ids)}\n\n"
        f"FIX REQUIRED — previous ScreenPlanOutlineWire had these exact lint/validation errors:\n{err_text}\n\n"
        "Targeted repair rule for `budget_flow_width` / `budget_flow_nodes`: consolidate screens onto at most 3 distinct "
        "primary `screen.actor` values and keep screen titles concise so the swimlane flow is <= 737 pt wide.\n\n"
        f"Previous ScreenPlanOutlineWire JSON:\n{prior_json[:24000]}\n\n"
        f"Fix EVERY error above and return clean ScreenPlanOutlineWire JSON strictly in '{spec_input.language}'."
    )


def build_stage2_system_prompt() -> str:
    return f"""You are authoring Stage 2 (`Stage2ScreenOutput`) for ONE Prototype IR screen.
Return strictly valid JSON matching the schema (`screen` + `datasets`). Follow every rule strictly:
1. Preserve the planned `screen.id`, `screen.title`, `screen.actor`, and `screen.archetype` verbatim.
2. Elements FIRST, then Slots (STRICT coherence):
   - Author `screen.elements` first with unique lowercase snake_case `id` values (`^[a-z][a-z0-9_]{{0,39}}$`). Keep element count `<= 18`.
   - Use ONLY allowed slot names for this screen's archetype (`ARCHETYPE_SLOTS`).
   - Place at least one authored element into the screen's slots (NEVER leave all slots empty).
   - CRITICAL: Every element ID listed in `slots.*.element_ids` and `children` MUST match an element defined in `screen.elements`.
3. Navigation & Event Handlers (`on`):
   - Declare at most ONE handler per event trigger (`click`, `submit`, `change`) on each element.
   - Action `kind: "goto"` MUST set `target` to one of the valid screen IDs in the plan.
   - If this screen is NOT `start_screen`, include at least one `button` or `link` in `actions` with `goto` to another valid screen.
4. States: `screen.states` has 1 to 4 unique entries from `default`, `empty`, `loading`, `error`. Screens with a `table` or `form` MUST include `"empty"` or `"error"`.
5. Datasets: every `table` or `chart` referencing `props.dataset` MUST define a matching `DatasetWire` entry in `datasets` (equal column/row widths, `<= 8` cols, `<= 10` rows).
6. Length Caps (no silent truncation; over-length text fails lint):
   - Labels, titles, buttons, badges, tabs, table headers/cells, placeholders: `<= {MAX_LABEL_LEN}` chars.
   - `note.text`, `text.text`, `alert.message`, `card.body`, `modal.body`, `empty_state.message`, `field.hint`, `list.items`, `timeline.events`, `action.text`, `state_waiver`: `<= {MAX_BODY_TEXT_LEN}` chars.
7. Coverage, Safety & Session Language:
   - Cite ONLY spec row IDs listed in the prompt (cover every row assigned to this screen!).
   - Plain text ONLY (no HTML tags, no `http://`/`https://`, no `javascript:`, emails only `@example.com`/`@example.org`, no `>= 9`-digit numbers).
   - Write ALL human-visible text strictly in the session language specified in the prompt; never mix characters from unrelated scripts or languages."""


def build_stage2_user_prompt(
    spec_input: PrototypeSpecInput,
    plan: ScreenPlan,
    item: ScreenPlanItem,
) -> str:
    allowed_slots = list(ARCHETYPE_SLOTS[item.archetype])
    valid_screen_ids = [s.id for s in plan.screens]
    planned_out_flows = [f for f in plan.flows if f.src == item.id]
    relevant_rows = [r for r in spec_input.rows if r["id"] in set(item.req_refs)] or list(spec_input.rows)
    row_cap = 300 if len(relevant_rows) > 15 else None
    rows_text = "\n".join(f"- {r['id']}: {r['text'][:row_cap] if row_cap else r['text']}" for r in relevant_rows)
    all_ids = [r["id"] for r in spec_input.rows]
    flows_text = (
        "\n".join(f"- {f.src} -> {f.dst} ({f.label})" for f in planned_out_flows)
        or "(add return goto back to start_screen or another screen)"
    )
    return (
        f"Prototype Title: {plan.title}\n"
        f"Session language: {spec_input.language}\n"
        f"start_screen: {plan.start_screen}\n"
        f"All valid screen IDs in plan: {valid_screen_ids}\n\n"
        f"Target Screen:\n"
        f"  id: {item.id}\n"
        f"  title: {item.title}\n"
        f"  actor: {item.actor}\n"
        f"  archetype: {item.archetype}\n"
        f"  is_start_screen: {item.id == plan.start_screen}\n"
        f"  allowed slots: {allowed_slots}\n"
        f"  assigned req_refs: {item.req_refs}\n"
        f"  purpose: {item.purpose}\n\n"
        f"Planned outgoing flows:\n{flows_text}\n\n"
        f"Assigned Spec Rows:\n{rows_text}\n"
        f"All valid spec IDs: {all_ids}\n\n"
        f"Author Stage2ScreenOutput JSON strictly in session language '{spec_input.language}'."
    )


def build_stage2_fix_prompt(
    spec_input: PrototypeSpecInput,
    plan: ScreenPlan,
    item: ScreenPlanItem,
    prior_payload: str,
    errors: list[str],
) -> str:
    err_text = "\n".join(f"- {e}" for e in errors)
    return (
        f"{build_stage2_user_prompt(spec_input, plan, item)}\n\n"
        f"FIX REQUIRED — previous Stage2ScreenOutput had these exact validation/lint errors:\n{err_text}\n\n"
        "Targeted repair rules:\n"
        "- `empty_screen_slots`: place at least one existing authored element ID into a valid slot for this archetype.\n"
        "- `dangling_slot_element`: define each named missing element inside `screen.elements` or remove it from `slots`.\n"
        f"- `text_too_long`: rewrite concisely under <= {MAX_LABEL_LEN} (labels/cells) or <= {MAX_BODY_TEXT_LEN} (notes/body).\n"
        f"- `unexpected_script_character`: rewrite strictly in session language '{spec_input.language}'.\n\n"
        f"Previous payload:\n{prior_payload[:16000]}\n\n"
        "Fix EVERY error listed above and return valid Stage2ScreenOutput JSON."
    )


def build_review_system_prompt() -> str:
    return (
        "You are reviewing a generated Prototype IR against its specification rows. "
        "Return strict JSON matching `PrototypeReviewResult`. Every finding MUST cite an exact specification row ID "
        "(e.g. `FR-001`, `US-002`, `KPI-001`) in `evidence`."
    )


def build_review_user_prompt(spec_input: PrototypeSpecInput, proto: Prototype) -> str:
    rows_text = "\n".join(f"- {r['id']}: {r['text']}" for r in spec_input.rows)
    return (
        f"Prototype Title: {proto.title}\n"
        f"Session language: {spec_input.language}\n\n"
        f"Specification Rows:\n{rows_text}\n\n"
        f"Prototype IR Summary JSON:\n{proto.model_dump_json()[:24000]}\n\n"
        "Report any missing requirements, misleading disclosures, or broken flows with exact spec row evidence."
    )


# --------------------------------------------------------------------------- Authoring Loop


def _route_lint_errors_to_screens(
    plan: ScreenPlan,
    proto: Prototype,
    lint_report: PrototypeLintReport,
    stage2_schema_failures: list[str],
) -> dict[str, list[str]]:
    errs_by_screen: dict[str, list[str]] = {}
    for err_msg in stage2_schema_failures:
        matched = False
        for it in plan.screens:
            if f"'{it.id}'" in err_msg:
                errs_by_screen.setdefault(it.id, []).append(err_msg)
                matched = True
        if not matched and plan.screens:
            errs_by_screen.setdefault(plan.screens[0].id, []).append(err_msg)

    for lf in lint_report.errors:
        # Flow-level width/node budgets depend on Stage 1 flows/actors; Stage 2 screen edits cannot change proto.flows.
        if lf.path == "flows" or lf.code in ("budget_flow_width", "budget_flow_nodes"):
            continue
        hit_scr: str | None = None
        if m := re.match(r"(?:prototype\.)?screens\.([a-z0-9_]+)\b", lf.path):
            hit_scr = m.group(1)
        elif m_idx := re.match(r"(?:prototype\.)?screens\[(\d+)\]", lf.path):
            idx_num = int(m_idx.group(1))
            if 0 <= idx_num < len(proto.screens):
                hit_scr = proto.screens[idx_num].id
        elif lf.path.startswith(("datasets.", "prototype.datasets.")):
            parts = lf.path.split(".")
            ds_id = parts[2] if parts[0] == "prototype" else parts[1]
            for scr in proto.screens:
                if any(el.props.get("dataset") == ds_id for el in scr.elements.values()):
                    hit_scr = scr.id
                    break
        if hit_scr and any(it.id == hit_scr for it in plan.screens):
            errs_by_screen.setdefault(hit_scr, []).append(f"[{lf.code}] {lf.path}: {lf.message}")
        elif plan.screens:
            errs_by_screen.setdefault(plan.start_screen, []).append(f"[{lf.code}] {lf.path}: {lf.message}")
    return errs_by_screen


async def classify_prototype_rows(
    spec_input: PrototypeSpecInput,
    *,
    caller: StrictJsonCaller,
    fix_budget: int = 2,
    max_screens: int = 12,
) -> tuple[list[RowClassification], str, int, int]:
    """Run shipped Stage 1 classification on *spec_input* (batched for >60 rows, single-call Stage 1 otherwise)."""
    lang = spec_input.language
    coverage_rows = [r for r in spec_input.rows if r["id"].startswith(COVERAGE_REF_PREFIXES)]
    if not coverage_rows:
        return [], "", 0, 0

    if len(coverage_rows) <= STAGE1_CLASSIFY_BATCH_SIZE:
        s1_schema = strict_json_schema(ScreenPlanWire)
        s1_raw = ""
        s1_errors: list[str] = []
        s1_rounds = 0
        model_id = ""
        for attempt in range(fix_budget + 1):
            with get_eval().stage(f"prototype_stage1_classify_single_r{attempt}"):
                up = (
                    build_stage1_user_prompt(spec_input)
                    if attempt == 0
                    else build_stage1_fix_prompt(spec_input, s1_raw, s1_errors)
                )
                s1_raw, used_model = await caller.complete_json(
                    call_name=f"prototype_stage1_r{attempt}",
                    schema_name="screen_plan",
                    schema=s1_schema,
                    system_prompt=build_stage1_system_prompt(max_screens=max_screens),
                    user_prompt=up,
                )
                model_id = used_model or model_id
                s1_rounds = attempt
                try:
                    pw = ScreenPlanWire.model_validate_json(s1_raw)
                    cand_plan = ScreenPlan.model_validate(pw.model_dump())
                    cand_plan = cand_plan.model_copy(
                        update={"row_classifications": enforce_user_story_not_non_ui(cand_plan.row_classifications)}
                    )
                    lrep = lint_screen_plan(
                        cand_plan,
                        known_spec_rows=spec_input.rows,
                        max_screens=max_screens,
                        sensitive_tokens=spec_input.sensitive_tokens,
                        language=lang,
                    )
                    if lrep.ok:
                        ordered, _ = lint_row_classifications(
                            cand_plan.row_classifications,
                            coverage_rows,
                            sensitive_tokens=spec_input.sensitive_tokens,
                            language=lang,
                        )
                        return ordered, model_id, s1_rounds, 0
                    s1_errors = [f"[{e.code}] {e.path}: {e.message}" for e in lrep.errors]
                except Exception as exc:  # noqa: BLE001
                    s1_errors = [f"stage1_schema_error: {exc}"]
        raise PrototypeAuthoringError(f"Stage 1 classification failed: {'; '.join(s1_errors)}")

    s1_classify_schema = strict_json_schema(RowClassificationBatchWire)
    batches = [
        coverage_rows[i : i + STAGE1_CLASSIFY_BATCH_SIZE]
        for i in range(0, len(coverage_rows), STAGE1_CLASSIFY_BATCH_SIZE)
    ]
    stage1_classify_batches = len(batches)
    classify_sys = build_stage1_classify_system_prompt()
    merged_classifications: list[RowClassification] = []
    s1_rounds = 0
    model_id = ""

    for b_idx, batch_rows in enumerate(batches, start=1):
        b_raw = ""
        b_errors: list[str] = []
        batch_result: list[RowClassification] | None = None
        for attempt in range(fix_budget + 1):
            with get_eval().stage(f"prototype_stage1_classify_b{b_idx}_r{attempt}"):
                up = (
                    build_stage1_classify_user_prompt(
                        spec_input, batch_rows, batch_index=b_idx, total_batches=stage1_classify_batches
                    )
                    if attempt == 0
                    else build_stage1_classify_fix_prompt(
                        spec_input,
                        batch_rows,
                        batch_index=b_idx,
                        total_batches=stage1_classify_batches,
                        prior_json=b_raw,
                        errors=b_errors,
                    )
                )
                b_raw, used_model = await caller.complete_json(
                    call_name=f"prototype_stage1_classify_b{b_idx}_r{attempt}",
                    schema_name="row_classification_batch",
                    schema=s1_classify_schema,
                    system_prompt=classify_sys,
                    user_prompt=up,
                )
                model_id = used_model or model_id
                s1_rounds = max(s1_rounds, attempt)
                try:
                    bw = RowClassificationBatchWire.model_validate_json(b_raw)
                    ordered_batch, brep = lint_row_classifications(
                        bw.row_classifications,
                        batch_rows,
                        sensitive_tokens=spec_input.sensitive_tokens,
                        language=lang,
                    )
                    if brep.ok:
                        batch_result = ordered_batch
                        b_errors = []
                        break
                    b_errors = [f"[{e.code}] {e.path}: {e.message}" for e in brep.errors]
                except Exception as exc:  # noqa: BLE001
                    b_errors = [f"stage1_classify_b{b_idx}_schema_error: {exc}"]
        if batch_result is None:
            raise PrototypeAuthoringError(
                f"Stage 1 batch {b_idx}/{stage1_classify_batches} classification failed: {'; '.join(b_errors)}"
            )
        merged_classifications.extend(batch_result)

    return merged_classifications, model_id, s1_rounds, stage1_classify_batches


async def author_prototype_ir(
    spec_input: PrototypeSpecInput,
    *,
    caller: StrictJsonCaller,
    config: AppConfig,
    skin: SkinName | None = None,
    review: bool | None = None,
) -> tuple[Prototype, PrototypeLintReport, dict[str, Any]]:
    """Run Stage 1 + Stage 2 authoring, bounded ``<= 2`` fix rounds, and optional grounded review."""
    proto_cfg = config.prototype
    max_screens = proto_cfg.max_screens
    fix_budget = min(max(0, int(proto_cfg.max_fix_rounds)), 2)
    use_review = proto_cfg.review if review is None else review
    chosen_skin: SkinName = skin or proto_cfg.skin
    lang = spec_input.language

    s1_schema = strict_json_schema(ScreenPlanWire)
    s1_outline_schema = strict_json_schema(ScreenPlanOutlineWire)
    s2_schema = strict_json_schema(Stage2ScreenOutput)
    review_schema = strict_json_schema(PrototypeReviewResult)

    # ---- Stage 1 ----
    plan: ScreenPlan | None = None
    s1_raw = ""
    s1_errors: list[str] = []
    s1_rounds = 0
    model_id = ""
    coverage_rows = [r for r in spec_input.rows if r["id"].startswith(COVERAGE_REF_PREFIXES)]
    stage1_batched = len(coverage_rows) > STAGE1_CLASSIFY_BATCH_SIZE
    stage1_classify_batches = 0

    if not stage1_batched:
        for attempt in range(fix_budget + 1):
            with get_eval().stage(f"prototype_stage1_r{attempt}"):
                up = (
                    build_stage1_user_prompt(spec_input)
                    if attempt == 0
                    else build_stage1_fix_prompt(spec_input, s1_raw, s1_errors)
                )
                s1_raw, model_id = await caller.complete_json(
                    call_name=f"prototype_stage1_r{attempt}",
                    schema_name="screen_plan",
                    schema=s1_schema,
                    system_prompt=build_stage1_system_prompt(max_screens=max_screens),
                    user_prompt=up,
                )
                s1_rounds = attempt
                try:
                    pw = ScreenPlanWire.model_validate_json(s1_raw)
                    cand_plan = ScreenPlan.model_validate(pw.model_dump())
                    cand_plan = cand_plan.model_copy(
                        update={"row_classifications": enforce_user_story_not_non_ui(cand_plan.row_classifications)}
                    )
                    lrep = lint_screen_plan(
                        cand_plan,
                        known_spec_rows=spec_input.rows,
                        max_screens=max_screens,
                        sensitive_tokens=spec_input.sensitive_tokens,
                        language=lang,
                    )
                    plan = cand_plan
                    if lrep.ok:
                        s1_errors = []
                        break
                    s1_errors = [f"[{e.code}] {e.path}: {e.message}" for e in lrep.errors]
                except Exception as exc:  # noqa: BLE001
                    s1_errors = [f"stage1_schema_error: {exc}"]
    else:
        merged_classifications, model_id, s1_rounds, stage1_classify_batches = await classify_prototype_rows(
            spec_input,
            caller=caller,
            fix_budget=fix_budget,
            max_screens=max_screens,
        )

        class_by_id = {rc.req_id: rc for rc in merged_classifications}
        ui_noted_rows = [
            {
                "id": r["id"],
                "kind": r["kind"],
                "disposition": class_by_id[r["id"]].disposition,
                "text": r["text"],
            }
            for r in coverage_rows
            if class_by_id[r["id"]].disposition in ("ui", "noted")
        ]
        supporting_ids = [r["id"] for r in spec_input.rows if r["id"].startswith(SUPPORTING_REF_PREFIXES)]
        outline_sys = build_stage1_outline_system_prompt(max_screens=max_screens)

        for attempt in range(fix_budget + 1):
            with get_eval().stage(f"prototype_stage1_outline_r{attempt}"):
                up = (
                    build_stage1_outline_user_prompt(spec_input, ui_noted_rows, supporting_ids)
                    if attempt == 0
                    else build_stage1_outline_fix_prompt(spec_input, ui_noted_rows, supporting_ids, s1_raw, s1_errors)
                )
                s1_raw, used_model = await caller.complete_json(
                    call_name=f"prototype_stage1_outline_r{attempt}",
                    schema_name="screen_plan_outline",
                    schema=s1_outline_schema,
                    system_prompt=outline_sys,
                    user_prompt=up,
                )
                model_id = used_model or model_id
                s1_rounds = max(s1_rounds, attempt)
                try:
                    ow = ScreenPlanOutlineWire.model_validate_json(s1_raw)
                    merged_payload = ow.model_dump()
                    merged_payload["row_classifications"] = [rc.model_dump() for rc in merged_classifications]
                    cand_plan = ScreenPlan.model_validate(merged_payload)
                    lrep = lint_screen_plan(
                        cand_plan,
                        known_spec_rows=spec_input.rows,
                        max_screens=max_screens,
                        sensitive_tokens=spec_input.sensitive_tokens,
                        language=lang,
                    )
                    plan = cand_plan
                    if lrep.ok:
                        s1_errors = []
                        break
                    s1_errors = [f"[{e.code}] {e.path}: {e.message}" for e in lrep.errors]
                except Exception as exc:  # noqa: BLE001
                    s1_errors = [f"stage1_outline_schema_error: {exc}"]

    if plan is None:
        raise PrototypeAuthoringError(f"Stage 1 planning failed: {'; '.join(s1_errors)}")

    # ---- Stage 2 per screen ----
    screens_by_id: dict[str, Screen] = {}
    datasets_by_id: dict[str, Dataset] = {}
    raw_s2_outputs: dict[str, str] = {}
    stage2_schema_failures: list[str] = []
    s2_sys = build_stage2_system_prompt()

    async def _author_screen(item: ScreenPlanItem, extra_errors: list[str] | None, tag: str) -> list[str]:
        nonlocal model_id
        up = (
            build_stage2_user_prompt(spec_input, plan, item)
            if not extra_errors
            else build_stage2_fix_prompt(spec_input, plan, item, raw_s2_outputs.get(item.id, ""), extra_errors)
        )
        raw_s2, used_model = await caller.complete_json(
            call_name=f"prototype_stage2_{item.id}_{tag}",
            schema_name="stage2_screen",
            schema=s2_schema,
            system_prompt=s2_sys,
            user_prompt=up,
        )
        model_id = used_model or model_id
        raw_s2_outputs[item.id] = raw_s2
        try:
            parsed = Stage2ScreenOutput.model_validate_json(raw_s2)
            scr = wire_to_screen(parsed.screen)
            screens_by_id[item.id] = scr
            for ds in parsed.datasets:
                datasets_by_id[ds.id] = Dataset(columns=list(ds.columns), rows=[list(r) for r in ds.rows])
            return []
        except Exception as exc:  # noqa: BLE001
            return [f"screen '{item.id}' conversion/schema error: {exc}"]

    for item in plan.screens:
        with get_eval().stage(f"prototype_stage2_{item.id}"):
            stage2_schema_failures.extend(await _author_screen(item, None, "r0"))

    def _assemble_proto() -> Prototype:
        return Prototype(
            prototype_id=re.sub(r"[^a-z0-9_-]+", "-", spec_input.session_id.lower()).strip("-") or "prototype-01",
            title=plan.title,
            skin=chosen_skin,
            actors=list(plan.actors),
            start_screen=plan.start_screen,
            screens=[screens_by_id[it.id] for it in plan.screens if it.id in screens_by_id],
            flows=list(plan.flows),
            datasets=datasets_by_id,
            row_classifications=list(plan.row_classifications),
        )

    proto = _assemble_proto()
    lint_rep = lint_prototype(
        proto,
        known_spec_rows=spec_input.rows,
        max_screens=max_screens,
        sensitive_tokens=spec_input.sensitive_tokens,
        language=lang,
    )
    s2_rounds = 0
    for rnd in range(1, fix_budget + 1):
        if not stage2_schema_failures and lint_rep.ok:
            break
        errs_by_screen = _route_lint_errors_to_screens(plan, proto, lint_rep, stage2_schema_failures)
        if not errs_by_screen:
            break
        s2_rounds = rnd
        stage2_schema_failures = []
        for item in plan.screens:
            if item.id in errs_by_screen:
                with get_eval().stage(f"prototype_fix_r{rnd}_{item.id}"):
                    stage2_schema_failures.extend(await _author_screen(item, errs_by_screen[item.id], f"fix{rnd}"))
        proto = _assemble_proto()
        lint_rep = lint_prototype(
            proto,
            known_spec_rows=spec_input.rows,
            max_screens=max_screens,
            sensitive_tokens=spec_input.sensitive_tokens,
            language=lang,
        )

    # ---- Optional grounded review (default false; shares author's model) ----
    review_info: dict[str, Any] = {
        "enabled": bool(use_review),
        "executed": False,
        "model_caveat": "Optional reviewer shares the author's local model; treat findings as advisory.",
        "open_findings": [],
    }
    if use_review:
        known_ids = {r["id"].upper() for r in spec_input.rows}
        with get_eval().stage("prototype_review"):
            raw_rev, _ = await caller.complete_json(
                call_name="prototype_review",
                schema_name="prototype_review",
                schema=review_schema,
                system_prompt=build_review_system_prompt(),
                user_prompt=build_review_user_prompt(spec_input, proto),
            )
            try:
                rev_parsed = PrototypeReviewResult.model_validate_json(raw_rev)
                kept: list[dict[str, str]] = []
                dropped = 0
                for finding in rev_parsed.findings:
                    cited = {m.group(0).upper() for m in _SPEC_REF_RE.finditer(finding.evidence or "")}
                    if cited & known_ids:
                        kept.append(finding.model_dump())
                    else:
                        dropped += 1
                review_info = {
                    "enabled": True,
                    "executed": True,
                    "verdict": rev_parsed.verdict,
                    "model_caveat": "Optional reviewer shares the author's local model; catch rate is optimistic.",
                    "open_findings": kept,
                    "dropped_ungrounded_count": dropped,
                }
            except Exception as exc:  # noqa: BLE001
                review_info["error"] = str(exc)

    meta = {
        "model_id": model_id or "unknown",
        "stage1_batched": stage1_batched,
        "stage1_classify_batches": stage1_classify_batches,
        "stage1_fix_rounds": s1_rounds,
        "stage2_fix_rounds": s2_rounds,
        "stage1_errors": s1_errors,
        "stage2_schema_failures": stage2_schema_failures,
        "review": review_info,
    }
    return proto, lint_rep, meta


def _write_flat_artifact(directory: Path, name: str, content: str) -> WrittenPrototypeArtifact:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    tmp_target = target.with_name(f".{name}.tmp")
    data = content.encode("utf-8")
    tmp_target.write_bytes(data)
    tmp_target.replace(target)
    return WrittenPrototypeArtifact(
        name=name,
        path=str(target),
        bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def _format_ledger_entries(entries: list[FidelityLedgerEntry]) -> list[dict[str, Any]]:
    return [entry.model_dump() for entry in entries]


async def generate_prototype_for_session(
    services: Services,
    state: SessionState,
    *,
    skin: SkinName | None = None,
    language: str | None = None,
    review: bool | None = None,
    run_chromium: bool = True,
    caller: StrictJsonCaller | None = None,
    model_override: str | None = None,
) -> PrototypeGenerationResult:
    """On-demand end-to-end prototype authoring & flat bundle write for one finished/persisted session."""
    spec_input = extract_prototype_spec_input(state, language_override=language)
    chosen_skin: SkinName = skin or services.config.prototype.skin
    active_caller = caller or GatewayStrictJsonCaller(services, state, model_override=model_override)
    out_dir = services.config.out_dir(state.session_id)

    ev = get_eval()
    with ev.run(
        f"prototype_{state.session_id}",
        {"session_id": state.session_id, "language": spec_input.language, "skin": chosen_skin},
    ):
        proto, lint_rep, auth_meta = await author_prototype_ir(
            spec_input,
            caller=active_caller,
            config=services.config,
            skin=chosen_skin,
            review=review,
        )
        cov = compute_prototype_coverage(proto, spec_input.rows)
        _, flow_ledger = plan_to_flow_ir(proto, enforce_budget=True)

        qa_stage_dir = out_dir / "_render"
        qa_html_path = qa_stage_dir / "prototype.html"
        try:
            html_text, render_meta, qa_rep = await asyncio.to_thread(
                run_prototype_qa,
                proto,
                html_path=qa_html_path if run_chromium else None,
                skin=chosen_skin,
                config=services.config,
                lang=spec_input.language,
                coverage=cov,
                run_chromium=run_chromium,
            )
        finally:
            qa_html_path.unlink(missing_ok=True)

        ir_json = json.dumps(json.loads(canonical_prototype_json(proto)), ensure_ascii=False, indent=2) + "\n"
        cov_json = cov.model_dump_json(indent=2) + "\n"
        ir_sha = prototype_ir_sha256(proto)

        metadata: dict[str, Any] = {
            "session_id": state.session_id,
            "title": proto.title,
            "language": spec_input.language,
            "skin": chosen_skin,
            "model_id": auth_meta["model_id"],
            "renderer_version": RENDERER_VERSION,
            "daisyui_version": DAISYUI_VERSION,
            "daisyui_license": DAISYUI_LICENSE,
            "ir_sha256": ir_sha,
            "html_sha256": render_meta["html_sha256"],
            "raw_bytes": render_meta["raw_bytes"],
            "gzip_bytes": render_meta["gzip_bytes"],
            "chrome_version": qa_rep.chrome_version,
            "unverified_browsers": qa_rep.unverified_browsers,
            "flow_ledger": _format_ledger_entries(flow_ledger),
            "lint_ok": lint_rep.ok,
            "lint_errors": [e.model_dump() for e in lint_rep.errors],
            "lint_warnings": [w.model_dump() for w in lint_rep.warnings],
            "qa_ok": qa_rep.ok,
            "qa_gates": [g.model_dump() for g in qa_rep.gates],
            "coverage_summary": {
                "total": cov.total_coverage_rows,
                "shown": cov.shown_count,
                "noted": cov.noted_count,
                "non_ui": cov.non_ui_count,
                "gap": cov.gap_count,
                "ui_coverage_ratio": cov.ui_coverage_ratio,
                "dangling_refs": cov.dangling_refs,
            },
            "stage1_batched": auth_meta["stage1_batched"],
            "stage1_classify_batches": auth_meta["stage1_classify_batches"],
            "stage1_fix_rounds": auth_meta["stage1_fix_rounds"],
            "stage2_fix_rounds": auth_meta["stage2_fix_rounds"],
            "stage1_errors": auth_meta["stage1_errors"],
            "stage2_schema_failures": auth_meta["stage2_schema_failures"],
            "review": auth_meta["review"],
            "t4_rubric_status": "open",
        }
        meta_json = json.dumps(metadata, ensure_ascii=False, indent=2) + "\n"

        written = [
            _write_flat_artifact(out_dir, "prototype.html", html_text),
            _write_flat_artifact(out_dir, "prototype_ir.json", ir_json),
            _write_flat_artifact(out_dir, "prototype_coverage.json", cov_json),
            _write_flat_artifact(out_dir, "prototype_metadata.json", meta_json),
        ]

        ev.score("lint_ok", 1.0 if lint_rep.ok else 0.0)
        ev.score("qa_ok", 1.0 if qa_rep.ok else 0.0)
        ev.score("coverage_ratio", cov.ui_coverage_ratio)
        ev.score("fix_rounds", auth_meta["stage1_fix_rounds"] + auth_meta["stage2_fix_rounds"])

    return PrototypeGenerationResult(
        session_id=state.session_id,
        language=spec_input.language,
        output_dir=str(out_dir),
        written=written,
        prototype=proto,
        coverage=cov,
        lint_report=lint_rep,
        qa_report=qa_rep,
        metadata=metadata,
    )

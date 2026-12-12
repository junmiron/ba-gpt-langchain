"""Diagram roles: generate Mermaid, validate in code, review with the model, revise once."""

from __future__ import annotations

import hashlib
import re

from ..context import requirements_rendered, spec_excerpt
from ..diagram_renderers import build_renderer_chain, render_with_chain
from ..eval_harness import get_eval
from ..events import Emitter, EventType, null_emitter
from ..mermaid_utils import (
    clean_mermaid,
    close_open_blocks,
    quote_risky_labels,
    validate_mermaid,
)
from ..prompts import render, template_identity
from ..schemas import DiagramSet, MermaidReviewResult, SessionState
from ..services import Services, session_model


def _save_png(services: Services, state: SessionState, position: int, png: bytes) -> str:
    """Write a rendered PNG into the deliverable folder and return its path (empty on failure)."""
    try:
        target = services.config.out_dir(state.session_id) / f"process_diagram_{position}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(png)
    except OSError:
        return ""
    return str(target)


async def render_diagram(
    services: Services,
    state: SessionState,
    item: dict,
    *,
    position: int,
) -> dict:
    """Render one diagram's final code to SVG (and optionally PNG), stamping the source hash.

    Kept separate from :func:`generate_diagrams` because a diagram the reviewer revises must be re-rendered
    afterwards: the live run shipped `process_diagram_1.svg` and `process_diagram_2.svg` with pre-revision
    labels while the `.mmd` files carried the corrected code (CR-03). `code_sha256` rides along so QA can prove
    the SVG on the page came from the code in the bundle instead of trusting the render order.
    """
    cfg = services.config.diagram
    with get_eval().stage(
        "diagram.render",
        session_id=state.session_id,
        position=position,
        diagram_type=str(item.get("diagram_type") or "mermaid"),
    ) as obs:
        code = clean_mermaid(item.get("code") or "")
        item["code"] = code
        chain = build_renderer_chain(cfg, working_dir=services.config.out_dir(state.session_id) / "_render")
        outcome = await render_with_chain("mermaid", code, diagram_id=f"ba-diagram-{position}", chain=chain)
        png_path = ""
        if outcome.result and outcome.result.png:
            # A PNG is a deliverable, so it goes straight into the output folder and only its path is kept in
            # the session state: raw image bytes in `state_json` are not JSON-serialisable and would break every
            # later save.
            png_path = _save_png(services, state, position, outcome.result.png)
        item["svg"] = outcome.result.svg if outcome.result else ""
        item["png_path"] = png_path
        item["render_error"] = outcome.error or ""
        item["provenance"] = outcome.provenance()
        item["code_sha256"] = hashlib.sha256(code.encode("utf-8")).hexdigest()
        render_ok = outcome.result is not None
        obs.update(
            renderer=outcome.result.renderer if outcome.result else "",
            ok=render_ok,
            error=outcome.error or None,
        )
        get_eval().score("acceptance_ok", render_ok, scope="stage")
        return item


async def generate_diagrams(services: Services, state: SessionState, *, emit: Emitter = null_emitter) -> list[dict]:
    with get_eval().stage(
        "diagram.author",
        session_id=state.session_id,
        prompt_version=template_identity("diagram")["sha256"],
    ):
        return await _generate_diagrams_run(services, state, emit=emit)


async def _generate_diagrams_run(
    services: Services, state: SessionState, *, emit: Emitter = null_emitter
) -> list[dict]:
    cfg = services.config.diagram
    system, user = render(
        "diagram",
        project_name=(state.plan.project_name if state.plan else state.title),
        spec_excerpt=spec_excerpt(state, max_chars=5200),
        requirements=requirements_rendered(state),
        max_diagrams=cfg.max_diagrams,
    )
    result = await services.gateway.structured(
        DiagramSet,
        system_prompt=system,
        user_prompt=user,
        role="diagrammer",
        emit=emit,
        step="diagram:generate",
        model_override=session_model(state, "diagrammer"),
    )
    parsed = result.parsed if isinstance(result.parsed, DiagramSet) else None
    if parsed is None or not parsed.diagrams:
        await emit(
            EventType.WARNING,
            {
                "step": "diagram:generate",
                "role": "diagrammer",
                "message": "no diagram produced",
                "detail": (result.error or "")[:300],
            },
        )
        return []

    diagrams: list[dict] = []
    for draft in parsed.diagrams[: cfg.max_diagrams]:
        code = clean_mermaid(draft.code)
        report = validate_mermaid(code)
        lint_ok_first_try = report.ok
        fix_rounds = 0
        if not report.ok:
            # Cheap deterministic repair first — most failures are unquoted labels or a dropped `end`.
            auto_fixed = close_open_blocks(quote_risky_labels(report.code))
            retry = validate_mermaid(auto_fixed)
            if retry.ok:
                await emit(
                    EventType.WARNING,
                    {
                        "step": "diagram:validate",
                        "role": "diagrammer",
                        "message": "auto-fixed Mermaid syntax (quoted labels)",
                    },
                )
                code, report = auto_fixed, retry
            else:
                # The model repairs the auto-fixed code, and the result is judged against that baseline. Comparing
                # with the original draft rejected repairs that were already better than what the model received.
                # When no repair wins, the auto-fixed code is kept — it is still better than the raw draft.
                fix_rounds = 1
                code, report = auto_fixed, retry
                repaired = await _repair(services, state, auto_fixed, retry.errors, emit=emit)
                if repaired:
                    candidate_report = validate_mermaid(repaired)
                    if candidate_report.ok or len(candidate_report.errors) < len(retry.errors):
                        code, report = candidate_report.code, candidate_report

        get_eval().score("lint_ok_first_try", lint_ok_first_try, scope="stage")
        get_eval().score("fix_rounds", fix_rounds, scope="stage")

        item = {
            "title": (draft.title or "Process diagram").strip(),
            "diagram_type": draft.diagram_type or "flowchart",
            "code": code,
            "notes": draft.notes or "",
            "links": [link.model_dump() for link in (draft.links or [])],
            "valid": report.ok,
            "errors": report.errors,
            "warnings": report.warnings,
        }
        # Rendering is a separate step so the revision loop in `_step_diagram` can re-render the corrected code
        # before the bundle ships (CR-03: SVGs of a superseded diagram reached both PDF and HTML).
        diagrams.append(await render_diagram(services, state, item, position=len(diagrams) + 1))

        await emit(
            EventType.DIAGRAM,
            {
                "step": "diagram:generate",
                "role": "diagrammer",
                "title": diagrams[-1]["title"],
                "valid": report.ok,
                "errors": report.errors[:6],
                "code": code,
            },
        )
    return [d for d in diagrams if d["code"]]


async def _repair(
    services: Services, state: SessionState, code: str, errors: list[str], *, emit: Emitter = null_emitter
) -> str:
    review = await review_diagram(
        services, state, {"title": "Repair pass", "code": code}, errors, emit=emit, step="diagram:repair"
    )
    return clean_mermaid(review.get("revised_code", "")) if review else ""


async def review_diagram(
    services: Services,
    state: SessionState,
    diagram: dict,
    validation_errors: list[str],
    *,
    emit: Emitter = null_emitter,
    step: str = "diagram:review",
) -> dict:
    with get_eval().stage(
        "diagram.review",
        session_id=state.session_id,
        step=step,
        prompt_version=template_identity("mermaid_review")["sha256"],
    ):
        return await _review_diagram_run(services, state, diagram, validation_errors, emit=emit, step=step)


async def _review_diagram_run(
    services: Services,
    state: SessionState,
    diagram: dict,
    validation_errors: list[str],
    *,
    emit: Emitter = null_emitter,
    step: str = "diagram:review",
) -> dict:
    system, user = render(
        "mermaid_review",
        title=diagram.get("title", "Diagram"),
        validation_errors=validation_errors or [],
        code=diagram.get("code", ""),
        spec_excerpt=spec_excerpt(state, max_chars=3500),
    )
    result = await services.gateway.structured(
        MermaidReviewResult,
        system_prompt=system,
        user_prompt=user,
        role="mermaid_reviewer",
        emit=emit,
        step=step,
        model_override=session_model(state, "mermaid_reviewer"),
    )
    parsed = result.parsed if isinstance(result.parsed, MermaidReviewResult) else None
    if parsed is None:
        await emit(
            EventType.WARNING,
            {
                "step": step,
                "role": "mermaid_reviewer",
                "message": "diagram reviewer unavailable — keeping the validator's verdict only",
                "detail": (result.error or "")[:300],
            },
        )
        return {
            "approved": not validation_errors,
            "summary": "reviewer unavailable",
            "issues": list(validation_errors),
            "revised_code": "",
        }

    revised = clean_mermaid(parsed.revised_code) if parsed.revised_code else ""
    if revised:
        check = validate_mermaid(revised)
        if not check.ok and len(check.errors) >= max(1, len(validation_errors)):
            # The "fix" is no better than the original — keep what we had.
            await emit(
                EventType.WARNING,
                {
                    "step": step,
                    "role": "mermaid_reviewer",
                    "message": "reviewer's revision did not validate — keeping previous code",
                },
            )
            revised = ""
    return {
        "approved": bool(parsed.approved) and (not validation_errors or bool(revised)),
        "summary": parsed.summary,
        "issues": parsed.issues + list(validation_errors),
        "revised_code": revised,
    }


def primary_diagram(diagrams: list[dict]) -> dict | None:
    """The diagram that ships as ``process_diagram.mmd`` — prefer a valid flowchart."""
    if not diagrams:
        return None
    for diagram in diagrams:
        if diagram.get("valid") and re.search(r"flowchart|graph", str(diagram.get("code", "")), re.I):
            return diagram
    for diagram in diagrams:
        if diagram.get("valid"):
            return diagram
    return diagrams[0]

"""Spike S2 variants: A_mermaid_text, B_ir, C_ir_review, and reviewer benchmark (Plan Section 5.1)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ba_agent.eval_harness import get_eval
from ba_agent.mermaid_utils import (
    _NODE_DECL_RE,
    clean_mermaid,
    close_open_blocks,
    quote_risky_labels,
    validate_mermaid,
)
from ba_agent.process_ir import (
    ProcessDiagram,
    coverage_errors,
    ir_sha256,
    lint_process_diagram,
    narration,
    to_mermaid,
)
from ba_agent.process_review import Review, apply_patches, grounded
from ba_agent.prompts import render as render_prompt
from ba_agent.schemas import DiagramSet, MermaidReviewResult


@dataclass(frozen=True)
class GoldenCase:
    case_id: str
    path: Path
    meta: dict[str, Any]
    spec_rows: list[dict[str, Any]]
    reference_ir: ProcessDiagram
    baseline_mmd: str
    seeded_files: list[Path] = field(default_factory=list)

    def spec_excerpt_text(self) -> str:
        lines = [f"# {self.reference_ir.title}", "", "## Functional & Integration Requirements", ""]
        for row in self.spec_rows:
            lines.append(f"- {row['id']} [{row['kind']}] ({row['actor']}): {row['text']}")
        return "\n".join(lines)

    def requirement_lines(self) -> list[str]:
        return [f"{row['id']} ({row['actor']}): {row['text']}" for row in self.spec_rows]


def load_golden_cases(cases_dir: Path) -> list[GoldenCase]:
    cases: list[GoldenCase] = []
    if not cases_dir.exists():
        return cases
    for case_dir in sorted(p for p in cases_dir.iterdir() if p.is_dir()):
        meta = json.loads((case_dir / "meta.json").read_text(encoding="utf-8"))
        spec_rows = json.loads((case_dir / "spec_rows.json").read_text(encoding="utf-8"))
        ref_ir = ProcessDiagram.model_validate_json((case_dir / "reference_ir.json").read_text(encoding="utf-8"))
        baseline_mmd = (case_dir / "baseline.mmd").read_text(encoding="utf-8")
        seeded_dir = case_dir / "seeded"
        seeded = sorted(seeded_dir.glob("*.json")) if seeded_dir.is_dir() else []
        cases.append(
            GoldenCase(
                case_id=case_dir.name,
                path=case_dir,
                meta=meta,
                spec_rows=spec_rows,
                reference_ir=ref_ir,
                baseline_mmd=baseline_mmd,
                seeded_files=seeded,
            )
        )
    return cases


def _mermaid_coverage_gaps(code: str, links: Sequence[Any], spec_rows: Sequence[dict[str, Any]]) -> int:
    """Estimate A_mermaid_text coverage gaps from declared node ids + links (Plan Section 5.2)."""
    declared_nodes = {m.group("id") for m in _NODE_DECL_RE.finditer(code or "")}
    in_scope = {str(r["id"]) for r in spec_rows if str(r.get("id") or "").startswith(("FR-", "INT-"))}
    covered: set[str] = set()
    dangling = 0
    for link in links or ():
        step_ref = getattr(link, "step_ref", None) or (link.get("step_ref") if isinstance(link, dict) else "")
        row_id = getattr(link, "row_id", None) or (link.get("row_id") if isinstance(link, dict) else "")
        if step_ref in declared_nodes and row_id in in_scope:
            covered.add(row_id)
        elif row_id and row_id not in in_scope:
            dangling += 1
    return len(in_scope - covered) + dangling


def _format_spec_rows(case: GoldenCase) -> str:
    return json.dumps(case.spec_rows, indent=2)


async def run_variant_a(
    gateway: Any,
    case: GoldenCase,
    *,
    repetition: int = 1,
    model_override: str | None = None,
) -> dict[str, Any]:
    """Run Variant A_mermaid_text: existing prompt + validate_mermaid + 1 repair pass."""
    run_id = f"A__{case.case_id}__r{repetition}"
    with get_eval().run(
        run_id,
        {
            "variant": "A_mermaid_text",
            "case_id": case.case_id,
            "prompt_version": "prompts/diagram.md.j2",
            "model": model_override or "default",
            "repetition": repetition,
        },
    ):
        system, user = render_prompt(
            "diagram",
            project_name=case.reference_ir.title,
            spec_excerpt=case.spec_excerpt_text(),
            requirements=case.requirement_lines(),
            max_diagrams=1,
        )
        with get_eval().stage("author", variant="A_mermaid_text"):
            gen = await gateway.structured(
                DiagramSet,
                system_prompt=system,
                user_prompt=user,
                role="diagrammer",
                model_override=model_override,
                step="s2:A:author",
            )
        parsed = gen.parsed if isinstance(gen.parsed, DiagramSet) else None
        if parsed is None or not parsed.diagrams:
            get_eval().score("lint_ok_first_try", False)
            get_eval().score("lint_ok_le_1_round", False)
            get_eval().score("fix_rounds", 1)
            get_eval().score("coverage_gaps", len(case.spec_rows))
            get_eval().score("acceptance_ok", False)
            return {"ok": False, "fix_rounds": 1, "coverage_gaps": len(case.spec_rows), "code": ""}

        draft = parsed.diagrams[0]
        code = clean_mermaid(draft.code)
        report = validate_mermaid(code)
        first_ok = report.ok
        repair_rounds = 0
        if not report.ok:
            auto = close_open_blocks(quote_risky_labels(report.code))
            retry = validate_mermaid(auto)
            if retry.ok:
                code, report = retry.code, retry
            else:
                repair_rounds = 1
                rev_sys, rev_user = render_prompt(
                    "mermaid_review",
                    title=draft.title or case.reference_ir.title,
                    validation_errors=retry.errors,
                    code=auto,
                    spec_excerpt=case.spec_excerpt_text(),
                )
                with get_eval().stage("repair", variant="A_mermaid_text"):
                    rev = await gateway.structured(
                        MermaidReviewResult,
                        system_prompt=rev_sys,
                        user_prompt=rev_user,
                        role="mermaid_reviewer",
                        model_override=model_override,
                        step="s2:A:repair",
                    )
                rev_parsed = rev.parsed if isinstance(rev.parsed, MermaidReviewResult) else None
                if rev_parsed and rev_parsed.revised_code:
                    cand = validate_mermaid(clean_mermaid(rev_parsed.revised_code))
                    if cand.ok or len(cand.errors) < len(retry.errors):
                        code, report = cand.code, cand

        gaps = _mermaid_coverage_gaps(code, draft.links, case.spec_rows)
        get_eval().score("lint_ok_first_try", bool(first_ok))
        get_eval().score("lint_ok_le_1_round", bool(report.ok))
        get_eval().score("fix_rounds", repair_rounds)
        get_eval().score("coverage_gaps", gaps)
        get_eval().score("acceptance_ok", bool(report.ok))
        return {
            "ok": report.ok,
            "lint_ok_first_try": first_ok,
            "fix_rounds": repair_rounds,
            "coverage_gaps": gaps,
            "code": code,
            "errors": list(report.errors),
        }


async def _author_ir_with_fixes(
    gateway: Any,
    case: GoldenCase,
    *,
    variant: str,
    max_fix_rounds: int,
    model_override: str | None,
) -> tuple[ProcessDiagram | None, int, bool, bool, list[str]]:
    author_sys, author_user = render_prompt(
        "process_author",
        project_name=case.reference_ir.title,
        spec_excerpt=case.spec_excerpt_text(),
        spec_rows_json=_format_spec_rows(case),
    )
    with get_eval().stage("author", variant=variant, prompt_version="process_author"):
        res = await gateway.structured(
            ProcessDiagram,
            system_prompt=author_sys,
            user_prompt=author_user,
            role="diagrammer",
            model_override=model_override,
            step=f"s2:{variant}:author",
        )
    ir = res.parsed if isinstance(res.parsed, ProcessDiagram) else None
    if ir is None:
        return None, 0, False, False, ["author produced no valid ProcessDiagram"]

    lint_errs, _ = lint_process_diagram(ir)
    cov_errs = coverage_errors(ir, case.spec_rows)
    all_errs = lint_errs + cov_errs
    lint_ok_first = not lint_errs
    lint_ok_r1 = lint_ok_first
    rounds = 0

    while all_errs and rounds < max_fix_rounds:
        rounds += 1
        fix_sys, fix_user = render_prompt(
            "process_fix",
            spec_rows_json=_format_spec_rows(case),
            current_ir_json=ir.model_dump_json(indent=2),
            errors=all_errs,
        )
        with get_eval().stage("fix", variant=variant, round=rounds, prompt_version="process_fix"):
            fix_res = await gateway.structured(
                ProcessDiagram,
                system_prompt=fix_sys,
                user_prompt=fix_user,
                role="diagrammer",
                model_override=model_override,
                step=f"s2:{variant}:fix:{rounds}",
            )
        cand = fix_res.parsed if isinstance(fix_res.parsed, ProcessDiagram) else None
        if cand is None:
            break
        ir = cand
        lint_errs, _ = lint_process_diagram(ir)
        if rounds == 1:
            lint_ok_r1 = not lint_errs
        cov_errs = coverage_errors(ir, case.spec_rows)
        all_errs = lint_errs + cov_errs

    lint_ok_le_1 = lint_ok_first or lint_ok_r1
    return ir, rounds, lint_ok_first, lint_ok_le_1, all_errs


async def run_variant_b(
    gateway: Any,
    case: GoldenCase,
    *,
    repetition: int = 1,
    max_fix_rounds: int = 2,
    model_override: str | None = None,
) -> dict[str, Any]:
    """Run Variant B_ir: IR authoring + deterministic lint & coverage + up to 2 fix rounds."""
    run_id = f"B__{case.case_id}__r{repetition}"
    with get_eval().run(
        run_id,
        {
            "variant": "B_ir",
            "case_id": case.case_id,
            "prompt_version": "s2_ir_v1",
            "model": model_override or "default",
            "repetition": repetition,
        },
    ):
        ir, fix_rounds, first_ok, lint_ok_le_1, all_errs = await _author_ir_with_fixes(
            gateway, case, variant="B_ir", max_fix_rounds=max_fix_rounds, model_override=model_override
        )
        if ir is None:
            get_eval().score("lint_ok_first_try", False)
            get_eval().score("lint_ok_le_1_round", False)
            get_eval().score("fix_rounds", fix_rounds)
            get_eval().score("coverage_gaps", len(case.spec_rows))
            get_eval().score("acceptance_ok", False)
            return {"ok": False, "fix_rounds": fix_rounds, "coverage_gaps": len(case.spec_rows), "errors": all_errs}

        lint_errs, _ = lint_process_diagram(ir)
        cov_errs = coverage_errors(ir, case.spec_rows)
        mmd = to_mermaid(ir)
        mmd_ok = validate_mermaid(mmd).ok
        lint_ok_now = not lint_errs

        get_eval().score("lint_ok_first_try", first_ok)
        get_eval().score("lint_ok_le_1_round", lint_ok_le_1)
        get_eval().score("fix_rounds", fix_rounds)
        get_eval().score("coverage_gaps", len(cov_errs))
        get_eval().score("acceptance_ok", bool(lint_ok_now and mmd_ok))
        return {
            "ok": lint_ok_now and not cov_errs and mmd_ok,
            "lint_ok_first_try": first_ok,
            "lint_ok_le_1_round": lint_ok_le_1,
            "fix_rounds": fix_rounds,
            "coverage_gaps": len(cov_errs),
            "ir_sha256": ir_sha256(ir),
            "mermaid": mmd,
            "errors": all_errs,
        }


async def run_variant_c(
    gateway: Any,
    case: GoldenCase,
    *,
    repetition: int = 1,
    max_fix_rounds: int = 2,
    max_review_rounds: int = 2,
    model_override: str | None = None,
) -> dict[str, Any]:
    """Run Variant C_ir_review: B_ir + semantic reviewer loop with grounded() and atomic apply_patches()."""
    run_id = f"C__{case.case_id}__r{repetition}"
    with get_eval().run(
        run_id,
        {
            "variant": "C_ir_review",
            "case_id": case.case_id,
            "prompt_version": "s2_ir_review_v1",
            "model": model_override or "default",
            "repetition": repetition,
        },
    ) as run_obs:
        ir, fix_rounds, first_ok, lint_ok_le_1, all_errs = await _author_ir_with_fixes(
            gateway, case, variant="C_ir_review", max_fix_rounds=max_fix_rounds, model_override=model_override
        )
        if ir is None:
            run_obs.update(status="failed_author")
            get_eval().score("approved", False)
            get_eval().score("lint_ok_first_try", False)
            get_eval().score("lint_ok_le_1_round", False)
            get_eval().score("fix_rounds", fix_rounds)
            get_eval().score("coverage_gaps", len(case.spec_rows))
            get_eval().score("acceptance_ok", False)
            return {"ok": False, "status": "failed_author", "errors": all_errs}

        total_findings = 0
        grounded_findings = 0
        dropped_findings = 0
        applied_ops = 0
        rejected_ops = 0
        status = "unresolved"
        open_findings: list[dict[str, Any]] = []

        for r_idx in range(1, max_review_rounds + 1):
            review_sys, review_user = render_prompt(
                "process_review",
                spec_rows_json=_format_spec_rows(case),
                narration=narration(ir),
                current_ir_json=ir.model_dump_json(indent=2),
            )
            with get_eval().stage("review", variant="C_ir_review", round=r_idx, prompt_version="process_review"):
                rev_res = await gateway.structured(
                    Review,
                    system_prompt=review_sys,
                    user_prompt=review_user,
                    role="mermaid_reviewer",
                    model_override=model_override,
                    step=f"s2:C:review:{r_idx}",
                )
            review = rev_res.parsed if isinstance(rev_res.parsed, Review) else None
            if review is None:
                break

            total_findings += len(review.findings)
            kept = [f for f in review.findings if grounded(f, case.spec_rows)]
            grounded_findings += len(kept)
            dropped_findings += len(review.findings) - len(kept)

            if review.verdict == "approve" or not kept:
                status = "approved"
                open_findings = []
                break

            with get_eval().stage("apply", variant="C_ir_review", round=r_idx):
                patched_ir, app_cnt, rej_cnt = apply_patches(ir, kept)
                applied_ops += app_cnt
                rejected_ops += rej_cnt
                ir = patched_ir
            open_findings = [f.model_dump(mode="json") for f in kept]
            if app_cnt == 0:
                break

        lint_errs, _ = lint_process_diagram(ir)
        cov_errs = coverage_errors(ir, case.spec_rows)
        mmd = to_mermaid(ir)
        mmd_ok = validate_mermaid(mmd).ok
        lint_ok_now = not lint_errs
        run_obs.update(status=status)

        get_eval().score("approved", status == "approved")
        get_eval().score("lint_ok_first_try", first_ok)
        get_eval().score("lint_ok_le_1_round", lint_ok_le_1)
        get_eval().score("fix_rounds", fix_rounds)
        get_eval().score("coverage_gaps", len(cov_errs))
        get_eval().score("findings_total", total_findings)
        get_eval().score("findings_grounded", grounded_findings)
        get_eval().score("findings_dropped", dropped_findings)
        get_eval().score("patches_applied", applied_ops)
        get_eval().score("patches_rejected", rejected_ops)
        get_eval().score("acceptance_ok", bool(lint_ok_now and mmd_ok))
        return {
            "ok": lint_ok_now and not cov_errs and mmd_ok,
            "status": status,
            "open_findings": open_findings,
            "fix_rounds": fix_rounds,
            "coverage_gaps": len(cov_errs),
            "findings_total": total_findings,
            "findings_grounded": grounded_findings,
            "findings_dropped": dropped_findings,
            "patches_applied": applied_ops,
            "patches_rejected": rejected_ops,
            "ir_sha256": ir_sha256(ir),
        }


async def run_reviewer_benchmark(
    gateway: Any,
    case: GoldenCase,
    *,
    seeded_file: Path | None = None,
    repetition: int = 1,
    model_override: str | None = None,
) -> dict[str, Any]:
    """Run C's reviewer in isolation on a seeded defective IR (or clean reference IR)."""
    if seeded_file is not None:
        payload = json.loads(seeded_file.read_text(encoding="utf-8"))
        target_ir = ProcessDiagram.model_validate(payload["diagram_ir"])
        expected = list(payload.get("expected") or [])
        mode = f"seeded:{seeded_file.stem}"
    else:
        target_ir = case.reference_ir
        expected = []
        mode = "clean"

    variant_name = "C_reviewer_seeded" if seeded_file is not None else "C_reviewer_clean"
    run_id = f"C_rev__{case.case_id}__{mode.replace(':', '_')}__r{repetition}"
    with get_eval().run(
        run_id,
        {
            "variant": variant_name,
            "case_id": case.case_id,
            "mode": mode,
            "prompt_version": "s2_review_v1",
            "model": model_override or "default",
            "repetition": repetition,
        },
    ):
        review_sys, review_user = render_prompt(
            "process_review",
            spec_rows_json=_format_spec_rows(case),
            narration=narration(target_ir),
            current_ir_json=target_ir.model_dump_json(indent=2),
        )
        with get_eval().stage("review", variant=variant_name, mode=mode, prompt_version="process_review"):
            rev_res = await gateway.structured(
                Review,
                system_prompt=review_sys,
                user_prompt=review_user,
                role="mermaid_reviewer",
                model_override=model_override,
                step=f"s2:C_rev:{mode}",
            )
        review = rev_res.parsed if isinstance(rev_res.parsed, Review) else Review(verdict="approve", findings=[])
        kept = [f for f in review.findings if grounded(f, case.spec_rows)]
        dropped = len(review.findings) - len(kept)

        caught = 0
        false_pos = 0
        if expected:
            cited_ids = {str(f.evidence).upper() for f in kept}
            for exp in expected:
                spec_ref = str(exp.get("spec_ref") or "").upper()
                if any(spec_ref in c for c in cited_ids) or (
                    review.verdict == "revise" and bool(kept) and not spec_ref
                ):
                    caught += 1
        else:
            false_pos = len(kept) if review.verdict == "revise" else 0

        get_eval().score("findings_total", len(review.findings))
        get_eval().score("findings_grounded", len(kept))
        get_eval().score("findings_dropped", dropped)
        if expected:
            get_eval().score("seeded_defects_caught", int(caught == len(expected)))
        else:
            get_eval().score("false_positives", false_pos)
        return {
            "case_id": case.case_id,
            "mode": mode,
            "verdict": review.verdict,
            "findings_total": len(review.findings),
            "findings_grounded": len(kept),
            "findings_dropped": dropped,
            "seeded_defects_caught": caught if expected else None,
            "false_positives": false_pos if not expected else None,
        }

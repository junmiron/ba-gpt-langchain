# Design: First Concept Prototype from Idea Refiner (`add-idea-refiner-prototype`)

## Context

See [proposal.md](proposal.md) (`Why`) for motivation. On branch `add-idea-refiner-prototype` (branched from `harden-idea-refiner` at `842777e`), both subsystems coexist:

- **Idea Refiner**: stores a typed `IdeaBrief` encoded in **wire format** (`IdeaBriefWire` via `brief_to_wire(brief).model_dump()`, verified in `src/ba_agent/workflow.py`) inside `SessionState.idea_brief` and persists `idea_brief.json` in wire format (`src/ba_agent/idea_refiner.py:548`) alongside `idea_brief.md`, deliberately minting zero `FR-`/`US-`/`KPI-` rows.
- **Prototype Generator**: validates `Prototype` IR via `prototype_ir.py`, authors Stage 1/2 screens via strict JSON Schema calls and inline prompt builders in `prototype_authoring.py` (no files under `prompts/`), renders self-contained daisyUI 5.8.3 HTML via `prototype_renderer.py`, runs QA Gates 1–7 via `prototype_qa.py` (unchanged by this design), and joins stakeholder comments read-only via `prototype_feedback.py`.

All 27 Round 1 EGM design-review findings (`F1`–`F19` clear fixes and owner-ratified defaults `E1`–`E8` = option `(a)`) are resolved and locked below. Requirements live in the four delta specs under `specs/`.

## Goals / Non-Goals

**Goals:**
- Reuse the existing Prototype IR, two-stage authoring, renderer, QA, and feedback stack via a session-scoped `source_kind="idea_brief"` profile.
- Preserve byte-identical `"spec"` canonical JSON, `ir_sha256` digests, rendered HTML (`boot_json.strings` untouched), CLI defaults, and `prototype_*` bundle filenames.
- Keep concept-prototype generation strictly on-demand and read-only with respect to SQLite `SessionState` and `idea_brief.*` files.

**Non-Goals:**
- Standalone no-session `--brief-file` / `--out-dir` mode or `generate_concept_prototype_from_brief()` in v1 (`E1` = `(a)` — session-only keeps full feedback parity without `GatewayStrictJsonCaller` or SQLite shims).
- New `PrototypeConfig` / `config.yaml` fields (`E2` = `(a)` — uses module constant `CONCEPT_MAX_SCREENS = 6`).
- Batched Stage 1 classify/outline for briefs with `> 60` usable claims (`E4` = `(a)` — refused cleanly with `PrototypeAuthoringError`).
- Auto-invoking prototype generation inside `WorkflowEngine._step_refine`.
- Minting synthetic `FR-`/`US-`/`KPI-` rows or promoting unconfirmed/inferred claims into settled ledger facts.
- Implementing separate backlog improvements (critic deduplication, objection-surfacing dialogue loop, dataset ID scoping, async Web UI job polling).
- Editing files under `prompts/`, `config.yaml`, `src/ba_agent/config.py`, or `src/ba_agent/prototype_qa.py`.

## Glossary

- **FSD**: Functional Specification Document (the full specification produced after the interview).
- **`boot_json`**: Embedded `<script id="proto-meta" type="application/json">` payload consumed by `RUNTIME_JS` inside `prototype.html`.
- **`non_standard_req_ref` / `dangling_req_ref` / `unconfirmed_claim_missing_disclosure`**: Lint finding codes in `prototype_ir.py` (`non_standard_req_ref` warns on IDs outside standard spec prefixes; `dangling_req_ref` errors on IDs absent from `known_ids`; `unconfirmed_claim_missing_disclosure` errors when an `"idea_brief"` screen references an unconfirmed claim ID without a `note`/`badge` element citing it).
- **`dangling_refs`**: List field inside `PrototypeCoverageReport` (`concept_prototype_coverage.json`) naming unknown referenced IDs.
- **`BA_EVAL_ENABLED`**: Environment flag toggling eval-harness instrumentation; HTML output must be byte-identical regardless of `0` vs `1`.
- **`"ui"` / `"noted"` / `"non-ui"`**: Stage 1 `RowClassification.disposition` values (distinct from coverage statuses `shown` / `noted` / `non-ui` / `gap`).
- **`CID_PATTERN`**: `idea_brief.py` regex `^c[0-9]{1,3}$` validating brief claim IDs.
- **`readiness(brief)`**: Deterministic `idea_brief.py` helper returning `{"ready": bool, "missing": list[str]}`.
- **`flow_ledger` / `t4_rubric_status`**: Existing prototype metadata fields recording collapsed overview screens and the open human rubric gate.

## Decisions

### Decision 1 — `source_kind` discriminator, canonical hash compatibility & prefix parameterization (`src/ba_agent/prototype_ir.py`)
- Add `PrototypeSourceKind = Literal["spec", "idea_brief"]` and `BRIEF_CLAIM_ID_RE = re.compile(r"^c[0-9]{1,3}$")`.
  - *Circular-import note*: `idea_brief.py:10` imports `strict_json_schema` from `prototype_ir.py`, so `BRIEF_CLAIM_ID_RE` MUST be defined locally in `prototype_ir.py` (never imported from `idea_brief.py`). Pin parity with a unit test asserting `BRIEF_CLAIM_ID_RE.pattern == CID_PATTERN`.
- Add `source_kind: PrototypeSourceKind = "spec"` to `Prototype` and `PrototypeWire`, preserved through `wire_to_prototype()` and `prototype_to_wire()`.
- **Hash compatibility**: In `canonical_prototype_json(proto)`, omit `"source_kind"` when `proto.source_kind == "spec"` so every existing `prototype_ir.json` and feedback export retains its exact `ir_sha256` and `raw_bytes` lint budget. Serialize `"source_kind": "idea_brief"` canonically when `"idea_brief"`. External readers inspecting `prototype_ir.json` must use `data.get("source_kind", "spec")`.
- Add shared helper `is_coverage_ref(rid: str, source_kind: PrototypeSourceKind = "spec") -> bool` (checks `COVERAGE_REF_PREFIXES` for `"spec"`, `BRIEF_CLAIM_ID_RE.match(rid)` for `"idea_brief"`).
- Thread `source_kind: PrototypeSourceKind | None = None` and `unconfirmed_ids: Iterable[str] = ()` into `lint_prototype`, `source_kind: PrototypeSourceKind | None = None` into `compute_prototype_coverage` (both resolving `source_kind or proto.source_kind`), and `source_kind: PrototypeSourceKind = "spec"` into `_check_req_refs`, `_coerce_spec_ids`, and `lint_screen_plan`. Do **not** add unused `source_kind` plumbing to `lint_row_classifications` (it checks `batch_rows` membership only).
- When `source_kind == "idea_brief"`:
  - Accept `c[0-9]{1,3}` IDs without `non_standard_req_ref` warnings while keeping `dangling_req_ref` / `dangling_refs` strict.
  - Validate every `row_classifications[i].req_id` against `known_ids` in `lint_screen_plan` and `lint_prototype` (verify zero regressions on existing `"spec"` tests) so hallucinated IDs cannot leak into `non_ui_audit` without a `dangling_req_ref` error.
  - Exclude `scope_out` claim IDs from `known_ids` so citing them triggers `dangling_req_ref`.
  - **Hard disclosure lint (`E3` = `(a)`)**: For every screen referencing any `cid in unconfirmed_ids` (in `scr.req_refs` or any element's `el.req_refs`), require at least one `note` or `badge` element on that screen whose `req_refs` contains `cid`; otherwise emit a blocking `unconfirmed_claim_missing_disclosure` error at `screens.{scr.id}` (routed back to that screen in Stage 2 repair).
  - In `compute_prototype_coverage`, gate `PROSE_CONTEXT_PREFIXES` (`UC-`) and `SUPPORTING_REF_PREFIXES` (`INT-`/`NFR-`/`DAT-`) strictly on `"spec"`, returning `supporting_refs=[]` and `prose_context_ids=[]` for `"idea_brief"`.
  - Guard `ui_denom == 0` degeneracy in `lint_screen_plan` / `lint_prototype` when `known_spec_rows` contains confirmed UI-relevant brief claims (`problem`, `actors`, `desired_outcome`, `scope_in`) so classifying every claim as `"non-ui"` cannot yield a false-green `ui_coverage_ratio = 1.0`.
- *Alternative rejected*: Minting synthetic `FR-` IDs from brief claims — rejected because it violates `idea-brief-ir` provenance and pollutes the ledger.

### Decision 2 — Module constant `CONCEPT_MAX_SCREENS = 6` (`src/ba_agent/prototype_authoring.py`, `E2` = `(a)`)
- Define `CONCEPT_MAX_SCREENS = 6` as a module constant in `src/ba_agent/prototype_authoring.py` (no edits to `src/ba_agent/config.py` or `config.yaml`).
- When `source_kind == "idea_brief"`, compute `effective_max_screens = min(proto_cfg.max_screens, CONCEPT_MAX_SCREENS)`.
- *Rationale*: Caps Stage 1 planned screens and Stage 2 per-screen calls without expanding the audited config surface; Stage 1 batching itself is governed by **row count (`> 60`)**, not `max_screens`.

### Decision 3 — Shared `IdeaBriefWire` loader & brief extraction adapter (`src/ba_agent/prototype_authoring.py`)
- Add shared helper `load_idea_brief_for_session(state: SessionState, session_dir: Path | None) -> IdeaBrief | None` reused by both authoring and feedback ingestion:
  - Both `SessionState.idea_brief` (`workflow.py`) and `<session_dir>/idea_brief.json` (`idea_refiner.py:548`) store **`IdeaBriefWire`** format (`hypothesis_baseline` is pair-list, not dict). Decode via `wire_to_brief(IdeaBriefWire.model_validate(...))` / `wire_to_brief(IdeaBriefWire.model_validate_json(...))`.
  - Check `state.idea_brief` first, then fall back to `<session_dir>/idea_brief.json` (when `session_dir` is provided). Return `None` when neither exists.
  - Wrap `ValidationError`, `OSError`, and JSON decode errors in `PrototypeAuthoringError` so HTTP routes return `409` instead of `500`.
- Extend `PrototypeSpecInput` with default-empty fields: `source_kind: PrototypeSourceKind = "spec"`, `scope_out: list[str]`, `unconfirmed_ids: list[str]`, `clipped_claim_ids: list[str]`, `title_clipped: bool = False`, `hypothesis_clipped: bool = False`, `open_objections: list[str]`, `readiness_missing: list[str]`.
- Signature (`E1` = `(a)` — session-only): `extract_prototype_input_from_brief(state: SessionState, brief: IdeaBrief, *, language_override: str | None = None) -> PrototypeSpecInput`.
- Validation & ordered `3×10` `(status, field)` routing table (`E7` = `(a)`):
  1. Run `lint_idea_brief(brief)`; raise `PrototypeAuthoringError` on any blocking finding (duplicate claim IDs or dangling objection citations).
  2. Check claims strictly in this precedence order:

| Priority | Match condition | Destination |
| --- | --- | --- |
| 1 | `field == "scope_out"` (any `status`: `confirmed`, `inferred`, `unknown`) | Append `f"{claim.id}: {claim.text}"` to `scope_out` only. Never enters `rows`, `unconfirmed_ids`, or `known_ids` (`scope_out` always beats `inferred`). |
| 2 | `status == "unknown"` (any of the 9 remaining fields, incl. `assumptions`) | Excluded from `rows` and `unconfirmed_ids`. Missing required fields travel via `readiness_missing`. |
| 3 | `status == "confirmed"` (all 9 remaining fields, incl. `assumptions`) | Confirmed coverage row under `c<n>`. If `claim.text_clipped`, append `claim.id` to `clipped_claim_ids` and prepend localized `[clipped]` / `[recortado]` before clamping to `MAX_BODY_TEXT_LEN = 400`. |
| 4 | `status == "inferred"` (all 9 remaining fields, incl. `assumptions`) | Unconfirmed coverage row under `c<n>` and `claim.id` added to `unconfirmed_ids`. Prepend localized `[clipped]` / `[recortado]` (if clipped, also added to `clipped_claim_ids`) then `[ASSUMPTION — UNCONFIRMED]` / `[SUPUESTO — SIN CONFIRMAR]` before clamping to `MAX_BODY_TEXT_LEN = 400`. |

  3. **Zero-confirmed refusal gate (`E7` = `(a)`)**: If zero `confirmed` claims exist outside `scope_out` (even if `inferred` claims exist), raise `PrototypeAuthoringError` without writing files.
  4. **Single-call Stage 1 row cap (`E4` = `(a)`)**: If `len(rows) > STAGE1_CLASSIFY_BATCH_SIZE` (`60`), raise `PrototypeAuthoringError` cleanly without writing files (guaranteeing `"idea_brief"` never enters batched Stage 1).
- Other extraction fields:
  - `domain_summary = brief.hypothesis or brief.title`.
  - `title = brief.title[:MAX_LABEL_LEN]`.
  - `language`: reuse `resolve_session_language(state, ...)` with precedence `language_override` -> non-default `resolve_session_language(state)` -> non-default `brief.language` -> `"en"`. Because `wire_to_brief()` always populates `language=wire.language` (`"language" in brief.model_fields_set` is always `True` for persisted briefs loaded via `load_idea_brief_for_session`), checking `model_fields_set` alone would let a default wire `"en"` override an explicit Spanish `state.language == "es"`. `"spec"` mode retains `override -> state -> "en"`.
  - **Concise leading-phrase `actors` extraction (`E8` = `(a)`)**: Split confirmed `actors` claim text on `,`, `;`, `\n`, or ` / `. For each segment, take the leading concise role phrase (up to 4 words before clause breaks `who`, `that`, `which`, `que`, `(`, or `:`), normalize via `_to_actor_id(...)` stripping trailing `_` after `[:40]`, deduplicate preserving order, and fall back to `["primary_user", "operator"]` when empty. Full prose remains in `spec_input.rows`.
  - `brief.objections` map to bounded `open_objections` (`[lens/severity] objection — Q: question_for_user`, capped for prompt size); `readiness(brief)["missing"]` maps to `readiness_missing`.
  - `sensitive_tokens`: `[state.plan.sponsor.strip()]` when `state.plan` and `state.plan.sponsor.strip()` are present, else `[]`.
  - Record `clipped_claim_ids`, `title_clipped`, and `hypothesis_clipped` from the brief's clip marks without mutating the stored `IdeaBrief`.

### Decision 4 — Brief-aware inline Stage 1 / Stage 2 / review prompts (`src/ba_agent/prototype_authoring.py`)
- Leave `"spec"` prompts untouched. All prototype prompts are inline Python builders in `src/ba_agent/prototype_authoring.py` (no files under `prompts/`).
- Use `is_coverage_ref(r["id"], spec_input.source_kind)` in both `author_prototype_ir` (`:873`) and `classify_prototype_rows` (`:730`), and keep `supporting_ids = []` for `"idea_brief"` (`:932`). Because `extract_prototype_input_from_brief` enforces `len(rows) <= 60` (`E4` = `(a)`), `"idea_brief"` always stays on the single-call Stage 1 path.
- For `source_kind == "idea_brief"`:
  - Pass `max_screens = min(proto_cfg.max_screens, CONCEPT_MAX_SCREENS)`.
  - Stage 1 prompts cite only brief claim IDs (`c1..cN`), treat `scope_out` as strict exclusions, keep `unconfirmed_ids` as disclosed assumptions, and include `open_objections` and `readiness_missing` as context.
  - Stage 2 prompts cite only assigned brief claim IDs, instruct adding a `note` or `badge` element citing each referenced `cid in unconfirmed_ids`, and receive `scope_out` plus a bounded `open_objections` summary so Stage 2 does not hallucinate excluded features.
  - **Grounded review matching**: keep `BRIEF_CLAIM_ID_RE = re.compile(r"^c[0-9]{1,3}$")` for whole-ID lint checks, and add unanchored `_BRIEF_REF_RE = re.compile(r"\bc[0-9]{1,3}\b", re.I)` for prose `.finditer(finding.evidence or "")`, normalizing both `cited` and `known_ids` identically (`.lower()` for `"idea_brief"`, `.upper()` for `"spec"`) so lowercase brief findings are never dropped.
- Thread `source_kind=spec_input.source_kind` into `_assemble_proto()` (`Prototype(..., source_kind=...)`, clamping `prototype_id` to `[:64].strip("_-") or "prototype-01"` so `PROTOTYPE_ID_PATTERN` never fails and `localStorage` keys never collide), `lint_screen_plan(...)`, and `lint_prototype(..., unconfirmed_ids=spec_input.unconfirmed_ids)`.

### Decision 5 — Non-clobbering flat bundle, staging path & source selection (`src/ba_agent/prototype_authoring.py`)
- Keep `_PROTOTYPE_BUNDLE_FILES` unchanged for `"spec"`; add `_CONCEPT_BUNDLE_FILES = ("concept_prototype.html", "concept_prototype_ir.json", "concept_prototype_coverage.json", "concept_prototype_metadata.json")` for `"idea_brief"`. Iterate over the selected tuple rather than hardcoding filenames.
- Stage QA HTML under `out_dir / "_render" / html_filename` (`"concept_prototype.html"` vs `"prototype.html"`) to avoid staging collisions; `prototype_qa.py` needs zero edits (`.proto-banner` class and CSP meta tag stay intact).
- Add `"source_kind": spec_input.source_kind` tag to `ev.run(...)` (no effect on `BA_EVAL_ENABLED` HTML parity).
- Metadata preserves `flow_ledger` and `t4_rubric_status: "open"`, adds `"source_kind"`, and for `"idea_brief"` also records:
  - `"brief_readiness": readiness(brief)` (full dict `{"ready": bool, "missing": list[str]}`),
  - `"unconfirmed_claim_ids"`,
  - `"clipped_claim_ids"`, `"title_clipped"`, `"hypothesis_clipped"`,
  - `"scope_out_count"`, `"open_objections_count"`.
- Source-selection error matrix (`generate_prototype_for_session(..., source="auto")`):

| `source` | Spec rows (`FR-`/`US-`/`KPI-`) | Brief exists | Usable & valid (`>=1` confirmed, `<=60` rows, lint-clean) | Outcome |
| --- | --- | --- | --- | --- |
| `"spec"` | Yes | any | any | `"spec"` (`prototype_*`) |
| `"spec"` | No | any | any | `PrototypeAuthoringError` / HTTP `409` / CLI exit `1` (no fallback) |
| `"idea_brief"` | any | Yes | Yes | `"idea_brief"` (`concept_prototype_*`) |
| `"idea_brief"` | any | No or corrupt | — | `PrototypeAuthoringError` / HTTP `409` / CLI exit `1` |
| `"idea_brief"` | any | Yes | No | `PrototypeAuthoringError` / HTTP `409` / CLI exit `1` |
| `"auto"` | Yes | any | any | `"spec"` (`prototype_*`) |
| `"auto"` | No | Yes | Yes | `"idea_brief"` (`concept_prototype_*`) |
| `"auto"` | No | No or invalid/empty | — | `PrototypeAuthoringError` / HTTP `409` / CLI exit `1` |

### Decision 6 — Separate `CONCEPT_UI_STRINGS` table & renderer disclosures (`src/ba_agent/prototype_renderer.py`)
- **Do NOT add `concept_*` keys to `UI_STRINGS`** (`get_ui_strings` copies all keys into `boot_json["strings"]`, which would break `"spec"` HTML byte identity).
- Define a separate `CONCEPT_UI_STRINGS: dict[str, dict[str, str]]` overlaid onto the local `strings` copy **only** when `proto.source_kind == "idea_brief"`, overriding existing keys verbatim (no `boot_json["source_kind"]` added — unused by `RUNTIME_JS`):

| Key | `en` | `es` *(draft pending native review)* |
| --- | --- | --- |
| `banner_prefix` *(followed by ` · {proto.title}`)* | `CONCEPT PROTOTYPE (FROM IDEA BRIEF) — EXPLORATORY, NOT FINAL REQUIREMENTS` | `PROTOTIPO CONCEPTUAL (DESDE BRIEF DE IDEA) — EXPLORATORIO, NO SON REQUISITOS FINALES` |
| `req_panel_label` | `Brief claims for this screen:` | `Afirmaciones del brief en esta pantalla:` |
| `coverage_summary_note` *(`#proto-coverage-note`)* | `Shows {shown} of {total} brief claims; {non_ui} are not shown because they are not interface behaviour` | `Muestra {shown} de {total} afirmaciones del brief; {non_ui} no se muestran porque no son comportamiento de interfaz` |
| `partial_coverage_note` *(`#proto-coverage-note`)* | `Partial coverage: covers {covered} of {total} UI-relevant brief claims ({gaps} uncovered in this {screens}-screen view; see concept_prototype_coverage.json).` | `Cobertura parcial: cubre {covered} de {total} afirmaciones de interfaz ({gaps} sin cubrir en esta vista de {screens} pantallas; consulte concept_prototype_coverage.json).` |
| `error_message` | `Simulated error state; confirm edge-case handling during the requirements interview.` | `Estado de error simulado; confirme el manejo de casos borde durante la entrevista de requisitos.` |

- Always include `"source_kind"` in the returned Python `meta` dict.
- When `scope_out` or clipped flags exist in concept mode, surface a compact disclosure note inside `#proto-coverage-note` so stakeholders see exclusions and truncations without inspecting JSON.

### Decision 7 — Brief-aware feedback ingestion (`src/ba_agent/prototype_feedback.py`, `E6` = `(a)`)
- Add optional metadata fields to `RequirementFeedbackGroup`:
  - `claim_field: str | None = None`
  - `claim_status: str | None = None`
  - `claim_clipped: bool | None = None`
  - `claim_proposed_by: str | None = None`
  Left `None` for `"spec"` prototypes; populated from `IdeaBrief.claims` for `"idea_brief"` prototypes alongside `spec_kind=claim.field`, `spec_title=f"{claim.field} ({claim.status})"`, `spec_text=claim.text`, `known_in_spec=True`.
- Add optional `brief: IdeaBrief | None = None` to `ingest_prototype_feedback(...)` and `_extract_brief_claim_lookup(brief)` (indexing all `brief.claims` so comments referencing `scope_out` / `unknown` claims still resolve).
- When `proto.source_kind == "idea_brief"`:
  - Resolve `brief` from explicit argument, or via shared `load_idea_brief_for_session(state, None)` (CLI passes `brief=load_idea_brief_for_session(state, session_dir)` for disk fallback). If no brief is found, emit a warning and keep items unmatched (never crash or mutate SQLite).
  - Branch warning strings (`:329`, `:373`) and Markdown headings on `source_kind` (`"concept_prototype_ir.json"` / `"brief claim"` vs `"prototype_ir.json"` / `"spec row"`).
  - Write `concept_prototype_feedback_report.json`, `concept_prototype_feedback_report.md`, and `concept_prototype_open_questions.md`.

### Decision 8 — CLI, HTTP & export entrypoints (`src/ba_agent/cli.py`, `src/ba_agent/server/app.py`, `E1` = `(a)`, `E5` = `(a)`)
- `ba-agent prototype generate <session_id> --source {auto,spec,idea_brief}` (default `"auto"`, `session_id` remains required — session-only v1).
- `ba-agent prototype ingest-feedback <session_id> <feedback_file> --source {auto,spec,idea_brief}` (default `"auto"`), always validating the IR via `Prototype.model_validate_json(...)`:

| Flags | IR file loaded | On missing / mismatch |
| --- | --- | --- |
| `--ir-path <p>` | `<p>` (uses loaded `proto.source_kind`) | Exit `1` if missing or contradicts explicit `--source` |
| `--source spec` | `prototype_ir.json` | Exit `1` if missing |
| `--source idea_brief` | `concept_prototype_ir.json` | Exit `1` if missing |
| `--source auto` | Match feedback bundle `ir_sha256` against `prototype_ir.json` and `concept_prototype_ir.json`; if only one exists, use it; if both exist and neither matches, fail exit `1` asking for `--source` / `--ir-path` | Exit `1` if neither exists |

- CLI loads `brief = load_idea_brief_for_session(state, session_dir)` when `proto_model.source_kind == "idea_brief"` and passes `brief=brief` to `ingest_prototype_feedback(...)`.
- `POST /api/sessions/{session_id}/prototype`: add `source: Literal["auto", "spec", "idea_brief"] = "auto"` to `PrototypeGenerateRequest`; return `"source_kind"` and matching `"html_url"`.
- `GET /api/sessions/{session_id}/export` (`E5` = `(a)`): add query parameter `include_concept: bool = False`; skip files whose name starts with `"concept_prototype_"` unless `include_concept=True`.

## Risks / Trade-offs

- **Risk**: Indirect prompt injection or XSS via untrusted free-text brief claims/objections flowing into prompts and HTML. → **Mitigation**: Brief text is treated strictly as untrusted data in inline prompts; `prototype_renderer.py` passes all dynamic strings through `html.escape`, Unicode-escapes `<`/`>` in `boot_json`, and enforces `DELIVERABLE_CSP` + `qa_html_structure`.
- **Risk**: Local LLM may invent `FR-` IDs, cite `scope_out` items, or drop `note`/`badge` disclosures for `unconfirmed_ids`. → **Mitigation**: `lint_screen_plan` / `lint_prototype` reject unknown or `scope_out` IDs (`dangling_req_ref`, including in `row_classifications`) and undisclosed unconfirmed claims (`unconfirmed_claim_missing_disclosure`), triggering bounded repair (`<= 2`).
- **Risk**: Draft Spanish strings in `CONCEPT_UI_STRINGS["es"]` lack native review. → **Mitigation**: Tracked alongside existing `UI_STRINGS["es"]` caveat for native review follow-up.
- **Risk**: Changing `Prototype` schema could alter existing `"spec"` IR hashes. → **Mitigation**: `canonical_prototype_json` omits `"source_kind"` when `"spec"`, pinned by baseline digest test.
- **Risk**: `HIGH` risk class (`AGENTS.md` §13). → **Mitigation**: Full offline tests and Tier 2 checks; no live E2E leg scheduled without owner approval.

## Detailed Implementation

### Task Group 1 — Prototype IR, canonical hash compatibility, lint, and coverage (`src/ba_agent/prototype_ir.py`)
1. Add `PrototypeSourceKind = Literal["spec", "idea_brief"]`, local `BRIEF_CLAIM_ID_RE = re.compile(r"^c[0-9]{1,3}$")`, and `is_coverage_ref(rid, source_kind)`.
2. Add `source_kind: PrototypeSourceKind = "spec"` to `Prototype` and `PrototypeWire`, update `wire_to_prototype` and `prototype_to_wire`.
3. Update `canonical_prototype_json` to omit `"source_kind"` when `proto.source_kind == "spec"`.
4. Thread `source_kind` through `_check_req_refs`, `_coerce_spec_ids`, `lint_screen_plan`, `lint_prototype` (`None -> proto.source_kind`, plus `unconfirmed_ids: Iterable[str] = ()` enforcing `unconfirmed_claim_missing_disclosure`), and `compute_prototype_coverage` (`None -> proto.source_kind`); leave `lint_row_classifications` untouched; validate `row_classifications[i].req_id` against `known_ids`; exclude `scope_out` IDs from `known_ids`; gate `UC-` and `INT-/NFR-/DAT-` checks on `"spec"`; guard `ui_denom == 0` when confirmed UI-relevant claims exist.

### Task Group 2 — `CONCEPT_MAX_SCREENS` constant and brief extraction adapter (`src/ba_agent/prototype_authoring.py`)
1. Add module constant `CONCEPT_MAX_SCREENS = 6` (zero changes to `config.py` / `config.yaml`).
2. Extend `PrototypeSpecInput` with `source_kind`, `scope_out`, `unconfirmed_ids`, `clipped_claim_ids`, `title_clipped`, `hypothesis_clipped`, `open_objections`, and `readiness_missing`.
3. Implement shared `load_idea_brief_for_session(state, session_dir)` decoding `IdeaBriefWire` -> `IdeaBrief` and wrapping errors in `PrototypeAuthoringError`, plus `extract_prototype_input_from_brief(state: SessionState, brief: IdeaBrief, *, language_override: str | None = None)` running `lint_idea_brief`, the ordered `3×10` table (`scope_out` > `unknown` > `confirmed` > `inferred`), zero-confirmed refusal, `<= 60` row cap, concise leading-phrase `actors` extraction, localized prefix-bounded text, clamped `title`, `resolve_session_language` reuse (`model_fields_set` check), `domain_summary`, bounded objections, and safe empty `sensitive_tokens`.

### Task Group 3 — Brief-aware inline prompts and non-clobbering bundle writer (`src/ba_agent/prototype_authoring.py`)
1. Extend inline Stage 1, Stage 2, and optional review prompts for `source_kind == "idea_brief"` (leaving `"spec"` prompts untouched and no edits under `prompts/`); pass `scope_out` and bounded `open_objections` to Stage 2.
2. Add unanchored `_BRIEF_REF_RE = re.compile(r"\bc[0-9]{1,3}\b", re.I)` for grounded review with symmetric casing normalization; use `is_coverage_ref` in `author_prototype_ir` and `classify_prototype_rows`; keep `supporting_ids = []` for `"idea_brief"`; use `min(proto_cfg.max_screens, CONCEPT_MAX_SCREENS)`; pass `unconfirmed_ids=spec_input.unconfirmed_ids` to `lint_prototype`; set `source_kind=spec_input.source_kind` in `_assemble_proto()` and clamp `prototype_id` to `[:64].strip("_-")`.
3. Extract shared `_generate_from_spec_input(...)` iterating over `_PROTOTYPE_BUNDLE_FILES` vs `_CONCEPT_BUNDLE_FILES`, staging QA HTML under `_render/<html_filename>`, tagging `ev.run(...)` with `source_kind`, and writing `brief_readiness` dict plus clip/unconfirmed/exclusion/objection metadata.
4. Add `source: Literal["auto", "spec", "idea_brief"] = "auto"` and optional `brief` to `generate_prototype_for_session` implementing the Decision 5 error matrix (session-only; no standalone helper).

### Task Group 4 — Renderer `CONCEPT_UI_STRINGS` and disclosures (`src/ba_agent/prototype_renderer.py`)
1. Add separate `CONCEPT_UI_STRINGS` (`en` and draft `es`) with exact copy/placeholders from Decision 6, leaving `UI_STRINGS` untouched.
2. Overlay `CONCEPT_UI_STRINGS` onto local `strings` only when `proto.source_kind == "idea_brief"`, omit `boot_json["source_kind"]`, always return `"source_kind"` in Python `meta`, and render compact `scope_out`/clipped disclosures in `#proto-coverage-note` for concept mode.

### Task Group 5 — Brief-aware feedback ingestion (`src/ba_agent/prototype_feedback.py`)
1. Add optional `claim_field`, `claim_status`, `claim_clipped`, and `claim_proposed_by` fields to `RequirementFeedbackGroup` (left `None` for `"spec"`), `_extract_brief_claim_lookup` (indexing all `brief.claims`), and optional `brief: IdeaBrief | None = None` to `ingest_prototype_feedback`.
2. For `proto.source_kind == "idea_brief"`, resolve brief via shared loader (warn + unmatched if missing), populate `claim_*` alongside `spec_*`, branch warning strings (`:329`, `:373`) and Markdown headings on `source_kind`, write `concept_prototype_feedback_report.json`, `concept_prototype_feedback_report.md`, and `concept_prototype_open_questions.md`, and keep SQLite unchanged.

### Task Group 6 — CLI, HTTP, and export entrypoints (`src/ba_agent/cli.py`, `src/ba_agent/server/app.py`)
1. Update `ba-agent prototype generate <session_id>` with `--source {auto,spec,idea_brief}` (default `"auto"`, keeping `session_id` required).
2. Update `ba-agent prototype ingest-feedback` with `--source {auto,spec,idea_brief}`, `ir_sha256` disambiguation in `--source auto`, `--ir-path` precedence table, `Prototype.model_validate_json(...)` validation, and `brief=load_idea_brief_for_session(state, session_dir)` forwarding.
3. Update `PrototypeGenerateRequest` and `POST /api/sessions/{session_id}/prototype` with `source`, returning `source_kind` and matching `html_url`; update `GET /api/sessions/{session_id}/export` with `include_concept: bool = False`, skipping `concept_prototype_*` files unless `True`.

### Task Group 7 — Offline tests, regression parity, and Tier 2 verification
1. Execute full test coverage across `tests/test_prototype_ir.py`, `tests/test_prototype_authoring.py`, `tests/test_prototype_renderer.py`, and `tests/test_prototype_feedback.py` per `tasks.md` Scenario mapping.
2. Run Tier 2 checks (`ruff check`, `ruff format --check`, `mypy src`, `python scripts/config_audit.py`, `python scripts/check_workspace.py --strict`, `openspec validate --all --strict`, `python -m pytest -rs -q`), append a `HIGH` entry to `docs/e2e_pending.md`, and stop without launching a live E2E leg.

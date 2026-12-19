# Spec Delta

## ADDED Requirements

### Requirement: Idea-brief extraction preserves provenance boundaries, exclusions, and caps
The system SHALL extract concept-prototype inputs from a session's `IdeaBrief` on demand (decoding `IdeaBriefWire` from `SessionState.idea_brief` or `<session_dir>/idea_brief.json`) after running `lint_idea_brief`, enforcing the ordered `3×10` `(status, field)` table, refusing briefs with lint errors, zero confirmed claims outside `scope_out`, or more than 60 usable claims, and extracting concise actor IDs.

#### Scenario: Invalid, corrupt, zero-confirmed, or oversized brief is refused without writing files
- **WHEN** concept-prototype generation runs on a corrupt `idea_brief` payload, a brief failing `lint_idea_brief`, a brief with zero confirmed claims outside `scope_out` (including inferred-only briefs), or more than 60 usable claims
- **THEN** authoring raises `PrototypeAuthoringError` (CLI exits non-zero, HTTP returns `409`) without writing partial concept bundle files

#### Scenario: Ordered claim routing preserves distinct roles and concise actor IDs
- **WHEN** `extract_prototype_input_from_brief` processes a valid brief containing `scope_out` (any status), `unknown`, `confirmed` (including `assumptions` and clipped claims), `inferred` (including `assumptions`), prose `actors`, `objections`, and missing readiness fields
- **THEN** `scope_out` beats `inferred` and routes exclusively to exclusions, `unknown` claims are omitted from rows, confirmed claims (including confirmed `assumptions`) map under `c<n>` with clipped IDs flagged, `inferred` claims carry localized unconfirmed prefixes and join `unconfirmed_ids`, `actors` yield concise leading-phrase IDs with fallback `primary_user`/`operator`, and objections and missing readiness entries travel as context

### Requirement: Concept-prototype authoring uses a bounded screen cap and non-clobbering bundle
When authoring from an `IdeaBrief`, the system SHALL run on demand (never inside `Phase.REFINE`), cap planned screens at `min(max_screens, 6)` using a module constant, emit flat `concept_prototype.html`, `concept_prototype_ir.json`, `concept_prototype_coverage.json`, and `concept_prototype_metadata.json` files without overwriting `prototype_*`, and preserve `BA_EVAL_ENABLED` byte parity.

#### Scenario: Brief-sourced generation writes four flat concept files without clobbering spec outputs
- **WHEN** on-demand concept-prototype generation runs for a persisted session
- **THEN** the four `concept_prototype_*` files are written with matching canonical SHA-256 digests, metadata records `source_kind: "idea_brief"`, `brief_readiness` (`{"ready", "missing"}`), `unconfirmed_claim_ids`, `clipped_claim_ids`, `title_clipped`, `hypothesis_clipped`, `scope_out_count`, and `open_objections_count`, existing `prototype_*` and `idea_brief.*` files stay untouched, and `BA_EVAL_ENABLED=0` vs `1` produces byte-identical HTML

#### Scenario: Concept screen budget caps Stage 1 planning and grounded review matches brief IDs
- **WHEN** `author_prototype_ir` runs with `source_kind="idea_brief"` and default config
- **THEN** Stage 1 planning and lint stay on the single-call path enforcing `min(max_screens, 6)` (`6`) rather than `max_screens` (`12`), and optional grounded review retains findings citing known brief claim IDs (`c[0-9]{1,3}`) embedded in prose evidence

### Requirement: CLI, HTTP, and export entrypoints support explicit and automatic source selection
The system SHALL accept `source` (`"auto"`, `"spec"`, or `"idea_brief"`, defaulting to `"auto"`) on `POST /api/sessions/{session_id}/prototype` and `--source` on session-scoped `ba-agent prototype generate`, preferring spec rows in `"auto"` mode, falling back to `IdeaBrief` when no `FR-`/`US-`/`KPI-` rows exist, and excluding `concept_prototype_*` from default export ZIPs unless opted in.

#### Scenario: Auto source selects spec rows when present and IdeaBrief otherwise
- **WHEN** `generate_prototype_for_session` or `POST /api/sessions/{session_id}/prototype` is invoked with `source="auto"`
- **THEN** sessions with `FR-`/`US-`/`KPI-` rows stay on `"spec"` (`prototype.html`), sessions with only an `IdeaBrief` select `"idea_brief"` (`concept_prototype.html`), and sessions with neither fail cleanly (`PrototypeAuthoringError` / HTTP `409` / CLI non-zero)

#### Scenario: Explicit idea_brief source runs even when spec rows exist
- **WHEN** a session has both FSD rows and an `IdeaBrief`, and prototype generation is called with `source="idea_brief"` (or `--source idea_brief`)
- **THEN** generation uses the `IdeaBrief`, writes `concept_prototype_*`, and leaves existing `prototype_*` artifacts untouched

#### Scenario: Default export ZIP excludes concept prototype files unless opted in
- **WHEN** `GET /api/sessions/{session_id}/export` is called on a session containing `concept_prototype_*` artifacts
- **THEN** the default ZIP excludes files prefixed with `concept_prototype_`, whereas `GET /api/sessions/{session_id}/export?include_concept=true` includes them

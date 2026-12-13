# ba_agent.tools

## Overview

The chat agent's contact surface with the session and the filesystem. `chat_tools.py`
builds the six `langchain-core` tools exposed to the model during an interactive interview;
`sandbox.py` is the path allow-list that keeps every model-named file inside the project.
Since the Spanish-support change the tools' category and kind inputs also resolve Spanish
words through accent-folded alias tables derived from `ba_agent.i18n`; English inputs behave
exactly as before. The package re-exports its public names from `tools/__init__.py`. This file
is the generated EGM contract; the human-maintained `README.md` beside it is left untouched.

## Interface

- `tools/__init__.py` — re-exports `Sandbox`, `build_chat_tools`, `get_sandbox` (`__all__`).
- `tools/chat_tools.py`
  - `ChatContext` (dataclass) — the per-session bundle the tools close over: `session_id`,
    `get_state() -> SessionState`, `mutate(fn)` (runs `fn(state) -> str` under the session
    lock and persists the result), `knowledge`, `sandbox`, optional `retriever` (falls back
    to `knowledge` when unset), optional `store`.
  - `build_chat_tools(ctx: ChatContext) -> list[Any]` — builds and returns the six tools
    exposed to the model:
    - `get_session_state()` — current workflow phase, subject coverage and counters.
    - `list_requirements(category="")` — list captured requirements, optional category filter;
      the filter word resolves through `resolve_category_filter` (canonical values plus Spanish
      aliases: funcional, no funcional, integración, datos, reportes); an unknown token keeps the
      historical answer — it matches nothing.
    - `search_knowledge(query, max_results=4)` — search the indexed knowledge base (uploaded
      documents and reference websites) through the retriever.
    - `read_artifact(name)` — read a generated artefact by bare file name; falls back to
      listing the session's available artefacts when the name is invalid or unreadable.
    - `add_ledger_note(kind, title, body, category="functional")` — record a stakeholder
      decision as a ledger item; maps the `category` word onto `RequirementCategory`
      (anything unknown reads as functional) and de-duplicates requirement restatements.
      `kind` also accepts Spanish words (hecho, requisito, riesgo, restriccion, supuesto,
      decision, pregunta abierta) via `_resolve_kind_alias`; a bare Spanish category word as
      kind ("integración", "dato", "reporte") or "requisito no funcional" records a categorised
      requirement row whose category comes from the kind name.
    - `skip_subject(name)` — mark an interview subject not applicable; the name matches subject
      names accent-folded in both directions plus a distinctive-word overlap
      (`_folded_key` / `_subject_match_terms`), accented or not.
  - `resolve_category_filter(word) -> RequirementCategory | None` — the canonical category a
    filter word names (canonical values, Spanish `CATEGORY_LABELS` labels accent-folded, plus
    singular/plural noun forms a model writes), or `None` when nothing matches; callers keep
    their historical answer for `None` (`chat_tools.py: resolve_category_filter`).
  - Spanish alias tables and helpers behind the tools (`chat_tools.py` module level):
    `_CATEGORY_FILTER_ALIASES` (built from `_CANONICAL_CATEGORY_VALUES`), `_KIND_ALIASES_ES`,
    `_KIND_CATEGORY_ALIASES_ES`, `_NFR_ES_QUALIFIERS`, `_CATEGORY_NOISE_WORDS`; helpers
    `_folded_key`, `_category_key`, `_resolve_kind_alias`, `_subject_match_terms`, and
    `_requirement_category`, which now delegates unknown words to `resolve_category_filter`
    before the functional fallback.
- `tools/sandbox.py`
  - `SandboxError(PermissionError)` — raised when a requested path escapes the allow-list.
  - `Sandbox(writable_roots, readable_roots=None)` — `resolve(path, *, write=False)`,
    `read_text(path, max_chars=20_000)`, `write_text(path, content)`.
  - `get_sandbox(config=None) -> Sandbox` — builds the sandbox from `AppConfig`: writable
    roots are outputs, data and uploads; readable roots are outputs, data and `docs`.

Imports from outside the package: `ba_agent.i18n` (`CATEGORY_LABELS`, `NFR_CATEGORY_ES`,
`STOPWORDS_ES`, `fold_accents`), `ba_agent.retriever.document_citation`, `ba_agent.schemas`
(`LedgerItem`, `LedgerKind`, `RequirementCategory`, `SessionState`), `ba_agent.config`
(`AppConfig`, `get_config`), and `langchain_core.tools.tool`.

## Invariants

- Every path a model can name is resolved (`Path.resolve()`, symlinks included) and checked
  against the allow-list roots; anything outside raises `SandboxError`
  (`sandbox.py: Sandbox.resolve`).
- `Sandbox` preserves root order and never sorts it: a relative path anchors on the first
  matching root, and for reads the root where the file actually exists wins
  (`sandbox.py: Sandbox.__init__` / `Sandbox.resolve`).
- The two mutating tools (`add_ledger_note`, `skip_subject`) run through `ChatContext.mutate`,
  so they take the per-session lock and cannot race a workflow step running concurrently
  (`chat_tools.py` module docstring; both tools return `await ctx.mutate(apply)`).
- `read_artifact` strips any directory component (`Path(name).name`) before use, so a
  model-supplied `../other_session/spec.md` cannot leak another session's artefacts — the
  sandbox checks roots, not session ownership (`chat_tools.py: read_artifact`).
- `add_ledger_note` de-duplicates requirement restatements: `find_similar` + `absorb` refine
  the existing ledger row instead of appending a second one
  (`chat_tools.py: add_ledger_note`).
- Read caps: `read_artifact` truncates at 12,000 chars; `search_knowledge` clamps
  `max_results` into 1..8; `Sandbox.read_text` truncates at `max_chars` (default 20,000).
- Spanish aliasing is additive: every alias table carries Spanish-only keys and identifiers
  and enum tokens stay canonical (design D1 — `chat_tools.py: _KIND_ALIASES_ES` comment), so
  English inputs behave exactly as before — unknown category words still read as functional
  (`chat_tools.py: _requirement_category`), unknown kinds still return the same "Invalid kind"
  message, and an unknown category filter token still matches nothing
  (`chat_tools.py: list_requirements`).
- Resolution mechanics: `_folded_key` is accent-insensitive in both directions ("integración"
  folds to "integracion") and normalises hyphens/underscores to spaces; `_category_key` strips
  the requirement noun via `_CATEGORY_NOISE_WORDS`; `resolve_category_filter` returns `None`
  for unknown words so callers keep their historical answer
  (`chat_tools.py: _folded_key` / `_category_key` / `resolve_category_filter`).
- When a Spanish kind name carries a category ("requisito no funcional", "integración",
  "dato", "reporte"), that category outranks the `category` argument for the ledger row
  (`chat_tools.py: add_ledger_note` — `resolved_category or _requirement_category(category)`).
- `skip_subject` matching combines a folded-key substring check in both directions with a
  distinctive-word overlap of 4+ letter folded tokens excluding Spanish stopwords
  (`chat_tools.py: skip_subject` / `_subject_match_terms`), so "marca datos como no
  aplicables" still finds the "Datos e Integraciones" subject, accented or not.

## Side Effects

- Disk: `Sandbox.read_text` / `Sandbox.write_text` read and write inside the sandbox roots
  (`write_text` creates parent directories); `read_artifact` reads through
  `ctx.sandbox.read_text`.
- Knowledge base: `search_knowledge` calls `retriever.ainvoke(query)` against the indexed
  knowledge base (uploaded documents and reference websites).
- Session state: `add_ledger_note` and `skip_subject` mutate `SessionState` through
  `ctx.mutate` and persist the result via the session store.

## Verification

- Run: `uv run pytest` — the offline suite; `pyproject.toml` `addopts` already excludes
  `-m live`, and `testpaths = ["tests"]`.
- Direct coverage for this package: `tests/test_chat_tools.py` (tool set and behaviour,
  including `test_build_chat_tools_exposes_exactly_the_documented_tool_set`),
  `tests/test_units.py` (`Sandbox` resolve / escape units), and
  `tests/test_spanish_support.py` — `test_chat_tool_category_filter_resolves_spanish_aliases`
  pins the Spanish alias resolution (`resolve_category_filter`, `_folded_key`).
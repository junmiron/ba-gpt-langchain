## Context

Today the diagram lane has two SVG producers: local `mmdc` (`mermaid_utils.render_svg_local`) and an optional remote service
(`BA_KROKI_URL` / `diagram.validator_url` → `mermaid_utils.render_svg`). In `roles/diagram.py:render_diagram`, the remote
result wins whenever it is non-empty (`if not svg and cfg.local_renderer:`); local runs only if there was none.
Post-processing (`mermaid_utils.normalize_svg_root`, per-diagram root id via `-I`, vector labels via `VECTOR_MERMAID_CONFIG`,
`--no-font-embed`) is tuned to `mmdc`.

Ground truth verified in `.scratch/changes/diagram-ir/P0.md` against commit `1c66f68`:
- `mermaid_utils.py:499` (`render_svg`), `:408` (`render_svg_local`), `:362` (`normalize_svg_root`), `:109` (`VECTOR_MERMAID_CONFIG`)
- `roles/diagram.py:34-78` (`render_diagram`)
- `config.py:297-314` (`DiagramConfig`), `:487` (`BA_KROKI_URL`)
- `artifacts/qa.py:1162-1192` (`audit_pdf` inline `<foreignObject>` and `<text>` checks; no XML/geometry/external-ref predicates yet)
- `artifacts/html.py:189` (`_EXECUTABLE_SVG_RE`)
- `export.py:113-165` (`write_deliverables` → `metadata.json` and `pdf_qa.json`)

## Goals / Non-Goals

**Goals**
- One acceptance contract for any SVG producer, so a bad SVG can never win.
- Producer-independent normalisation and id namespacing.
- Renderer provenance in QA and the manifest.
- Zero change in output for today's default configuration (`mmdc` only).

**Non-Goals**
- Adopting Kroki, or using it as a second-opinion validator for Mermaid.
- The diagram IR, Graphviz, BPMN, C4 (separate changes).
- Changing Mermaid authoring, validation or the repair ladder.

## Decisions

### D1. Renderer interface keyed by kind (`src/ba_agent/diagram_renderers.py`)

```python
class DiagramRenderer(Protocol):
    name: str                      # "mmdc", "remote"
    kinds: frozenset[str]          # {"mermaid"} for both today
    def version(self) -> str: ...  # cached; "unknown" if it cannot be determined
    async def render(self, kind: str, source: str, *, diagram_id: str) -> RenderResult | None: ...

@dataclass(frozen=True)
class RenderResult:
    svg: str
    renderer: str
    renderer_version: str
    png: bytes | None = None
```

`None` means "no result" (down, timeout, empty, non-SVG). Exceptions inside a renderer are caught at the chain boundary and
recorded as an `Attempt` (`outcome="error"`), never propagated as a run failure.

**Why:** later changes add Graphviz and others behind the same interface, with the chain keyed by kind.

### D2. Ordered chain with accept-then-fallback

```python
async def render_with_chain(
    kind: str,
    source: str,
    *,
    diagram_id: str,
    chain: Mapping[str, Sequence[DiagramRenderer]],
    accept: Callable[..., AcceptanceVerdict] = accept_svg,
) -> Outcome:
    attempts: list[Attempt] = []
    for renderer in chain.get(kind, ()):
        try:
            res = await renderer.render(kind, source, diagram_id=diagram_id)
        except Exception as exc:
            attempts.append(Attempt(renderer.name, "error", (f"{type(exc).__name__}: {exc}",), safe_version(renderer)))
            continue
        if res is None:
            attempts.append(Attempt(renderer.name, "no_result", reasons_if_any, safe_version(renderer)))
            continue
        verdict = accept(res.svg, kind=kind, source=source)
        if verdict.ok:
            normalised = normalise_svg(res.svg, diagram_id=diagram_id)
            return Outcome(result=replace(res, svg=normalised), attempts=tuple(attempts))
        attempts.append(Attempt(renderer.name, "rejected", verdict.reasons, res.renderer_version))
    return Outcome(result=None, attempts=tuple(attempts))
```

Default chain for `mermaid`: `[MmdcRenderer]` (when `local_renderer` is True). With a remote configured (`validator_url` set):
`[RemoteRenderer, MmdcRenderer]` (preserving today's precedence). The behavioural change is only that a remote SVG failing
acceptance now falls through to `mmdc` instead of winning and failing QA later.

**Alternative rejected:** make `mmdc` primary and remote a validator. That is the "cross-validator" role the review argued
against: `mmdc` already fails on bad syntax, and a different Mermaid version in the remote would raise false disagreements.

### D3. Acceptance = the existing QA predicates, shared (`src/ba_agent/artifacts/svg_checks.py`)

Acceptance runs, per producer SVG:
1. Well-formed XML (`check_well_formed_xml`: bounded `ElementTree` check rejecting `<!ENTITY` declarations and verifying root `<svg>`).
2. Non-degenerate root geometry (`check_usable_geometry`: `viewBox` or positive `width`/`height` resolvable).
3. No `<foreignObject>` (`check_no_foreign_object`).
4. Native `<text>` labels present when the source expects labels (`check_native_text_labels`).
5. No external references or scripts (`check_no_external_refs`: reuses `EXECUTABLE_SVG_RE` plus non-fragment `href`/`xlink:href`/`url(...)` checks).

`artifacts/qa.py` and `artifacts/html.py` import these predicates from `svg_checks.py` so there is one definition and
acceptance can never be weaker than QA. `mermaid_utils.render_svg` remains the low-level HTTP transport helper so existing
transport unit tests remain intact; acceptance runs at the chain boundary (`render_with_chain`).

### D4. Normalisation after acceptance, for every producer (`svg_checks.normalise_svg`)

Root-geometry normalisation (`normalize_svg_root` semantics: explicit `width`/`height` from `viewBox`, drop `max-width` style;
or synthesise `viewBox` from positive `width`/`height`) and per-diagram element-id prefixing (`normalise_svg(svg, diagram_id=...)`)
run on the *accepted* SVG regardless of producer.

To guarantee **byte-identical** output on `mmdc` SVGs produced with `-I {diagram_id}`, if the root `<svg>` element already
carries `id="{diagram_id}"`, `normalise_svg` only ensures root geometry (which `mmdc` already passed through) and leaves
inner element ids untouched. When the root `<svg>` lacks `diagram_id` (e.g., a remote SVG with `id="my-svg"` or no `id`),
`normalise_svg` sets root `id="{diagram_id}"`, prefixes inner `id="..."` attributes with `{diagram_id}-`, and rewrites
matching `#id` / `url(#id)` / `href="#id"` references. Running `normalise_svg` a second time is a no-op (idempotent).

### D5. Provenance

Each figure records `{"renderer": str | None, "renderer_version": str, "attempts": [{"renderer", "outcome", "reasons", "renderer_version"}]}`
in `item["provenance"]`, surfaced in `pdf_qa.json` under `checks["diagram_provenance"]` and in `metadata.json` under
`diagram_provenance` (as well as inside `metadata["qa"]["checks"]["diagram_provenance"]`). Readers treat `diagram_provenance`
as optional so older bundles remain valid. `code_sha256` stays a hash of `code` only.

### D6. Configuration compatibility

`BA_KROKI_URL` and `diagram.validator_url` keep their meaning and map to `RemoteRenderer` ahead of `MmdcRenderer`. No new
config fields are added (keeping `config_audit.py` clean with 0 dead fields and 0 `config.yaml` drift).

## Risks / Trade-offs

- **Refactor of the `mmdc` path** may subtly change bytes. Mitigation: golden SVG comparison on all committed `.mmd` fixtures
  captured before edits, with the default configuration, as the gate for the change.
- **Version detection** (`mmdc --version`, remote headers / `/health`) adds a subprocess or request. Mitigation: cache per
  executable path / endpoint; `"unknown"` is always allowed and network/subprocess errors never fail a render.
- **Acceptance vs existing `audit_pdf` behaviour**: `audit_pdf` keeps its existing `hard_failures` set for backward
  compatibility with existing stubbed tests (which pass minimal `<svg>` snippets without `viewBox`), while sharing the exact
  `check_no_foreign_object` and `check_native_text_labels` predicates.

## Migration Plan

1. Capture golden SVGs on existing fixtures with default `mmdc` config.
2. Add `artifacts/svg_checks.py` and wire `qa.py`, `html.py`, and `mermaid_utils.py` to it.
3. Add `diagram_renderers.py` (`DiagramRenderer`, `MmdcRenderer`, `RemoteRenderer`, `render_with_chain`).
4. Update `roles/diagram.py:render_diagram` and `export.py:write_deliverables` for chain rendering and provenance.
5. Verify golden byte-identity, chain tests, adversarial predicate tests, full pytest suite, lint/types, and `openspec validate --all --strict`.

"""Ordered diagram renderer chain with shared SVG acceptance and provenance."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal, Protocol

from . import mermaid_utils
from .config import DiagramConfig
from .graphviz_swimlane import find_neato, graphviz_semver, render_process_svg
from .i18n import Language
from .process_ir import ProcessDiagram
from .svg_checks import AcceptanceVerdict, accept_svg, normalise_svg

_MMDC_VERSION_CACHE: dict[str, str] = {}
_REMOTE_VERSION_CACHE: dict[str, str] = {}


@dataclass(frozen=True)
class RenderResult:
    """Raw SVG (and optional PNG bytes) returned by one diagram renderer."""

    svg: str
    renderer: str
    renderer_version: str
    png: bytes | None = None


@dataclass(frozen=True)
class Attempt:
    """One producer's attempt recorded for provenance."""

    renderer: str
    outcome: Literal["accepted", "rejected", "no_result", "error"]
    reasons: tuple[str, ...] = ()
    renderer_version: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "renderer": self.renderer,
            "outcome": self.outcome,
            "reasons": list(self.reasons),
            "renderer_version": self.renderer_version,
        }


@dataclass(frozen=True)
class Outcome:
    """Final result of running the ordered renderer chain for one diagram."""

    result: RenderResult | None
    attempts: tuple[Attempt, ...] = field(default_factory=tuple)
    error: str | None = None

    def provenance(self) -> dict[str, Any]:
        return {
            "renderer": self.result.renderer if self.result else None,
            "renderer_version": self.result.renderer_version if self.result else "unknown",
            "attempts": [attempt.to_dict() for attempt in self.attempts],
        }


class DiagramRenderer(Protocol):
    """Producer interface keyed by diagram kind."""

    name: str
    kinds: frozenset[str]

    def version(self) -> str: ...

    async def render(
        self, kind: str, source: str, *, diagram_id: str, language: Language = "en"
    ) -> RenderResult | None: ...


def _safe_version(renderer: DiagramRenderer) -> str:
    try:
        ver = (renderer.version() or "").strip()
    except Exception:  # noqa: BLE001 - version probing must never fail a render
        return "unknown"
    return ver or "unknown"


class MmdcRenderer:
    """Local ``mermaid-cli`` (``mmdc``) producer for Mermaid diagrams."""

    name: str = "mmdc"
    kinds: frozenset[str] = frozenset({"mermaid"})

    def __init__(self, *, working_dir: Path, timeout: float = 120.0, want_png: bool = False) -> None:
        self.working_dir = working_dir
        self.timeout = timeout
        self.want_png = want_png
        self.last_error: str | None = None

    def version(self) -> str:
        binary = mermaid_utils.mermaid_cli()
        if not binary:
            return "unknown"
        cached = _MMDC_VERSION_CACHE.get(binary)
        if cached is not None:
            return cached
        detected = "unknown"
        try:
            proc = subprocess.run(
                [binary, "--version"],
                capture_output=True,
                text=True,
                timeout=15,
                stdin=subprocess.DEVNULL,
            )
            if proc.returncode == 0:
                line = (proc.stdout or "").strip().splitlines()[0].strip() if (proc.stdout or "").strip() else ""
                if line:
                    detected = line
        except Exception:  # noqa: BLE001 - version probing is best-effort only
            detected = "unknown"
        _MMDC_VERSION_CACHE[binary] = detected
        return detected

    async def render(
        self, kind: str, source: str, *, diagram_id: str, language: Language = "en"
    ) -> RenderResult | None:
        # `language` is accepted for Protocol parity; mermaid sources arrive already localized.
        if kind not in self.kinds:
            self.last_error = f"unsupported diagram kind: {kind}"
            return None
        svg, png, error = mermaid_utils.render_svg_local(
            source,
            self.working_dir,
            timeout=self.timeout,
            want_png=self.want_png,
            svg_id=diagram_id,
        )
        self.last_error = error
        if not svg:
            return None
        return RenderResult(svg=svg, renderer=self.name, renderer_version=self.version(), png=png)


class RemoteRenderer:
    """Optional remote Mermaid renderer (``BA_KROKI_URL`` / ``diagram.validator_url``)."""

    name: str = "remote"
    kinds: frozenset[str] = frozenset({"mermaid"})

    def __init__(self, endpoint: str, *, timeout: float = 20.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout
        self.last_error: str | None = None

    def version(self) -> str:
        return _REMOTE_VERSION_CACHE.get(self.endpoint, "unknown")

    async def _probe_version(self) -> str:
        if self.endpoint in _REMOTE_VERSION_CACHE:
            return _REMOTE_VERSION_CACHE[self.endpoint]
        detected = "unknown"
        try:
            import httpx

            async with httpx.AsyncClient(timeout=min(self.timeout, 5.0)) as client:
                getter = getattr(client, "get", None)
                if callable(getter):
                    resp = await getter(f"{self.endpoint}/health")
                    if getattr(resp, "status_code", 0) == 200:
                        header_ver = resp.headers.get("x-kroki-version") if hasattr(resp, "headers") else None
                        if header_ver:
                            detected = str(header_ver).strip() or "unknown"
                        else:
                            payload = resp.json()
                            if isinstance(payload, dict):
                                ver = payload.get("version")
                                if isinstance(ver, dict):
                                    kroki = ver.get("kroki")
                                    if isinstance(kroki, dict) and kroki.get("number"):
                                        detected = str(kroki["number"]).strip() or "unknown"
                                elif isinstance(ver, str) and ver.strip():
                                    detected = ver.strip()
        except Exception:  # noqa: BLE001 - version probing must never block or fail rendering
            detected = "unknown"
        _REMOTE_VERSION_CACHE[self.endpoint] = detected
        return detected

    async def render(
        self, kind: str, source: str, *, diagram_id: str, language: Language = "en"
    ) -> RenderResult | None:
        # `language` is accepted for Protocol parity; mermaid sources arrive already localized.
        if kind not in self.kinds:
            self.last_error = f"unsupported diagram kind: {kind}"
            return None
        svg, error = await mermaid_utils.render_svg(source, self.endpoint, timeout=self.timeout)
        self.last_error = error
        if not svg:
            return None
        ver = await self._probe_version()
        return RenderResult(svg=svg, renderer=self.name, renderer_version=ver)


class GraphvizRenderer:
    """Local Graphviz ``neato -n`` swimlane renderer for ``process`` IR JSON payloads."""

    name: str = "graphviz"
    kinds: frozenset[str] = frozenset({"process"})

    def __init__(
        self,
        *,
        timeout: float = 30.0,
        lane_mode: str = "bands_friendly",
        language: Language = "en",
    ) -> None:
        self.timeout = timeout
        self.lane_mode = lane_mode
        # The session language rides on the renderer instance (set by build_renderer_chain); the
        # renderer Protocol's render() stays keyword-compatible with every existing implementer.
        self.language = language
        self.last_error: str | None = None

    def version(self) -> str:
        try:
            binary = find_neato()
        except FileNotFoundError:
            return "unknown"
        return graphviz_semver(binary)

    async def render(
        self, kind: str, source: str, *, diagram_id: str, language: Language | None = None
    ) -> RenderResult | None:
        lang = language or self.language
        if kind not in self.kinds:
            self.last_error = f"unsupported diagram kind: {kind}"
            return None
        try:
            binary = find_neato()
        except FileNotFoundError as exc:
            self.last_error = str(exc)
            return None
        try:
            ir = ProcessDiagram.model_validate_json(source)
            svg = render_process_svg(
                ir,
                slug=diagram_id,
                lane_mode=self.lane_mode,
                neato_bin=binary,
                timeout=self.timeout,
                language=lang,
            )
        except Exception as exc:  # noqa: BLE001 - renderer failures fall through cleanly
            self.last_error = f"{type(exc).__name__}: {exc}"
            return None
        self.last_error = None
        return RenderResult(svg=svg, renderer=self.name, renderer_version=self.version())


def build_renderer_chain(
    cfg: DiagramConfig,
    *,
    working_dir: Path,
    language: Language = "en",
) -> dict[str, list[DiagramRenderer]]:
    """Build the ordered renderer chain per diagram kind from config.

    Default for ``mermaid``: ``[mmdc]`` (when ``local_renderer`` is enabled).
    When ``validator_url`` (``BA_KROKI_URL``) is configured: ``[remote, mmdc]``.
    ``process`` uses ``[graphviz]`` (``neato -n`` ``bands_friendly``).
    """
    mermaid_chain: list[DiagramRenderer] = []
    if cfg.validator_url:
        mermaid_chain.append(RemoteRenderer(cfg.validator_url))
    if cfg.local_renderer:
        mermaid_chain.append(
            MmdcRenderer(
                working_dir=working_dir,
                timeout=cfg.render_timeout_seconds,
                want_png=cfg.emit_png,
            )
        )
    process_chain: list[DiagramRenderer] = [
        GraphvizRenderer(timeout=min(float(cfg.render_timeout_seconds), 60.0), language=language),
    ]
    return {"mermaid": mermaid_chain, "process": process_chain}


async def render_with_chain(
    kind: str,
    source: str,
    *,
    diagram_id: str,
    chain: Mapping[str, Sequence[DiagramRenderer]],
    accept: Callable[..., AcceptanceVerdict] = accept_svg,
    language: Language = "en",
) -> Outcome:
    """Try each configured renderer for *kind* until one yields an accepted SVG."""
    attempts: list[Attempt] = []
    last_error: str | None = None
    candidates = chain.get(kind, ())
    if not candidates:
        return Outcome(result=None, attempts=(), error=None)

    for renderer in candidates:
        try:
            res = await renderer.render(kind, source, diagram_id=diagram_id, language=language)
        except Exception as exc:  # noqa: BLE001 - renderer failures fall through to the next candidate
            reason = f"{type(exc).__name__}: {exc}"
            last_error = reason
            attempts.append(
                Attempt(
                    renderer=renderer.name,
                    outcome="error",
                    reasons=(reason,),
                    renderer_version=_safe_version(renderer),
                )
            )
            continue

        if res is None:
            err = getattr(renderer, "last_error", None)
            reasons = (str(err),) if err else ()
            if err:
                last_error = str(err)
            attempts.append(
                Attempt(
                    renderer=renderer.name,
                    outcome="no_result",
                    reasons=reasons,
                    renderer_version=_safe_version(renderer),
                )
            )
            continue

        verdict = accept(res.svg, kind=kind, source=source)
        if verdict.ok:
            normalised_svg = normalise_svg(res.svg, diagram_id=diagram_id)
            accepted_result = replace(res, svg=normalised_svg)
            attempts.append(
                Attempt(
                    renderer=renderer.name,
                    outcome="accepted",
                    reasons=(),
                    renderer_version=res.renderer_version or _safe_version(renderer),
                )
            )
            return Outcome(result=accepted_result, attempts=tuple(attempts), error=None)

        last_error = "; ".join(verdict.reasons)
        attempts.append(
            Attempt(
                renderer=renderer.name,
                outcome="rejected",
                reasons=verdict.reasons,
                renderer_version=res.renderer_version or _safe_version(renderer),
            )
        )

    return Outcome(result=None, attempts=tuple(attempts), error=last_error)

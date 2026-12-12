"""Minimal, zero-overhead evaluation harness (Design Section 15.5).

With ``BA_EVAL_ENABLED`` unset or falsey, :func:`get_eval` returns a :class:`NoOpEval` whose context
managers and :meth:`score` calls do nothing. When enabled, :class:`JsonlEval` always writes structured
JSONL records under :func:`default_eval_dir` (``.scratch/eval/runs`` by default) and optionally
forwards traces, spans, generations, and scores to a local Langfuse server when credentials are
present. Langfuse failures are logged at DEBUG and never fail a pipeline run.
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlparse

log = logging.getLogger(__name__)

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9._-]+")

_ACTIVE_EVAL: contextvars.ContextVar[Eval | None] = contextvars.ContextVar("ba_active_eval", default=None)
_RUN_ID: contextvars.ContextVar[str] = contextvars.ContextVar("ba_eval_run_id", default="")
_RUN_FILE: contextvars.ContextVar[Path | None] = contextvars.ContextVar("ba_eval_run_file", default=None)
_STAGE_STACK: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar("ba_eval_stage_stack", default=())
_PROMPT_VERSION_STACK: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar(
    "ba_eval_prompt_version_stack", default=()
)


@runtime_checkable
class Eval(Protocol):
    """Thin evaluation contract wrapped around pipeline runs, stages, and model calls."""

    def run(self, run_id: str, meta: dict[str, Any]) -> AbstractContextManager[Any]: ...

    def stage(self, name: str, **attrs: Any) -> AbstractContextManager[Any]: ...

    def llm_call(self, name: str, model: str, prompt_version: str, **kw: Any) -> AbstractContextManager[Any]: ...

    def score(self, name: str, value: float | bool | str, *, scope: str = "trace") -> None: ...


class _NoOpHandle:
    """Observation handle returned by :class:`NoOpEval`."""

    def update(self, **fields: Any) -> None:
        return None


_NOOP_HANDLE = _NoOpHandle()


class NoOpEval:
    """Zero-overhead default implementation when evaluation is disabled."""

    def run(self, run_id: str, meta: dict[str, Any]) -> AbstractContextManager[Any]:
        return nullcontext(_NOOP_HANDLE)

    def stage(self, name: str, **attrs: Any) -> AbstractContextManager[Any]:
        return nullcontext(_NOOP_HANDLE)

    def llm_call(self, name: str, model: str, prompt_version: str, **kw: Any) -> AbstractContextManager[Any]:
        return nullcontext(_NOOP_HANDLE)

    def score(self, name: str, value: float | bool | str, *, scope: str = "trace") -> None:
        return None


_NOOP_EVAL = NoOpEval()


@dataclass
class ObservationHandle:
    """Mutable attribute collector yielded from :meth:`JsonlEval` context managers."""

    fields: dict[str, Any] = field(default_factory=dict)

    def update(self, **fields: Any) -> None:
        for key, value in fields.items():
            if value is not None:
                self.fields[key] = value


def is_eval_enabled() -> bool:
    """Return ``True`` when ``BA_EVAL_ENABLED`` is set to a truthy flag."""
    return os.environ.get("BA_EVAL_ENABLED", "").strip().lower() in _TRUTHY


def default_eval_dir() -> Path:
    """Root directory where ``<run_id>/run.jsonl`` files are written."""
    configured = os.environ.get("BA_EVAL_DIR", "").strip()
    return Path(configured) if configured else Path(".scratch/eval/runs")


def current_prompt_version() -> str:
    """Most specific ``prompt_version`` pushed onto the enclosing eval context, if any."""
    stack = _PROMPT_VERSION_STACK.get()
    return stack[-1] if stack else ""


def _safe_run_segment(run_id: str) -> str:
    cleaned = _SAFE_SEGMENT_RE.sub("_", (run_id or "").strip()).strip("._")
    return cleaned or "run"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        try:
            return _json_safe(model_dump())
        except Exception:  # noqa: BLE001 - best-effort serialization for arbitrary telemetry fields
            pass
    return str(value)


def _extract_langfuse_env() -> tuple[str, str, str] | None:
    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY", "").strip()
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY", "").strip()
    if not (public_key and secret_key):
        return None
    base_url = (
        os.environ.get("LANGFUSE_BASE_URL", "").strip()
        or os.environ.get("LANGFUSE_HOST", "").strip()
        or "http://127.0.0.1:3000"
    )
    return (public_key, secret_key, base_url)


class LangfuseForwarder:
    """Optional Langfuse v3+ OpenTelemetry client wrapper that never raises to callers."""

    def __init__(
        self,
        *,
        public_key: str = "",
        secret_key: str = "",
        base_url: str = "http://127.0.0.1:3000",
        client: Any = None,
    ) -> None:
        self._public_key = public_key
        self._secret_key = secret_key
        self._base_url = base_url
        self._client = client
        self._init_attempted = client is not None

    @classmethod
    def from_env(cls) -> LangfuseForwarder | None:
        creds = _extract_langfuse_env()
        if creds is None:
            return None
        return cls(public_key=creds[0], secret_key=creds[1], base_url=creds[2])

    def _is_reachable(self) -> bool:
        try:
            parsed = urlparse(self._base_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError as exc:
            log.debug("langfuse endpoint unreachable (%s): %s", self._base_url, exc)
            return False

    def _ensure_client(self) -> Any:
        if self._init_attempted:
            return self._client
        self._init_attempted = True
        if not self._is_reachable():
            return None
        try:
            from langfuse import Langfuse
        except Exception as exc:  # noqa: BLE001 - optional dev dependency may be absent
            log.debug("langfuse SDK not installed; continuing with JSONL only: %s", exc)
            return None
        try:
            try:
                self._client = Langfuse(
                    public_key=self._public_key,
                    secret_key=self._secret_key,
                    base_url=self._base_url,
                    timeout=5,
                )
            except TypeError:
                self._client = Langfuse(
                    public_key=self._public_key,
                    secret_key=self._secret_key,
                    host=self._base_url,
                )
        except Exception as exc:  # noqa: BLE001 - misconfigured or unreachable Langfuse must not break runs
            log.debug("langfuse client init failed: %s", exc)
            self._client = None
        return self._client

    @contextmanager
    def observe_run(self, run_id: str, meta: dict[str, Any]) -> Iterator[Any]:
        client = self._ensure_client()
        if client is None:
            yield None
            return
        with ExitStack() as stack:
            obs = None
            try:
                start_obs = getattr(client, "start_as_current_observation", None)
                if callable(start_obs):
                    obs = stack.enter_context(
                        start_obs(
                            as_type="span",
                            name=f"run:{run_id}",
                            metadata=_json_safe(meta),
                        )
                    )
                    update_span_trace = getattr(obs, "update_trace", None)
                    tags = [str(meta["variant"])] if meta.get("variant") else None
                    if callable(update_span_trace):
                        update_span_trace(
                            session_id=run_id,
                            metadata=_json_safe(meta),
                            tags=tags,
                        )
                    else:
                        update_trace = getattr(client, "update_current_trace", None)
                        if callable(update_trace):
                            update_trace(
                                session_id=run_id,
                                metadata=_json_safe(meta),
                                tags=tags,
                            )
            except Exception as exc:  # noqa: BLE001
                log.debug("langfuse observe_run setup failed: %s", exc)
                obs = None
            try:
                yield obs
            finally:
                try:
                    flush = getattr(client, "flush", None)
                    if callable(flush):
                        flush()
                except Exception as exc:  # noqa: BLE001
                    log.debug("langfuse flush failed: %s", exc)

    @contextmanager
    def observe_span(
        self,
        *,
        as_type: str,
        name: str,
        model: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> Iterator[Any]:
        client = self._ensure_client()
        if client is None:
            yield None
            return
        with ExitStack() as stack:
            obs = None
            try:
                start_obs = getattr(client, "start_as_current_observation", None)
                if callable(start_obs):
                    kwargs: dict[str, Any] = {
                        "as_type": as_type,
                        "name": name,
                        "metadata": _json_safe(metadata or {}),
                    }
                    if as_type == "generation" and model:
                        kwargs["model"] = model
                    obs = stack.enter_context(start_obs(**kwargs))
            except Exception as exc:  # noqa: BLE001
                log.debug("langfuse observe_span(%s) setup failed: %s", name, exc)
                obs = None
            yield obs

    @staticmethod
    def update_observation(obs: Any, fields: dict[str, Any]) -> None:
        if obs is None:
            return
        try:
            update = getattr(obs, "update", None)
            if not callable(update):
                return
            payload: dict[str, Any] = {"metadata": _json_safe(fields)}
            tokens_in = fields.get("tokens_in")
            tokens_out = fields.get("tokens_out")
            if isinstance(tokens_in, (int, float)) or isinstance(tokens_out, (int, float)):
                payload["usage_details"] = {
                    "input": int(tokens_in or 0),
                    "output": int(tokens_out or 0),
                }
            if fields.get("error"):
                payload["level"] = "ERROR"
                payload["status_message"] = str(fields["error"])
            update(**payload)
        except Exception as exc:  # noqa: BLE001
            log.debug("langfuse observation update failed: %s", exc)

    def record_score(self, name: str, value: float | bool | str, *, scope: str = "trace") -> None:
        client = self._ensure_client()
        if client is None:
            return
        try:
            if isinstance(value, bool):
                score_val: float | str = 1.0 if value else 0.0
                data_type = "BOOLEAN"
            elif isinstance(value, str):
                score_val = value
                data_type = "CATEGORICAL"
            else:
                score_val = float(value)
                data_type = "NUMERIC"

            if scope == "stage" and callable(getattr(client, "score_current_span", None)):
                client.score_current_span(name=name, value=score_val, data_type=data_type)
            elif callable(getattr(client, "score_current_trace", None)):
                client.score_current_trace(name=name, value=score_val, data_type=data_type)
        except Exception as exc:  # noqa: BLE001
            log.debug("langfuse score(%s) failed: %s", name, exc)


class JsonlEval:
    """Always-writes-JSONL evaluator with optional non-blocking Langfuse forwarding."""

    def __init__(self, output_dir: Path, forwarder: LangfuseForwarder | None = None) -> None:
        self.output_dir = Path(output_dir)
        self.forwarder = forwarder
        self._lock = threading.Lock()

    def _resolve_run_file(self, run_id: str | None = None) -> tuple[str, Path]:
        active_file = _RUN_FILE.get()
        active_id = _RUN_ID.get()
        if active_file is not None and active_id:
            return active_id, active_file
        resolved_id = (run_id or "").strip() or "standalone"
        path = self.output_dir / _safe_run_segment(resolved_id) / "run.jsonl"
        return resolved_id, path

    def _write_record(self, path: Path, record: dict[str, Any]) -> None:
        try:
            line = json.dumps(_json_safe(record), ensure_ascii=False)
            with self._lock:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
        except Exception as exc:  # noqa: BLE001 - evaluation logging must never abort the pipeline
            log.debug("eval JSONL write failed (%s): %s", path, exc)

    @contextmanager
    def run(self, run_id: str, meta: dict[str, Any]) -> Iterator[ObservationHandle]:
        safe_dir = self.output_dir / _safe_run_segment(run_id)
        run_file = safe_dir / "run.jsonl"
        handle = ObservationHandle()
        t_run = _RUN_ID.set(run_id)
        t_file = _RUN_FILE.set(run_file)
        t_stage = _STAGE_STACK.set(())
        t_pv = _PROMPT_VERSION_STACK.set(())
        started = time.perf_counter()
        self._write_record(
            run_file,
            {
                "ts": _utc_now(),
                "event": "run_start",
                "run_id": run_id,
                "meta": dict(meta or {}),
            },
        )
        ok = True
        err_msg = ""
        try:
            fwd_cm = self.forwarder.observe_run(run_id, meta) if self.forwarder else nullcontext(None)
            with fwd_cm as lf_obs:
                try:
                    yield handle
                except BaseException as exc:
                    ok = False
                    err_msg = f"{type(exc).__name__}: {exc}"
                    raise
                finally:
                    if self.forwarder is not None:
                        self.forwarder.update_observation(
                            lf_obs,
                            {**handle.fields, **({"error": err_msg} if err_msg else {})},
                        )
        finally:
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self._write_record(
                run_file,
                {
                    "ts": _utc_now(),
                    "event": "run_end",
                    "run_id": run_id,
                    "ok": ok,
                    "error": err_msg or None,
                    "latency_ms": latency_ms,
                    "attrs": handle.fields,
                },
            )
            _PROMPT_VERSION_STACK.reset(t_pv)
            _STAGE_STACK.reset(t_stage)
            _RUN_FILE.reset(t_file)
            _RUN_ID.reset(t_run)

    @contextmanager
    def stage(self, name: str, **attrs: Any) -> Iterator[ObservationHandle]:
        run_id, run_file = self._resolve_run_file(str(attrs.get("session_id") or ""))
        handle = ObservationHandle(fields=dict(attrs))
        stages = _STAGE_STACK.get()
        t_stage = _STAGE_STACK.set((*stages, name))
        prompt_ver = str(attrs.get("prompt_version") or "")
        t_pv = _PROMPT_VERSION_STACK.set((*_PROMPT_VERSION_STACK.get(), prompt_ver)) if prompt_ver else None
        started = time.perf_counter()
        ok = True
        err_msg = ""
        try:
            fwd_cm = (
                self.forwarder.observe_span(as_type="span", name=name, metadata=attrs)
                if self.forwarder
                else nullcontext(None)
            )
            with fwd_cm as lf_obs:
                try:
                    yield handle
                except BaseException as exc:
                    ok = False
                    err_msg = f"{type(exc).__name__}: {exc}"
                    raise
                finally:
                    if self.forwarder is not None:
                        self.forwarder.update_observation(
                            lf_obs,
                            {**handle.fields, **({"error": err_msg} if err_msg else {})},
                        )
        finally:
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self._write_record(
                run_file,
                {
                    "ts": _utc_now(),
                    "event": "stage",
                    "run_id": run_id,
                    "stage": name,
                    "parent_stage": stages[-1] if stages else None,
                    "ok": ok,
                    "error": err_msg or None,
                    "latency_ms": latency_ms,
                    "attrs": handle.fields,
                },
            )
            if t_pv is not None:
                _PROMPT_VERSION_STACK.reset(t_pv)
            _STAGE_STACK.reset(t_stage)

    @contextmanager
    def llm_call(self, name: str, model: str, prompt_version: str, **kw: Any) -> Iterator[ObservationHandle]:
        run_id, run_file = self._resolve_run_file()
        effective_pv = prompt_version or current_prompt_version()
        stages = _STAGE_STACK.get()
        stage_name = stages[-1] if stages else None
        handle = ObservationHandle(fields=dict(kw))
        started = time.perf_counter()
        ok = True
        err_msg = ""
        try:
            fwd_cm = (
                self.forwarder.observe_span(
                    as_type="generation",
                    name=name,
                    model=model,
                    metadata={"prompt_version": effective_pv, "stage": stage_name, **kw},
                )
                if self.forwarder
                else nullcontext(None)
            )
            with fwd_cm as lf_obs:
                try:
                    yield handle
                except BaseException as exc:
                    ok = False
                    err_msg = f"{type(exc).__name__}: {exc}"
                    raise
                finally:
                    if self.forwarder is not None:
                        self.forwarder.update_observation(
                            lf_obs,
                            {**handle.fields, **({"error": err_msg} if err_msg else {})},
                        )
        finally:
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self._write_record(
                run_file,
                {
                    "ts": _utc_now(),
                    "event": "llm_call",
                    "run_id": run_id,
                    "stage": stage_name,
                    "name": name,
                    "model": model,
                    "prompt_version": effective_pv,
                    "ok": ok,
                    "error": err_msg or None,
                    "latency_ms": latency_ms,
                    "attrs": handle.fields,
                },
            )

    def score(self, name: str, value: float | bool | str, *, scope: str = "trace") -> None:
        run_id, run_file = self._resolve_run_file()
        stages = _STAGE_STACK.get()
        self._write_record(
            run_file,
            {
                "ts": _utc_now(),
                "event": "score",
                "run_id": run_id,
                "stage": stages[-1] if stages else None,
                "name": name,
                "value": value,
                "scope": scope,
            },
        )
        if self.forwarder is not None:
            self.forwarder.record_score(name, value, scope=scope)


_JSONL_CACHE_LOCK = threading.Lock()
_JSONL_CACHE: dict[tuple[Path, tuple[str, str, str] | None], JsonlEval] = {}


def get_eval() -> Eval:
    """Return the active evaluator (no-op unless ``BA_EVAL_ENABLED`` is truthy or overridden via :func:`use_eval`)."""
    bound = _ACTIVE_EVAL.get()
    if bound is not None:
        return bound
    if not is_eval_enabled():
        return _NOOP_EVAL
    out_dir = default_eval_dir().resolve()
    creds = _extract_langfuse_env()
    key = (out_dir, creds)
    with _JSONL_CACHE_LOCK:
        cached = _JSONL_CACHE.get(key)
        if cached is None:
            forwarder = (
                LangfuseForwarder(public_key=creds[0], secret_key=creds[1], base_url=creds[2]) if creds else None
            )
            cached = JsonlEval(out_dir, forwarder=forwarder)
            _JSONL_CACHE[key] = cached
        return cached


@contextmanager
def use_eval(evaluator: Eval) -> Iterator[Eval]:
    """Temporarily bind an explicit :class:`Eval` implementation for the current async/thread context."""
    token = _ACTIVE_EVAL.set(evaluator)
    try:
        yield evaluator
    finally:
        _ACTIVE_EVAL.reset(token)


__all__ = [
    "Eval",
    "JsonlEval",
    "LangfuseForwarder",
    "NoOpEval",
    "ObservationHandle",
    "current_prompt_version",
    "default_eval_dir",
    "get_eval",
    "is_eval_enabled",
    "use_eval",
]

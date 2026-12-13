"""Model gateway for LM Studio (OpenAI-compatible) built on plain ``langchain-openai``.

Responsibilities:

* **Catalogue** — list models with load state, tool-calling capability and context length so the UI
  dropdown can make informed choices (LM Studio admin API ``/api/v0/models``, falling back to ``/v1/models``).
* **Per-role routing** — one default model plus optional per-role overrides, hot-swappable.
* **Structured output ladder** — ``json_schema`` → ``function_calling`` → prompt+repair, so the same code
  runs on a frontier-class local model and on a 4B that only produces prose.
* **Resource safety** — one global semaphore (never two requests fighting for VRAM), load-aware timeouts,
  bounded retries and usage accounting.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Iterable, Sequence
from typing import Any, TypeVar

import httpx
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel as _PBaseModel
from pydantic import Field

from .config import AppConfig, get_config
from .eval_harness import current_prompt_version, get_eval
from .events import Emitter, EventType, null_emitter
from .jsonx import dumps, extract_json

T = TypeVar("T", bound=_PBaseModel)


# --------------------------------------------------------------------------- catalogue


class ModelInfo(_PBaseModel):
    id: str
    type: str = "llm"
    state: str = "unknown"  # loaded | not-loaded | loading | unknown
    capabilities: list[str] = Field(default_factory=list)
    max_context_length: int | None = None
    loaded_context_length: int | None = None
    quantization: str | None = None
    publisher: str | None = None

    @property
    def is_chat(self) -> bool:
        return self.type in ("llm", "vlm") or self.type == "unknown"

    #: True when the catalogue actually told us what the model can do. Providers with an admin API
    #: (LM Studio) report capabilities; plain OpenAI-compatible servers do not, so an empty list means
    #: "unknown", not "cannot".
    capabilities_known: bool = False

    @property
    def supports_tools(self) -> bool:
        return "tool_use" in self.capabilities

    @property
    def context_length(self) -> int | None:
        return self.loaded_context_length or self.max_context_length


class StructuredResult(_PBaseModel):
    parsed: Any | None = None
    raw_text: str = ""
    method: str = ""
    attempts: int = 0
    latency_ms: int = 0
    model: str = ""
    degraded: bool = False
    error: str | None = None


class TextResult(_PBaseModel):
    text: str = ""
    reasoning: str = ""
    latency_ms: int = 0
    model: str = ""
    error: str | None = None


# --------------------------------------------------------------------------- helpers


def _message_text(content: Any) -> str:
    """Normalise langchain message content (str or list of content blocks) to text."""
    if isinstance(content, str):
        return content
    parts: list[str] = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if block.get("type") in ("text", "output_text") and isinstance(block.get("text"), str):
                    parts.append(block["text"])
                elif isinstance(block.get("content"), str):
                    parts.append(block["content"])
    return "".join(parts)


def _chunk_delta(chunk: Any) -> tuple[str, str]:
    """Return ``(text_delta, reasoning_delta)`` from a streamed chunk."""
    text = _message_text(getattr(chunk, "content", ""))
    extra = getattr(chunk, "additional_kwargs", {}) or {}
    reasoning = extra.get("reasoning_content") or extra.get("reasoning") or ""
    if not isinstance(reasoning, str):
        reasoning = _message_text(reasoning)
    return text or "", reasoning or ""


def build_messages(
    system_prompt: str | None, user_prompt: str | None, extra: Sequence[BaseMessage] | None = None
) -> list[BaseMessage]:
    messages: list[BaseMessage] = []
    if system_prompt:
        messages.append(SystemMessage(content=system_prompt))
    if extra:
        messages.extend(extra)
    if user_prompt is not None:
        messages.append(HumanMessage(content=user_prompt))
    return messages


_SCHEMA_INSTRUCTION = """\
ANSWER FORMAT (STRICT)
Return a single JSON object and nothing else — no prose, no code fences.
It must validate against this JSON Schema:
{schema}
"""


# --------------------------------------------------------------------------- gateway


#: Shown verbatim in the UI when nothing can be called — it has to say what to do about it.
def no_model_message(provider: str) -> str:
    if provider == "strata":
        return "No Strata model reachable. Start the Strata server (q2_0 on the 5090) and press Resume."
    return (
        "No LM Studio chat model available. Start LM Studio and load a chat model (or pick one in the model "
        "dropdown), then press Resume."
    )


NO_MODEL_MESSAGE = no_model_message("lmstudio")  # kept for callers that predate provider profiles


log = logging.getLogger(__name__)


class ModelGateway:
    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or get_config()
        self._cache: dict[tuple, ChatOpenAI] = {}
        self._tool_probe: dict[str, bool] = {}
        self.rebind()

    def rebind(self) -> None:
        """Re-derive the client wiring from the *current* active profile.

        The profile is read here rather than snapshotted at construction so a provider switch
        (UI dropdown, `--provider`, `BA_PROVIDER`) takes effect without restarting the server:
        otherwise the cached ChatOpenAI clients keep pointing at the backend the gateway was
        built for.
        """
        profile = self.config.active_profile
        self._http_timeout = httpx.Timeout(profile.request_timeout_s, connect=profile.connect_timeout_s)
        self._client_kwargs: dict[str, Any] = {
            "api_key": profile.api_key,
            "base_url": profile.base_url,
            "timeout": self._http_timeout,
            "max_retries": 0,
            # Sent as a request-body parameter: local Qwen lanes truncate a batched tool call mid-payload,
            # so both reference implementations ask the backend for one tool call at a time.
            "model_kwargs": {"parallel_tool_calls": profile.parallel_tool_calls},
        }
        self._cache.clear()
        self._tool_probe.clear()
        self._catalog: list[ModelInfo] = []
        self._catalog_ts: float = 0.0
        #: One semaphore per (base_url, model) — CR-20. A single gateway-wide semaphore with
        #: `max_concurrency: 1` serialised *every* call in the process, so a fan-out (batched drafting, a
        #: simulated human answering while a writer drafts) could never overlap, and a session against a
        #: second backend waited behind the first one's model. Concurrency is what a local server can do
        #: per model, so that is the unit being limited.
        self._lanes: dict[tuple[str, str], asyncio.Semaphore] = {}
        #: Structured-output rung that last worked for each model. A quantised local model fails
        #: ``json_schema`` the same way on every call, so re-probing it burns a full request timeout
        #: on each of the ~29 steps in a run.
        self._learned_rung: dict[str, str] = {}
        #: Why the last embedding attempt failed, if it did. Surfaced in the knowledge status so
        #: "vector search off" is explainable rather than a silent degradation to BM25.
        self.embed_error: str | None = None
        self.usage: dict[str, Any] = {
            "calls": 0,
            "failures": 0,
            "prompt_chars": 0,
            "completion_chars": 0,
            "tokens_in": 0,
            "tokens_out": 0,
        }
        #: How many structured calls each rung actually satisfied, so a run that silently fell back to
        #: prompt-mode JSON for every step is visible in metadata rather than hidden inside the ladder.
        self.rung_counts: dict[str, int] = {}
        #: The id `resolve_model(None)` discovered from the backend, for when the config names none.
        self.served_default_model: str | None = None
        #: Cumulative time actually spent inside model calls (used for per-step metrics in the UI).
        self.total_model_ms: int = 0

    def _lane(self, model_id: str | None) -> asyncio.Semaphore:
        """The semaphore for one (base_url, model) pair, created on first use.

        Rebinding a provider clears the lanes (see :meth:`rebind`): a semaphore inherited across a
        backend switch would carry the old backend's concurrency limit.
        """
        profile = self.config.active_profile
        key = (profile.base_url, model_id or "")
        lane = self._lanes.get(key)
        if lane is None:
            lane = asyncio.Semaphore(max(1, profile.max_concurrency))
            self._lanes[key] = lane
        return lane

    def _count_message_usage(self, message: Any) -> None:
        """Book the token counts a backend reports, when it reports them.

        `prompt_chars` and `completion_chars` were the whole of cost accounting, and characters are not tokens:
        a thinking model's real cost is its reasoning, which no counter saw. An OpenAI-compatible server that
        omits `usage_metadata` (local streaming servers do, unless asked with `stream_options.include_usage`)
        adds nothing here — a missing number is left missing rather than estimated from character counts.
        """
        usage = getattr(message, "usage_metadata", None)
        if usage is None and isinstance(message, dict):
            usage = message.get("usage_metadata")
        if not isinstance(usage, dict):
            return
        # `+=` on a missing key would raise inside a call that already succeeded: a test (or a resumed
        # process) can hand the gateway a `usage` dict that predates a counter. Read-modify-write instead.
        self.usage["tokens_in"] = float(self.usage.get("tokens_in", 0)) + int(usage.get("input_tokens", 0) or 0)
        self.usage["tokens_out"] = float(self.usage.get("tokens_out", 0)) + int(usage.get("output_tokens", 0) or 0)

    # -- catalogue ----------------------------------------------------------

    async def list_models(self, refresh: bool = False) -> list[ModelInfo]:
        lm = self.config.active_profile
        now = time.monotonic()
        if not refresh and self._catalog and (now - self._catalog_ts) < 10:
            return self._catalog

        models: list[ModelInfo] = []
        admin_url = getattr(lm, "admin_url", None)
        if admin_url:
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(8.0)) as client:
                    resp = await client.get(f"{admin_url}/models")
                    resp.raise_for_status()
                    payload = resp.json()
                for item in payload.get("data", []):
                    models.append(
                        ModelInfo(
                            id=item.get("id", ""),
                            type=item.get("type") or "llm",
                            state=item.get("state") or "unknown",
                            capabilities=item.get("capabilities") or [],
                            capabilities_known=True,
                            max_context_length=item.get("max_context_length"),
                            loaded_context_length=item.get("loaded_context_length"),
                            quantization=item.get("quantization"),
                            publisher=item.get("publisher"),
                        )
                    )
            except Exception:  # noqa: BLE001 - admin API failed, retry with the OpenAI-compatible endpoint
                models = await self._list_models_openai_compat()
        else:
            models = await self._list_models_openai_compat()

        self._catalog = models
        self._catalog_ts = now
        return models

    async def _list_models_openai_compat(self) -> list[ModelInfo]:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(8.0)) as client:
                resp = await client.get(
                    f"{self.config.active_profile.base_url}/models",
                    headers={"Authorization": f"Bearer {self.config.active_profile.api_key}"},
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
        except Exception:  # noqa: BLE001 - catalogue unavailable: return an empty list, not a crash
            return []
        out = []
        for item in data:
            model_id = str(item.get("id", ""))
            is_embed = "embed" in model_id.lower()
            meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
            raw_ctx = item.get("max_context_length") or item.get("context_length") or meta.get("n_ctx")
            max_ctx: int | None = None
            if isinstance(raw_ctx, int) and raw_ctx > 0:
                max_ctx = raw_ctx
            out.append(
                ModelInfo(
                    id=model_id,
                    type="embeddings" if is_embed else "llm",
                    state="unknown",
                    max_context_length=max_ctx,
                )
            )
        return out

    async def health(self) -> dict[str, Any]:
        models = await self.list_models(refresh=True)
        chat = [m for m in models if m.is_chat]
        loaded = [m for m in chat if m.state == "loaded"]
        default = await self.resolve_model(None)
        return {
            "reachable": bool(models),
            "provider": self.config.provider,
            "base_url": self.config.active_profile.base_url,
            "chat_models": [m.model_dump() for m in chat],
            "embedding_models": [m.model_dump() for m in models if not m.is_chat],
            "loaded": [m.id for m in loaded],
            "default_model": default,
        }

    async def resolve_model(self, requested: str | None) -> str | None:
        """Pick a usable model id: explicit → config default → first loaded chat → first chat."""
        if requested:
            return requested
        cfg_default = self.config.active_profile.default_model
        if cfg_default:
            return cfg_default
        models = [m for m in await self.list_models() if m.is_chat]
        discovered: str | None = None
        for model in models:
            if model.state == "loaded":
                discovered = model.id
                break
        else:
            discovered = models[0].id if models else None
        # Remembered so a shipped bundle can name the model its config left the backend to choose.
        self.served_default_model = discovered
        return discovered

    async def model_info(self, model_id: str | None) -> ModelInfo | None:
        if not model_id:
            return None
        for model in await self.list_models():
            if model.id == model_id:
                return model
        return None

    # -- chat clients -------------------------------------------------------

    def role_model(self, role: str, overrides: dict[str, str] | None = None) -> str | None:
        overrides = overrides or {}
        return overrides.get(role) or self.config.role(role).model or self.config.active_profile.default_model

    def chat(
        self,
        model: str | None,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        streaming: bool = False,
    ) -> ChatOpenAI:
        if not model:
            raise RuntimeError(
                f"No chat model available for provider '{self.config.provider}'. Load a model in the "
                "backend (or pick one in the UI dropdown)."
            )
        key = (model, temperature, max_output_tokens, streaming)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        kwargs: dict[str, Any] = {**self._client_kwargs, "model": model, "streaming": streaming}
        if temperature is not None:
            kwargs["temperature"] = temperature
        if max_output_tokens:
            kwargs["max_tokens"] = max_output_tokens
        client = ChatOpenAI(**kwargs)
        self._cache[key] = client
        return client

    async def probe_tools(self, model_id: str | None) -> bool:
        """Ask the model to call a trivial tool and see whether it actually does.

        Providers without an admin API (Strata) never tell us what a model supports, so the only honest
        answer comes from trying. One tiny request, cached per model.
        """
        resolved = await self.resolve_model(model_id)
        if not resolved:
            return False
        if resolved in self._tool_probe:
            return self._tool_probe[resolved]
        from langchain_core.tools import Tool

        noop = Tool(
            name="ping",
            description="Return 'pong'. Call this tool to confirm you can call tools.",
            func=lambda: "pong",
        )
        try:
            async with self._lane(resolved):
                runnable = self.chat(resolved).bind_tools([noop])
                message = await runnable.ainvoke(
                    [HumanMessage("Call the ping tool exactly once. Do not answer in prose.")]
                )
            called = bool(getattr(message, "tool_calls", None))
        except Exception:  # noqa: BLE001 - a failed probe just means "not proven"
            called = False
        self._tool_probe[resolved] = called
        return called

    # -- structured calls ---------------------------------------------------

    def _ladder(self, model_id: str | None) -> list[str]:
        """Rung order for structured calls: the profile's declared order wins, then a single forced
        method, then a capability probe of the model catalogue."""
        profile = self.config.active_profile
        declared = list(profile.structured_output_rungs or [])
        if declared:
            return declared
        configured = (profile.structured_output_method or "auto").lower()
        if configured in ("json_schema", "function_calling", "prompt"):
            return [configured]
        ladder = ["json_schema"]
        info = next((m for m in self._catalog if m.id == model_id), None)
        # Unknown capability means unknown capability, not a denial: a server that lists no
        # capabilities (Strata) still handles function calling fine. The ladder self-corrects via
        # `_learned_rung` if the rung turns out to fail.
        if info is None or info.supports_tools or not info.capabilities_known:
            ladder.append("function_calling")
        ladder.append("prompt")

        #: Start where this model last succeeded, keeping the rest of the ladder as fallback. A rung
        #: that is not in the ladder (capability changed after a reload) is ignored.
        learned = self._learned_rung.get(model_id or "")
        if learned and learned in ladder:
            return [learned] + [rung for rung in ladder if rung != learned]
        return ladder

    @staticmethod
    def _is_transport_error(exc: BaseException) -> bool:
        """True when the call never reached the model, as opposed to the model answering badly.

        A refused connection is not a JSON problem. Treating it as one wastes the whole ladder and
        then reports "ladder exhausted" for a backend that is merely down.
        """
        if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
            return True
        name = type(exc).__name__
        return any(token in name for token in ("Connection", "Timeout", "Connect", "Unreachable", "APIConnection"))

    @staticmethod
    def _is_timeout_error(exc: BaseException) -> bool:
        """True when the connection held but the model produced nothing in time.

        Worth separating from the other transport errors: a refused connection is cheap to retry and
        usually clears, while a hung generation costs ``request_timeout_s`` on every retry. Three
        retries at 300 s is fifteen minutes burned on one role.
        """
        return isinstance(exc, TimeoutError) or "Timeout" in type(exc).__name__

    async def structured(
        self,
        schema: type[T],
        *,
        system_prompt: str,
        user_prompt: str,
        role: str = "",
        model_override: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        emit: Emitter = null_emitter,
        step: str = "",
    ) -> StructuredResult:
        """Invoke the model until the reply validates against *schema* (or the ladder is exhausted)."""
        params = self.config.role(role) if role else None
        model_id = await self.resolve_model(model_override or (params.model if params else None))
        temperature = params.temperature if (temperature is None and params) else temperature
        max_output_tokens = params.max_output_tokens if max_output_tokens is None and params else max_output_tokens

        # Nothing to call: fail once, loudly, instead of failing the whole ladder with retries and burying the
        # real reason ("LM Studio has no chat model") under nine identical warnings.
        if not model_id:
            self.usage["failures"] += 1
            msg = no_model_message(self.config.provider)
            await emit(EventType.WARNING, {"step": step, "role": role, "message": msg})
            return StructuredResult(parsed=None, raw_text="", method="no_model", attempts=0, degraded=True, error=msg)

        tokens_in_before = int(self.usage.get("tokens_in", 0) or 0)
        tokens_out_before = int(self.usage.get("tokens_out", 0) or 0)
        with get_eval().llm_call(
            step or role or "structured",
            model_id,
            current_prompt_version(),
            role=role,
            step=step,
            schema=schema.__name__,
        ) as obs:
            res = await self._structured_run(
                schema,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                role=role,
                model_id=model_id,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                emit=emit,
                step=step,
            )
            obs.update(
                method=res.method,
                attempts=res.attempts,
                latency_ms=res.latency_ms,
                degraded=res.degraded,
                error=res.error,
                tokens_in=max(0, int(self.usage.get("tokens_in", 0) or 0) - tokens_in_before),
                tokens_out=max(0, int(self.usage.get("tokens_out", 0) or 0) - tokens_out_before),
            )
            return res

    async def _structured_run(
        self,
        schema: type[T],
        *,
        system_prompt: str,
        user_prompt: str,
        role: str,
        model_id: str,
        temperature: float | None,
        max_output_tokens: int | None,
        emit: Emitter,
        step: str,
    ) -> StructuredResult:
        started = time.perf_counter()
        attempts = 0
        errors: list[str] = []
        raw_text = ""
        #: Consecutive transport failures. Once the backend is demonstrably unreachable there is
        # no point walking json_schema -> function_calling -> prompt: every rung fails for the same reason.
        transport_failures = 0
        transport_budget = self.config.active_profile.max_retries + 1
        #: Rungs that hung rather than refused. Each gets exactly one attempt: retrying a hung
        # request costs request_timeout_s again, and the ladder has other rungs worth trying.
        rungs = self._ladder(model_id)
        timed_out_rungs = 0

        for method in rungs:
            messages = build_messages(system_prompt, user_prompt)
            if method == "prompt":
                messages[
                    0
                ].content = f"{system_prompt}\n\n{_SCHEMA_INSTRUCTION.format(schema=dumps(schema.model_json_schema()))}"
            for attempt in range(1, self.config.active_profile.max_retries + 2):
                attempts += 1
                try:
                    async with self._lane(model_id):
                        if method == "prompt":
                            raw_text = await self._complete(model_id, messages, temperature, max_output_tokens)
                            data = extract_json(raw_text)
                            if data is None:
                                raise ValueError("no JSON object found in the model reply")
                            parsed = schema.model_validate(data)
                        else:
                            runnable = self.chat(
                                model_id, temperature=temperature, max_output_tokens=max_output_tokens
                            ).with_structured_output(schema, method=method, include_raw=True)  # type: ignore[arg-type]
                            result = await runnable.ainvoke(messages)
                            raw_message = result.get("raw") if isinstance(result, dict) else None
                            raw_text = _message_text(getattr(raw_message, "content", ""))
                            parsed_value: Any = result.get("parsed") if isinstance(result, dict) else result
                            parsed = parsed_value
                            if parsed is None:
                                raise ValueError(
                                    str((result or {}).get("parsing_error") or "model returned no valid payload")
                                )

                    if method != "prompt":
                        self._count_message_usage(raw_message)
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    prompt_chars = sum(len(m.content) for m in messages if isinstance(m.content, str))
                    self.usage["calls"] += 1
                    self.total_model_ms += latency_ms
                    self._learned_rung[model_id or ""] = method
                    self.rung_counts[method] = self.rung_counts.get(method, 0) + 1
                    self.usage["prompt_chars"] += prompt_chars
                    self.usage["completion_chars"] += len(raw_text)
                    try:
                        await emit(
                            EventType.LOG,
                            {
                                "category": "model_call",
                                "role": role,
                                "step": step,
                                "model": model_id or "",
                                "method": method,
                                "attempts": attempts,
                                "latency_ms": latency_ms,
                                "prompt_chars": prompt_chars,
                                "completion_chars": len(raw_text),
                            },
                        )
                    except Exception as exc:  # noqa: BLE001 - telemetry must not turn a good reply into a retry
                        log.debug("could not emit model-call timing for %s/%s: %s", role, step, exc)
                    return StructuredResult(
                        parsed=parsed,
                        raw_text=raw_text,
                        method=method,
                        attempts=attempts,
                        latency_ms=latency_ms,
                        model=model_id or "",
                    )
                except Exception as exc:  # noqa: BLE001 — every failure is recoverable via the ladder
                    errors.append(f"{method}#{attempt}: {type(exc).__name__}: {exc}")
                    self.usage["failures"] += 1

                    if self._is_transport_error(exc):
                        if self._is_timeout_error(exc):
                            timed_out_rungs += 1
                            if timed_out_rungs >= len(rungs):
                                errors.append(f"backend unresponsive: {type(exc).__name__}: {exc}")
                                await emit(
                                    EventType.WARNING,
                                    {
                                        "step": step,
                                        "role": role,
                                        "model": model_id,
                                        "message": (
                                            f"every rung timed out ({timed_out_rungs} attempt(s)) — the backend is "
                                            "unresponsive, not picky about the output method"
                                        ),
                                        "detail": str(exc)[:400],
                                    },
                                )
                                return StructuredResult(
                                    parsed=None,
                                    raw_text="",
                                    method="unreachable",
                                    attempts=attempts,
                                    latency_ms=int((time.perf_counter() - started) * 1000),
                                    model=model_id or "",
                                    degraded=True,
                                    error=f"backend unresponsive: {type(exc).__name__}: {exc}",
                                )
                            await emit(
                                EventType.WARNING,
                                {
                                    "step": step,
                                    "role": role,
                                    "model": model_id,
                                    "message": (
                                        f"{method} rung timed out after "
                                        f"{self.config.active_profile.request_timeout_s} s — moving to the next rung "
                                        "instead of retrying a hung request"
                                    ),
                                    "detail": str(exc)[:400],
                                },
                            )
                            break

                        # The model never answered, so there is nothing to correct. A refused
                        # connection is cheap to retry and usually clears, so backing off and retrying
                        # the same rung is the right move; walking the ladder would produce identical
                        # failures for a backend that is simply down.
                        transport_failures += 1
                        if transport_failures >= transport_budget:
                            errors.append(f"backend unreachable: {type(exc).__name__}: {exc}")
                            await emit(
                                EventType.WARNING,
                                {
                                    "step": step,
                                    "role": role,
                                    "model": model_id,
                                    "message": f"backend unreachable after {transport_failures} attempt(s) — giving up",
                                    "detail": str(exc)[:400],
                                },
                            )
                            return StructuredResult(
                                parsed=None,
                                raw_text="",
                                method="unreachable",
                                attempts=attempts,
                                latency_ms=int((time.perf_counter() - started) * 1000),
                                model=model_id or "",
                                degraded=True,
                                error=f"backend unreachable: {type(exc).__name__}: {exc}",
                            )
                        await emit(
                            EventType.WARNING,
                            {
                                "step": step,
                                "role": role,
                                "model": model_id,
                                "message": f"backend unreachable ({type(exc).__name__}) — backing off and retrying",
                                "detail": str(exc)[:400],
                            },
                        )
                        await asyncio.sleep(min(4.0, 0.5 * 2 ** (transport_failures - 1)))
                        continue

                    await emit(
                        EventType.WARNING,
                        {
                            "step": step,
                            "role": role,
                            "model": model_id,
                            "message": f"structured output failed ({method}, attempt {attempt}) — retrying",
                            "detail": str(exc)[:400],
                        },
                    )
                    messages = [
                        *messages,
                        AIMessage(content=raw_text or ""),
                        HumanMessage(
                            content="Your previous reply was not valid for the required JSON schema.\n"
                            f"Validation problem: {str(exc)[:500]}\n"
                            "Return ONLY the corrected JSON object, nothing else."
                        ),
                    ]
                    raw_text = ""

        # Thinking models can exhaust a token budget on internal reasoning and fail every rung of the ladder
        # without producing parseable output. One final uncapped prompt attempt recovers what the cap starved.
        if max_output_tokens is not None:
            await emit(
                EventType.WARNING,
                {
                    "step": step,
                    "role": role,
                    "model": model_id,
                    "message": (
                        f"ladder exhausted under a {max_output_tokens}-token cap — trying once more without a cap"
                    ),
                },
            )
            messages = build_messages(system_prompt, user_prompt)
            messages[
                0
            ].content = f"{system_prompt}\n\n{_SCHEMA_INSTRUCTION.format(schema=dumps(schema.model_json_schema()))}"
            try:
                async with self._lane(model_id):
                    raw_text = await self._complete(model_id, messages, temperature, None)
                data = extract_json(raw_text)
                if data is not None:
                    parsed = schema.model_validate(data)
                    attempts += 1
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    prompt_chars = sum(len(m.content) for m in messages if isinstance(m.content, str))
                    self.usage["calls"] += 1
                    self.usage["prompt_chars"] += prompt_chars
                    self.usage["completion_chars"] += len(raw_text)
                    self.total_model_ms += latency_ms
                    try:
                        await emit(
                            EventType.LOG,
                            {
                                "category": "model_call",
                                "role": role,
                                "step": step,
                                "model": model_id or "",
                                "method": "prompt_uncapped",
                                "attempts": attempts,
                                "latency_ms": latency_ms,
                                "prompt_chars": prompt_chars,
                                "completion_chars": len(raw_text),
                            },
                        )
                    except Exception as exc:  # noqa: BLE001 - telemetry must not turn a good reply into a retry
                        log.debug("could not emit model-call timing for %s/%s: %s", role, step, exc)
                    return StructuredResult(
                        parsed=parsed,
                        raw_text=raw_text,
                        method="prompt_uncapped",
                        attempts=attempts,
                        latency_ms=latency_ms,
                        model=model_id or "",
                    )
                errors.append("prompt_uncapped: no JSON object found in the model reply")
            except Exception as exc:  # noqa: BLE001
                self.usage["failures"] += 1
                attempts += 1
                errors.append(f"prompt_uncapped: {type(exc).__name__}: {exc}")

        return StructuredResult(
            parsed=None,
            raw_text="",
            method="failed",
            attempts=attempts,
            latency_ms=int((time.perf_counter() - started) * 1000),
            model=model_id or "",
            degraded=True,
            error=" | ".join(errors[-3:]),
        )

    # -- text calls ---------------------------------------------------------

    async def stream_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        role: str = "",
        model_override: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        emit: Emitter = null_emitter,
        step: str = "",
    ) -> TextResult:
        params = self.config.role(role) if role else None
        model_id = await self.resolve_model(model_override or (params.model if params else None))
        temperature = params.temperature if (temperature is None and params) else temperature
        max_output_tokens = params.max_output_tokens if max_output_tokens is None and params else max_output_tokens

        if not model_id:
            self.usage["failures"] += 1
            msg = no_model_message(self.config.provider)
            await emit(EventType.WARNING, {"step": step, "role": role, "message": msg})
            return TextResult(error=msg)

        tokens_in_before = int(self.usage.get("tokens_in", 0) or 0)
        tokens_out_before = int(self.usage.get("tokens_out", 0) or 0)
        with get_eval().llm_call(
            step or role or "stream_text",
            model_id,
            current_prompt_version(),
            role=role,
            step=step,
        ) as obs:
            res = await self._stream_text_run(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                role=role,
                model_id=model_id,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                emit=emit,
                step=step,
            )
            obs.update(
                latency_ms=res.latency_ms,
                completion_chars=len(res.text),
                reasoning_chars=len(res.reasoning),
                error=res.error,
                tokens_in=max(0, int(self.usage.get("tokens_in", 0) or 0) - tokens_in_before),
                tokens_out=max(0, int(self.usage.get("tokens_out", 0) or 0) - tokens_out_before),
            )
            return res

    async def _stream_text_run(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        role: str,
        model_id: str,
        temperature: float | None,
        max_output_tokens: int | None,
        emit: Emitter,
        step: str,
    ) -> TextResult:
        started = time.perf_counter()
        model_ms = 0

        async def _stream_once(token_cap: int | None) -> tuple[str, str, str | None]:
            nonlocal model_ms
            chunks: list[str] = []
            reasoning: list[str] = []
            pending: list[str] = []

            async def flush() -> None:
                if not pending:
                    return
                text = "".join(pending)
                pending.clear()
                await emit(EventType.TOKEN, {"step": step, "role": role, "model": model_id, "text": text})

            t0 = time.perf_counter()
            try:
                client = self.chat(model_id, temperature=temperature, max_output_tokens=token_cap, streaming=True)
                async with self._lane(model_id):
                    async for chunk in client.astream(build_messages(system_prompt, user_prompt)):
                        delta, think = _chunk_delta(chunk)
                        if think:
                            reasoning.append(think)
                            await emit(
                                EventType.REASONING, {"step": step, "role": role, "model": model_id, "text": think}
                            )
                        if delta:
                            chunks.append(delta)
                            pending.append(delta)
                            buffer_len = sum(len(p) for p in pending)
                            if "\n" in delta or buffer_len > 80:
                                await flush()
                await flush()
            except Exception as exc:  # noqa: BLE001
                self.usage["failures"] += 1
                model_ms += int((time.perf_counter() - t0) * 1000)
                return "".join(chunks), "".join(reasoning), f"{type(exc).__name__}: {exc}"
            self.usage["calls"] += 1
            # Streaming calls used to be invisible to cost accounting: the structured paths record
            # prompt_chars (see the model_call log below in _attempt), stream_text recorded only calls and
            # completion. A run that reported 282,924 prompt characters had actually rendered 271,153 in the
            # writer pass alone, and the difference was only discoverable by replaying the render offline.
            prompt_chars = sum(
                len(m.content) for m in build_messages(system_prompt, user_prompt) if isinstance(m.content, str)
            )
            self.usage["prompt_chars"] += prompt_chars
            model_ms += int((time.perf_counter() - t0) * 1000)
            try:
                await emit(
                    EventType.LOG,
                    {
                        "category": "model_call",
                        "role": role,
                        "step": step,
                        "model": model_id or "",
                        "method": "stream_text",
                        "attempts": 1,
                        "latency_ms": int((time.perf_counter() - t0) * 1000),
                        "prompt_chars": prompt_chars,
                        "completion_chars": len("".join(chunks)),
                    },
                )
            except Exception as exc:  # noqa: BLE001 - telemetry must never break a good reply
                log.debug("could not emit streaming model-call record for %s/%s: %s", role, step, exc)
            return "".join(chunks), "".join(reasoning), None

        text, reasoning_text, error = await _stream_once(max_output_tokens)

        # Thinking models (e.g. Qwen3 served by LM Studio) can spend their entire token budget on internal
        # reasoning and emit zero visible content — the stream ends cleanly with finish_reason=length and an
        # empty completion. One uncapped retry recovers the output; request_timeout_s still bounds it.
        if not text.strip() and error is None and max_output_tokens is not None:
            await emit(
                EventType.WARNING,
                {
                    "step": step,
                    "role": role,
                    "model": model_id,
                    "message": (
                        f"no visible output within {max_output_tokens} tokens — the model likely spent its "
                        f"budget on internal reasoning; retrying without a token cap"
                    ),
                },
            )
            text2, reasoning_text2, error2 = await _stream_once(None)
            if text2.strip() or error2 is not None:
                text, reasoning_text, error = text2, reasoning_text2, error2

        latency_ms = int((time.perf_counter() - started) * 1000)
        self.total_model_ms += model_ms
        self.usage["completion_chars"] += len(text)
        # What a thinking model spent its budget on before the first visible character. Recorded here and not
        # in the per-chunk telemetry so one number answers "why was this call slow" (design WP/latency: a
        # non-thinking lane for the cheap roles is only worth routing to once the reasoning is measured).
        self.usage["reasoning_chars"] = float(self.usage.get("reasoning_chars", 0)) + len(reasoning_text)
        return TextResult(text=text, reasoning=reasoning_text, model=model_id or "", latency_ms=latency_ms, error=error)

    async def _complete(
        self,
        model_id: str | None,
        messages: list[BaseMessage],
        temperature: float | None,
        max_output_tokens: int | None,
    ) -> str:
        client = self.chat(model_id, temperature=temperature, max_output_tokens=max_output_tokens)
        message = await client.ainvoke(messages)
        self._count_message_usage(message)
        return _message_text(message.content)

    # -- agent loop support -------------------------------------------------

    def bind_tools(self, model_id: str | None, tools: Iterable[Any], *, role: str = ""):
        params = self.config.role(role) if role else None
        return self.chat(model_id, temperature=params.temperature if params else None).bind_tools(list(tools))

    # -- embeddings ---------------------------------------------------------

    async def embed(self, texts: Sequence[str]) -> list[list[float]] | None:
        model = self.config.active_profile.embedding_model
        if not model or not texts:
            return None
        vectors: list[list[float]] = []
        batch = max(1, self.config.knowledge.embed_batch_size)
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(
                    self.config.active_profile.request_timeout_s, connect=self.config.active_profile.connect_timeout_s
                )
            ) as client:
                for start in range(0, len(texts), batch):
                    slice_ = list(texts[start : start + batch])
                    resp = await client.post(
                        f"{self.config.active_profile.base_url}/embeddings",
                        headers={"Authorization": f"Bearer {self.config.active_profile.api_key}"},
                        json={"model": model, "input": slice_},
                    )
                    resp.raise_for_status()
                    data = resp.json().get("data", [])
                    if len(data) != len(slice_):
                        raise RuntimeError("embedding response size mismatch")
                    vectors.extend([item["embedding"] for item in sorted(data, key=lambda d: d.get("index", 0))])
        except Exception as exc:  # noqa: BLE001 - embeddings are optional; retrieval degrades to BM25
            self.embed_error = f"{model}: {exc}"
            log.warning("embedding failed, falling back to BM25: %s", self.embed_error)
            return None
        self.embed_error = None
        return vectors

    async def aclose(self) -> None:
        self._cache.clear()


_gateway: ModelGateway | None = None


def get_gateway(config: AppConfig | None = None) -> ModelGateway:
    global _gateway
    if _gateway is None or (config is not None and _gateway.config is not config):
        _gateway = ModelGateway(config)
    return _gateway

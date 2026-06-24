"""Unified LLM provider abstraction with automatic LangFuse observability.

Every agent in the system talks to LLMs *exclusively* through :class:`LLMProvider`.
Agent modules must never import a vendor SDK directly. This keeps three guarantees:

1.  Provider switching (Claude / Gemini / Ollama) is a single config change.
2.  Every call is traced in LangFuse (latency, cost, input, output, tags).
3.  Structured-output parsing + retry is centralised and consistent.

The module is defensive: if a vendor SDK or LangFuse is not installed / configured,
it degrades to a deterministic stub so the rest of the platform keeps running and
remains demonstrable. Real keys + packages activate the real path automatically.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any

from config import settings
from utils.logger import get_logger

log = get_logger("llm_service")


# --------------------------------------------------------------------------- LangFuse
class _LangFuseShim:
    """No-op stand-in used when LangFuse is unavailable so call sites stay clean."""

    def update_current_trace(self, *_, **__):  # noqa: D401
        return None

    def update_current_observation(self, *_, **__):
        return None

    def get_prompt(self, *_, **__):
        raise RuntimeError("LangFuse unavailable")

    def trace(self, *_, **__):
        return _NullSpan()

    def flush(self):
        return None


class _NullSpan:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def span(self, *_, **__):
        return _NullSpan()

    def end(self, *_, **__):
        return None

    def update(self, *_, **__):
        return None


def _build_langfuse():
    if not settings.langfuse_enabled:
        log.info("LangFuse disabled (no keys) — tracing runs in no-op mode.")
        return _LangFuseShim(), None
    try:
        from langfuse import Langfuse  # type: ignore

        client = Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            host=settings.LANGFUSE_HOST,
        )
        log.info("LangFuse initialised → %s", settings.LANGFUSE_HOST)
        return client, client
    except Exception as exc:  # pragma: no cover - depends on optional dep
        log.warning("LangFuse init failed (%s) — falling back to no-op.", exc)
        return _LangFuseShim(), None


langfuse, _real_langfuse = _build_langfuse()


def _langfuse_context():
    """Return the langfuse decorator context (or a shim)."""
    try:
        from langfuse.decorators import langfuse_context  # type: ignore

        return langfuse_context
    except Exception:
        return _LangFuseShim()


langfuse_context = _langfuse_context()


def _observe_decorator():
    try:
        from langfuse.decorators import observe  # type: ignore

        return observe
    except Exception:
        def observe(*_a, **_k):  # type: ignore
            def wrap(fn):
                return fn

            return wrap

        return observe


observe = _observe_decorator()


# --------------------------------------------------------------- token / cost helper
# Approximate per-1K-token USD pricing for cost estimation when the provider does
# not return usage. Values are conservative public list prices.
_PRICING = {
    "claude-sonnet-4-5": (0.003, 0.015),
    "claude-opus-4-8": (0.015, 0.075),
    "gemini-2.5-flash": (0.000075, 0.0003),
    "default": (0.001, 0.003),
}


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    pin, pout = _PRICING.get(model, _PRICING["default"])
    return round((prompt_tokens / 1000) * pin + (completion_tokens / 1000) * pout, 6)


def rough_token_count(text: str) -> int:
    return max(1, len(text) // 4)


# --------------------------------------------------------------------------- provider
class LLMResult:
    """Carries the response text plus observability metadata back to callers."""

    def __init__(
        self,
        text: str,
        *,
        provider: str,
        model: str,
        call_id: str,
        latency_ms: int,
        prompt_tokens: int,
        completion_tokens: int,
        cost: float,
        trace_id: str | None,
    ):
        self.text = text
        self.provider = provider
        self.model = model
        self.call_id = call_id
        self.latency_ms = latency_ms
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.cost = cost
        self.trace_id = trace_id

    def as_meta(self) -> dict[str, Any]:
        return {
            "llm_provider": self.provider,
            "llm_model": self.model,
            "llm_call_id": self.call_id,
            "langfuse_trace_id": self.trace_id,
            "latency_ms": self.latency_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cost": self.cost,
        }


class LLMProvider:
    """Provider-agnostic async LLM client with LangFuse tracing baked in."""

    def __init__(self):
        self.provider = settings.LLM_PROVIDER
        self.model = settings.active_model
        self._client = self._init_client()

    # --------------------------------------------------------------- init clients
    def _init_client(self):
        try:
            if self.provider == "claude":
                if not settings.ANTHROPIC_API_KEY:
                    return None
                import anthropic  # type: ignore

                return anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
            if self.provider == "gemini":
                if not settings.GEMINI_API_KEY:
                    return None
                import google.generativeai as genai  # type: ignore

                genai.configure(api_key=settings.GEMINI_API_KEY)
                return genai.GenerativeModel(self.model)
            if self.provider == "ollama":
                from openai import AsyncOpenAI  # type: ignore

                return AsyncOpenAI(
                    base_url=f"{settings.OLLAMA_BASE_URL}/v1", api_key="ollama"
                )
        except Exception as exc:  # pragma: no cover - optional deps
            log.warning("LLM client init failed for %s: %s", self.provider, exc)
        return None

    @property
    def available(self) -> bool:
        return self._client is not None

    # --------------------------------------------------------------- raw provider
    async def _call_provider(self, system_prompt: str, user_prompt: str, temperature: float) -> str:
        if self._client is None:
            return self._stub_response(system_prompt, user_prompt)

        if self.provider == "claude":
            resp = await self._client.messages.create(
                model=self.model,
                max_tokens=4096,
                temperature=temperature,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            return "".join(
                block.text for block in resp.content if getattr(block, "type", "") == "text"
            )

        if self.provider == "gemini":
            full = f"{system_prompt}\n\n{user_prompt}"
            resp = await self._client.generate_content_async(
                full, generation_config={"temperature": temperature}
            )
            return resp.text or ""

        if self.provider == "ollama":
            resp = await self._client.chat.completions.create(
                model=self.model,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return resp.choices[0].message.content or ""

        return self._stub_response(system_prompt, user_prompt)

    def _stub_response(self, system_prompt: str, user_prompt: str) -> str:
        """Deterministic offline response. Honours JSON requests so structured
        parsing keeps working in demos without credentials."""
        if "json" in (system_prompt + user_prompt).lower():
            return json.dumps(
                {
                    "_stub": True,
                    "note": "LLM provider not configured; returning structured stub.",
                    "summary": user_prompt[:200],
                }
            )
        return (
            "[stub] LLM provider not configured. Configure LLM_PROVIDER and the "
            "matching API key to receive real completions."
        )

    # --------------------------------------------------------------- public API
    @observe(name="llm_complete")
    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        agent_name: str = "unknown",
        ticket_key: str | None = None,
        session_id: str | None = None,
    ) -> LLMResult:
        call_id = uuid.uuid4().hex
        trace_id = None
        try:
            langfuse_context.update_current_trace(
                name=f"{agent_name}.complete",
                session_id=session_id,
                tags=[agent_name, self.provider, ticket_key or "no-ticket"],
                metadata={"ticket": ticket_key, "agent": agent_name, "model": self.model},
            )
            trace_id = getattr(langfuse_context, "get_current_trace_id", lambda: None)()
        except Exception:
            pass

        start = time.perf_counter()
        text = await self._call_provider(system_prompt, user_prompt, temperature)
        latency_ms = int((time.perf_counter() - start) * 1000)

        ptok = rough_token_count(system_prompt + user_prompt)
        ctok = rough_token_count(text)
        cost = estimate_cost(self.model, ptok, ctok)

        try:
            langfuse_context.update_current_observation(
                output=text,
                metadata={"latency_ms": latency_ms, "cost": cost, "agent": agent_name},
            )
        except Exception:
            pass

        log.info("%s.complete provider=%s %dms ~$%.5f", agent_name, self.provider, latency_ms, cost)
        return LLMResult(
            text,
            provider=self.provider,
            model=self.model,
            call_id=call_id,
            latency_ms=latency_ms,
            prompt_tokens=ptok,
            completion_tokens=ctok,
            cost=cost,
            trace_id=trace_id,
        )

    @observe(name="llm_complete_structured")
    async def complete_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        output_schema: dict,
        agent_name: str = "unknown",
        ticket_key: str | None = None,
        session_id: str | None = None,
        temperature: float = 0.2,
    ) -> dict:
        schema_hint = json.dumps(output_schema, indent=2)
        base_instruction = (
            f"{system_prompt}\n\nYou MUST respond with a single valid JSON object that "
            f"conforms to this schema (return ONLY JSON, no prose, no markdown fences):\n"
            f"{schema_hint}"
        )

        last_error = ""
        for attempt in range(3):
            strictness = "" if attempt == 0 else (
                f"\n\nPREVIOUS ATTEMPT FAILED TO PARSE: {last_error}. "
                "Return ONLY the raw JSON object with no commentary."
            )
            result = await self.complete(
                base_instruction + strictness,
                user_prompt,
                temperature=temperature,
                agent_name=agent_name,
                ticket_key=ticket_key,
                session_id=session_id,
            )
            parsed = _extract_json(result.text)
            if parsed is not None:
                parsed["_llm_meta"] = result.as_meta()
                return parsed
            last_error = f"attempt {attempt + 1}: could not parse JSON"
            log.warning("Structured parse failed for %s (%s)", agent_name, last_error)

        # Final fallback: never raise into the pipeline; return an explicit error object.
        return {
            "_parse_failed": True,
            "_error": last_error,
            "_raw": result.text[:1000],
            "_llm_meta": result.as_meta(),
        }

    # --------------------------------------------------------------- CrewAI bridge
    def get_crewai_llm(self):
        """Return a LangChain chat model wired with a LangFuse callback for CrewAI.

        Returns ``None`` if the relevant LangChain integration package is missing,
        in which case the orchestrator falls back to direct LLMProvider calls.
        """
        callbacks = []
        try:
            from langfuse.callback import CallbackHandler  # type: ignore

            if settings.langfuse_enabled:
                callbacks = [CallbackHandler()]
        except Exception:
            callbacks = []

        try:
            if self.provider == "claude":
                from langchain_anthropic import ChatAnthropic  # type: ignore

                return ChatAnthropic(
                    model=self.model,
                    anthropic_api_key=settings.ANTHROPIC_API_KEY,
                    temperature=0.3,
                    callbacks=callbacks,
                )
            if self.provider == "gemini":
                from langchain_google_genai import ChatGoogleGenerativeAI  # type: ignore

                return ChatGoogleGenerativeAI(
                    model=self.model,
                    google_api_key=settings.GEMINI_API_KEY,
                    temperature=0.3,
                    callbacks=callbacks,
                )
            if self.provider == "ollama":
                from langchain_community.chat_models import ChatOllama  # type: ignore

                return ChatOllama(
                    model=self.model,
                    base_url=settings.OLLAMA_BASE_URL,
                    temperature=0.3,
                    callbacks=callbacks,
                )
        except Exception as exc:  # pragma: no cover - optional deps
            log.warning("get_crewai_llm unavailable (%s); CrewAI will use fallback path.", exc)
        return None

    async def reload(self, provider: str, config: dict) -> None:
        """Hot-swap the active provider/model at runtime (used by settings API)."""
        self.provider = provider
        if provider == "claude":
            settings.ANTHROPIC_API_KEY = config.get("api_key", settings.ANTHROPIC_API_KEY)
            self.model = config.get("model", settings.ANTHROPIC_MODEL)
        elif provider == "gemini":
            settings.GEMINI_API_KEY = config.get("api_key", settings.GEMINI_API_KEY)
            self.model = config.get("model", settings.GEMINI_MODEL)
        elif provider == "ollama":
            settings.OLLAMA_BASE_URL = config.get("base_url", settings.OLLAMA_BASE_URL)
            self.model = config.get("model", settings.OLLAMA_MODEL)
        settings.LLM_PROVIDER = provider  # type: ignore[assignment]
        self._client = self._init_client()
        log.info("LLM provider reloaded → %s / %s", provider, self.model)


def _extract_json(text: str) -> dict | None:
    """Best-effort extraction of a JSON object from an LLM response."""
    if not text:
        return None
    # strip markdown fences
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # brace matching fallback
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    return None
    return None


# Process-wide singleton (cheap, reused across requests).
_provider_singleton: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    global _provider_singleton
    if _provider_singleton is None:
        _provider_singleton = LLMProvider()
    return _provider_singleton

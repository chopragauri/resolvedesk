"""Provider factory. Model names come from the environment and are never hardcoded."""

from __future__ import annotations

from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from resolvedesk.config import Settings, get_settings

_PROVIDER_MAP = {"gemini": "google_genai", "groq": "groq"}


def require_live_settings(settings: Settings | None = None) -> Settings:
    current = settings or get_settings()
    if current.llm_provider == "fake":
        raise RuntimeError("LLM_PROVIDER=fake has no remote chat model")
    mapped = _PROVIDER_MAP.get(current.llm_provider)
    if mapped is None:
        raise RuntimeError(f"Unsupported LLM_PROVIDER '{current.llm_provider}'")
    if not current.llm_model:
        raise RuntimeError("LLM_MODEL is required when LLM_PROVIDER is gemini or groq")
    if current.llm_provider == "gemini" and not current.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is required for LLM_PROVIDER=gemini")
    if current.llm_provider == "groq" and not current.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is required for LLM_PROVIDER=groq")
    return current


def build_chat_model(settings: Settings | None = None) -> BaseChatModel:
    current = require_live_settings(settings)
    kwargs: dict[str, Any] = {}
    if current.llm_provider == "gemini":
        kwargs["google_api_key"] = current.google_api_key
    else:
        kwargs["api_key"] = current.groq_api_key
    return init_chat_model(
        current.llm_model,
        model_provider=_PROVIDER_MAP[current.llm_provider],
        **kwargs,
    )


def estimated_cost_usd(input_tokens: int, output_tokens: int, settings: Settings | None = None) -> float | None:
    current = settings or get_settings()
    if current.llm_input_usd_per_million is None or current.llm_output_usd_per_million is None:
        return None
    return (
        input_tokens * current.llm_input_usd_per_million + output_tokens * current.llm_output_usd_per_million
    ) / 1_000_000

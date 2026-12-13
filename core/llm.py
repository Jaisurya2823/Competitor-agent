"""
core/llm.py — LLM factory with automatic provider fallback.
Uses Anthropic if key present, falls back to OpenAI automatically.
"""
from __future__ import annotations
from functools import lru_cache
from langchain_core.language_models import BaseChatModel
import structlog

log = structlog.get_logger(__name__)


@lru_cache(maxsize=4)
def get_llm(temperature: float = 0.1, max_tokens: int = 4096) -> BaseChatModel:
    from core.config import settings

    provider = settings.effective_llm_provider

    if provider == "anthropic" and settings.anthropic_api_key:
        from langchain_anthropic import ChatAnthropic
        log.info("llm.init", provider="anthropic", model=settings.llm_model)
        return ChatAnthropic(
            model=settings.llm_model,
            anthropic_api_key=settings.anthropic_api_key,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    elif settings.openai_api_key:
        from langchain_openai import ChatOpenAI
        log.info("llm.init", provider="openai", model="gpt-4o-mini")
        return ChatOpenAI(
            model="gpt-4o-mini",
            openai_api_key=settings.openai_api_key,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    else:
        raise RuntimeError(
            "No LLM API key found. Set ANTHROPIC_API_KEY or OPENAI_API_KEY in .env"
        )


def get_analyst_llm() -> BaseChatModel:
    return get_llm(temperature=0.1, max_tokens=4096)


def get_synthesis_llm() -> BaseChatModel:
    return get_llm(temperature=0.2, max_tokens=8192)


def get_judge_llm() -> BaseChatModel:
    return get_llm(temperature=0.0, max_tokens=1024)

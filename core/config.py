"""
core/config.py — Pydantic settings. Auto-selects LLM provider based on available keys.
"""
from __future__ import annotations
from functools import lru_cache
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── LLM ──
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    llm_provider: Literal["anthropic", "openai"] = "anthropic"
    llm_model: str = "claude-sonnet-4-6"
    embedding_model: str = "text-embedding-3-small"

    # ── Data sources ──
    tavily_api_key: str = ""
    serper_api_key: str = ""
    newsapi_key: str = ""
    twitter_bearer_token: str = ""
    crunchbase_api_key: str = ""
    sec_user_agent: str = "CompetitorAgent/1.0 contact@example.com"

    # ── Memory ──
    pinecone_api_key: str = ""
    pinecone_index: str = "competitor-agent"
    pinecone_environment: str = "us-east-1"
    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "sqlite+aiosqlite:///./competitor_agent.db"
    database_url_sync: str = "sqlite:///./competitor_agent.db"

    # ── API ──
    api_secret_key: str = "change_this_to_a_random_secret_32chars"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    environment: Literal["development", "staging", "production"] = "development"

    # ── Observability ──
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "competitor-agent"
    sentry_dsn: str = ""

    # ── Delivery ──
    slack_webhook_url: str = ""
    sendgrid_api_key: str = ""
    email_from: str = "reports@example.com"

    # ── Quality ──
    confidence_threshold: float = 0.60   # Lowered: more realistic for partial keys
    max_retries: int = 2
    max_gather_results: int = 20
    chunk_size: int = 512
    chunk_overlap: int = 64
    top_k_retrieval: int = 12

    @property
    def effective_llm_provider(self) -> str:
        """Auto-fallback: use OpenAI if Anthropic key missing."""
        if self.llm_provider == "anthropic" and not self.anthropic_api_key:
            if self.openai_api_key:
                return "openai"
        return self.llm_provider

    @property
    def has_llm(self) -> bool:
        return bool(self.anthropic_api_key or self.openai_api_key)

    @property
    def has_vector_store(self) -> bool:
        return bool(self.pinecone_api_key and self.openai_api_key)

    @property
    def use_sqlite(self) -> bool:
        return "sqlite" in self.database_url

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def debug(self) -> bool:
        return self.environment == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

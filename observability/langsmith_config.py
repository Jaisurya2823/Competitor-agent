"""
observability/langsmith_config.py — LangSmith tracing configuration.
Automatically wraps LangGraph runs with full trace capture.
"""
from __future__ import annotations
import os
from core.config import settings
import structlog

log = structlog.get_logger(__name__)


def setup_langsmith() -> None:
    """Configure LangSmith tracing environment variables."""
    if not settings.langchain_api_key:
        log.warning("langsmith.no_api_key — tracing disabled")
        return

    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
    os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project
    os.environ["LANGCHAIN_ENDPOINT"] = "https://api.smith.langchain.com"

    log.info("langsmith.enabled", project=settings.langchain_project)

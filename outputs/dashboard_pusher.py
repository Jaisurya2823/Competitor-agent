"""outputs/dashboard_pusher.py — Pushes report to Redis pub/sub for real-time dashboard updates."""
from __future__ import annotations
import json
from typing import Any
from memory.cache import get_cache
import structlog

log = structlog.get_logger(__name__)

DASHBOARD_CHANNEL = "competitor_agent:reports"


def push_to_dashboard(report: dict[str, Any], job_id: str) -> None:
    """Publish report to Redis channel for SSE/WebSocket consumers."""
    cache = get_cache()
    payload = {
        "event": "report_ready",
        "job_id": job_id,
        "company": report.get("company"),
        "confidence_score": (report.get("quality_metrics") or {}).get("overall", 0),
        "summary": report.get("summary"),
        "generated_at": report.get("generated_at"),
    }
    cache.publish(DASHBOARD_CHANNEL, payload)

    # Also store full report in Redis for 24h (dashboard can fetch it)
    cache.set(f"report:{job_id}", report, ttl_seconds=86400)
    log.info("dashboard.pushed", job_id=job_id, channel=DASHBOARD_CHANNEL)

"""agents/quality/replan_node.py — Re-plans after quality gate failure."""
from __future__ import annotations
from core.state import AgentState
import structlog

log = structlog.get_logger(__name__)


def replan_node(state: AgentState) -> dict:
    """Increment retry count and clear stale data for re-gathering."""
    retry = state.get("retry_count", 0) + 1
    gaps = state.get("error", "No specific gaps identified")
    log.info("replan.triggered", retry=retry, gaps=gaps)
    return {
        "retry_count": retry,
        # Reset gathered data so gatherers run fresh
        "raw_docs": [],
        "embeddings": [],
        "citations": [],
        "swot": None,
        "pricing": None,
        "sentiment": None,
        "positioning": None,
        "feature_gaps": None,
        "report": None,
        "confidence_score": 0.0,
    }

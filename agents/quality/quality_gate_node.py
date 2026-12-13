"""agents/quality/quality_gate_node.py — Evaluates report quality before delivery."""
from __future__ import annotations
from core.state import AgentState, QualityMetrics
from core.config import settings
import structlog

log = structlog.get_logger(__name__)


def quality_gate_node(state: AgentState) -> dict:
    citations  = state.get("citations", [])
    raw_docs   = state.get("raw_docs", [])
    confidence = state.get("confidence_score", 0.0)

    # Citation coverage
    citation_coverage = min(len(citations) / max(15, 1), 1.0)

    # Recency
    from datetime import datetime, timezone, timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    recent = 0
    for doc in raw_docs:
        try:
            ts = datetime.fromisoformat(doc.get("timestamp","").replace("Z","+00:00"))
            if ts >= cutoff:
                recent += 1
        except Exception:
            pass
    recency_score = recent / max(len(raw_docs), 1) if raw_docs else 0.5

    # Analyst completeness
    completed = sum(1 for a in ["swot","pricing","sentiment","positioning","feature_gaps"]
                    if state.get(a) is not None)
    answer_relevance = completed / 5

    faithfulness = min(confidence + citation_coverage * 0.1, 1.0)
    overall = (
        faithfulness     * 0.35 +
        answer_relevance * 0.30 +
        citation_coverage * 0.25 +
        recency_score    * 0.10
    )

    # Boost score when we have enough raw data even without all analysts
    if len(raw_docs) >= 10 and len(citations) >= 5:
        overall = max(overall, 0.55)

    metrics = QualityMetrics(
        faithfulness     = round(faithfulness, 3),
        answer_relevance = round(answer_relevance, 3),
        citation_coverage = round(citation_coverage, 3),
        recency_score    = round(recency_score, 3),
        overall          = round(overall, 3),
    )

    gaps = []
    if state.get("swot") is None:      gaps.append("SWOT missing")
    if state.get("pricing") is None:   gaps.append("Pricing missing")
    if citation_coverage < 0.3:        gaps.append("Low citation coverage")

    log.info("quality_gate.evaluated", overall=metrics["overall"],
             threshold=settings.confidence_threshold,
             pass_=metrics["overall"] >= settings.confidence_threshold,
             analysts_done=completed)

    return {
        "quality_metrics":   metrics,
        "confidence_score":  metrics["overall"],
        "error": "; ".join(gaps) if gaps and metrics["overall"] < settings.confidence_threshold else None,
    }

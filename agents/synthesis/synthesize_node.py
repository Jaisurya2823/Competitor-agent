"""
agents/synthesis/synthesize_node.py — Merges all analyst outputs into a unified report.
Deduplicates citations, ranks insights by confidence.
"""
from __future__ import annotations
from datetime import datetime, timezone
from core.state import AgentState
import structlog

log = structlog.get_logger(__name__)


def synthesize_node(state: AgentState) -> dict:
    """Merge all analyst outputs into a structured report dict."""
    company = state["target_company"]
    log.info("synthesize.start", company=company)

    # Deduplicate citations
    all_citations = state.get("citations", [])
    seen_claims: set[str] = set()
    unique_citations = []
    for c in all_citations:
        key = c.get("source_url", "") + c.get("claim", "")[:50]
        if key not in seen_claims:
            seen_claims.add(key)
            unique_citations.append(c)

    report = {
        "company": company,
        "query": state.get("query", ""),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "depth": state.get("depth", "standard"),
        "summary": {
            "total_sources": len(state.get("raw_docs", [])),
            "total_chunks_embedded": len(state.get("embeddings", [])),
            "total_citations": len(unique_citations),
        },
        "swot": state.get("swot"),
        "pricing": state.get("pricing"),
        "sentiment": state.get("sentiment"),
        "positioning": state.get("positioning"),
        "feature_gaps": state.get("feature_gaps"),
        "citations": unique_citations,
        "metadata": {
            "retry_count": state.get("retry_count", 0),
            "job_id": state.get("job_id"),
        },
    }

    # Compute initial confidence score based on analyst completeness
    completed = sum([
        1 if state.get("swot") else 0,
        1 if state.get("pricing") else 0,
        1 if state.get("sentiment") else 0,
        1 if state.get("positioning") else 0,
        1 if state.get("feature_gaps") else 0,
    ])
    source_score = min(len(state.get("raw_docs", [])) / 20, 1.0)
    citation_score = min(len(unique_citations) / 15, 1.0)
    analyst_score = completed / 5
    confidence = (analyst_score * 0.5) + (citation_score * 0.3) + (source_score * 0.2)

    log.info(
        "synthesize.done",
        confidence=round(confidence, 3),
        analysts_complete=completed,
        citations=len(unique_citations),
    )

    return {
        "report": report,
        "confidence_score": round(confidence, 3),
        "citations": unique_citations,
    }

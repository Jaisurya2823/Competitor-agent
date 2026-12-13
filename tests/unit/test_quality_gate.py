"""tests/unit/test_quality_gate.py — Unit tests for the quality gate node."""
import pytest
from agents.quality.quality_gate_node import quality_gate_node
from core.state import AgentState


def _make_state(**kwargs) -> dict:
    base = {
        "query": "Analyze Notion",
        "target_company": "Notion",
        "depth": "standard",
        "task_plan": [],
        "routing_decision": {},
        "raw_docs": [],
        "embeddings": [],
        "swot": None,
        "pricing": None,
        "sentiment": None,
        "positioning": None,
        "feature_gaps": None,
        "confidence_score": 0.0,
        "quality_metrics": None,
        "retry_count": 0,
        "citations": [],
        "report": None,
        "error": None,
        "job_id": "test-001",
        "delivered_to": [],
    }
    base.update(kwargs)
    return base


def test_quality_gate_all_analysts_present():
    """When all analysts complete, quality score should be high."""
    state = _make_state(
        swot={"strengths": ["s1", "s2", "s3"], "weaknesses": ["w1"], "opportunities": ["o1"], "threats": ["t1"], "citations": []},
        pricing={"tiers": [{"name": "Free", "price": 0, "period": "month"}], "free_tier": True, "trial_available": False, "pricing_model": "freemium", "scraped_at": "2024-01-01", "citations": []},
        sentiment={"overall_score": 0.5, "review_count": 20, "positive_themes": [], "negative_themes": [], "sources": [], "citations": []},
        positioning={"icp": "SMB", "key_messages": [], "differentiators": [], "target_verticals": [], "citations": []},
        feature_gaps=[{"feature": "API", "competitor_has": True, "our_status": "no", "priority": "high", "evidence": "docs", "citation": {"claim": "c", "source_url": "u", "source_title": "t", "confidence": 0.9}}],
        citations=[{"claim": f"claim {i}", "source_url": f"http://url{i}.com", "source_title": f"Source {i}", "confidence": 0.9} for i in range(20)],
        raw_docs=[{"url": f"http://url{i}.com", "title": f"Doc {i}", "content": "content", "source_type": "web", "timestamp": "2024-11-01T00:00:00+00:00", "relevance_score": 0.8, "fingerprint": f"fp{i}"} for i in range(20)],
        confidence_score=0.8,
    )
    result = quality_gate_node(state)
    assert result["confidence_score"] >= 0.60
    assert result["quality_metrics"]["answer_relevance"] == 1.0


def test_quality_gate_no_analysts():
    """When no analysts complete, quality gate should fail."""
    state = _make_state(confidence_score=0.0, raw_docs=[], citations=[])
    result = quality_gate_node(state)
    assert result["confidence_score"] < 0.75
    assert result["quality_metrics"]["answer_relevance"] == 0.0


def test_quality_gate_identifies_gaps():
    """Missing analysts should appear in error message."""
    state = _make_state(
        swot=None,
        pricing=None,
        confidence_score=0.1,
    )
    result = quality_gate_node(state)
    assert result["error"] is not None
    assert "SWOT" in result["error"] or "Pricing" in result["error"]


def test_quality_gate_citation_coverage():
    """High citation count should boost citation_coverage score."""
    citations = [
        {"claim": f"c{i}", "source_url": f"http://u{i}.com", "source_title": f"t{i}", "confidence": 0.9}
        for i in range(20)
    ]
    state = _make_state(citations=citations, confidence_score=0.5)
    result = quality_gate_node(state)
    assert result["quality_metrics"]["citation_coverage"] >= 1.0

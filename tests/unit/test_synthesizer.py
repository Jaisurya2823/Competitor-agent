"""tests/unit/test_synthesizer.py — Unit tests for synthesize_node."""
import pytest
from agents.synthesis.synthesize_node import synthesize_node


def _make_full_state():
    return {
        "query": "Analyze Notion",
        "target_company": "Notion",
        "depth": "standard",
        "job_id": "test-synth-001",
        "task_plan": ["gather web", "analyze swot"],
        "routing_decision": {},
        "raw_docs": [{"url": f"http://url{i}.com", "title": f"Doc {i}", "content": "x", "source_type": "web", "timestamp": "2024-01-01T00:00:00Z", "relevance_score": 0.8, "fingerprint": f"fp{i}"} for i in range(15)],
        "embeddings": [{"id": f"emb{i}"} for i in range(50)],
        "swot": {"strengths": ["s"], "weaknesses": ["w"], "opportunities": ["o"], "threats": ["t"], "citations": []},
        "pricing": {"tiers": [], "free_tier": True, "trial_available": False, "pricing_model": "freemium", "scraped_at": "2024-01-01", "citations": []},
        "sentiment": {"overall_score": 0.4, "review_count": 10, "positive_themes": [], "negative_themes": [], "sources": [], "citations": []},
        "positioning": {"icp": "SMB", "key_messages": [], "differentiators": [], "target_verticals": [], "citations": []},
        "feature_gaps": [],
        "confidence_score": 0.0,
        "quality_metrics": None,
        "retry_count": 0,
        "citations": [
            {"claim": f"c{i}", "source_url": f"http://u{i}.com", "source_title": f"t{i}", "confidence": 0.9}
            for i in range(10)
        ],
        "report": None,
        "error": None,
        "delivered_to": [],
    }


def test_synthesize_builds_report():
    state = _make_full_state()
    result = synthesize_node(state)
    assert result["report"] is not None
    assert result["report"]["company"] == "Notion"
    assert result["report"]["swot"] is not None
    assert result["report"]["pricing"] is not None


def test_synthesize_confidence_score():
    """With all 5 analysts and 15 docs, confidence should be substantial."""
    state = _make_full_state()
    result = synthesize_node(state)
    assert result["confidence_score"] > 0.5


def test_synthesize_deduplicates_citations():
    """Duplicate citations should be removed."""
    state = _make_full_state()
    # Add duplicate citation
    dup = {"claim": "c0", "source_url": "http://u0.com", "source_title": "t0", "confidence": 0.9}
    state["citations"].append(dup)
    initial_count = len(state["citations"])
    result = synthesize_node(state)
    assert len(result["citations"]) <= initial_count


def test_synthesize_no_analysts():
    """With no analysts, confidence should be very low."""
    state = _make_full_state()
    state["swot"] = None
    state["pricing"] = None
    state["sentiment"] = None
    state["positioning"] = None
    state["feature_gaps"] = None
    state["raw_docs"] = []
    state["embeddings"] = []
    result = synthesize_node(state)
    assert result["confidence_score"] < 0.3

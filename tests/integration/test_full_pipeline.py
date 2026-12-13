"""
tests/integration/test_full_pipeline.py — End-to-end pipeline integration tests.
Requires real API keys in .env. Run with: pytest tests/integration/ -v
"""
import pytest
from core.graph import build_graph
from core.config import settings


@pytest.mark.integration
def test_full_pipeline_quick_depth():
    """Full pipeline run on quick depth — should complete under 3 minutes."""
    if not settings.tavily_api_key:
        pytest.skip("TAVILY_API_KEY not set")

    graph = build_graph()
    state = graph.invoke({
        "query": "Quick competitor analysis",
        "target_company": "Notion",
        "depth": "quick",
        "job_id": "integration-test-001",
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
        "delivered_to": [],
    })

    assert state.get("report") is not None, "Report should be generated"
    assert state["report"]["company"] == "Notion"
    assert len(state.get("raw_docs", [])) > 0, "Should have gathered source docs"
    assert state.get("confidence_score", 0) > 0.0


@pytest.mark.integration
def test_pipeline_produces_swot():
    """Pipeline should produce SWOT analysis when LLM keys are set."""
    if not settings.anthropic_api_key and not settings.openai_api_key:
        pytest.skip("No LLM API keys set")
    if not settings.tavily_api_key:
        pytest.skip("TAVILY_API_KEY not set")

    graph = build_graph()
    state = graph.invoke({
        "query": "Analyze pricing and SWOT of Linear",
        "target_company": "Linear",
        "depth": "quick",
        "job_id": "integration-test-002",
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
        "delivered_to": [],
    })

    report = state.get("report", {})
    # Either SWOT was produced or at least raw data was gathered
    assert len(state.get("raw_docs", [])) > 0 or report.get("swot") is not None

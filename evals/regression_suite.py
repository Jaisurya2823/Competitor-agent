"""
evals/regression_suite.py — Regression tests against golden dataset.
Run with: pytest evals/regression_suite.py -v
"""
from __future__ import annotations
import json
from pathlib import Path
import pytest
from core.graph import build_graph
from evals.ragas_eval import run_ragas
from evals.rubric_eval import run_rubrics
from core.config import settings

GOLDEN_DIR = Path(__file__).parent / "golden_data"
QUERIES_FILE = GOLDEN_DIR / "queries.json"


def load_golden_cases() -> list[dict]:
    if not QUERIES_FILE.exists():
        return []
    with open(QUERIES_FILE) as f:
        return json.load(f)


GOLDEN_CASES = load_golden_cases()


@pytest.mark.skipif(not GOLDEN_CASES, reason="No golden dataset found — run scripts/seed_golden_data.py first")
@pytest.mark.parametrize("case", GOLDEN_CASES)
def test_regression(case: dict):
    """Full pipeline regression test against golden dataset."""
    graph = build_graph()

    initial_state = {
        "query": case["query"],
        "target_company": case["target"],
        "depth": case.get("depth", "standard"),
        "job_id": f"eval_{case.get('id', 'unknown')}",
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
    }

    final_state = graph.invoke(initial_state)

    # RAGAS metrics
    ragas_scores = run_ragas(final_state, case.get("expected", {}))
    assert ragas_scores["faithfulness"] >= 0.80, (
        f"Faithfulness {ragas_scores['faithfulness']:.2f} < 0.80 for {case['target']}"
    )
    assert ragas_scores["answer_relevancy"] >= 0.75, (
        f"Relevancy {ragas_scores['answer_relevancy']:.2f} < 0.75 for {case['target']}"
    )

    # Rubric metrics
    rubric_scores = run_rubrics(final_state)
    assert rubric_scores["citation_coverage"]["pass"], (
        f"Citation coverage failed for {case['target']}: {rubric_scores['citation_coverage']['reason']}"
    )
    assert rubric_scores["overall_rubric_score"] >= 0.60, (
        f"Overall rubric score {rubric_scores['overall_rubric_score']:.2f} < 0.60 for {case['target']}"
    )

    # Report completeness
    report = final_state.get("report", {})
    assert report, f"No report generated for {case['target']}"
    assert final_state.get("confidence_score", 0) >= settings.confidence_threshold, (
        f"Confidence {final_state.get('confidence_score'):.2f} below threshold for {case['target']}"
    )

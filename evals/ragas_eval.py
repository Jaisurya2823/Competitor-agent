"""
evals/ragas_eval.py — RAGAS-based evaluation of agent outputs.
Measures faithfulness, answer relevance, context precision, context recall.
"""
from __future__ import annotations
from typing import Any
from datasets import Dataset
from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall,
)
from core.llm import get_judge_llm
from core.config import settings
import structlog

log = structlog.get_logger(__name__)


def run_ragas(
    agent_state: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, float]:
    """
    Run RAGAS metrics against an agent output.

    Args:
        agent_state: Final state from graph.invoke()
        expected: Ground truth from golden dataset

    Returns:
        Dict of metric name -> score (0-1)
    """
    report = agent_state.get("report", {})
    raw_docs = agent_state.get("raw_docs", [])

    # Build RAGAS dataset format
    # answer = synthesized report as text
    answer = _report_to_text(report)
    question = agent_state.get("query", "")
    contexts = [doc.get("content", "") for doc in raw_docs[:10]]
    ground_truth = expected.get("answer", "")

    if not answer or not contexts:
        log.warning("ragas.insufficient_data")
        return {"faithfulness": 0.0, "answer_relevancy": 0.0, "context_precision": 0.0, "context_recall": 0.0}

    dataset = Dataset.from_dict({
        "question": [question],
        "answer": [answer],
        "contexts": [contexts],
        "ground_truth": [ground_truth],
    })

    try:
        llm = get_judge_llm()
        result = evaluate(
            dataset,
            metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
            llm=llm,
        )
        scores = {
            "faithfulness": float(result["faithfulness"]),
            "answer_relevancy": float(result["answer_relevancy"]),
            "context_precision": float(result["context_precision"]),
            "context_recall": float(result["context_recall"]),
        }
        log.info("ragas.scores", **scores)
        return scores
    except Exception as exc:
        log.error("ragas.failed", error=str(exc))
        return {"faithfulness": 0.0, "answer_relevancy": 0.0, "context_precision": 0.0, "context_recall": 0.0}


def _report_to_text(report: dict) -> str:
    """Convert structured report to text for RAGAS evaluation."""
    parts = []
    if report.get("swot"):
        swot = report["swot"]
        parts.append("Strengths: " + "; ".join(swot.get("strengths", [])))
        parts.append("Weaknesses: " + "; ".join(swot.get("weaknesses", [])))
        parts.append("Opportunities: " + "; ".join(swot.get("opportunities", [])))
        parts.append("Threats: " + "; ".join(swot.get("threats", [])))
    if report.get("pricing"):
        p = report["pricing"]
        tiers = "; ".join(f"{t['name']}: ${t['price']}/{t['period']}" for t in p.get("tiers", []))
        parts.append(f"Pricing model: {p.get('pricing_model')}. Tiers: {tiers}")
    if report.get("sentiment"):
        s = report["sentiment"]
        parts.append(f"Sentiment score: {s.get('overall_score')}. Positive: {'; '.join(s.get('positive_themes', [])[:3])}")
    if report.get("positioning"):
        pos = report["positioning"]
        parts.append(f"ICP: {pos.get('icp')}. Differentiators: {'; '.join(pos.get('differentiators', [])[:3])}")
    return "\n".join(parts)

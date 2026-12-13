"""
evals/rubric_eval.py — Custom LLM-as-judge rubric evaluations.
Scores SWOT completeness, pricing accuracy, citation coverage, recency, feature gap depth.
"""
from __future__ import annotations
import json
from typing import Any
from datetime import datetime, timezone, timedelta
from langchain_core.messages import SystemMessage, HumanMessage
from core.llm import get_judge_llm
import structlog

log = structlog.get_logger(__name__)

JUDGE_SYSTEM = """You are a strict quality evaluator for competitive intelligence reports.
Score the given dimension on a scale of 1-5. Be harsh — only give 5 for truly excellent work.
Respond ONLY with valid JSON: {"score": <int 1-5>, "reason": "<one sentence>"}"""


def run_rubrics(agent_state: dict[str, Any]) -> dict[str, Any]:
    """
    Run all custom rubric evaluations on an agent output.
    Returns dict of rubric_name -> {score, pass, reason}.
    """
    report = agent_state.get("report", {})
    raw_docs = agent_state.get("raw_docs", [])
    citations = agent_state.get("citations", [])

    results = {}

    results["swot_completeness"] = _eval_swot(report.get("swot"))
    results["pricing_accuracy"] = _eval_pricing(report.get("pricing"))
    results["citation_coverage"] = _eval_citations(citations, report)
    results["recency"] = _eval_recency(raw_docs)
    results["feature_gap_depth"] = _eval_feature_gaps(report.get("feature_gaps"))

    # Overall pass/fail
    scores = [v["score"] for v in results.values()]
    results["overall_rubric_score"] = round(sum(scores) / (len(scores) * 5), 3)
    results["pass"] = results["overall_rubric_score"] >= 0.60

    log.info("rubrics.done", overall=results["overall_rubric_score"], pass_=results["pass"])
    return results


def _llm_score(dimension: str, content: str) -> dict:
    """Ask the judge LLM to score a specific dimension."""
    try:
        llm = get_judge_llm()
        response = llm.invoke([
            SystemMessage(content=JUDGE_SYSTEM),
            HumanMessage(content=f"Dimension: {dimension}\n\nContent to evaluate:\n{content[:3000]}"),
        ])
        raw = response.content
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw.strip())
        score = int(data.get("score", 1))
        return {"score": score, "pass": score >= 4, "reason": data.get("reason", "")}
    except Exception as exc:
        log.error("rubric.llm_score_failed", dimension=dimension, error=str(exc))
        return {"score": 1, "pass": False, "reason": f"Evaluation failed: {exc}"}


def _eval_swot(swot: dict | None) -> dict:
    if not swot:
        return {"score": 1, "pass": False, "reason": "SWOT analysis missing entirely"}

    all_points = (
        swot.get("strengths", []) +
        swot.get("weaknesses", []) +
        swot.get("opportunities", []) +
        swot.get("threats", [])
    )

    # Rule-based: all 4 quadrants populated with >= 3 points each
    for quadrant in ["strengths", "weaknesses", "opportunities", "threats"]:
        if len(swot.get(quadrant, [])) < 3:
            return {"score": 2, "pass": False, "reason": f"SWOT {quadrant} has fewer than 3 points"}

    # LLM quality check
    content = json.dumps(swot, indent=2)
    return _llm_score(
        "SWOT completeness: Are all 4 quadrants populated with specific, evidence-backed, non-generic points?",
        content,
    )


def _eval_pricing(pricing: dict | None) -> dict:
    if not pricing:
        return {"score": 1, "pass": False, "reason": "Pricing data missing"}

    tiers = pricing.get("tiers", [])
    if not tiers:
        return {"score": 2, "pass": False, "reason": "No pricing tiers extracted"}

    # Check tiers have price and name
    for t in tiers:
        if "price" not in t or "name" not in t:
            return {"score": 2, "pass": False, "reason": "Pricing tiers missing price or name fields"}

    content = json.dumps(pricing, indent=2)
    return _llm_score(
        "Pricing accuracy: Are pricing tiers specific, complete, and sourced? Is the pricing model correctly identified?",
        content,
    )


def _eval_citations(citations: list, report: dict) -> dict:
    """Citation coverage: every analyst section has citations."""
    if not citations:
        return {"score": 1, "pass": False, "reason": "No citations found in report"}

    # Count sections with citations
    sections_with_cites = 0
    total_sections = 0
    for section in ["swot", "pricing", "sentiment", "positioning", "feature_gaps"]:
        section_data = report.get(section)
        if section_data:
            total_sections += 1
            section_cites = section_data.get("citations", []) if isinstance(section_data, dict) else []
            if section_cites:
                sections_with_cites += 1

    if total_sections == 0:
        return {"score": 1, "pass": False, "reason": "No analyst sections found"}

    coverage = sections_with_cites / total_sections
    score = round(coverage * 5)
    return {
        "score": score,
        "pass": score >= 4,
        "reason": f"{sections_with_cites}/{total_sections} sections have citations ({coverage:.0%} coverage)",
        "citation_count": len(citations),
        "coverage_ratio": coverage,
    }


def _eval_recency(raw_docs: list) -> dict:
    """Recency: >= 70% of sources are from last 90 days."""
    if not raw_docs:
        return {"score": 1, "pass": False, "reason": "No source documents found"}

    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    recent = 0
    parseable = 0
    for doc in raw_docs:
        ts_str = doc.get("timestamp", "")
        if not ts_str:
            continue
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            parseable += 1
            if ts >= cutoff:
                recent += 1
        except ValueError:
            pass

    if parseable == 0:
        return {"score": 3, "pass": True, "reason": "Cannot determine recency (no timestamps)"}

    ratio = recent / parseable
    if ratio >= 0.80:
        return {"score": 5, "pass": True, "reason": f"{ratio:.0%} of sources are recent (< 90 days)"}
    elif ratio >= 0.60:
        return {"score": 4, "pass": True, "reason": f"{ratio:.0%} of sources are recent"}
    elif ratio >= 0.40:
        return {"score": 3, "pass": False, "reason": f"Only {ratio:.0%} of sources are recent"}
    else:
        return {"score": 2, "pass": False, "reason": f"Most sources are stale — only {ratio:.0%} recent"}


def _eval_feature_gaps(feature_gaps: list | None) -> dict:
    if not feature_gaps:
        return {"score": 1, "pass": False, "reason": "Feature gap analysis missing"}

    if len(feature_gaps) < 5:
        return {"score": 2, "pass": False, "reason": f"Only {len(feature_gaps)} feature gaps — need at least 5"}

    # Check high-priority gaps have evidence
    high_priority_with_evidence = sum(
        1 for g in feature_gaps
        if g.get("priority") == "high" and g.get("evidence")
    )

    content = json.dumps(feature_gaps[:10], indent=2)
    result = _llm_score(
        "Feature gap depth: Are feature gaps specific, evidence-backed, and prioritized correctly?",
        content,
    )
    result["total_gaps"] = len(feature_gaps)
    result["high_priority_evidenced"] = high_priority_with_evidence
    return result

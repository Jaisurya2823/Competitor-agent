"""
evals/eval_runner.py — Orchestrates all evaluation suites.
Run with: python evals/eval_runner.py --company "Notion" --depth standard
"""
from __future__ import annotations
import json
import sys
import argparse
from datetime import datetime
from pathlib import Path
from core.graph import build_graph
from evals.ragas_eval import run_ragas
from evals.rubric_eval import run_rubrics
import structlog

log = structlog.get_logger(__name__)

RESULTS_DIR = Path("eval_results")
RESULTS_DIR.mkdir(exist_ok=True)


def run_eval(company: str, query: str, depth: str = "standard") -> dict:
    """Run full evaluation for a single company."""
    log.info("eval.start", company=company, depth=depth)

    graph = build_graph()
    initial_state = {
        "query": query,
        "target_company": company,
        "depth": depth,
        "job_id": f"eval_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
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

    ragas_scores = run_ragas(final_state, {"answer": f"Analysis of {company}"})
    rubric_scores = run_rubrics(final_state)

    results = {
        "company": company,
        "depth": depth,
        "timestamp": datetime.utcnow().isoformat(),
        "confidence_score": final_state.get("confidence_score", 0.0),
        "quality_metrics": final_state.get("quality_metrics"),
        "ragas": ragas_scores,
        "rubrics": rubric_scores,
        "sources_gathered": len(final_state.get("raw_docs", [])),
        "citations": len(final_state.get("citations", [])),
        "retry_count": final_state.get("retry_count", 0),
        "pass": (
            ragas_scores.get("faithfulness", 0) >= 0.80
            and rubric_scores.get("overall_rubric_score", 0) >= 0.60
        ),
    }

    # Save results
    result_file = RESULTS_DIR / f"{company.replace(' ', '_')}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
    result_file.write_text(json.dumps(results, indent=2))
    log.info("eval.done", company=company, pass_=results["pass"], file=str(result_file))

    _print_summary(results)
    return results


def _print_summary(results: dict) -> None:
    status = "✅ PASS" if results["pass"] else "❌ FAIL"
    print(f"\n{'='*60}")
    print(f"{status} — {results['company']} | Depth: {results['depth']}")
    print(f"{'='*60}")
    print(f"Confidence:      {results['confidence_score']:.2%}")
    print(f"Sources:         {results['sources_gathered']}")
    print(f"Citations:       {results['citations']}")
    print(f"Retries:         {results['retry_count']}")
    print(f"\nRAGAS scores:")
    for k, v in results["ragas"].items():
        bar = "█" * int(v * 20) + "░" * (20 - int(v * 20))
        print(f"  {k:<25} {bar} {v:.2f}")
    print(f"\nRubric scores:")
    for k, v in results["rubrics"].items():
        if isinstance(v, dict) and "score" in v:
            score = v["score"]
            bar = "█" * score + "░" * (5 - score)
            status_icon = "✓" if v.get("pass") else "✗"
            print(f"  {status_icon} {k:<25} [{bar}] {score}/5  {v.get('reason','')}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run competitor analysis eval")
    parser.add_argument("--company", required=True, help="Company to analyze")
    parser.add_argument("--query", default="Comprehensive competitor analysis", help="Analysis query")
    parser.add_argument("--depth", choices=["quick", "standard", "deep"], default="standard")
    args = parser.parse_args()

    results = run_eval(args.company, args.query, args.depth)
    sys.exit(0 if results["pass"] else 1)

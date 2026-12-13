"""
core/graph.py — LangGraph StateGraph. All node imports are lazy (inside build_graph)
to prevent circular imports when FastAPI starts.
"""
from __future__ import annotations
from core.state import AgentState
from core.config import settings
import structlog

log = structlog.get_logger(__name__)
_graph = None


def route_quality(state: AgentState) -> str:
    score = state.get("confidence_score", 0.0)
    retry = state.get("retry_count", 0)
    if score >= settings.confidence_threshold:
        return "pass"
    if retry >= settings.max_retries:
        return "abort"
    return "retry"


def build_graph(checkpointer=None):
    from langgraph.graph import StateGraph, END
    from agents.planner.planner_node        import plan_node
    from agents.gatherers.web_search_node   import web_search_node
    from agents.gatherers.scraper_node      import scraper_node
    from agents.gatherers.news_node         import news_node
    from agents.gatherers.social_node       import social_node
    from agents.gatherers.finance_node      import finance_node
    from agents.gatherers.join_embed_node   import join_and_embed_node
    from agents.analysts.swot_node          import swot_node
    from agents.analysts.pricing_node       import pricing_node
    from agents.analysts.sentiment_node     import sentiment_node
    from agents.analysts.positioning_node   import positioning_node
    from agents.analysts.feature_gap_node   import feature_gap_node
    from agents.synthesis.synthesize_node   import synthesize_node
    from agents.quality.quality_gate_node   import quality_gate_node
    from agents.quality.replan_node         import replan_node
    from agents.synthesis.deliver_node      import deliver_node

    g = StateGraph(AgentState)

    g.add_node("plan",         plan_node)
    g.add_node("web_search",   web_search_node)
    g.add_node("scraper",      scraper_node)
    g.add_node("news",         news_node)
    g.add_node("social",       social_node)
    g.add_node("finance",      finance_node)
    g.add_node("join_embed",   join_and_embed_node)
    g.add_node("swot",         swot_node)
    g.add_node("pricing",      pricing_node)
    g.add_node("sentiment",    sentiment_node)
    g.add_node("positioning",  positioning_node)
    g.add_node("feature_gap",  feature_gap_node)
    g.add_node("synthesize",   synthesize_node)
    g.add_node("quality_gate", quality_gate_node)
    g.add_node("replan",       replan_node)
    g.add_node("deliver",      deliver_node)

    g.set_entry_point("plan")

    for node in ["web_search", "scraper", "news", "social", "finance"]:
        g.add_edge("plan", node)
        g.add_edge(node, "join_embed")

    for node in ["swot", "pricing", "sentiment", "positioning", "feature_gap"]:
        g.add_edge("join_embed", node)
        g.add_edge(node, "synthesize")

    g.add_edge("synthesize", "quality_gate")
    g.add_conditional_edges(
        "quality_gate", route_quality,
        {"pass": "deliver", "retry": "replan", "abort": END},
    )
    g.add_edge("replan",  "plan")
    g.add_edge("deliver", END)

    log.info("graph.compiled")
    return g.compile(checkpointer=checkpointer)


def get_graph(checkpointer=None):
    global _graph
    if _graph is None or checkpointer is not None:
        _graph = build_graph(checkpointer=checkpointer)
    return _graph

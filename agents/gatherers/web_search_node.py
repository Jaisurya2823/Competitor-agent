"""agents/gatherers/web_search_node.py — Tavily web search with current-year queries."""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone
from core.state import AgentState, SourceDoc
import structlog

log = structlog.get_logger(__name__)
YEAR  = datetime.now().year
MONTH = datetime.now().strftime("%B %Y")


def web_search_node(state: AgentState) -> dict:
    routing = state.get("routing_decision", {})
    if "web_search" not in routing.get("gatherers", ["web_search"]):
        return {"raw_docs": [], "embeddings": []}

    from core.config import settings
    if not settings.tavily_api_key:
        log.warning("web_search.no_tavily_key")
        return {"raw_docs": [], "embeddings": []}

    company = state["target_company"]
    queries = routing.get("search_queries") or _default_queries(company)
    # Force recency
    queries = [q if str(YEAR) in q else f"{q} {YEAR}" for q in queries]
    queries += [f"{company} latest news {MONTH}", f"{company} press release {MONTH}"]

    from tavily import TavilyClient
    from tenacity import retry, stop_after_attempt, wait_exponential

    client = TavilyClient(api_key=settings.tavily_api_key)
    docs, seen = [], set()
    depth  = state.get("depth", "standard")
    max_r  = {"quick": 5, "standard": 8, "deep": 12}.get(depth, 8)

    for query in queries:
        try:
            results = client.search(
                query=query,
                search_depth="advanced" if depth == "deep" else "basic",
                max_results=max_r,
            ).get("results", [])
            for r in results:
                content = (r.get("content") or "").strip()
                if len(content) < 80:
                    continue
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=r.get("url",""), title=r.get("title",""),
                    content=content, source_type="web",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    relevance_score=float(r.get("score", 0.5)),
                    fingerprint=fp,
                ))
        except Exception as exc:
            log.warning("web_search.query_failed", query=query[:50], error=str(exc))

    log.info("web_search.done", docs=len(docs))
    return {"raw_docs": docs, "embeddings": []}


def _default_queries(company):
    return [
        f"{company} pricing {YEAR}", f"{company} features {YEAR}",
        f"{company} reviews {YEAR}", f"{company} funding {YEAR}",
        f"{company} vs competitors {YEAR}", f"{company} news {MONTH}",
    ]

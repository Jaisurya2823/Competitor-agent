"""agents/analysts/sentiment_node.py — Customer sentiment analyst."""
from __future__ import annotations
import json
from core.state import AgentState, SentimentData, Citation
import structlog

log = structlog.get_logger(__name__)

SYSTEM = """Analyze customer sentiment from the provided sources.
Respond ONLY with valid JSON (no markdown):
{
  "overall_score": 0.3,
  "review_count": 45,
  "positive_themes": ["great support", "easy to use"],
  "negative_themes": ["expensive", "slow"],
  "sources": ["reddit", "twitter"],
  "citations": [{"claim": "...", "source_url": "...", "source_title": "...", "confidence": 0.8}]
}
overall_score: -1.0 (very negative) to 1.0 (very positive)"""


def sentiment_node(state: AgentState) -> dict:
    company = state["target_company"]
    log.info("sentiment.start", company=company)
    context = _get_context(state, f"{company} customer review opinion feedback experience complaint")
    if not context:
        return {"sentiment": None}
    try:
        from core.llm import get_analyst_llm
        from langchain_core.messages import SystemMessage, HumanMessage
        resp = get_analyst_llm().invoke([
            SystemMessage(content=SYSTEM),
            HumanMessage(content=f"Company: {company}\n\nSources:\n{context}\n\nAnalyze sentiment."),
        ])
        d = _parse(resp.content)
        sentiment = SentimentData(
            overall_score=float(d.get("overall_score", 0.0)),
            review_count=int(d.get("review_count", 0)),
            positive_themes=d.get("positive_themes", []),
            negative_themes=d.get("negative_themes", []),
            sources=d.get("sources", []),
            citations=[Citation(**c) for c in d.get("citations", []) if _valid(c)],
        )
        log.info("sentiment.done", score=sentiment["overall_score"])
        return {"sentiment": sentiment, "citations": sentiment["citations"]}
    except Exception as exc:
        log.error("sentiment.failed", error=str(exc))
        return {"sentiment": None}


def _get_context(state, query):
    try:
        from memory.vector_store import get_vector_store
        chunks = get_vector_store().similarity_search(query=query, k=12)
        if chunks:
            return "\n---\n".join(f"[{c.get('metadata',{}).get('url','')}]\n{c.get('text','')}" for c in chunks if c.get("text"))
    except Exception:
        pass
    docs = [d for d in state.get("raw_docs", []) if d.get("source_type") in ("social", "news", "web")]
    return "\n---\n".join(f"[{d.get('url','')}]\n{d.get('content','')[:500]}" for d in docs[:12])


def _valid(c):
    return isinstance(c, dict) and all(k in c for k in ("claim","source_url","source_title","confidence"))


def _parse(text):
    text = text.strip()
    if "```" in text:
        for p in text.split("```"):
            c = p[4:].strip() if p.startswith("json") else p.strip()
            if c.startswith("{"):
                text = c; break
    try:
        return json.loads(text)
    except Exception:
        return {}

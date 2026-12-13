"""agents/analysts/pricing_node.py — Pricing intelligence analyst."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from core.state import AgentState, PricingData, Citation
import structlog

log = structlog.get_logger(__name__)

SYSTEM = """You are a pricing intelligence analyst.
Extract exact pricing tiers and model from the provided sources.
If pricing is not public, say so explicitly.

Respond ONLY with valid JSON (no markdown):
{
  "tiers": [{"name": "Free", "price": 0, "currency": "USD", "period": "month", "features": ["f1"], "limits": {}}],
  "free_tier": true,
  "trial_available": true,
  "pricing_model": "freemium",
  "scraped_at": "2024-01-01T00:00:00Z",
  "citations": [{"claim": "...", "source_url": "...", "source_title": "...", "confidence": 0.9}]
}
pricing_model values: per_seat | usage_based | flat_rate | freemium | custom | unknown"""


def pricing_node(state: AgentState) -> dict:
    company = state["target_company"]
    log.info("pricing.start", company=company)
    context = _get_context(state, f"{company} pricing plans tiers cost subscription price")
    if not context:
        return {"pricing": None}
    try:
        from core.llm import get_analyst_llm
        from langchain_core.messages import SystemMessage, HumanMessage
        llm  = get_analyst_llm()
        resp = llm.invoke([
            SystemMessage(content=SYSTEM),
            HumanMessage(content=f"Company: {company}\n\nSources:\n{context}\n\nExtract pricing."),
        ])
        data    = _parse(resp.content)
        pricing = PricingData(
            tiers=data.get("tiers", []),
            free_tier=bool(data.get("free_tier", False)),
            trial_available=bool(data.get("trial_available", False)),
            pricing_model=data.get("pricing_model", "unknown"),
            scraped_at=data.get("scraped_at", datetime.now(timezone.utc).isoformat()),
            citations=[Citation(**c) for c in data.get("citations", []) if _valid(c)],
        )
        log.info("pricing.done", tiers=len(pricing["tiers"]))
        return {"pricing": pricing, "citations": pricing["citations"]}
    except Exception as exc:
        log.error("pricing.failed", error=str(exc))
        return {"pricing": None}


def _get_context(state, query):
    try:
        from memory.vector_store import get_vector_store
        chunks = get_vector_store().similarity_search(query=query, k=12,
                                                      filter={"source_type": {"$in": ["scrape", "web"]}})
        if chunks:
            return "\n---\n".join(f"[{c.get('metadata',{}).get('url','')}]\n{c.get('text','')}" for c in chunks if c.get("text"))
    except Exception:
        pass
    docs = state.get("raw_docs", [])
    return "\n---\n".join(f"[{d.get('url','')}]\n{d.get('content','')[:600]}" for d in docs[:12])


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

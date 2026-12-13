"""agents/analysts/positioning_node.py — Market positioning analyst."""
from __future__ import annotations
import json
from core.state import AgentState, PositioningData, Citation
import structlog

log = structlog.get_logger(__name__)

SYSTEM = """Extract market positioning from the provided sources.
Respond ONLY with valid JSON (no markdown):
{
  "icp": "description of ideal customer profile",
  "key_messages": ["message 1"],
  "differentiators": ["differentiator 1"],
  "target_verticals": ["SaaS", "Enterprise"],
  "citations": [{"claim": "...", "source_url": "...", "source_title": "...", "confidence": 0.85}]
}"""


def positioning_node(state: AgentState) -> dict:
    company = state["target_company"]
    log.info("positioning.start", company=company)
    context = _get_context(state, f"{company} target customer ideal use case market messaging positioning")
    if not context:
        return {"positioning": None}
    try:
        from core.llm import get_analyst_llm
        from langchain_core.messages import SystemMessage, HumanMessage
        resp = get_analyst_llm().invoke([
            SystemMessage(content=SYSTEM),
            HumanMessage(content=f"Company: {company}\n\nSources:\n{context}"),
        ])
        d = _parse(resp.content)
        pos = PositioningData(
            icp=d.get("icp", ""),
            key_messages=d.get("key_messages", []),
            differentiators=d.get("differentiators", []),
            target_verticals=d.get("target_verticals", []),
            citations=[Citation(**c) for c in d.get("citations", []) if _valid(c)],
        )
        log.info("positioning.done")
        return {"positioning": pos, "citations": pos["citations"]}
    except Exception as exc:
        log.error("positioning.failed", error=str(exc))
        return {"positioning": None}


def _get_context(state, query):
    try:
        from memory.vector_store import get_vector_store
        chunks = get_vector_store().similarity_search(query=query, k=12)
        if chunks:
            return "\n---\n".join(f"[{c.get('metadata',{}).get('url','')}]\n{c.get('text','')}" for c in chunks if c.get("text"))
    except Exception:
        pass
    docs = state.get("raw_docs", [])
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

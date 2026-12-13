"""agents/analysts/swot_node.py — SWOT analyst. Falls back to raw_docs if Pinecone empty."""
from __future__ import annotations
import json
from core.state import AgentState, SWOTAnalysis, Citation
import structlog

log = structlog.get_logger(__name__)

SYSTEM = """You are a senior business intelligence analyst.
Produce a rigorous SWOT analysis based ONLY on the provided sources.
Every point must be evidence-backed. No generic filler.

Respond ONLY with valid JSON (no markdown fences):
{
  "strengths": ["specific strength with evidence"],
  "weaknesses": ["specific weakness with evidence"],
  "opportunities": ["specific opportunity with evidence"],
  "threats": ["specific threat with evidence"],
  "citations": [{"claim": "...", "source_url": "...", "source_title": "...", "confidence": 0.9}]
}"""


def swot_node(state: AgentState) -> dict:
    company = state["target_company"]
    log.info("swot.start", company=company)
    context = _get_context(state, f"{company} strengths weaknesses opportunities threats competitive")
    if not context:
        log.warning("swot.no_context")
        return {"swot": None}
    try:
        from core.llm import get_analyst_llm
        from langchain_core.messages import SystemMessage, HumanMessage
        llm = get_analyst_llm()
        resp = llm.invoke([
            SystemMessage(content=SYSTEM),
            HumanMessage(content=f"Company: {company}\n\nSources:\n{context}\n\nProduce SWOT analysis."),
        ])
        data = _parse(resp.content)
        swot = SWOTAnalysis(
            strengths=data.get("strengths", []),
            weaknesses=data.get("weaknesses", []),
            opportunities=data.get("opportunities", []),
            threats=data.get("threats", []),
            citations=[Citation(**c) for c in data.get("citations", []) if _valid_citation(c)],
        )
        log.info("swot.done", s=len(swot["strengths"]), w=len(swot["weaknesses"]))
        return {"swot": swot, "citations": swot["citations"]}
    except Exception as exc:
        log.error("swot.failed", error=str(exc))
        return {"swot": None}


def _get_context(state, query):
    # Try vector store first
    try:
        from memory.vector_store import get_vector_store
        chunks = get_vector_store().similarity_search(query=query, k=12)
        if chunks:
            return "\n---\n".join(
                f"[{c.get('metadata',{}).get('url','')} | {c.get('metadata',{}).get('source_type','')}]\n{c.get('text','')}"
                for c in chunks if c.get("text")
            )
    except Exception:
        pass
    # Fallback to raw_docs
    docs = state.get("raw_docs", [])
    if docs:
        return "\n---\n".join(
            f"[{d.get('url','')} | {d.get('source_type','')}]\n{d.get('content','')[:600]}"
            for d in docs[:15]
        )
    return ""


def _valid_citation(c):
    return isinstance(c, dict) and "claim" in c and "source_url" in c and "source_title" in c and "confidence" in c


def _parse(text):
    text = text.strip()
    if "```" in text:
        parts = text.split("```")
        for i, p in enumerate(parts):
            candidate = p[4:].strip() if p.startswith("json") else p.strip()
            if candidate.startswith("{"):
                text = candidate
                break
    try:
        return json.loads(text)
    except Exception:
        return {}

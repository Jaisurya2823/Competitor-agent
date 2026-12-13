"""agents/analysts/feature_gap_node.py — Feature gap analysis."""
from __future__ import annotations
import json
from core.state import AgentState, FeatureGap, Citation
import structlog

log = structlog.get_logger(__name__)

SYSTEM = """Identify product features and gaps from the provided sources.
Respond ONLY with a valid JSON array (no markdown):
[
  {
    "feature": "SSO / SAML",
    "competitor_has": true,
    "our_status": "unknown",
    "priority": "high",
    "evidence": "Listed on enterprise pricing page",
    "citation": {"claim": "...", "source_url": "...", "source_title": "...", "confidence": 0.9}
  }
]
Return at least 6 features. priority: high | medium | low."""


def feature_gap_node(state: AgentState) -> dict:
    company = state["target_company"]
    log.info("feature_gap.start", company=company)
    context = _get_context(state, f"{company} features product capabilities integrations API enterprise roadmap")
    if not context:
        return {"feature_gaps": None}
    try:
        from core.llm import get_analyst_llm
        from langchain_core.messages import SystemMessage, HumanMessage
        resp = get_analyst_llm().invoke([
            SystemMessage(content=SYSTEM),
            HumanMessage(content=f"Company: {company}\n\nSources:\n{context}\n\nList product features and gaps."),
        ])
        items = _parse(resp.content)
        if not isinstance(items, list):
            items = items.get("features", items.get("gaps", []))

        gaps, citations = [], []
        for item in items:
            cit_data = item.get("citation", {})
            if not _valid(cit_data):
                cit_data = {"claim": item.get("feature",""), "source_url": "",
                            "source_title": "inferred", "confidence": 0.5}
            cit = Citation(**cit_data)
            gaps.append(FeatureGap(
                feature=item.get("feature",""),
                competitor_has=bool(item.get("competitor_has", False)),
                our_status=item.get("our_status","unknown"),
                priority=item.get("priority","medium"),
                evidence=item.get("evidence",""),
                citation=cit,
            ))
            citations.append(cit)
        log.info("feature_gap.done", gaps=len(gaps))
        return {"feature_gaps": gaps, "citations": citations}
    except Exception as exc:
        log.error("feature_gap.failed", error=str(exc))
        return {"feature_gaps": None}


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
            if c.startswith(("[","{")):
                text = c; break
    try:
        return json.loads(text)
    except Exception:
        return []

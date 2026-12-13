"""
core/state.py — Typed state shared across every LangGraph node.
Annotated fields with operator.add merge results from parallel nodes.
"""
from __future__ import annotations
import operator
from typing import Annotated, Any, Optional
from typing_extensions import TypedDict


class SourceDoc(TypedDict):
    url: str
    title: str
    content: str
    source_type: str          # web | scrape | news | social | finance
    timestamp: str            # ISO-8601
    relevance_score: float
    fingerprint: str          # MD5 dedup hash


class Citation(TypedDict):
    claim: str
    source_url: str
    source_title: str
    confidence: float


class SWOTAnalysis(TypedDict):
    strengths: list[str]
    weaknesses: list[str]
    opportunities: list[str]
    threats: list[str]
    citations: list[Citation]


class PricingData(TypedDict):
    tiers: list[dict[str, Any]]
    free_tier: bool
    trial_available: bool
    pricing_model: str        # per_seat | usage | flat | freemium
    scraped_at: str
    citations: list[Citation]


class SentimentData(TypedDict):
    overall_score: float      # -1.0 to 1.0
    review_count: int
    positive_themes: list[str]
    negative_themes: list[str]
    sources: list[str]
    citations: list[Citation]


class PositioningData(TypedDict):
    icp: str                  # Ideal customer profile
    key_messages: list[str]
    differentiators: list[str]
    target_verticals: list[str]
    citations: list[Citation]


class FeatureGap(TypedDict):
    feature: str
    competitor_has: bool
    our_status: str
    priority: str             # high | medium | low
    evidence: str
    citation: Citation


class QualityMetrics(TypedDict):
    faithfulness: float
    answer_relevance: float
    citation_coverage: float
    recency_score: float
    overall: float


class AgentState(TypedDict):
    # ── input ──
    query: str
    target_company: str
    depth: str                               # quick | standard | deep

    # ── planner output ──
    task_plan: list[str]
    routing_decision: dict[str, Any]

    # ── gathered data — Annotated[..., operator.add] merges parallel node results ──
    raw_docs: Annotated[list[SourceDoc], operator.add]
    embeddings: Annotated[list[dict[str, Any]], operator.add]

    # ── analyst outputs ──
    swot: Optional[SWOTAnalysis]
    pricing: Optional[PricingData]
    sentiment: Optional[SentimentData]
    positioning: Optional[PositioningData]
    feature_gaps: Optional[list[FeatureGap]]

    # ── quality ──
    confidence_score: float
    quality_metrics: Optional[QualityMetrics]
    retry_count: int
    citations: Annotated[list[Citation], operator.add]

    # ── final ──
    report: Optional[dict[str, Any]]
    error: Optional[str]
    job_id: Optional[str]
    delivered_to: list[str]

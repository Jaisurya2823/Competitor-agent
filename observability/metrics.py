"""
observability/metrics.py — Prometheus metrics for the agent pipeline.
Tracks per-node latency, confidence scores, retry rates, throughput.
"""
from prometheus_client import Counter, Histogram, Gauge, Summary

# ── Job metrics ──
jobs_total = Counter(
    "competitor_agent_jobs_total",
    "Total number of analysis jobs",
    ["status"],  # pending | running | completed | failed
)

job_duration_seconds = Histogram(
    "competitor_agent_job_duration_seconds",
    "Duration of full analysis jobs",
    ["depth"],
    buckets=[30, 60, 120, 240, 360, 480, 600, 720],
)

# ── Agent node metrics ──
node_duration_seconds = Histogram(
    "competitor_agent_node_duration_seconds",
    "Duration of individual agent nodes",
    ["node_name"],
    buckets=[1, 5, 10, 30, 60, 120],
)

node_errors_total = Counter(
    "competitor_agent_node_errors_total",
    "Number of errors per agent node",
    ["node_name"],
)

# ── Quality metrics ──
confidence_score = Histogram(
    "competitor_agent_confidence_score",
    "Distribution of final confidence scores",
    buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.9, 1.0],
)

retry_count = Counter(
    "competitor_agent_retries_total",
    "Total number of quality gate retries",
)

# ── Data pipeline metrics ──
docs_gathered_total = Histogram(
    "competitor_agent_docs_gathered",
    "Number of source documents gathered per job",
    ["source_type"],
    buckets=[5, 10, 20, 30, 50, 100],
)

citations_per_report = Histogram(
    "competitor_agent_citations_per_report",
    "Number of citations per final report",
    buckets=[5, 10, 15, 20, 30, 50],
)

# ── Active jobs ──
active_jobs = Gauge(
    "competitor_agent_active_jobs",
    "Number of currently running analysis jobs",
)

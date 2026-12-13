"""agents/planner/planner_node.py — Supervisor agent that decomposes the query."""
from __future__ import annotations
import json
from datetime import datetime
from core.state import AgentState
import structlog

log = structlog.get_logger(__name__)

CURRENT_YEAR  = datetime.now().year
CURRENT_MONTH = datetime.now().strftime("%B %Y")

SYSTEM = f"""You are the Supervisor Agent for a competitor analysis system.
Decompose the user query into a research plan.
Today is {CURRENT_MONTH}.

Respond ONLY with valid JSON (no markdown):
{{
  "task_plan": ["task 1", "task 2"],
  "routing_decision": {{
    "gatherers": ["web_search", "scraper", "news", "social", "finance"],
    "analysts": ["swot", "pricing", "sentiment", "positioning", "feature_gap"],
    "search_queries": [
      "CompanyName pricing plans {CURRENT_YEAR}",
      "CompanyName product features {CURRENT_YEAR}",
      "CompanyName customer reviews {CURRENT_YEAR}",
      "CompanyName funding news {CURRENT_YEAR}",
      "CompanyName vs competitors {CURRENT_YEAR}",
      "CompanyName latest news {CURRENT_MONTH}",
      "CompanyName product roadmap {CURRENT_YEAR}",
      "CompanyName layoffs hiring {CURRENT_YEAR}"
    ],
    "scrape_targets": [
      "https://company.com/pricing",
      "https://company.com/features"
    ]
  }}
}}"""


def plan_node(state: AgentState) -> dict:
    company     = state["target_company"]
    depth       = state.get("depth", "standard")
    retry_count = state.get("retry_count", 0)
    log.info("planner.start", company=company, depth=depth, retry=retry_count)

    try:
        from core.llm import get_analyst_llm
        from langchain_core.messages import SystemMessage, HumanMessage

        retry_ctx = ""
        if retry_count > 0:
            retry_ctx = f"\nRETRY {retry_count}: Previous run failed quality gate. Gaps: {state.get('error','')}. Use more targeted queries."

        llm  = get_analyst_llm()
        resp = llm.invoke([
            SystemMessage(content=SYSTEM),
            HumanMessage(content=(
                f"Analyze competitor: {company}\n"
                f"Query: {state.get('query','Comprehensive competitor analysis')}\n"
                f"Depth: {depth}\n"
                f"{retry_ctx}\n"
                f"Replace 'CompanyName' with '{company}' in all queries."
            )),
        ])
        raw = resp.content.strip()
        if "```" in raw:
            for p in raw.split("```"):
                c = p[4:].strip() if p.startswith("json") else p.strip()
                if c.startswith("{"):
                    raw = c; break
        plan = json.loads(raw)
    except Exception as exc:
        log.warning("planner.llm_failed_using_defaults", error=str(exc))
        # Fallback: use sensible defaults so pipeline still runs
        plan = _default_plan(company, depth)

    # Always ensure gatherers list is complete for standard/deep
    routing = plan.get("routing_decision", {})
    if depth in ("standard", "deep"):
        routing.setdefault("gatherers", ["web_search", "scraper", "news", "social", "finance"])
        routing.setdefault("analysts",  ["swot", "pricing", "sentiment", "positioning", "feature_gap"])
    elif depth == "quick":
        routing.setdefault("gatherers", ["web_search", "news"])
        routing.setdefault("analysts",  ["swot", "pricing"])

    log.info("planner.done", tasks=len(plan.get("task_plan",[])),
             gatherers=routing.get("gatherers",[]))

    return {
        "task_plan":        plan.get("task_plan", []),
        "routing_decision": routing,
        "retry_count":      retry_count,
        "raw_docs":         [],
        "embeddings":       [],
        "citations":        [],
        "delivered_to":     [],
        "confidence_score": 0.0,
        "error":            None,
    }


def _default_plan(company: str, depth: str) -> dict:
    gatherers = (["web_search", "scraper", "news", "social", "finance"]
                 if depth != "quick" else ["web_search", "news"])
    analysts  = (["swot", "pricing", "sentiment", "positioning", "feature_gap"]
                 if depth != "quick" else ["swot", "pricing"])
    slug = company.lower().replace(" ", "")
    return {
        "task_plan": [
            f"Search web for {company} pricing and features",
            f"Scrape {company} website",
            f"Gather news about {company}",
            f"Analyze {company} SWOT and pricing",
        ],
        "routing_decision": {
            "gatherers": gatherers,
            "analysts":  analysts,
            "search_queries": [
                f"{company} pricing plans {CURRENT_YEAR}",
                f"{company} product features {CURRENT_YEAR}",
                f"{company} customer reviews {CURRENT_YEAR}",
                f"{company} funding valuation {CURRENT_YEAR}",
                f"{company} vs competitors comparison {CURRENT_YEAR}",
                f"{company} latest news {CURRENT_MONTH}",
                f"{company} product updates {CURRENT_MONTH}",
            ],
            "scrape_targets": [
                f"https://{slug}.com/pricing",
                f"https://{slug}.com/features",
                f"https://{slug}.com",
                f"https://{slug}.io/pricing",
            ],
        },
    }

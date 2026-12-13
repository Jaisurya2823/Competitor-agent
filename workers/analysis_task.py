"""
workers/analysis_task.py — Celery task running the full LangGraph pipeline.
All imports are lazy. Handles missing LLM key gracefully with web-only fallback.
"""
from __future__ import annotations
from datetime import datetime, timezone
from workers.celery_app import celery_app
import structlog

log = structlog.get_logger(__name__)


def _get_sync_session():
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy import create_engine
    from core.config import settings
    url = settings.database_url_sync
    if "sqlite" in url:
        engine = create_engine(url, connect_args={"check_same_thread": False})
    else:
        engine = create_engine(url)
    return sessionmaker(bind=engine)()


@celery_app.task(
    bind=True,
    name="workers.analysis_task.run_analysis",
    max_retries=0,
    soft_time_limit=600,
    time_limit=720,
)
def run_analysis(self, job_id: str, target_company: str, query: str, depth: str = "standard") -> dict:
    from memory.database import Job, Report, JobStatus
    from memory.cache import get_cache
    from core.config import settings

    log.info("task.start", job_id=job_id, company=target_company)
    cache = get_cache()
    db    = _get_sync_session()

    try:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            log.error("task.job_not_found", job_id=job_id)
            return {"error": "Job not found"}

        job.status     = JobStatus.RUNNING
        job.updated_at = datetime.now(timezone.utc)
        db.commit()
        cache.set_job_status(job_id, {"status": "running"})

        # ── Run full LangGraph pipeline ──
        if settings.has_llm:
            final_state = _run_full_pipeline(job_id, target_company, query, depth)
        else:
            # No LLM key at all — web-only data collection
            final_state = _run_web_only(job_id, target_company, query, depth)

        report       = final_state.get("report")
        confidence   = final_state.get("confidence_score", 0.0)
        delivered_to = final_state.get("delivered_to", [])

        if report:
            db_report = Report(
                job_id=job_id,
                target_company=target_company,
                report_data=report,
                quality_metrics=final_state.get("quality_metrics"),
            )
            db.add(db_report)
            job.status           = JobStatus.COMPLETED
            job.confidence_score = confidence
            job.delivered_to     = delivered_to
            job.completed_at     = datetime.now(timezone.utc)
            job.updated_at       = datetime.now(timezone.utc)
            db.commit()
            cache.set_job_status(job_id, {
                "status": "completed",
                "confidence_score": confidence,
                "delivered_to": delivered_to,
            })
            log.info("task.completed", job_id=job_id, confidence=confidence)
        else:
            job.status        = JobStatus.FAILED
            job.error_message = final_state.get("error", "No report generated")
            job.updated_at    = datetime.now(timezone.utc)
            db.commit()
            cache.set_job_status(job_id, {"status": "failed", "error": job.error_message})
            log.error("task.failed", job_id=job_id)

        return {"job_id": job_id, "status": job.status.value, "confidence_score": confidence}

    except Exception as exc:
        log.exception("task.exception", job_id=job_id, error=str(exc))
        try:
            from memory.database import JobStatus as JS
            j = db.query(Job).filter(Job.id == job_id).first()
            if j:
                j.status        = JS.FAILED
                j.error_message = str(exc)[:500]
                j.updated_at    = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            pass
        raise
    finally:
        db.close()


def _run_full_pipeline(job_id, target_company, query, depth) -> dict:
    from core.graph import get_graph
    initial = {
        "query": query, "target_company": target_company,
        "depth": depth, "job_id": job_id,
        "task_plan": [], "routing_decision": {},
        "raw_docs": [], "embeddings": [],
        "swot": None, "pricing": None, "sentiment": None,
        "positioning": None, "feature_gaps": None,
        "confidence_score": 0.0, "quality_metrics": None,
        "retry_count": 0, "citations": [],
        "report": None, "error": None, "delivered_to": [],
    }
    return get_graph().invoke(initial)


def _run_web_only(job_id, target_company, query, depth) -> dict:
    """Fallback when no LLM key: gather web data, return structured report without LLM analysis."""
    log.warning("task.no_llm_key_web_only_mode", job_id=job_id)
    gather_state = {
        "target_company": target_company,
        "depth": "quick",
        "routing_decision": {
            "gatherers": ["web_search", "news"],
            "search_queries": [
                f"{target_company} pricing plans 2024",
                f"{target_company} product features",
                f"{target_company} customer reviews",
                f"{target_company} funding news",
                f"{target_company} competitors",
            ],
        },
    }

    raw_docs = []
    try:
        from agents.gatherers.web_search_node import web_search_node
        raw_docs.extend(web_search_node(gather_state).get("raw_docs", []))
    except Exception as e:
        log.warning("web_only.web_search_failed", error=str(e))
    try:
        from agents.gatherers.news_node import news_node
        raw_docs.extend(news_node(gather_state).get("raw_docs", []))
    except Exception as e:
        log.warning("web_only.news_failed", error=str(e))

    citations = [
        {"claim": d.get("title", d.get("content", "")[:100]),
         "source_url": d.get("url", ""),
         "source_title": d.get("title", ""),
         "confidence": d.get("relevance_score", 0.5)}
        for d in raw_docs[:20]
    ]

    report = {
        "company": target_company,
        "query": query,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "depth": depth,
        "mode": "web-only (no LLM key configured)",
        "summary": {
            "total_sources": len(raw_docs),
            "total_chunks_embedded": 0,
            "total_citations": len(citations),
            "note": "Set ANTHROPIC_API_KEY or OPENAI_API_KEY for full AI analysis",
        },
        "swot": None, "pricing": None,
        "sentiment": None, "positioning": None,
        "feature_gaps": None,
        "raw_sources": [
            {"url": d.get("url"), "title": d.get("title"), "snippet": d.get("content", "")[:300]}
            for d in raw_docs[:30]
        ],
        "citations": citations,
        "metadata": {"job_id": job_id, "mode": "web_only"},
    }
    confidence = min(0.4 + len(citations) * 0.015, 0.65)
    return {
        "report": report,
        "confidence_score": confidence,
        "quality_metrics": {
            "faithfulness": 0.0, "answer_relevance": 0.0,
            "citation_coverage": min(len(citations)/15, 1.0),
            "recency_score": 1.0, "overall": confidence,
        },
        "delivered_to": ["json"],
        "citations": citations,
    }

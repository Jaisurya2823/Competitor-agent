"""api/routers/analysis.py — POST /analyze, GET /status/{job_id}"""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from api.schemas import AnalysisRequest, JobResponse, JobStatusResponse
from memory.database import get_db, Job, JobStatus
import structlog

log = structlog.get_logger(__name__)
router = APIRouter()


def _redis_available() -> bool:
    """True only when a real Redis is reachable (so a Celery worker can consume tasks)."""
    try:
        from memory.cache import get_cache
        return get_cache()._client is not None
    except Exception:
        return False


def _queue_task(job_id: str, target_company: str, query: str, depth: str):
    """Queue via Celery when Redis is up; otherwise run in a background thread."""
    kwargs = {"job_id": job_id, "target_company": target_company, "query": query, "depth": depth}

    if _redis_available():
        try:
            from workers.celery_app import celery_app
            celery_app.send_task("workers.analysis_task.run_analysis", kwargs=kwargs)
            return
        except Exception as exc:
            log.warning("queue.celery_failed_running_in_thread", error=str(exc))

    import threading
    from workers.analysis_task import run_analysis
    threading.Thread(target=run_analysis, kwargs=kwargs, daemon=True, name=f"job-{job_id[:8]}").start()
    log.info("queue.running_in_thread", job_id=job_id)


@router.post("/analyze", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_analysis(request: AnalysisRequest, db: AsyncSession = Depends(get_db)):
    job_id = str(uuid.uuid4())
    job = Job(
        id=job_id,
        target_company=request.target_company,
        query=request.query,
        depth=request.depth,
        status=JobStatus.PENDING,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.commit()

    _queue_task(job_id, request.target_company, request.query, request.depth)
    log.info("analysis.queued", job_id=job_id, company=request.target_company)

    return JobResponse(
        job_id=job_id, status="pending",
        target_company=request.target_company,
        created_at=job.created_at,
    )


@router.get("/status/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return JobStatusResponse(
        job_id=job.id, status=job.status.value,
        target_company=job.target_company,
        confidence_score=job.confidence_score,
        retry_count=job.retry_count,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        delivered_to=job.delivered_to or [],
    )


@router.get("/jobs", response_model=list[JobStatusResponse])
async def list_jobs(limit: int = 50, offset: int = 0, db: AsyncSession = Depends(get_db)):
    """List recent analysis jobs, newest first."""
    result = await db.execute(
        select(Job).order_by(Job.created_at.desc()).limit(min(limit, 200)).offset(offset)
    )
    return [
        JobStatusResponse(
            job_id=j.id, status=j.status.value,
            target_company=j.target_company,
            confidence_score=j.confidence_score,
            retry_count=j.retry_count or 0,
            created_at=j.created_at, updated_at=j.updated_at,
            completed_at=j.completed_at, error_message=j.error_message,
            delivered_to=j.delivered_to or [],
        )
        for j in result.scalars().all()
    ]

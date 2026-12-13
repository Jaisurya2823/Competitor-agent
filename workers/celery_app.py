"""workers/celery_app.py — Celery app. Auto-detects Redis vs in-memory broker."""
from celery import Celery
from core.config import settings

_use_memory = not settings.redis_url or settings.redis_url.startswith("memory://")

celery_app = Celery(
    "competitor_agent",
    broker  = "memory://" if _use_memory else settings.redis_url,
    backend = "cache+memory://" if _use_memory else settings.redis_url,
    include = ["workers.analysis_task", "workers.notification_task"],
)

celery_app.conf.update(
    task_serializer          = "json",
    accept_content           = ["json"],
    result_serializer        = "json",
    timezone                 = "UTC",
    enable_utc               = True,
    task_track_started       = True,
    task_acks_late           = True,
    worker_prefetch_multiplier = 1,
    task_soft_time_limit     = 600,
    task_time_limit          = 720,
    result_expires           = 86400,
    task_always_eager        = _use_memory,   # run inline when no Redis
    task_store_eager_result  = True,
)

"""workers/notification_task.py — Celery task for async delivery (Slack, email)."""
from workers.celery_app import celery_app
import structlog

log = structlog.get_logger(__name__)

@celery_app.task(name="workers.notification_task.deliver_report")
def deliver_report(report: dict, job_id: str, channels: list[str]) -> dict:
    """Async delivery of report to specified channels."""
    delivered = []
    if "slack" in channels:
        try:
            from outputs.slack_notifier import send_slack_notification
            send_slack_notification(report, job_id)
            delivered.append("slack")
        except Exception as exc:
            log.error("notify.slack_failed", error=str(exc))
    if "email" in channels:
        try:
            from outputs.email_sender import send_email_digest
            send_email_digest(report, job_id)
            delivered.append("email")
        except Exception as exc:
            log.error("notify.email_failed", error=str(exc))
    log.info("notify.done", delivered=delivered, job_id=job_id)
    return {"delivered": delivered}

"""agents/synthesis/deliver_node.py — Routes report to output channels. All safe/optional."""
from __future__ import annotations
from core.state import AgentState
import structlog

log = structlog.get_logger(__name__)


def deliver_node(state: AgentState) -> dict:
    report   = state.get("report", {})
    job_id   = state.get("job_id", "unknown")
    delivered: list[str] = []

    if not report:
        return {"delivered_to": ["none"]}

    # PDF — optional, skip if WeasyPrint not installed
    try:
        from outputs.pdf_generator import generate_pdf
        pdf_path = generate_pdf(report, job_id)
        delivered.append(f"pdf:{pdf_path}")
    except Exception as exc:
        log.warning("deliver.pdf_skipped", error=str(exc)[:80])

    # Dashboard — push to Redis (no-op if Redis unavailable)
    try:
        from outputs.dashboard_pusher import push_to_dashboard
        push_to_dashboard(report, job_id)
        delivered.append("dashboard")
    except Exception as exc:
        log.warning("deliver.dashboard_skipped", error=str(exc)[:80])

    # Slack — only if webhook configured
    try:
        from core.config import settings
        if settings.slack_webhook_url:
            from outputs.slack_notifier import send_slack_notification
            send_slack_notification(report, job_id)
            delivered.append("slack")
    except Exception as exc:
        log.warning("deliver.slack_failed", error=str(exc)[:80])

    # Email — only if SendGrid configured
    try:
        from core.config import settings
        if settings.sendgrid_api_key:
            from outputs.email_sender import send_email_digest
            send_email_digest(report, job_id)
            delivered.append("email")
    except Exception as exc:
        log.warning("deliver.email_failed", error=str(exc)[:80])

    # JSON is always "delivered" (accessible via API)
    delivered.append("json")

    log.info("deliver.done", channels=delivered, job_id=job_id)
    return {"delivered_to": delivered}

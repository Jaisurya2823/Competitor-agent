"""outputs/email_sender.py — SendGrid HTML email digest."""
from __future__ import annotations
from typing import Any
import sendgrid
from sendgrid.helpers.mail import Mail, To
from core.config import settings
import structlog

log = structlog.get_logger(__name__)


def send_email_digest(report: dict[str, Any], job_id: str, to_email: str | None = None) -> None:
    if not to_email:
        to_email = settings.email_from  # Send to self by default

    company = report.get("company", "Unknown")
    confidence = (report.get("quality_metrics") or {}).get("overall", 0)
    swot = report.get("swot") or {}
    pricing = report.get("pricing") or {}

    strengths_html = "".join(f"<li>{s}</li>" for s in (swot.get("strengths") or [])[:5])
    weaknesses_html = "".join(f"<li>{w}</li>" for w in (swot.get("weaknesses") or [])[:5])
    tiers_html = "".join(
        f"<tr><td>{t.get('name')}</td><td>${t.get('price')}/{t.get('period')}</td></tr>"
        for t in (pricing.get("tiers") or [])[:5]
    )

    html = f"""
    <html><body style="font-family:Arial,sans-serif;max-width:700px;margin:0 auto;padding:20px">
    <h1 style="color:#4f8ef7">Competitor Analysis: {company}</h1>
    <p style="color:#6b7280">Confidence: {confidence:.0%} | Job: {job_id}</p>
    <h2>SWOT Highlights</h2>
    <table width="100%"><tr>
    <td style="background:#d1fae5;padding:12px;border-radius:8px;vertical-align:top">
      <strong>Strengths</strong><ul>{strengths_html}</ul>
    </td>
    <td style="background:#fee2e2;padding:12px;border-radius:8px;vertical-align:top">
      <strong>Weaknesses</strong><ul>{weaknesses_html}</ul>
    </td>
    </tr></table>
    <h2>Pricing</h2>
    <table border="1" cellpadding="8" style="border-collapse:collapse;width:100%">
    <tr><th>Tier</th><th>Price</th></tr>{tiers_html}
    </table>
    <p style="color:#9ca3af;font-size:11px;margin-top:32px">
    Competitor Analysis Agent | {report.get("generated_at", "")}
    </p>
    </body></html>
    """

    sg = sendgrid.SendGridAPIClient(api_key=settings.sendgrid_api_key)
    message = Mail(
        from_email=settings.email_from,
        to_emails=to_email,
        subject=f"Competitor Analysis: {company}",
        html_content=html,
    )
    response = sg.send(message)
    if response.status_code not in (200, 202):
        raise RuntimeError(f"SendGrid failed: {response.status_code}")
    log.info("email.sent", to=to_email, company=company)

"""
outputs/pdf_generator.py — Generates a branded PDF report from the analysis output.
Uses Jinja2 for HTML templating + WeasyPrint for PDF conversion.
"""
from __future__ import annotations
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from jinja2 import Environment, BaseLoader
import structlog

log = structlog.get_logger(__name__)

OUTPUT_DIR = Path("reports")
OUTPUT_DIR.mkdir(exist_ok=True)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body { font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; margin: 0; padding: 40px; }
  h1 { font-size: 28px; font-weight: 700; border-bottom: 3px solid #4f8ef7; padding-bottom: 12px; }
  h2 { font-size: 18px; font-weight: 600; color: #4f8ef7; margin-top: 32px; }
  h3 { font-size: 14px; font-weight: 600; color: #374151; }
  .meta { color: #6b7280; font-size: 12px; margin-bottom: 32px; }
  .section { background: #f9fafb; border-left: 4px solid #4f8ef7; padding: 16px; margin: 16px 0; border-radius: 0 8px 8px 0; }
  .swot-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin: 16px 0; }
  .swot-cell { padding: 16px; border-radius: 8px; }
  .strengths { background: #d1fae5; }
  .weaknesses { background: #fee2e2; }
  .opportunities { background: #dbeafe; }
  .threats { background: #fef3c7; }
  .swot-cell h3 { margin: 0 0 8px 0; }
  .swot-cell ul { margin: 0; padding-left: 18px; }
  .swot-cell li { font-size: 12px; margin-bottom: 4px; }
  .tier { background: white; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px; margin: 8px 0; }
  .tier .price { font-size: 20px; font-weight: 700; color: #4f8ef7; }
  .gap { padding: 8px 12px; border-left: 3px solid #f59e0b; margin: 6px 0; font-size: 12px; }
  .gap.high { border-color: #ef4444; }
  .gap.medium { border-color: #f59e0b; }
  .gap.low { border-color: #10b981; }
  .footer { margin-top: 40px; padding-top: 16px; border-top: 1px solid #e5e7eb; font-size: 10px; color: #9ca3af; }
  .citation { font-size: 10px; color: #6b7280; margin: 2px 0; }
  .score-badge { display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }
  .score-high { background: #d1fae5; color: #065f46; }
  .score-mid { background: #fef3c7; color: #92400e; }
  .score-low { background: #fee2e2; color: #991b1b; }
  @page { margin: 2cm; }
</style>
</head>
<body>
<h1>Competitor Analysis: {{ report.company }}</h1>
<div class="meta">
  Generated: {{ generated_at }} &nbsp;|&nbsp; Depth: {{ report.depth }} &nbsp;|&nbsp;
  Sources: {{ report.summary.total_sources }} &nbsp;|&nbsp;
  Citations: {{ report.summary.total_citations }}
  {% if quality %}
  &nbsp;|&nbsp; Confidence: 
  <span class="score-badge {% if quality.overall >= 0.75 %}score-high{% elif quality.overall >= 0.5 %}score-mid{% else %}score-low{% endif %}">
    {{ "%.0f"|format(quality.overall * 100) }}%
  </span>
  {% endif %}
</div>

{% if report.swot %}
<h2>SWOT Analysis</h2>
<div class="swot-grid">
  <div class="swot-cell strengths"><h3>Strengths</h3><ul>{% for s in report.swot.strengths %}<li>{{ s }}</li>{% endfor %}</ul></div>
  <div class="swot-cell weaknesses"><h3>Weaknesses</h3><ul>{% for w in report.swot.weaknesses %}<li>{{ w }}</li>{% endfor %}</ul></div>
  <div class="swot-cell opportunities"><h3>Opportunities</h3><ul>{% for o in report.swot.opportunities %}<li>{{ o }}</li>{% endfor %}</ul></div>
  <div class="swot-cell threats"><h3>Threats</h3><ul>{% for t in report.swot.threats %}<li>{{ t }}</li>{% endfor %}</ul></div>
</div>
{% endif %}

{% if report.pricing %}
<h2>Pricing Intelligence</h2>
<div class="section">
  <strong>Model:</strong> {{ report.pricing.pricing_model }} &nbsp;|&nbsp;
  <strong>Free tier:</strong> {{ "Yes" if report.pricing.free_tier else "No" }} &nbsp;|&nbsp;
  <strong>Trial:</strong> {{ "Yes" if report.pricing.trial_available else "No" }}
</div>
{% for tier in report.pricing.tiers %}
<div class="tier">
  <strong>{{ tier.name }}</strong>
  <span class="price">${{ tier.price }}/{{ tier.period }}</span>
  {% if tier.features %}<ul>{% for f in tier.features %}<li style="font-size:12px">{{ f }}</li>{% endfor %}</ul>{% endif %}
</div>
{% endfor %}
{% endif %}

{% if report.sentiment %}
<h2>Customer Sentiment</h2>
<div class="section">
  <strong>Overall Score:</strong> {{ "%.2f"|format(report.sentiment.overall_score) }} (-1 to +1) &nbsp;|&nbsp;
  <strong>Reviews analyzed:</strong> {{ report.sentiment.review_count }}
</div>
<h3>Positive themes</h3>
<ul>{% for t in report.sentiment.positive_themes %}<li style="font-size:12px">{{ t }}</li>{% endfor %}</ul>
<h3>Negative themes</h3>
<ul>{% for t in report.sentiment.negative_themes %}<li style="font-size:12px">{{ t }}</li>{% endfor %}</ul>
{% endif %}

{% if report.positioning %}
<h2>Market Positioning</h2>
<div class="section">
  <strong>ICP:</strong> {{ report.positioning.icp }}
</div>
<h3>Key messages</h3>
<ul>{% for m in report.positioning.key_messages %}<li style="font-size:12px">{{ m }}</li>{% endfor %}</ul>
<h3>Differentiators</h3>
<ul>{% for d in report.positioning.differentiators %}<li style="font-size:12px">{{ d }}</li>{% endfor %}</ul>
{% endif %}

{% if report.feature_gaps %}
<h2>Feature Gap Analysis</h2>
{% for gap in report.feature_gaps %}
<div class="gap {{ gap.priority }}">
  <strong>{{ gap.feature }}</strong> — 
  {{ "✓ Has it" if gap.competitor_has else "✗ Missing" }} | Priority: {{ gap.priority|upper }}<br>
  <span style="color:#6b7280">{{ gap.evidence }}</span>
</div>
{% endfor %}
{% endif %}

{% if report.citations %}
<h2>Sources & Citations</h2>
{% for c in report.citations[:20] %}
<div class="citation">• {{ c.claim[:100] }}... — <a href="{{ c.source_url }}">{{ c.source_url[:80] }}</a></div>
{% endfor %}
{% endif %}

<div class="footer">
  Competitor Analysis Agent v1.0 | Report ID: {{ job_id }} | Confidential — Internal use only
</div>
</body>
</html>
"""


def generate_pdf(report: dict[str, Any], job_id: str) -> str:
    """Generate a PDF report and return the file path."""
    try:
        from weasyprint import HTML as WeasyHTML
    except ImportError:
        log.warning("pdf.weasyprint_not_installed — saving HTML instead")
        return _save_html(report, job_id)

    env = Environment(loader=BaseLoader())
    template = env.from_string(HTML_TEMPLATE)

    html_content = template.render(
        report=report,
        job_id=job_id,
        generated_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        quality=report.get("quality_metrics"),
    )

    output_path = OUTPUT_DIR / f"{job_id}.pdf"
    WeasyHTML(string=html_content).write_pdf(str(output_path))
    log.info("pdf.generated", path=str(output_path))
    return str(output_path)


def _save_html(report: dict, job_id: str) -> str:
    """Fallback: save as HTML if WeasyPrint not available."""
    env = Environment(loader=BaseLoader())
    template = env.from_string(HTML_TEMPLATE)
    html_content = template.render(
        report=report,
        job_id=job_id,
        generated_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        quality=report.get("quality_metrics"),
    )
    path = OUTPUT_DIR / f"{job_id}.html"
    path.write_text(html_content)
    return str(path)

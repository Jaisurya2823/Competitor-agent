"""
agents/gatherers/scraper_node.py — Async Playwright scraper.
Scrapes pricing pages, features, changelog, careers, blog, and G2/Capterra.
Always gets CURRENT page content — no caching.
"""
from __future__ import annotations
import asyncio
import hashlib
from datetime import datetime, timezone
from urllib.parse import urlparse, urljoin
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout
import trafilatura
from core.state import AgentState, SourceDoc
from core.config import settings
import structlog

log = structlog.get_logger(__name__)

TIMEOUT_MS = 25_000
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def scraper_node(state: AgentState) -> dict:
    routing  = state.get("routing_decision", {})
    if "scraper" not in routing.get("gatherers", ["scraper"]):
        return {"raw_docs": [], "embeddings": []}

    targets = routing.get("scrape_targets", [])
    company = state["target_company"]

    # Build comprehensive target list
    if not targets:
        targets = _build_targets(company)
    else:
        # Extend provided targets with high-value pages
        targets = targets + _build_targets(company)

    # Deduplicate
    seen_urls: set[str] = set()
    unique_targets = []
    for t in targets:
        if t not in seen_urls:
            seen_urls.add(t)
            unique_targets.append(t)

    docs = asyncio.run(_scrape_all(unique_targets[:20]))  # Cap at 20 pages
    log.info("scraper.done", docs=len(docs), targets=len(unique_targets))
    return {"raw_docs": docs, "embeddings": []}


def _build_targets(company: str) -> list[str]:
    """Build a comprehensive list of pages to scrape for a company."""
    slug = company.lower().replace(" ", "")
    slug_dash = company.lower().replace(" ", "-")
    base = f"https://{slug}.com"
    base_io = f"https://{slug}.io"

    return [
        # Core pages — most likely to have current pricing and features
        f"{base}/pricing",
        f"{base}/features",
        f"{base}",
        f"{base}/about",
        f"{base}/blog",
        f"{base}/changelog",
        f"{base}/whats-new",
        f"{base}/enterprise",
        f"{base}/customers",
        f"{base}/integrations",
        f"{base}/security",
        f"{base}/careers",
        # .io variant (common for dev tools)
        f"{base_io}/pricing",
        f"{base_io}/features",
        f"{base_io}",
        # Review pages
        f"https://www.g2.com/products/{slug_dash}/reviews",
        f"https://www.capterra.com/p/search/?q={slug}",
    ]


async def _scrape_all(urls: list[str]) -> list[SourceDoc]:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
        )
        context = await browser.new_context(
            user_agent=USER_AGENT,
            viewport={"width": 1280, "height": 900},
            java_script_enabled=True,
            ignore_https_errors=True,
        )
        # Run all scrapes concurrently, max 5 at a time
        semaphore = asyncio.Semaphore(5)
        tasks = [_scrape_one(context, url, semaphore) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        await browser.close()

    docs = []
    for r in results:
        if isinstance(r, SourceDoc):
            docs.append(r)
        elif isinstance(r, Exception):
            log.debug("scraper.page_skipped", error=str(r)[:80])
    return docs


async def _scrape_one(context, url: str, semaphore: asyncio.Semaphore) -> SourceDoc:
    async with semaphore:
        page = None
        try:
            page = await context.new_page()

            # Block heavy resources to speed up scraping
            await page.route("**/*.{png,jpg,jpeg,gif,webp,svg,ico,woff,woff2,ttf}", lambda r: r.abort())
            await page.route("**/{analytics,tracking,ads}**", lambda r: r.abort())

            resp = await page.goto(url, wait_until="domcontentloaded", timeout=TIMEOUT_MS)

            # Skip non-200 responses
            if resp and resp.status >= 400:
                raise Exception(f"HTTP {resp.status}")

            # Wait for JS content to settle
            await page.wait_for_timeout(1500)

            html  = await page.content()
            title = await page.title()

            # Try trafilatura first (best at extracting article/content text)
            text = trafilatura.extract(
                html,
                include_links=False,
                include_images=False,
                include_tables=True,
                no_fallback=False,
                favor_recall=True,
            )

            # Fallback to full visible text
            if not text or len(text) < 150:
                text = await page.evaluate(
                    """() => {
                        // Remove nav, footer, scripts, ads
                        const remove = document.querySelectorAll('nav,footer,script,style,[class*="cookie"],[class*="banner"],[id*="chat"]');
                        remove.forEach(el => el.remove());
                        return document.body?.innerText || '';
                    }"""
                )

            content = (text or "").strip()
            if len(content) < 100:
                raise Exception("Insufficient content extracted")

            # Cap content at 10k chars but keep the most useful part
            content = content[:10000]
            fp = hashlib.md5(content[:256].encode()).hexdigest()

            return SourceDoc(
                url=url,
                title=title or url,
                content=content,
                source_type="scrape",
                timestamp=datetime.now(timezone.utc).isoformat(),
                relevance_score=0.90,
                fingerprint=fp,
            )
        except PlaywrightTimeout:
            raise Exception(f"Timeout: {url}")
        except Exception as exc:
            raise Exception(f"Scrape failed {url}: {exc}")
        finally:
            if page:
                try:
                    await page.close()
                except Exception:
                    pass

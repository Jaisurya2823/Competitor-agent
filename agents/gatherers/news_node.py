"""
agents/gatherers/news_node.py — Live news agent.
Sources: NewsAPI (last 30 days), Google News RSS, TechCrunch, VentureBeat,
         ProductHunt, Hacker News, PR Newswire, BusinessWire.
Always pulls CURRENT data — date-filtered to last 30-90 days.
"""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone, timedelta
from urllib.parse import quote_plus
import feedparser
import requests
from core.state import AgentState, SourceDoc
from core.config import settings
import structlog

log = structlog.get_logger(__name__)

# Date range for freshness — last 30 days
DATE_FROM = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
DATE_TO   = datetime.now().strftime("%Y-%m-%d")
CURRENT_YEAR = datetime.now().year

TECH_RSS_FEEDS = [
    "https://techcrunch.com/feed/",
    "https://venturebeat.com/feed/",
    "https://www.businesswire.com/rss/home/rss_home.rss",
    "https://www.prnewswire.com/rss/news-releases-list.rss",
    "https://feeds.feedburner.com/entrepreneur/latest",
]

HN_API = "https://hn.algolia.com/api/v1/search"
PH_API  = "https://api.producthunt.com/v2/api/graphql"


def news_node(state: AgentState) -> dict:
    routing = state.get("routing_decision", {})
    if "news" not in routing.get("gatherers", ["news"]):
        return {"raw_docs": [], "embeddings": []}

    company = state["target_company"]
    docs: list[SourceDoc] = []
    seen: set[str] = set()

    # 1. NewsAPI — last 30 days
    if settings.newsapi_key:
        docs.extend(_fetch_newsapi(company, seen))

    # 2. Google News RSS — always current
    docs.extend(_fetch_google_news_rss(company, seen))

    # 3. Hacker News — recent discussions
    docs.extend(_fetch_hacker_news(company, seen))

    # 4. Tech RSS feeds — filter by company name
    docs.extend(_fetch_rss_feeds(company, seen))

    # 5. ProductHunt — recent launches / upvotes
    docs.extend(_fetch_producthunt(company, seen))

    # 6. SEC press releases (8-K filings) — if public company
    docs.extend(_fetch_sec_press(company, seen))

    log.info("news.done", docs=len(docs))
    return {"raw_docs": docs, "embeddings": []}


def _fetch_newsapi(company: str, seen: set) -> list[SourceDoc]:
    docs = []
    try:
        # NewsAPI /everything — date-filtered to last 30 days
        for endpoint, params in [
            ("everything", {
                "q": f'"{company}"',
                "language": "en",
                "sortBy": "publishedAt",
                "from": DATE_FROM,
                "to": DATE_TO,
                "pageSize": 20,
                "apiKey": settings.newsapi_key,
            }),
            ("everything", {
                "q": company,
                "language": "en",
                "sortBy": "relevancy",
                "from": DATE_FROM,
                "pageSize": 10,
                "domains": "techcrunch.com,venturebeat.com,forbes.com,bloomberg.com,wired.com",
                "apiKey": settings.newsapi_key,
            }),
        ]:
            resp = requests.get(
                f"https://newsapi.org/v2/{endpoint}",
                params=params, timeout=12
            )
            if resp.status_code != 200:
                continue
            for art in resp.json().get("articles", []):
                content = " ".join(filter(None, [
                    art.get("title", ""),
                    art.get("description", ""),
                    art.get("content", ""),
                ])).strip()
                if len(content) < 60:
                    continue
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=art.get("url", ""),
                    title=art.get("title", ""),
                    content=content[:4000],
                    source_type="news",
                    timestamp=art.get("publishedAt", datetime.now(timezone.utc).isoformat()),
                    relevance_score=0.80,
                    fingerprint=fp,
                ))
    except Exception as exc:
        log.warning("news.newsapi_failed", error=str(exc))
    return docs


def _fetch_google_news_rss(company: str, seen: set) -> list[SourceDoc]:
    docs = []
    # Multiple Google News queries for broader coverage
    queries = [
        company,
        f"{company} funding",
        f"{company} product launch",
        f"{company} {CURRENT_YEAR}",
    ]
    for q in queries:
        try:
            encoded = quote_plus(q)
            url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
            feed = feedparser.parse(url)
            for entry in feed.entries[:8]:
                content = f"{entry.get('title', '')} {entry.get('summary', '')}".strip()
                if len(content) < 40:
                    continue
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                # Parse published date
                published = entry.get("published", "")
                try:
                    from email.utils import parsedate_to_datetime
                    ts = parsedate_to_datetime(published).isoformat()
                except Exception:
                    ts = datetime.now(timezone.utc).isoformat()
                docs.append(SourceDoc(
                    url=entry.get("link", ""),
                    title=entry.get("title", ""),
                    content=content[:2000],
                    source_type="news",
                    timestamp=ts,
                    relevance_score=0.72,
                    fingerprint=fp,
                ))
        except Exception as exc:
            log.warning("news.google_rss_failed", query=q, error=str(exc))
    return docs


def _fetch_hacker_news(company: str, seen: set) -> list[SourceDoc]:
    """Hacker News Algolia API — recent stories and Ask HN discussions."""
    docs = []
    try:
        # Search stories mentioning the company
        for tag in ["story", "ask_hn"]:
            resp = requests.get(
                HN_API,
                params={
                    "query": company,
                    "tags": tag,
                    "numericFilters": f"created_at_i>{int((datetime.now() - timedelta(days=180)).timestamp())}",
                    "hitsPerPage": 10,
                },
                timeout=10,
            )
            if resp.status_code != 200:
                continue
            for hit in resp.json().get("hits", []):
                title = hit.get("title", "")
                story_text = hit.get("story_text") or hit.get("comment_text") or ""
                content = f"{title}\n{story_text}".strip()
                if len(content) < 30:
                    content = title
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
                ts = datetime.fromtimestamp(
                    hit.get("created_at_i", datetime.now(timezone.utc).timestamp()),
                    tz=timezone.utc
                ).isoformat()
                score = hit.get("points", 0)
                docs.append(SourceDoc(
                    url=url,
                    title=title,
                    content=content[:3000],
                    source_type="news",
                    timestamp=ts,
                    relevance_score=min(0.5 + score / 2000, 0.95),
                    fingerprint=fp,
                ))
    except Exception as exc:
        log.warning("news.hackernews_failed", error=str(exc))
    return docs


def _fetch_rss_feeds(company: str, seen: set) -> list[SourceDoc]:
    """Scrape tech RSS feeds, filter entries mentioning the company."""
    docs = []
    company_lower = company.lower()
    for feed_url in TECH_RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries[:30]:
                title = entry.get("title", "")
                summary = entry.get("summary", "")
                if company_lower not in title.lower() and company_lower not in summary.lower():
                    continue
                content = f"{title}\n{summary}".strip()
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=entry.get("link", ""),
                    title=title,
                    content=content[:2000],
                    source_type="news",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    relevance_score=0.68,
                    fingerprint=fp,
                ))
        except Exception as exc:
            log.warning("news.rss_failed", feed=feed_url, error=str(exc))
    return docs


def _fetch_producthunt(company: str, seen: set) -> list[SourceDoc]:
    """ProductHunt — search for the company's products and launches."""
    docs = []
    try:
        # ProductHunt public search (no auth needed for basic search)
        url = "https://www.producthunt.com/search"
        params = {"q": company}
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html",
        }
        resp = requests.get(url, params=params, headers=headers, timeout=10)
        if resp.status_code == 200:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            # Extract product cards
            for item in soup.select("[data-test='post-item']")[:5]:
                name = item.get_text(strip=True)[:200]
                if not name or company.lower() not in name.lower():
                    continue
                fp = hashlib.md5(name.encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=f"https://www.producthunt.com/search?q={quote_plus(company)}",
                    title=f"ProductHunt: {company}",
                    content=name,
                    source_type="news",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    relevance_score=0.65,
                    fingerprint=fp,
                ))
    except Exception as exc:
        log.warning("news.producthunt_failed", error=str(exc))
    return docs


def _fetch_sec_press(company: str, seen: set) -> list[SourceDoc]:
    """SEC EDGAR 8-K press releases — most recent filings."""
    docs = []
    try:
        headers = {"User-Agent": settings.sec_user_agent}
        resp = requests.get(
            "https://efts.sec.gov/LATEST/search-index",
            params={
                "q": f'"{company}"',
                "forms": "8-K",
                "dateRange": "custom",
                "startdt": DATE_FROM,
                "enddt": DATE_TO,
            },
            headers=headers,
            timeout=10,
        )
        if resp.status_code == 200:
            hits = resp.json().get("hits", {}).get("hits", [])[:5]
            for hit in hits:
                src = hit.get("_source", {})
                content = (
                    f"SEC 8-K Filing: {src.get('entity_name', company)}\n"
                    f"Filed: {src.get('file_date', '')}\n"
                    f"Period: {src.get('period_of_report', '')}"
                )
                fp = hashlib.md5(content.encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company={quote_plus(company)}&type=8-K",
                    title=f"SEC 8-K: {src.get('entity_name', company)} ({src.get('file_date', '')})",
                    content=content,
                    source_type="news",
                    timestamp=src.get("file_date", datetime.now(timezone.utc).isoformat()),
                    relevance_score=0.85,
                    fingerprint=fp,
                ))
    except Exception as exc:
        log.warning("news.sec_press_failed", error=str(exc))
    return docs

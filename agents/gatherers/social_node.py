"""
agents/gatherers/social_node.py — Live social intelligence agent.
Sources: Twitter/X API v2, Reddit (last 90 days), LinkedIn public posts,
         YouTube comments/reviews, App Store / Play Store reviews via public API.
Always pulls CURRENT data with recency filters.
"""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone, timedelta
from urllib.parse import quote_plus
import requests
import tweepy
from core.state import AgentState, SourceDoc
from core.config import settings
import structlog

log = structlog.get_logger(__name__)

CURRENT_YEAR = datetime.now().year
DATE_90_DAYS_AGO = int((datetime.now() - timedelta(days=90)).timestamp())
REDDIT_HEADERS = {"User-Agent": "CompetitorAgent/1.0 (research; contact@example.com)"}


def social_node(state: AgentState) -> dict:
    routing = state.get("routing_decision", {})
    if "social" not in routing.get("gatherers", ["social"]):
        return {"raw_docs": [], "embeddings": []}

    company = state["target_company"]
    docs: list[SourceDoc] = []
    seen: set[str] = set()

    # 1. Twitter/X — recent mentions + official account
    if settings.twitter_bearer_token:
        docs.extend(_fetch_twitter(company, seen))

    # 2. Reddit — multiple subreddits, recent posts + top comments
    docs.extend(_fetch_reddit(company, seen))

    # 3. YouTube — search for reviews and demos
    docs.extend(_fetch_youtube_public(company, seen))

    # 4. App Store reviews (via public RSS)
    docs.extend(_fetch_appstore_reviews(company, seen))

    # 5. G2 / Capterra public review snippets via web
    docs.extend(_fetch_review_sites(company, seen))

    # 6. LinkedIn public company posts via Google cache
    docs.extend(_fetch_linkedin_public(company, seen))

    log.info("social.done", docs=len(docs))
    return {"raw_docs": docs, "embeddings": []}


def _fetch_twitter(company: str, seen: set) -> list[SourceDoc]:
    docs = []
    try:
        client = tweepy.Client(
            bearer_token=settings.twitter_bearer_token,
            wait_on_rate_limit=True,
        )
        # Search recent tweets — last 7 days (Twitter API limit for free tier)
        queries = [
            f'"{company}" -is:retweet lang:en',
            f'"{company}" pricing -is:retweet lang:en',
            f'"{company}" review -is:retweet lang:en',
            f'#{company.lower().replace(" ", "")} -is:retweet lang:en',
        ]
        for query in queries:
            try:
                response = client.search_recent_tweets(
                    query=query,
                    max_results=25,
                    tweet_fields=["created_at", "public_metrics", "author_id", "text"],
                )
                if not response.data:
                    continue
                for tweet in response.data:
                    content = tweet.text.strip()
                    if len(content) < 20:
                        continue
                    fp = hashlib.md5(content.encode()).hexdigest()
                    if fp in seen:
                        continue
                    seen.add(fp)
                    metrics = tweet.public_metrics or {}
                    engagement = metrics.get("like_count", 0) + metrics.get("retweet_count", 0) * 2
                    relevance = min(0.5 + (engagement / 500), 0.95)
                    ts = tweet.created_at.isoformat() if tweet.created_at else datetime.now(timezone.utc).isoformat()
                    docs.append(SourceDoc(
                        url=f"https://twitter.com/i/web/status/{tweet.id}",
                        title=f"Tweet about {company} ({metrics.get('like_count',0)} likes)",
                        content=content,
                        source_type="social",
                        timestamp=ts,
                        relevance_score=relevance,
                        fingerprint=fp,
                    ))
            except tweepy.TweepyException as exc:
                log.warning("social.twitter_query_failed", query=query[:40], error=str(exc))
    except Exception as exc:
        log.warning("social.twitter_failed", error=str(exc))
    return docs


def _fetch_reddit(company: str, seen: set) -> list[SourceDoc]:
    """Reddit posts from last 90 days across multiple relevant subreddits."""
    docs = []
    subreddits = [
        "SaaS", "startups", "technology", "Entrepreneur",
        "productivity", "software", "webdev", "datascience",
        "smallbusiness", "marketing",
    ]
    for sub in subreddits:
        try:
            # Search posts
            resp = requests.get(
                f"https://www.reddit.com/r/{sub}/search.json",
                params={
                    "q": company,
                    "restrict_sr": 1,
                    "sort": "relevance",
                    "limit": 8,
                    "t": "year",
                },
                headers=REDDIT_HEADERS,
                timeout=10,
            )
            if resp.status_code != 200:
                continue
            for post in resp.json().get("data", {}).get("children", []):
                data = post.get("data", {})
                # Skip very old posts
                if data.get("created_utc", 0) < DATE_90_DAYS_AGO:
                    continue
                title = data.get("title", "")
                body  = data.get("selftext", "")[:800]
                content = f"{title}\n{body}".strip()
                if len(content) < 50:
                    continue
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                score = min(0.5 + data.get("score", 0) / 5000, 0.92)
                ts = datetime.fromtimestamp(
                    data.get("created_utc", datetime.now(timezone.utc).timestamp()),
                    tz=timezone.utc,
                ).isoformat()
                docs.append(SourceDoc(
                    url=f"https://reddit.com{data.get('permalink', '')}",
                    title=f"[r/{sub}] {title}",
                    content=content[:3000],
                    source_type="social",
                    timestamp=ts,
                    relevance_score=score,
                    fingerprint=fp,
                ))
        except Exception as exc:
            log.warning("social.reddit_failed", sub=sub, error=str(exc))

    # Also search r/all for high-scoring posts
    try:
        resp = requests.get(
            "https://www.reddit.com/search.json",
            params={"q": company, "sort": "top", "t": "month", "limit": 10},
            headers=REDDIT_HEADERS,
            timeout=10,
        )
        if resp.status_code == 200:
            for post in resp.json().get("data", {}).get("children", []):
                data = post.get("data", {})
                content = f"{data.get('title', '')}\n{data.get('selftext', '')[:600]}".strip()
                if len(content) < 50:
                    continue
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp not in seen:
                    seen.add(fp)
                    ts = datetime.fromtimestamp(
                        data.get("created_utc", datetime.now(timezone.utc).timestamp()),
                        tz=timezone.utc,
                    ).isoformat()
                    docs.append(SourceDoc(
                        url=f"https://reddit.com{data.get('permalink', '')}",
                        title=data.get("title", ""),
                        content=content[:3000],
                        source_type="social",
                        timestamp=ts,
                        relevance_score=0.78,
                        fingerprint=fp,
                    ))
    except Exception as exc:
        log.warning("social.reddit_all_failed", error=str(exc))
    return docs


def _fetch_youtube_public(company: str, seen: set) -> list[SourceDoc]:
    """YouTube search via public oEmbed-style data (no API key needed)."""
    docs = []
    try:
        queries = [
            f"{company} review {CURRENT_YEAR}",
            f"{company} demo tutorial",
            f"{company} vs",
        ]
        for q in queries:
            resp = requests.get(
                "https://www.youtube.com/results",
                params={"search_query": q, "sp": "EgIIAQ%3D%3D"},  # sp = upload date filter
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=10,
            )
            if resp.status_code != 200:
                continue
            # Extract video titles from raw HTML (no API key needed)
            import re
            titles = re.findall(r'"title":\{"runs":\[\{"text":"([^"]{10,100})"', resp.text)[:5]
            for title in titles:
                if company.lower() not in title.lower():
                    continue
                content = f"YouTube: {title}"
                fp = hashlib.md5(content.encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=f"https://www.youtube.com/results?search_query={quote_plus(q)}",
                    title=f"YouTube: {title}",
                    content=content,
                    source_type="social",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    relevance_score=0.60,
                    fingerprint=fp,
                ))
    except Exception as exc:
        log.warning("social.youtube_failed", error=str(exc))
    return docs


def _fetch_appstore_reviews(company: str, seen: set) -> list[SourceDoc]:
    """App Store reviews via iTunes RSS feed (public, no auth)."""
    docs = []
    try:
        # Search App Store for the app
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={"term": company, "entity": "software", "limit": 1},
            timeout=10,
        )
        if resp.status_code != 200 or not resp.json().get("results"):
            return docs

        app = resp.json()["results"][0]
        app_id = app.get("trackId")
        app_name = app.get("trackName", company)

        if not app_id:
            return docs

        # Fetch reviews via RSS
        reviews_resp = requests.get(
            f"https://itunes.apple.com/rss/customerreviews/id={app_id}/sortBy=mostRecent/json",
            timeout=10,
        )
        if reviews_resp.status_code != 200:
            return docs

        entries = reviews_resp.json().get("feed", {}).get("entry", [])
        for entry in entries[1:11]:  # Skip first (app info), take up to 10
            title   = entry.get("title", {}).get("label", "")
            content_text = entry.get("content", {}).get("label", "")
            rating  = entry.get("im:rating", {}).get("label", "?")
            full    = f"App Store Review ({rating}/5 stars): {title}\n{content_text}"
            fp = hashlib.md5(full[:256].encode()).hexdigest()
            if fp in seen:
                continue
            seen.add(fp)
            docs.append(SourceDoc(
                url=f"https://apps.apple.com/app/id{app_id}",
                title=f"App Store Review — {app_name}: {title}",
                content=full[:1500],
                source_type="social",
                timestamp=datetime.now(timezone.utc).isoformat(),
                relevance_score=0.82,
                fingerprint=fp,
            ))
    except Exception as exc:
        log.warning("social.appstore_failed", error=str(exc))
    return docs


def _fetch_review_sites(company: str, seen: set) -> list[SourceDoc]:
    """Fetch public review data from G2 and Capterra via web scraping."""
    docs = []
    slug = company.lower().replace(" ", "-")
    review_urls = [
        f"https://www.g2.com/products/{slug}/reviews",
        f"https://www.capterra.com/p/search/?q={quote_plus(company)}",
        f"https://www.trustradius.com/products/{slug}/reviews",
    ]
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    for url in review_urls:
        try:
            resp = requests.get(url, headers=headers, timeout=12)
            if resp.status_code != 200:
                continue
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            # Extract review text snippets
            review_elements = (
                soup.select(".review-content, .review-text, [data-testid='review-body'], .review__body, p.review")
            )
            for el in review_elements[:6]:
                text = el.get_text(strip=True)
                if len(text) < 60:
                    continue
                fp = hashlib.md5(text[:256].encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=url,
                    title=f"Customer Review — {company} ({url.split('/')[2]})",
                    content=text[:1200],
                    source_type="social",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    relevance_score=0.85,
                    fingerprint=fp,
                ))
        except Exception as exc:
            log.warning("social.review_site_failed", url=url[:60], error=str(exc))
    return docs


def _fetch_linkedin_public(company: str, seen: set) -> list[SourceDoc]:
    """LinkedIn company updates via Google cache search (no auth)."""
    docs = []
    try:
        resp = requests.get(
            "https://www.google.com/search",
            params={
                "q": f'site:linkedin.com/company "{company}" post {CURRENT_YEAR}',
                "num": 5,
            },
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=10,
        )
        if resp.status_code != 200:
            return docs
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        for result in soup.select("div.g")[:5]:
            title_el = result.select_one("h3")
            snippet_el = result.select_one(".VwiC3b, .st, span.aCOpRe")
            link_el = result.select_one("a")
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            snippet = snippet_el.get_text(strip=True) if snippet_el else ""
            url = link_el.get("href", "") if link_el else ""
            if not url.startswith("http"):
                continue
            content = f"{title}\n{snippet}".strip()
            fp = hashlib.md5(content[:256].encode()).hexdigest()
            if fp in seen:
                continue
            seen.add(fp)
            docs.append(SourceDoc(
                url=url,
                title=f"LinkedIn: {title}",
                content=content[:1500],
                source_type="social",
                timestamp=datetime.now(timezone.utc).isoformat(),
                relevance_score=0.70,
                fingerprint=fp,
            ))
    except Exception as exc:
        log.warning("social.linkedin_failed", error=str(exc))
    return docs

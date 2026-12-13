"""
agents/gatherers/finance_node.py — Live financial intelligence agent.
Sources: SEC EDGAR (latest filings), Crunchbase, Yahoo Finance (live stock/funding),
         SimilarWeb public traffic data, LinkedIn employee count trends,
         BuiltWith tech stack, job postings (LinkedIn/Indeed via RSS).
Always pulls CURRENT data.
"""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone, timedelta
from urllib.parse import quote_plus
import requests
from core.state import AgentState, SourceDoc
from core.config import settings
import structlog

log = structlog.get_logger(__name__)

CURRENT_YEAR  = datetime.now().year
CURRENT_MONTH = datetime.now().strftime("%B %Y")
DATE_FROM     = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
DATE_TO       = datetime.now().strftime("%Y-%m-%d")


def finance_node(state: AgentState) -> dict:
    routing = state.get("routing_decision", {})
    if "finance" not in routing.get("gatherers", ["finance"]):
        return {"raw_docs": [], "embeddings": []}

    company = state["target_company"]
    docs: list[SourceDoc] = []
    seen: set[str] = set()

    # 1. Crunchbase — funding rounds, investors, valuation
    if settings.crunchbase_api_key:
        docs.extend(_fetch_crunchbase(company, seen))

    # 2. Yahoo Finance — live stock data, financials (public companies)
    docs.extend(_fetch_yahoo_finance(company, seen))

    # 3. SEC EDGAR — latest 10-K, 10-Q, 8-K filings
    docs.extend(_fetch_sec_edgar(company, seen))

    # 4. Job postings — hiring signals = growth / strategy
    docs.extend(_fetch_job_postings(company, seen))

    # 5. BuiltWith — tech stack intelligence
    docs.extend(_fetch_builtwith(company, seen))

    # 6. SimilarWeb public traffic estimates
    docs.extend(_fetch_similarweb_public(company, seen))

    # 7. LinkedIn employee count via public search
    docs.extend(_fetch_linkedin_employees(company, seen))

    # 8. GitHub — open-source activity (dev mindshare)
    docs.extend(_fetch_github_activity(company, seen))

    log.info("finance.done", docs=len(docs))
    return {"raw_docs": docs, "embeddings": []}


def _fetch_crunchbase(company: str, seen: set) -> list[SourceDoc]:
    docs = []
    try:
        url = "https://api.crunchbase.com/api/v4/searches/organizations"
        headers = {
            "X-cb-user-key": settings.crunchbase_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "field_ids": [
                "short_description", "funding_total", "last_funding_type",
                "last_funding_at", "num_employees_enum", "founded_on",
                "categories", "location_identifiers", "investor_identifiers",
                "num_funding_rounds", "revenue_range", "ipo_status",
                "rank_org", "website_url",
            ],
            "query": [
                {"type": "predicate", "field_id": "facet_ids",
                 "operator_id": "includes", "values": ["company"]},
                {"type": "predicate", "field_id": "name",
                 "operator_id": "contains", "values": [company]},
            ],
            "limit": 1,
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=12)
        if resp.status_code == 200:
            entities = resp.json().get("entities", [])
            if entities:
                p = entities[0].get("properties", {})
                funding = p.get("funding_total", {})
                investors = [i.get("value", "") for i in p.get("investor_identifiers", [])[:8]]
                content = (
                    f"Company: {company}\n"
                    f"Description: {p.get('short_description', 'N/A')}\n"
                    f"Total Funding: {funding.get('value_usd', 'N/A')} USD\n"
                    f"Funding Rounds: {p.get('num_funding_rounds', 'N/A')}\n"
                    f"Last Funding Type: {p.get('last_funding_type', 'N/A')}\n"
                    f"Last Funding Date: {p.get('last_funding_at', 'N/A')}\n"
                    f"Employees: {p.get('num_employees_enum', 'N/A')}\n"
                    f"Founded: {p.get('founded_on', {}).get('value', 'N/A')}\n"
                    f"IPO Status: {p.get('ipo_status', 'N/A')}\n"
                    f"Revenue Range: {p.get('revenue_range', 'N/A')}\n"
                    f"Key Investors: {', '.join(investors)}\n"
                    f"Categories: {[c.get('value','') for c in p.get('categories', [])[:6]]}\n"
                    f"Website: {p.get('website_url', 'N/A')}"
                )
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp not in seen:
                    seen.add(fp)
                    docs.append(SourceDoc(
                        url=f"https://www.crunchbase.com/organization/{company.lower().replace(' ','-')}",
                        title=f"{company} — Crunchbase Funding Profile",
                        content=content,
                        source_type="finance",
                        timestamp=datetime.now(timezone.utc).isoformat(),
                        relevance_score=0.95,
                        fingerprint=fp,
                    ))
    except Exception as exc:
        log.warning("finance.crunchbase_failed", error=str(exc))
    return docs


def _fetch_yahoo_finance(company: str, seen: set) -> list[SourceDoc]:
    """Yahoo Finance — live price, market cap, revenue for public companies."""
    docs = []
    try:
        import yfinance as yf
        # Try to find the ticker
        search_resp = requests.get(
            "https://query1.finance.yahoo.com/v1/finance/search",
            params={"q": company, "quotesCount": 1, "newsCount": 0},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        if search_resp.status_code != 200:
            return docs

        quotes = search_resp.json().get("quotes", [])
        if not quotes:
            return docs

        ticker_sym = quotes[0].get("symbol", "")
        if not ticker_sym:
            return docs

        ticker = yf.Ticker(ticker_sym)
        info   = ticker.info

        content = (
            f"Yahoo Finance — {company} ({ticker_sym})\n"
            f"Market Cap: ${info.get('marketCap', 'N/A'):,}\n"
            f"Revenue (TTM): ${info.get('totalRevenue', 'N/A'):,}\n"
            f"Revenue Growth: {info.get('revenueGrowth', 'N/A')}\n"
            f"Gross Margins: {info.get('grossMargins', 'N/A')}\n"
            f"Operating Margins: {info.get('operatingMargins', 'N/A')}\n"
            f"Employees: {info.get('fullTimeEmployees', 'N/A')}\n"
            f"52-Week High: ${info.get('fiftyTwoWeekHigh', 'N/A')}\n"
            f"52-Week Low: ${info.get('fiftyTwoWeekLow', 'N/A')}\n"
            f"Current Price: ${info.get('currentPrice', 'N/A')}\n"
            f"PE Ratio: {info.get('forwardPE', 'N/A')}\n"
            f"Business Summary: {str(info.get('longBusinessSummary', ''))[:600]}"
        )
        fp = hashlib.md5(content[:256].encode()).hexdigest()
        if fp not in seen:
            seen.add(fp)
            docs.append(SourceDoc(
                url=f"https://finance.yahoo.com/quote/{ticker_sym}",
                title=f"{company} ({ticker_sym}) — Yahoo Finance Live Data",
                content=content,
                source_type="finance",
                timestamp=datetime.now(timezone.utc).isoformat(),
                relevance_score=0.95,
                fingerprint=fp,
            ))

        # Also grab recent news from Yahoo Finance
        news = ticker.news or []
        for item in news[:5]:
            title   = item.get("title", "")
            content_n = f"Yahoo Finance News: {title}\n{item.get('summary', '')}"
            fp2 = hashlib.md5(content_n[:256].encode()).hexdigest()
            if fp2 in seen:
                continue
            seen.add(fp2)
            docs.append(SourceDoc(
                url=item.get("link", f"https://finance.yahoo.com/quote/{ticker_sym}"),
                title=f"YFinance News: {title}",
                content=content_n[:1500],
                source_type="finance",
                timestamp=datetime.fromtimestamp(
                    item.get("providerPublishTime", datetime.now(timezone.utc).timestamp()),
                    tz=timezone.utc,
                ).isoformat(),
                relevance_score=0.80,
                fingerprint=fp2,
            ))
    except Exception as exc:
        log.warning("finance.yahoo_failed", error=str(exc))
    return docs


def _fetch_sec_edgar(company: str, seen: set) -> list[SourceDoc]:
    """SEC EDGAR — latest 10-K annual, 10-Q quarterly, 8-K press releases."""
    docs = []
    headers = {"User-Agent": settings.sec_user_agent}
    for form_type in ["10-K", "10-Q", "8-K"]:
        try:
            resp = requests.get(
                "https://efts.sec.gov/LATEST/search-index",
                params={
                    "q": f'"{company}"',
                    "forms": form_type,
                    "dateRange": "custom",
                    "startdt": DATE_FROM,
                    "enddt": DATE_TO,
                },
                headers=headers,
                timeout=10,
            )
            if resp.status_code != 200:
                continue
            hits = resp.json().get("hits", {}).get("hits", [])[:3]
            for hit in hits:
                src = hit.get("_source", {})
                content = (
                    f"SEC {form_type}: {src.get('entity_name', company)}\n"
                    f"Filed: {src.get('file_date', '')}\n"
                    f"Period: {src.get('period_of_report', '')}\n"
                    f"Form: {form_type}"
                )
                fp = hashlib.md5(content.encode()).hexdigest()
                if fp in seen:
                    continue
                seen.add(fp)
                docs.append(SourceDoc(
                    url=f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company={quote_plus(company)}&type={form_type}",
                    title=f"SEC {form_type}: {src.get('entity_name', company)} ({src.get('file_date', '')})",
                    content=content,
                    source_type="finance",
                    timestamp=src.get("file_date", datetime.now(timezone.utc).isoformat()),
                    relevance_score=0.88,
                    fingerprint=fp,
                ))
        except Exception as exc:
            log.warning("finance.sec_failed", form=form_type, error=str(exc))
    return docs


def _fetch_job_postings(company: str, seen: set) -> list[SourceDoc]:
    """Job postings — hiring volume and roles reveal growth areas and strategy."""
    docs = []
    try:
        # LinkedIn Jobs RSS (public)
        resp = requests.get(
            "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
            params={"keywords": company, "location": "", "start": 0},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        job_count = 0
        if resp.status_code == 200:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            jobs = soup.select("li")
            roles = []
            for job in jobs[:20]:
                title_el = job.select_one("h3, .base-search-card__title")
                if title_el:
                    roles.append(title_el.get_text(strip=True))
            job_count = len(roles)
            if roles:
                content = (
                    f"{company} is currently hiring {job_count}+ roles.\n"
                    f"Recent open positions:\n" +
                    "\n".join(f"- {r}" for r in roles[:15])
                )
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp not in seen:
                    seen.add(fp)
                    docs.append(SourceDoc(
                        url=f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(company)}",
                        title=f"{company} — Active Job Openings ({job_count}+ roles)",
                        content=content,
                        source_type="finance",
                        timestamp=datetime.now(timezone.utc).isoformat(),
                        relevance_score=0.80,
                        fingerprint=fp,
                    ))

        # Indeed via public RSS
        rss_resp = requests.get(
            f"https://www.indeed.com/rss?q={quote_plus(company)}&l=&sort=date",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        if rss_resp.status_code == 200:
            import feedparser
            feed = feedparser.parse(rss_resp.content)
            indeed_jobs = []
            for entry in feed.entries[:10]:
                indeed_jobs.append(entry.get("title", ""))
            if indeed_jobs:
                content = (
                    f"{company} Indeed job listings (most recent):\n" +
                    "\n".join(f"- {j}" for j in indeed_jobs)
                )
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp not in seen:
                    seen.add(fp)
                    docs.append(SourceDoc(
                        url=f"https://www.indeed.com/jobs?q={quote_plus(company)}",
                        title=f"{company} — Indeed Job Postings",
                        content=content,
                        source_type="finance",
                        timestamp=datetime.now(timezone.utc).isoformat(),
                        relevance_score=0.75,
                        fingerprint=fp,
                    ))
    except Exception as exc:
        log.warning("finance.jobs_failed", error=str(exc))
    return docs


def _fetch_builtwith(company: str, seen: set) -> list[SourceDoc]:
    """BuiltWith technology stack — what tech the company uses (free public lookup)."""
    docs = []
    try:
        slug = company.lower().replace(" ", "")
        domains_to_try = [f"{slug}.com", f"{slug}.io", f"www.{slug}.com"]
        for domain in domains_to_try:
            resp = requests.get(
                f"https://builtwith.com/{domain}",
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=10,
            )
            if resp.status_code != 200:
                continue
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            techs = []
            for tag in soup.select(".BuiltWith-List li, .technology-name, [class*='tech']")[:30]:
                text = tag.get_text(strip=True)
                if text and len(text) < 60:
                    techs.append(text)
            if techs:
                content = (
                    f"{company} Technology Stack (BuiltWith — {domain}):\n" +
                    "\n".join(f"- {t}" for t in techs[:25])
                )
                fp = hashlib.md5(content[:256].encode()).hexdigest()
                if fp not in seen:
                    seen.add(fp)
                    docs.append(SourceDoc(
                        url=f"https://builtwith.com/{domain}",
                        title=f"{company} Tech Stack — BuiltWith",
                        content=content,
                        source_type="finance",
                        timestamp=datetime.now(timezone.utc).isoformat(),
                        relevance_score=0.78,
                        fingerprint=fp,
                    ))
                break
    except Exception as exc:
        log.warning("finance.builtwith_failed", error=str(exc))
    return docs


def _fetch_similarweb_public(company: str, seen: set) -> list[SourceDoc]:
    """SimilarWeb public overview — traffic estimates and engagement metrics."""
    docs = []
    try:
        slug   = company.lower().replace(" ", "")
        domain = f"{slug}.com"
        resp = requests.get(
            f"https://www.similarweb.com/website/{domain}/",
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Accept": "text/html",
            },
            timeout=12,
        )
        if resp.status_code != 200:
            return docs
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        metrics = {}
        for el in soup.select("[data-testid], .engagement-list__item, .overview-stat"):
            label = el.select_one(".engagement-list__item-name, .metric-label, label")
            value = el.select_one(".engagement-list__item-value, .metric-value, strong")
            if label and value:
                metrics[label.get_text(strip=True)] = value.get_text(strip=True)
        if metrics:
            content = (
                f"{company} Web Traffic Intelligence (SimilarWeb — {domain}):\n" +
                "\n".join(f"{k}: {v}" for k, v in list(metrics.items())[:12])
            )
            fp = hashlib.md5(content[:256].encode()).hexdigest()
            if fp not in seen:
                seen.add(fp)
                docs.append(SourceDoc(
                    url=f"https://www.similarweb.com/website/{domain}/",
                    title=f"{company} Web Traffic — SimilarWeb",
                    content=content,
                    source_type="finance",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    relevance_score=0.82,
                    fingerprint=fp,
                ))
    except Exception as exc:
        log.warning("finance.similarweb_failed", error=str(exc))
    return docs


def _fetch_linkedin_employees(company: str, seen: set) -> list[SourceDoc]:
    """LinkedIn employee count and growth via public company page."""
    docs = []
    try:
        slug = company.lower().replace(" ", "-")
        resp = requests.get(
            f"https://www.linkedin.com/company/{slug}/about/",
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=12,
        )
        if resp.status_code != 200:
            return docs
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        about_items = soup.select(".org-page-details__definition-text, .about-us__description p")
        texts = [el.get_text(strip=True) for el in about_items if el.get_text(strip=True)]
        if texts:
            content = f"{company} LinkedIn Company Profile:\n" + "\n".join(texts[:8])
            fp = hashlib.md5(content[:256].encode()).hexdigest()
            if fp not in seen:
                seen.add(fp)
                docs.append(SourceDoc(
                    url=f"https://www.linkedin.com/company/{slug}/about/",
                    title=f"{company} — LinkedIn Company Profile",
                    content=content,
                    source_type="finance",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    relevance_score=0.75,
                    fingerprint=fp,
                ))
    except Exception as exc:
        log.warning("finance.linkedin_employees_failed", error=str(exc))
    return docs


def _fetch_github_activity(company: str, seen: set) -> list[SourceDoc]:
    """GitHub — public repos, stars, commits = developer mindshare signal."""
    docs = []
    try:
        # Search GitHub organizations
        resp = requests.get(
            "https://api.github.com/search/users",
            params={"q": f"{company} type:org", "per_page": 1},
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "CompetitorAgent/1.0",
            },
            timeout=10,
        )
        if resp.status_code != 200:
            return docs
        items = resp.json().get("items", [])
        if not items:
            return docs

        org_login = items[0].get("login", "")
        if not org_login:
            return docs

        # Fetch org repos
        repos_resp = requests.get(
            f"https://api.github.com/orgs/{org_login}/repos",
            params={"sort": "stars", "per_page": 10},
            headers={"User-Agent": "CompetitorAgent/1.0"},
            timeout=10,
        )
        if repos_resp.status_code != 200:
            return docs

        repos = repos_resp.json()
        total_stars = sum(r.get("stargazers_count", 0) for r in repos)
        top_repos   = [
            f"{r['name']} ({r.get('stargazers_count',0)}★, {r.get('language','?')})"
            for r in sorted(repos, key=lambda x: x.get("stargazers_count", 0), reverse=True)[:8]
        ]
        content = (
            f"{company} GitHub Organization: {org_login}\n"
            f"Total Stars across top repos: {total_stars:,}\n"
            f"Public Repos: {len(repos)}\n"
            f"Top repositories:\n" + "\n".join(f"- {r}" for r in top_repos)
        )
        fp = hashlib.md5(content[:256].encode()).hexdigest()
        if fp not in seen:
            seen.add(fp)
            docs.append(SourceDoc(
                url=f"https://github.com/{org_login}",
                title=f"{company} GitHub — {total_stars:,} stars, {len(repos)} repos",
                content=content,
                source_type="finance",
                timestamp=datetime.now(timezone.utc).isoformat(),
                relevance_score=0.80,
                fingerprint=fp,
            ))
    except Exception as exc:
        log.warning("finance.github_failed", error=str(exc))
    return docs

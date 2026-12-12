"""Crawler for GovernmentJobs.com (California public-sector governance & records roles)."""

from __future__ import annotations

import logging
import re
import time
from typing import Callable, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from bot.classifier import classify_topics
from bot.models import JobPosting, parse_compensation
from bot.regions import classify_california_region

logger = logging.getLogger(__name__)

BASE_URL = "https://www.governmentjobs.com"
SEARCH_URL = f"{BASE_URL}/jobs"

DEFAULT_QUERIES: list[str] = [
    "records management",
    "document control",
    "document management",
    "information governance",
    "data governance",
    "privacy",
    "ai governance",
    "data risk",
    "public records",
    "records specialist",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _extract_card_details(item) -> tuple[str, str, str]:
    """Extract (compensation_raw, job_type, closing_info) from a GovernmentJobs li.job-item."""
    comp_raw = ""
    job_type = (item.get("data-job-type") or "").strip()
    closing_info = ""

    for div in item.select("div.primaryInfo, div.secondaryInfo"):
        txt = re.sub(r"\s+", " ", div.get_text(" ", strip=True)).strip()
        if not txt:
            continue
        if "$" in txt:
            parts = [p.strip() for p in txt.split("|")]
            for part in parts:
                if "$" in part:
                    comp_raw = part
                elif re.search(r"close|continuous|open until", part, re.I):
                    closing_info = part
                elif not job_type and re.search(r"full|part|temp|regular|intern", part, re.I):
                    job_type = part
        elif re.search(r"close|continuous|open until", txt, re.I) and not closing_info:
            closing_info = txt

    # Fallback to data-salary-min/max attributes if text did not include "$"
    if not comp_raw:
        smin = (item.get("data-salary-min") or "").strip()
        smax = (item.get("data-salary-max") or "").strip()
        if smin and smin != "0":
            if smax and smax != "0" and smax != smin:
                comp_raw = f"${smin} - ${smax}"
            else:
                comp_raw = f"${smin}"

    return comp_raw, job_type, closing_info


def _fetch_detail_snippet(client: httpx.Client, url: str) -> tuple[str, str]:
    """Fetch brief description snippet and posted date from a GovernmentJobs detail page."""
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return "", ""
        soup = BeautifulSoup(resp.text, "lxml")

        posted = ""
        for dt in soup.select(".term-description, .job-detail-term, dd, span"):
            txt = dt.get_text(" ", strip=True)
            m = re.search(r"(\d{1,2}/\d{1,2}/\d{4})", txt)
            if m and ("open" in txt.lower() or "post" in txt.lower()):
                posted = m.group(1)
                break

        desc_el = soup.select_one("#details-info, .job-description, #job-description, .description-section")
        if desc_el:
            desc_text = re.sub(r"\s+", " ", desc_el.get_text(" ", strip=True))
            return desc_text[:600], posted
    except Exception as exc:
        logger.debug("GovernmentJobs detail fetch skipped for %s: %s", url, exc)
    return "", ""


def crawl_governmentjobs(
    queries: Optional[list[str]] = None,
    max_pages_per_query: int = 2,
    fetch_details_limit: int = 25,
    delay_seconds: float = 0.6,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> list[JobPosting]:
    """Crawl GovernmentJobs.com for California records & information governance roles."""
    search_queries = queries or DEFAULT_QUERIES
    seen_ids: dict[str, JobPosting] = {}

    with httpx.Client(headers=HEADERS, timeout=20.0, follow_redirects=True) as client:
        for query in search_queries:
            if progress_cb:
                progress_cb(f"GovernmentJobs.com: searching '{query}' in California...")
            for page in range(1, max_pages_per_query + 1):
                params = {
                    "keyword": query,
                    "location": "California",
                    "page": page,
                }
                try:
                    resp = client.get(SEARCH_URL, params=params)
                    if resp.status_code != 200:
                        logger.warning("GovernmentJobs HTTP %s for query=%s page=%s", resp.status_code, query, page)
                        break
                except Exception as exc:
                    logger.warning("GovernmentJobs request failed for query=%s page=%s: %s", query, page, exc)
                    break

                soup = BeautifulSoup(resp.text, "lxml")
                items = soup.select("li.job-item")
                if not items:
                    break

                new_on_page = 0
                for item in items:
                    job_id = (item.get("data-job-id") or "").strip()
                    title = (item.get("data-job-title") or "").strip()
                    employer = (item.get("data-job-employer") or "").strip()
                    location = (item.get("data-job-location") or "").strip()
                    location = re.sub(r"^CA\s+(\d{5}),\s*CA$", r"CA \1", location)
                    department = (item.get("data-job-department") or "").strip()
                    category = (item.get("data-job-category") or "").strip()

                    link_el = item.select_one("a.job-details-link")
                    if not title and link_el:
                        title = link_el.get_text(" ", strip=True)
                    href = link_el.get("href", "") if link_el else ""
                    if not job_id and href:
                        m_id = re.search(r"/jobs/([^/]+)", href)
                        job_id = m_id.group(1) if m_id else href
                    if not job_id or not title:
                        continue

                    url = urljoin(BASE_URL, href) if href else BASE_URL

                    # Enforce California-only & map to region
                    region = classify_california_region(location, employer)
                    if region is None:
                        continue

                    # Relevance & topic classification (filters out promoted off-topic ads)
                    topics, score = classify_topics(
                        title=title,
                        department=f"{department} {category}".strip(),
                        query_hint=query,
                    )
                    if not topics or score < 6:
                        continue

                    comp_raw, job_type, closing_info = _extract_card_details(item)
                    comp_disp, sal_min, sal_max = parse_compensation(comp_raw)

                    snippet_parts = [p for p in (department, category, job_type, closing_info) if p]
                    snippet = " · ".join(snippet_parts)

                    if job_id in seen_ids:
                        # Merge any newly discovered topics
                        existing = seen_ids[job_id]
                        merged_topics = list(dict.fromkeys(existing.topics + topics))
                        existing.topics = merged_topics
                        existing.relevance_score = max(existing.relevance_score, score)
                        continue

                    seen_ids[job_id] = JobPosting(
                        source="governmentjobs",
                        external_id=job_id,
                        title=title,
                        organization=employer or "California Public Agency",
                        location_raw=location or "California",
                        region=region,
                        url=url,
                        compensation_raw=comp_raw,
                        compensation_display=comp_disp,
                        salary_min_annual=sal_min,
                        salary_max_annual=sal_max,
                        topics=topics,
                        job_type=job_type,
                        closing_date=closing_info,
                        description_snippet=snippet,
                        relevance_score=score,
                    )
                    new_on_page += 1

                if len(items) < 10 or (page > 1 and new_on_page == 0):
                    break
                time.sleep(delay_seconds)

        # Light detail-page enrichment for top jobs to capture fuller description snippets
        enriched = 0
        for job in sorted(seen_ids.values(), key=lambda j: -j.relevance_score):
            if enriched >= fetch_details_limit:
                break
            desc, posted = _fetch_detail_snippet(client, job.url)
            if desc:
                job.description_snippet = desc
                # Re-classify with fuller description to catch secondary topics
                topics, score = classify_topics(job.title, desc)
                if topics:
                    job.topics = list(dict.fromkeys(job.topics + topics))
                    job.relevance_score = max(job.relevance_score, score)
            if posted and not job.posted_date:
                job.posted_date = posted
            enriched += 1
            time.sleep(0.3)

    results = sorted(seen_ids.values(), key=lambda j: (-j.relevance_score, j.title))
    logger.info("GovernmentJobs crawl complete: %d relevant California postings", len(results))
    return results

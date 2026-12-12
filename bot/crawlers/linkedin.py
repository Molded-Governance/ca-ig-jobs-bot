"""Crawler for LinkedIn public job postings in California."""

from __future__ import annotations

import logging
import re
import time
from typing import Callable, Optional

import httpx
from bs4 import BeautifulSoup

from bot.classifier import classify_topics
from bot.models import JobPosting, extract_compensation_from_description, parse_compensation
from bot.regions import classify_california_region

logger = logging.getLogger(__name__)

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

# Balanced queries covering all requested topics + California regions
DEFAULT_SEARCHES: list[tuple[str, str]] = [
    ("information governance", "California"),
    ("records management", "California"),
    ("document control", "California"),
    ("document control specialist", "California"),
    ("ai governance", "California"),
    ("data governance", "California"),
    ("data privacy", "California"),
    ("data risk", "California"),
    ("privacy governance", "Sacramento, California"),
    ("document control", "San Diego, California"),
    ("data governance", "San Diego, California"),
    ("records management", "Los Angeles, California"),
    ("records management", "Riverside, California"),
    ("data governance", "Bay Area, California"),
    ("records", "Redding, California"),
    ("records management", "Chico, California"),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _get_with_retry(
    client: httpx.Client,
    url: str,
    params: Optional[dict] = None,
    retries: int = 3,
    base_delay: float = 1.8,
) -> Optional[httpx.Response]:
    """GET with polite exponential backoff on HTTP 429 or transient errors."""
    for attempt in range(retries):
        try:
            resp = client.get(url, params=params)
            if resp.status_code == 200:
                return resp
            if resp.status_code in (429, 502, 503, 504):
                wait = base_delay * (attempt + 1.5)
                logger.debug("LinkedIn HTTP %s on %s, backing off %.1fs", resp.status_code, url, wait)
                time.sleep(wait)
                continue
            return None
        except Exception as exc:
            logger.debug("LinkedIn request error (%s): %s", url, exc)
            time.sleep(base_delay)
    return None


def _extract_job_id(card, link_href: str) -> str:
    urn = (card.get("data-entity-urn") or "").strip()
    m = re.search(r"(\d+)$", urn)
    if m:
        return m.group(1)
    m2 = re.search(r"-(\d+)(?:\?|$)", link_href or "")
    if m2:
        return m2.group(1)
    m3 = re.search(r"/view/(\d+)", link_href or "")
    return m3.group(1) if m3 else ""


def _clean_linkedin_url(href: str, job_id: str) -> str:
    if job_id:
        return f"https://www.linkedin.com/jobs/view/{job_id}/"
    return href.split("?")[0] if href else "https://www.linkedin.com/jobs/"


def _enrich_linkedin_detail(client: httpx.Client, job: JobPosting) -> None:
    """Fetch LinkedIn public detail card to extract compensation & full description."""
    resp = _get_with_retry(client, DETAIL_URL.format(job_id=job.external_id), retries=2, base_delay=1.5)
    if not resp:
        return

    soup = BeautifulSoup(resp.text, "lxml")

    # Structured salary badge if present
    sal_el = soup.select_one(".salary, .compensation__salary")
    if sal_el:
        raw_sal = re.sub(r"\s+", " ", sal_el.get_text(" ", strip=True))
        disp, lo, hi = parse_compensation(raw_sal)
        if lo is not None:
            job.compensation_raw = raw_sal
            job.compensation_display = disp
            job.salary_min_annual = lo
            job.salary_max_annual = hi

    # Employment type from job criteria list
    for item in soup.select("li.description__job-criteria-item"):
        header = item.select_one("h3")
        val = item.select_one("span")
        if header and val and "employment type" in header.get_text(strip=True).lower():
            job.job_type = val.get_text(" ", strip=True)
            break

    # Description text (also check for CA SB 1162 pay-transparency salary ranges)
    desc_el = soup.select_one(".show-more-less-html__markup, .description__text")
    if desc_el:
        desc_text = re.sub(r"\s+", " ", desc_el.get_text(" ", strip=True))
        job.description_snippet = desc_text[:650]

        if job.salary_min_annual is None:
            disp, lo, hi = extract_compensation_from_description(desc_text)
            if lo is not None:
                job.compensation_raw = disp
                job.compensation_display = disp
                job.salary_min_annual = lo
                job.salary_max_annual = hi

        # Re-classify with description to enrich topic badges
        topics, score = classify_topics(job.title, desc_text)
        if topics:
            job.topics = list(dict.fromkeys(job.topics + topics))
            job.relevance_score = max(job.relevance_score, score)


def crawl_linkedin(
    searches: Optional[list[tuple[str, str]]] = None,
    max_pages_per_search: int = 1,
    enrich_details_limit: int = 35,
    delay_seconds: float = 1.2,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> list[JobPosting]:
    """Crawl LinkedIn guest job search API for California governance & records postings."""
    search_pairs = searches or DEFAULT_SEARCHES
    seen_ids: dict[str, JobPosting] = {}

    with httpx.Client(headers=HEADERS, timeout=20.0, follow_redirects=True) as client:
        for keywords, location_query in search_pairs:
            if progress_cb:
                progress_cb(f"LinkedIn: searching '{keywords}' in {location_query}...")
            for page in range(max_pages_per_search):
                params = {
                    "keywords": keywords,
                    "location": location_query,
                    "start": page * 25,
                    "f_TPR": "r2592000",  # posted within past 30 days
                }
                resp = _get_with_retry(client, SEARCH_URL, params=params)
                if not resp:
                    logger.warning("LinkedIn search failed for keywords='%s' loc='%s'", keywords, location_query)
                    break

                soup = BeautifulSoup(resp.text, "lxml")
                cards = soup.select("div.base-card, div.job-search-card")
                if not cards:
                    break

                for card in cards:
                    title_el = card.select_one("h3.base-search-card__title")
                    company_el = card.select_one("h4.base-search-card__subtitle")
                    loc_el = card.select_one("span.job-search-card__location")
                    sal_el = card.select_one("span.job-search-card__salary-info")
                    time_el = card.select_one("time")
                    link_el = card.select_one("a.base-card__full-link")

                    title = title_el.get_text(" ", strip=True) if title_el else ""
                    company = company_el.get_text(" ", strip=True) if company_el else ""
                    location = loc_el.get_text(" ", strip=True) if loc_el else ""
                    href = link_el.get("href", "") if link_el else ""
                    job_id = _extract_job_id(card, href)
                    if not job_id or not title:
                        continue

                    # Strict California check & region assignment
                    region = classify_california_region(location, company)
                    if region is None:
                        continue

                    # Title relevance check before spending detail requests
                    topics, score = classify_topics(title=title, query_hint=keywords)
                    if not topics or score < 6:
                        continue

                    sal_raw = sal_el.get_text(" ", strip=True) if sal_el else ""
                    comp_disp, sal_min, sal_max = parse_compensation(sal_raw)
                    posted_date = (time_el.get("datetime") or "").strip() if time_el else ""

                    if job_id in seen_ids:
                        existing = seen_ids[job_id]
                        existing.topics = list(dict.fromkeys(existing.topics + topics))
                        existing.relevance_score = max(existing.relevance_score, score)
                        continue

                    seen_ids[job_id] = JobPosting(
                        source="linkedin",
                        external_id=job_id,
                        title=title,
                        organization=company or "Confidential",
                        location_raw=location or "California",
                        region=region,
                        url=_clean_linkedin_url(href, job_id),
                        compensation_raw=sal_raw,
                        compensation_display=comp_disp,
                        salary_min_annual=sal_min,
                        salary_max_annual=sal_max,
                        topics=topics,
                        posted_date=posted_date,
                        relevance_score=score,
                    )

                time.sleep(delay_seconds)

        # Fetch detail pages to extract California pay-transparency compensation & descriptions
        candidates = sorted(
            seen_ids.values(),
            key=lambda j: (0 if j.salary_min_annual is None else 1, -j.relevance_score),
        )
        enriched = 0
        for job in candidates:
            if enriched >= enrich_details_limit:
                break
            if progress_cb and enriched % 8 == 0:
                progress_cb(f"LinkedIn: enriching compensation & details ({enriched + 1}/{min(len(candidates), enrich_details_limit)})...")
            _enrich_linkedin_detail(client, job)
            enriched += 1
            time.sleep(0.9)

    results = sorted(seen_ids.values(), key=lambda j: (-j.relevance_score, j.title))
    logger.info("LinkedIn crawl complete: %d relevant California postings", len(results))
    return results

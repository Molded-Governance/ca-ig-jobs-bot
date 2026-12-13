"""Crawler for Google Jobs postings in California via sanctioned search APIs.

Direct scraping of google.com/search?ibp=htl;jobs is gated by anti-bot JS checks.
This crawler uses either:
  1. SerpApi (`SERPAPI_API_KEY`) — engine=google_jobs (free tier: 100 searches/mo)
  2. RapidAPI JSearch (`JSEARCH_API_KEY` or `RAPIDAPI_KEY`) — Google for Jobs API
     (free tier: 200 requests/mo)

If neither API key is configured, the crawler skips gracefully without affecting
GovernmentJobs.com or LinkedIn crawls.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import time
from typing import Any, Callable, Optional

import httpx

from bot.classifier import classify_topics
from bot.models import JobPosting, extract_compensation_from_description, parse_compensation
from bot.regions import classify_california_region

logger = logging.getLogger(__name__)

SERPAPI_URL = "https://serpapi.com/search.json"
JSEARCH_URL = "https://jsearch.p.rapidapi.com/search"

# Compact query set designed to fit comfortably inside free monthly API quotas
# when running on a weekly cadence (~7 queries x 4 weeks = 28 requests/month).
DEFAULT_QUERIES: list[str] = [
    "information governance",
    "records management",
    "document control",
    "data governance",
    "ai governance",
    "data privacy",
    "data risk",
]


def _make_external_id(raw_id: str, title: str, company: str, location: str) -> str:
    if raw_id:
        return hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:24]
    key = f"{title.lower().strip()}|{company.lower().strip()}|{location.lower().strip()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def _pick_serpapi_url(item: dict[str, Any]) -> str:
    apply_opts = item.get("apply_options") or []
    if isinstance(apply_opts, list):
        for opt in apply_opts:
            if isinstance(opt, dict) and opt.get("link"):
                return str(opt["link"])
    if item.get("share_link"):
        return str(item["share_link"])
    if item.get("related_links"):
        first = item["related_links"][0]
        if isinstance(first, dict) and first.get("link"):
            return str(first["link"])
    return "https://www.google.com/search?ibp=htl;jobs"


def _parse_serpapi_job(item: dict[str, Any], query: str, source_name: str = "google_jobs") -> Optional[JobPosting]:
    title = (item.get("title") or "").strip()
    company = (item.get("company_name") or "").strip()
    location = (item.get("location") or "").strip()
    description = re.sub(r"\s+", " ", (item.get("description") or "")).strip()

    if not title:
        return None

    region = classify_california_region(location, company)
    if region is None:
        return None

    topics, score = classify_topics(title=title, description=description[:1500], query_hint=query)
    if not topics or score < 6:
        return None

    ext = item.get("detected_extensions") or {}
    salary_raw = str(ext.get("salary") or "").strip()
    comp_disp, sal_min, sal_max = parse_compensation(salary_raw)
    if sal_min is None and description:
        comp_disp, sal_min, sal_max = extract_compensation_from_description(description)
        if sal_min is not None and not salary_raw:
            salary_raw = comp_disp

    posted_date = str(ext.get("posted_at") or "").strip()
    job_type = str(ext.get("schedule_type") or "").strip()
    via = str(item.get("via") or "").strip()

    snippet = description[:650]
    if via and snippet and via.lower() not in snippet.lower():
        snippet = f"Listed {via}. {snippet}"[:650]

    url = _pick_serpapi_url(item)
    ext_id = _make_external_id(str(item.get("job_id") or ""), title, company, location)

    return JobPosting(
        source=source_name,
        external_id=ext_id,
        title=title,
        organization=company or "Confidential",
        location_raw=location or "California",
        region=region,
        url=url,
        compensation_raw=salary_raw,
        compensation_display=comp_disp,
        salary_min_annual=sal_min,
        salary_max_annual=sal_max,
        topics=topics,
        job_type=job_type,
        posted_date=posted_date,
        description_snippet=snippet,
        relevance_score=score,
    )


def _format_jsearch_salary(item: dict[str, Any], description: str) -> tuple[str, str, Optional[int], Optional[int]]:
    min_s = item.get("job_min_salary")
    max_s = item.get("job_max_salary")
    period = (item.get("job_salary_period") or "").strip()

    if min_s is not None or max_s is not None:
        lo = min_s if min_s is not None else max_s
        hi = max_s if max_s is not None else min_s
        raw = f"${lo} - ${hi} {period}".strip() if lo != hi else f"${lo} {period}".strip()
        disp, ann_lo, ann_hi = parse_compensation(raw)
        if ann_lo is not None:
            return raw, disp, ann_lo, ann_hi

    if description:
        disp, ann_lo, ann_hi = extract_compensation_from_description(description)
        if ann_lo is not None:
            return disp, disp, ann_lo, ann_hi

    return "", "Not disclosed", None, None


def _parse_jsearch_job(item: dict[str, Any], query: str, source_name: str = "google_jobs") -> Optional[JobPosting]:
    title = (item.get("job_title") or "").strip()
    company = (item.get("employer_name") or "").strip()
    city = (item.get("job_city") or "").strip()
    state = (item.get("job_state") or "").strip()
    location = ", ".join(p for p in (city, state) if p) or (item.get("job_location") or "").strip()
    description = re.sub(r"\s+", " ", (item.get("job_description") or "")).strip()

    if not title:
        return None

    region = classify_california_region(location, company)
    if region is None:
        return None

    topics, score = classify_topics(title=title, description=description[:1500], query_hint=query)
    if not topics or score < 6:
        return None

    sal_raw, comp_disp, sal_min, sal_max = _format_jsearch_salary(item, description)
    posted_raw = str(item.get("job_posted_at_datetime_utc") or "")
    posted_date = posted_raw[:10] if len(posted_raw) >= 10 else ""
    job_type = str(item.get("job_employment_type") or "").replace("_", " ").title()
    url = str(item.get("job_apply_link") or item.get("job_google_link") or "https://www.google.com/search?ibp=htl;jobs")
    ext_id = _make_external_id(str(item.get("job_id") or ""), title, company, location)

    return JobPosting(
        source=source_name,
        external_id=ext_id,
        title=title,
        organization=company or "Confidential",
        location_raw=location or "California",
        region=region,
        url=url,
        compensation_raw=sal_raw,
        compensation_display=comp_disp,
        salary_min_annual=sal_min,
        salary_max_annual=sal_max,
        topics=topics,
        job_type=job_type,
        posted_date=posted_date,
        description_snippet=description[:650],
        relevance_score=score,
    )


def is_google_jobs_configured() -> bool:
    return bool(
        os.environ.get("SERPAPI_API_KEY", "").strip()
        or os.environ.get("JSEARCH_API_KEY", "").strip()
        or os.environ.get("RAPIDAPI_KEY", "").strip()
    )


def crawl_google_jobs(
    queries: Optional[list[str]] = None,
    delay_seconds: float = 0.5,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> list[JobPosting]:
    """Crawl Google Jobs for California governance & records postings via SerpApi or JSearch."""
    serpapi_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    jsearch_key = (os.environ.get("JSEARCH_API_KEY") or os.environ.get("RAPIDAPI_KEY") or "").strip()

    if not serpapi_key and not jsearch_key:
        logger.info("Google Jobs crawler skipped: set SERPAPI_API_KEY or JSEARCH_API_KEY to enable.")
        return []

    search_queries = queries or DEFAULT_QUERIES
    seen_ids: dict[str, JobPosting] = {}

    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        for query in search_queries:
            if progress_cb:
                progress_cb(f"Google Jobs: searching '{query}' in California...")

            if serpapi_key:
                try:
                    resp = client.get(
                        SERPAPI_URL,
                        params={
                            "engine": "google_jobs",
                            "q": f"{query} California",
                            "location": "California, United States",
                            "hl": "en",
                            "gl": "us",
                            "chips": "date_posted:month",
                            "api_key": serpapi_key,
                        },
                    )
                    if resp.status_code != 200:
                        logger.warning("SerpApi Google Jobs HTTP %s for query=%s", resp.status_code, query)
                        continue
                    payload = resp.json()
                    for item in payload.get("jobs_results") or []:
                        job = _parse_serpapi_job(item, query=query, source_name="google_jobs")
                        if not job:
                            continue
                        if job.external_id in seen_ids:
                            existing = seen_ids[job.external_id]
                            existing.topics = list(dict.fromkeys(existing.topics + job.topics))
                            existing.relevance_score = max(existing.relevance_score, job.relevance_score)
                        else:
                            seen_ids[job.external_id] = job
                except Exception as exc:
                    logger.warning("SerpApi Google Jobs error for query=%s: %s", query, exc)
            else:
                try:
                    resp = client.get(
                        JSEARCH_URL,
                        headers={
                            "X-RapidAPI-Key": jsearch_key,
                            "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
                        },
                        params={
                            "query": f"{query} in California",
                            "page": "1",
                            "num_pages": "1",
                            "date_posted": "month",
                        },
                    )
                    if resp.status_code != 200:
                        logger.warning("JSearch Google Jobs HTTP %s for query=%s", resp.status_code, query)
                        continue
                    payload = resp.json()
                    for item in payload.get("data") or []:
                        job = _parse_jsearch_job(item, query=query, source_name="google_jobs")
                        if not job:
                            continue
                        if job.external_id in seen_ids:
                            existing = seen_ids[job.external_id]
                            existing.topics = list(dict.fromkeys(existing.topics + job.topics))
                            existing.relevance_score = max(existing.relevance_score, job.relevance_score)
                        else:
                            seen_ids[job.external_id] = job
                except Exception as exc:
                    logger.warning("JSearch Google Jobs error for query=%s: %s", query, exc)

            time.sleep(delay_seconds)

    results = sorted(seen_ids.values(), key=lambda j: (-j.relevance_score, j.title))
    logger.info("Google Jobs crawl complete: %d relevant California postings", len(results))
    return results

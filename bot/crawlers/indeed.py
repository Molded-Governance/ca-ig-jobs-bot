"""Crawler for Indeed job postings in California via sanctioned APIs.

Direct scraping of indeed.com/jobs and indeed.com/rss is gated by Cloudflare
anti-bot challenges (HTTP 403). This crawler fetches California Indeed postings
via sanctioned API providers:
  1. RapidAPI JSearch (`JSEARCH_API_KEY` or `RAPIDAPI_KEY`) — filters results to
     Indeed listings (`job_publisher == "Indeed"` or indeed.com apply links).
  2. SerpApi (`SERPAPI_API_KEY`) — queries Google Jobs (`engine=google_jobs`) and
     extracts Indeed-sourced listings (`via Indeed` / `indeed.com` apply links).

If no API key is configured, the crawler skips gracefully without affecting
GovernmentJobs.com or LinkedIn crawls.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable, Optional

import httpx

from bot.crawlers.google_jobs import (
    DEFAULT_QUERIES,
    JSEARCH_URL,
    SERPAPI_URL,
    _parse_jsearch_job,
    _parse_serpapi_job,
)
from bot.models import JobPosting

logger = logging.getLogger(__name__)


def _extract_indeed_link_serpapi(item: dict[str, Any]) -> Optional[str]:
    """Return the Indeed apply URL if this SerpApi Google Jobs item is sourced via Indeed."""
    apply_opts = item.get("apply_options") or []
    if isinstance(apply_opts, list):
        for opt in apply_opts:
            if not isinstance(opt, dict):
                continue
            link = str(opt.get("link") or "")
            title = str(opt.get("title") or "").lower()
            if "indeed.com" in link.lower() or "indeed" in title:
                return link or None

    via = str(item.get("via") or "").lower()
    if "indeed" in via:
        share = str(item.get("share_link") or "")
        return share or "https://www.indeed.com"
    return None


def _is_indeed_jsearch(item: dict[str, Any]) -> bool:
    publisher = str(item.get("job_publisher") or "").lower()
    apply_link = str(item.get("job_apply_link") or "").lower()
    if "indeed" in publisher or "indeed.com" in apply_link:
        return True
    for opt in item.get("apply_options") or []:
        if isinstance(opt, dict):
            if "indeed" in str(opt.get("publisher") or "").lower():
                return True
            if "indeed.com" in str(opt.get("apply_link") or "").lower():
                return True
    return False


def _extract_indeed_link_jsearch(item: dict[str, Any]) -> str:
    apply_link = str(item.get("job_apply_link") or "")
    if "indeed.com" in apply_link.lower():
        return apply_link
    for opt in item.get("apply_options") or []:
        if isinstance(opt, dict):
            link = str(opt.get("apply_link") or "")
            if "indeed.com" in link.lower() or "indeed" in str(opt.get("publisher") or "").lower():
                if link:
                    return link
    return apply_link or str(item.get("job_google_link") or "https://www.indeed.com")


def is_indeed_configured() -> bool:
    return bool(
        os.environ.get("JSEARCH_API_KEY", "").strip()
        or os.environ.get("RAPIDAPI_KEY", "").strip()
        or os.environ.get("SERPAPI_API_KEY", "").strip()
    )


def crawl_indeed(
    queries: Optional[list[str]] = None,
    delay_seconds: float = 0.5,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> list[JobPosting]:
    """Crawl Indeed California governance & records postings via JSearch or SerpApi."""
    jsearch_key = (os.environ.get("JSEARCH_API_KEY") or os.environ.get("RAPIDAPI_KEY") or "").strip()
    serpapi_key = os.environ.get("SERPAPI_API_KEY", "").strip()

    if not jsearch_key and not serpapi_key:
        logger.info("Indeed crawler skipped: set SERPAPI_API_KEY or JSEARCH_API_KEY to enable.")
        return []

    search_queries = queries or DEFAULT_QUERIES
    seen_ids: dict[str, JobPosting] = {}

    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        for query in search_queries:
            if progress_cb:
                progress_cb(f"Indeed: searching '{query}' in California...")

            if jsearch_key:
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
                        logger.warning("JSearch Indeed HTTP %s for query=%s", resp.status_code, query)
                        continue
                    for item in resp.json().get("data") or []:
                        if not _is_indeed_jsearch(item):
                            continue
                        job = _parse_jsearch_job(item, query=query, source_name="indeed")
                        if not job:
                            continue
                        job.url = _extract_indeed_link_jsearch(item)
                        if job.external_id in seen_ids:
                            existing = seen_ids[job.external_id]
                            existing.topics = list(dict.fromkeys(existing.topics + job.topics))
                            existing.relevance_score = max(existing.relevance_score, job.relevance_score)
                        else:
                            seen_ids[job.external_id] = job
                except Exception as exc:
                    logger.warning("JSearch Indeed error for query=%s: %s", query, exc)
            else:
                try:
                    resp = client.get(
                        SERPAPI_URL,
                        params={
                            "engine": "google_jobs",
                            "q": f"{query} California site:indeed.com",
                            "location": "California, United States",
                            "hl": "en",
                            "gl": "us",
                            "chips": "date_posted:month",
                            "api_key": serpapi_key,
                        },
                    )
                    if resp.status_code != 200:
                        logger.warning("SerpApi Indeed HTTP %s for query=%s", resp.status_code, query)
                        continue
                    for item in resp.json().get("jobs_results") or []:
                        indeed_url = _extract_indeed_link_serpapi(item)
                        if not indeed_url:
                            continue
                        job = _parse_serpapi_job(item, query=query, source_name="indeed")
                        if not job:
                            continue
                        job.url = indeed_url
                        if job.external_id in seen_ids:
                            existing = seen_ids[job.external_id]
                            existing.topics = list(dict.fromkeys(existing.topics + job.topics))
                            existing.relevance_score = max(existing.relevance_score, job.relevance_score)
                        else:
                            seen_ids[job.external_id] = job
                except Exception as exc:
                    logger.warning("SerpApi Indeed error for query=%s: %s", query, exc)

            time.sleep(delay_seconds)

    results = sorted(seen_ids.values(), key=lambda j: (-j.relevance_score, j.title))
    logger.info("Indeed crawl complete: %d relevant California postings", len(results))
    return results

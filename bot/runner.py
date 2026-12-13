"""Crawl orchestration across GovernmentJobs.com, LinkedIn, Google Jobs, and Indeed."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from bot.crawlers.google_jobs import crawl_google_jobs, is_google_jobs_configured
from bot.crawlers.governmentjobs import crawl_governmentjobs
from bot.crawlers.indeed import crawl_indeed, is_indeed_configured
from bot.crawlers.linkedin import crawl_linkedin
from bot.db import finish_crawl_run, init_db, start_crawl_run, upsert_source_jobs

logger = logging.getLogger(__name__)

_crawl_lock = threading.Lock()
_crawl_state: dict[str, Any] = {
    "is_running": False,
    "message": "Idle",
    "started_at": None,
    "last_completed_at": None,
    "last_error": "",
}


def get_crawl_state() -> dict[str, Any]:
    return dict(_crawl_state)


def run_full_crawl(
    trigger_type: str = "manual",
    db_path: Optional[Path] = None,
    govjobs_pages: int = 2,
    linkedin_pages: int = 1,
    govjobs_detail_limit: int = 20,
    linkedin_detail_limit: int = 35,
) -> dict[str, Any]:
    """Execute a full California crawl across all enabled job sources."""
    if not _crawl_lock.acquire(blocking=False):
        return {"started": False, "message": "A crawl is already in progress."}

    init_db(db_path)
    run_id = start_crawl_run(trigger_type=trigger_type, db_path=db_path)

    _crawl_state["is_running"] = True
    _crawl_state["started_at"] = datetime.now(timezone.utc).isoformat()
    _crawl_state["message"] = "Starting California job crawl..."
    _crawl_state["last_error"] = ""

    def _progress(msg: str) -> None:
        _crawl_state["message"] = msg
        logger.info("[crawl] %s", msg)

    gov_count = 0
    li_count = 0
    gj_count = 0
    indeed_count = 0
    errors: list[str] = []

    try:
        try:
            gov_jobs = crawl_governmentjobs(
                max_pages_per_query=govjobs_pages,
                fetch_details_limit=govjobs_detail_limit,
                progress_cb=_progress,
            )
            gov_count = upsert_source_jobs("governmentjobs", gov_jobs, db_path=db_path)
        except Exception as exc:
            logger.exception("GovernmentJobs crawler error")
            errors.append(f"GovernmentJobs: {exc}")

        try:
            li_jobs = crawl_linkedin(
                max_pages_per_search=linkedin_pages,
                enrich_details_limit=linkedin_detail_limit,
                progress_cb=_progress,
            )
            li_count = upsert_source_jobs("linkedin", li_jobs, db_path=db_path)
        except Exception as exc:
            logger.exception("LinkedIn crawler error")
            errors.append(f"LinkedIn: {exc}")

        if is_google_jobs_configured():
            try:
                gj_jobs = crawl_google_jobs(progress_cb=_progress)
                gj_count = upsert_source_jobs("google_jobs", gj_jobs, db_path=db_path)
            except Exception as exc:
                logger.exception("Google Jobs crawler error")
                errors.append(f"Google Jobs: {exc}")
        else:
            logger.info("Google Jobs skipped (SERPAPI_API_KEY / JSEARCH_API_KEY not set)")

        if is_indeed_configured():
            try:
                indeed_jobs = crawl_indeed(progress_cb=_progress)
                indeed_count = upsert_source_jobs("indeed", indeed_jobs, db_path=db_path)
            except Exception as exc:
                logger.exception("Indeed crawler error")
                errors.append(f"Indeed: {exc}")
        else:
            logger.info("Indeed skipped (SERPAPI_API_KEY / JSEARCH_API_KEY not set)")

        total_found = gov_count + li_count + gj_count + indeed_count
        status = "success" if not errors else ("partial" if total_found > 0 else "failed")
        err_msg = "; ".join(errors)
        finish_crawl_run(
            run_id=run_id,
            status=status,
            govjobs_count=gov_count,
            linkedin_count=li_count,
            google_jobs_count=gj_count,
            indeed_count=indeed_count,
            error_message=err_msg,
            db_path=db_path,
        )
        _crawl_state["last_completed_at"] = datetime.now(timezone.utc).isoformat()
        _crawl_state["last_error"] = err_msg
        _crawl_state["message"] = (
            f"Completed: {gov_count} GovernmentJobs + {li_count} LinkedIn + "
            f"{gj_count} Google Jobs + {indeed_count} Indeed"
        )
        return {
            "started": True,
            "run_id": run_id,
            "status": status,
            "govjobs_count": gov_count,
            "linkedin_count": li_count,
            "google_jobs_count": gj_count,
            "indeed_count": indeed_count,
            "error": err_msg,
        }
    finally:
        _crawl_state["is_running"] = False
        _crawl_lock.release()

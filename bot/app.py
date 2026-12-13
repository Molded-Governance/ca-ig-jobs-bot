"""FastAPI backend serving the California IG & Records Job Board and weekly scheduler."""

from __future__ import annotations

import csv
import io
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from bot.db import get_summary, init_db, query_jobs
from bot.runner import get_crawl_state, run_full_crawl
from bot.scheduler import get_schedule_info, start_scheduler, stop_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


import os


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    start_scheduler()
    # On fresh cloud deploys (e.g. Render) with an empty DB, kick off an initial crawl automatically
    if (
        os.environ.get("AUTO_CRAWL_ON_EMPTY", "1") == "1"
        and "PYTEST_CURRENT_TEST" not in os.environ
        and get_summary()["total_jobs"] == 0
    ):
        logger.info("Empty database detected on startup; launching initial background crawl...")
        threading.Thread(
            target=run_full_crawl,
            kwargs={"trigger_type": "startup"},
            daemon=True,
        ).start()
    yield
    stop_scheduler()


app = FastAPI(
    title="California Records & Information Governance Job Tracker",
    description=(
        "Weekly crawler & searchable UI for California jobs in Records Management, "
        "Information Governance, Privacy, AI Governance, Data Governance, and Data Risk."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "schedule": get_schedule_info()}


@app.get("/api/summary")
def api_summary() -> dict:
    summary = get_summary()
    summary["schedule"] = get_schedule_info()
    summary["crawl_state"] = get_crawl_state()
    return summary


SOURCE_LABELS = {
    "governmentjobs": "GovernmentJobs.com",
    "linkedin": "LinkedIn",
    "google_jobs": "Google Jobs",
    "indeed": "Indeed",
}


@app.get("/api/jobs")
def api_jobs(
    region: Optional[str] = Query(default=None, description="California region filter"),
    topic: Optional[str] = Query(default=None, description="Governance topic filter"),
    source: Optional[str] = Query(default=None, description="governmentjobs | linkedin | google_jobs | indeed"),
    search: Optional[str] = Query(default=None, description="Keyword search"),
    has_compensation: bool = Query(default=False, description="Only jobs with disclosed pay"),
    min_salary: Optional[int] = Query(default=None, ge=0, description="Minimum annual salary (USD)"),
    max_salary: Optional[int] = Query(default=None, ge=0, description="Maximum annual salary (USD)"),
    sort: str = Query(default="relevance", description="Sort order"),
) -> dict:
    jobs = query_jobs(
        region=region,
        topic=topic,
        source=source,
        search=search,
        has_compensation=has_compensation,
        min_salary=min_salary,
        max_salary=max_salary,
        sort=sort,
    )
    return {"count": len(jobs), "jobs": jobs}


@app.get("/api/jobs/export.csv")
def api_export_csv(
    region: Optional[str] = Query(default=None),
    topic: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    has_compensation: bool = Query(default=False),
    min_salary: Optional[int] = Query(default=None, ge=0),
    max_salary: Optional[int] = Query(default=None, ge=0),
    sort: str = Query(default="relevance"),
) -> StreamingResponse:
    jobs = query_jobs(
        region=region,
        topic=topic,
        source=source,
        search=search,
        has_compensation=has_compensation,
        min_salary=min_salary,
        max_salary=max_salary,
        sort=sort,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Title",
            "Organization",
            "Location",
            "California Region",
            "Compensation",
            "Topics",
            "Source",
            "Posted Date",
            "URL",
        ]
    )
    for j in jobs:
        writer.writerow(
            [
                j["title"],
                j["organization"],
                j["location_raw"],
                j["region"],
                j["compensation_display"],
                "; ".join(j["topics"]),
                SOURCE_LABELS.get(j["source"], j["source"]),
                j["posted_date"] or j["last_seen_at"][:10],
                j["url"],
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="california_ig_jobs.csv"'},
    )


@app.post("/api/crawl")
def api_trigger_crawl() -> JSONResponse:
    state = get_crawl_state()
    if state["is_running"]:
        return JSONResponse(
            status_code=202,
            content={"started": False, "message": "A crawl is already running.", "crawl_state": state},
        )

    thread = threading.Thread(
        target=run_full_crawl,
        kwargs={"trigger_type": "manual"},
        daemon=True,
    )
    thread.start()
    return JSONResponse(
        status_code=202,
        content={
            "started": True,
            "message": "Refresh started across enabled California job sources.",
            "crawl_state": get_crawl_state(),
        },
    )


@app.get("/api/crawl/status")
def api_crawl_status() -> dict:
    return {
        "crawl_state": get_crawl_state(),
        "schedule": get_schedule_info(),
        "summary": get_summary(),
    }

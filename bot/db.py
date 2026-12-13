"""SQLite persistence layer for job postings and weekly crawl history."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from bot.models import JobPosting
from bot.regions import REGIONS, STATEWIDE_REGION
from bot.classifier import TOPICS

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "jobs.db"


def get_db_path() -> Path:
    env_path = os.environ.get("DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    """Create database schema if it does not already exist."""
    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                external_id TEXT NOT NULL,
                title TEXT NOT NULL,
                organization TEXT NOT NULL,
                location_raw TEXT NOT NULL,
                region TEXT NOT NULL,
                url TEXT NOT NULL,
                compensation_raw TEXT NOT NULL DEFAULT '',
                compensation_display TEXT NOT NULL DEFAULT 'Not disclosed',
                salary_min_annual INTEGER,
                salary_max_annual INTEGER,
                topics_json TEXT NOT NULL DEFAULT '[]',
                job_type TEXT NOT NULL DEFAULT '',
                posted_date TEXT NOT NULL DEFAULT '',
                closing_date TEXT NOT NULL DEFAULT '',
                description_snippet TEXT NOT NULL DEFAULT '',
                relevance_score INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                UNIQUE(source, external_id)
            );

            CREATE INDEX IF NOT EXISTS idx_jobs_active_region ON jobs(is_active, region);
            CREATE INDEX IF NOT EXISTS idx_jobs_active_source ON jobs(is_active, source);
            CREATE INDEX IF NOT EXISTS idx_jobs_salary ON jobs(salary_max_annual DESC);

            CREATE TABLE IF NOT EXISTS crawl_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trigger_type TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                govjobs_count INTEGER NOT NULL DEFAULT 0,
                linkedin_count INTEGER NOT NULL DEFAULT 0,
                google_jobs_count INTEGER NOT NULL DEFAULT 0,
                indeed_count INTEGER NOT NULL DEFAULT 0,
                total_active INTEGER NOT NULL DEFAULT 0,
                error_message TEXT NOT NULL DEFAULT ''
            );
            """
        )
        # Idempotent migration for existing SQLite databases
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(crawl_runs)").fetchall()}
        if "google_jobs_count" not in cols:
            conn.execute("ALTER TABLE crawl_runs ADD COLUMN google_jobs_count INTEGER NOT NULL DEFAULT 0")
        if "indeed_count" not in cols:
            conn.execute("ALTER TABLE crawl_runs ADD COLUMN indeed_count INTEGER NOT NULL DEFAULT 0")


def start_crawl_run(trigger_type: str = "manual", db_path: Optional[Path] = None) -> int:
    with connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO crawl_runs (trigger_type, status, started_at) VALUES (?, 'running', ?)",
            (trigger_type, _utc_now()),
        )
        return int(cur.lastrowid)


def finish_crawl_run(
    run_id: int,
    status: str,
    govjobs_count: int = 0,
    linkedin_count: int = 0,
    google_jobs_count: int = 0,
    indeed_count: int = 0,
    error_message: str = "",
    db_path: Optional[Path] = None,
) -> None:
    with connect(db_path) as conn:
        total_active = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_active = 1").fetchone()[0]
        conn.execute(
            """
            UPDATE crawl_runs
            SET status = ?, finished_at = ?, govjobs_count = ?, linkedin_count = ?,
                google_jobs_count = ?, indeed_count = ?,
                total_active = ?, error_message = ?
            WHERE id = ?
            """,
            (
                status,
                _utc_now(),
                govjobs_count,
                linkedin_count,
                google_jobs_count,
                indeed_count,
                total_active,
                error_message,
                run_id,
            ),
        )


def upsert_source_jobs(source: str, postings: list[JobPosting], db_path: Optional[Path] = None) -> int:
    """Upsert all postings for a source and archive listings missing from a successful crawl."""
    if not postings:
        return 0

    now = _utc_now()
    seen_external_ids: list[str] = []

    with connect(db_path) as conn:
        for job in postings:
            seen_external_ids.append(job.external_id)
            conn.execute(
                """
                INSERT INTO jobs (
                    source, external_id, title, organization, location_raw, region, url,
                    compensation_raw, compensation_display, salary_min_annual, salary_max_annual,
                    topics_json, job_type, posted_date, closing_date, description_snippet,
                    relevance_score, is_active, first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(source, external_id) DO UPDATE SET
                    title = excluded.title,
                    organization = excluded.organization,
                    location_raw = excluded.location_raw,
                    region = excluded.region,
                    url = excluded.url,
                    compensation_raw = CASE
                        WHEN excluded.salary_min_annual IS NOT NULL THEN excluded.compensation_raw
                        ELSE jobs.compensation_raw
                    END,
                    compensation_display = CASE
                        WHEN excluded.salary_min_annual IS NOT NULL THEN excluded.compensation_display
                        ELSE jobs.compensation_display
                    END,
                    salary_min_annual = COALESCE(excluded.salary_min_annual, jobs.salary_min_annual),
                    salary_max_annual = COALESCE(excluded.salary_max_annual, jobs.salary_max_annual),
                    topics_json = excluded.topics_json,
                    job_type = CASE WHEN excluded.job_type != '' THEN excluded.job_type ELSE jobs.job_type END,
                    posted_date = CASE WHEN excluded.posted_date != '' THEN excluded.posted_date ELSE jobs.posted_date END,
                    closing_date = CASE WHEN excluded.closing_date != '' THEN excluded.closing_date ELSE jobs.closing_date END,
                    description_snippet = CASE
                        WHEN LENGTH(excluded.description_snippet) > LENGTH(jobs.description_snippet)
                        THEN excluded.description_snippet
                        ELSE jobs.description_snippet
                    END,
                    relevance_score = excluded.relevance_score,
                    is_active = 1,
                    last_seen_at = excluded.last_seen_at
                """,
                (
                    job.source,
                    job.external_id,
                    job.title,
                    job.organization,
                    job.location_raw,
                    job.region,
                    job.url,
                    job.compensation_raw,
                    job.compensation_display,
                    job.salary_min_annual,
                    job.salary_max_annual,
                    json.dumps(job.topics),
                    job.job_type,
                    job.posted_date,
                    job.closing_date,
                    job.description_snippet,
                    job.relevance_score,
                    now,
                    now,
                ),
            )

        # Mark jobs from this source that were not present in the latest crawl as inactive
        placeholders = ",".join("?" for _ in seen_external_ids)
        conn.execute(
            f"UPDATE jobs SET is_active = 0 WHERE source = ? AND external_id NOT IN ({placeholders})",
            [source, *seen_external_ids],
        )

    return len(seen_external_ids)


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["topics"] = json.loads(d.pop("topics_json", "[]") or "[]")
    return d


def query_jobs(
    region: Optional[str] = None,
    topic: Optional[str] = None,
    source: Optional[str] = None,
    search: Optional[str] = None,
    has_compensation: bool = False,
    min_salary: Optional[int] = None,
    max_salary: Optional[int] = None,
    sort: str = "relevance",
    db_path: Optional[Path] = None,
) -> list[dict[str, Any]]:
    """Query active California job postings with filters and sorting."""
    clauses = ["is_active = 1"]
    params: list[Any] = []

    if region and region.lower() != "all":
        clauses.append("region = ?")
        params.append(region)

    if source and source.lower() != "all":
        clauses.append("source = ?")
        params.append(source.lower())

    eff_min = int(min_salary) if (min_salary is not None and min_salary > 0) else None
    eff_max = int(max_salary) if (max_salary is not None and max_salary > 0) else None
    if eff_min is not None and eff_max is not None and eff_min > eff_max:
        eff_min, eff_max = eff_max, eff_min

    if has_compensation or eff_min is not None or eff_max is not None:
        clauses.append("(salary_min_annual IS NOT NULL OR salary_max_annual IS NOT NULL)")

    # Include any job whose salary interval [job_lo, job_hi] overlaps [eff_min, eff_max]
    # at any point: job_hi >= eff_min AND job_lo <= eff_max.
    if eff_min is not None:
        clauses.append(
            "MAX(COALESCE(salary_min_annual, salary_max_annual), COALESCE(salary_max_annual, salary_min_annual)) >= ?"
        )
        params.append(eff_min)

    if eff_max is not None:
        clauses.append(
            "MIN(COALESCE(salary_min_annual, salary_max_annual), COALESCE(salary_max_annual, salary_min_annual)) <= ?"
        )
        params.append(eff_max)

    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append(
            "(title LIKE ? OR organization LIKE ? OR location_raw LIKE ? OR description_snippet LIKE ?)"
        )
        params.extend([q, q, q, q])

    order_map = {
        "compensation_desc": "COALESCE(salary_max_annual, salary_min_annual, 0) DESC, relevance_score DESC, title ASC",
        "compensation_asc": "CASE WHEN salary_min_annual IS NULL THEN 1 ELSE 0 END ASC, salary_min_annual ASC, title ASC",
        "newest": "CASE WHEN posted_date != '' THEN posted_date ELSE last_seen_at END DESC, relevance_score DESC",
        "title": "LOWER(title) ASC",
        "relevance": "relevance_score DESC, COALESCE(salary_max_annual, 0) DESC, last_seen_at DESC",
    }
    order_by = order_map.get(sort, order_map["relevance"])

    sql = f"SELECT * FROM jobs WHERE {' AND '.join(clauses)} ORDER BY {order_by}"
    with connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()

    results = [_row_to_dict(r) for r in rows]

    if topic and topic.lower() != "all":
        t_low = topic.lower()
        results = [j for j in results if any(t.lower() == t_low for t in j["topics"])]

    return results


def get_summary(db_path: Optional[Path] = None) -> dict[str, Any]:
    """Return aggregate counts by region, topic, source, salary bounds, and latest crawl metadata."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT source, region, topics_json, salary_min_annual, salary_max_annual FROM jobs WHERE is_active = 1"
        ).fetchall()
        last_run = conn.execute(
            "SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        recent_runs = conn.execute(
            "SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 8"
        ).fetchall()

    region_counts: dict[str, int] = {r: 0 for r in REGIONS}
    statewide_count = 0
    topic_counts: dict[str, int] = {t: 0 for t in TOPICS}
    source_counts: dict[str, int] = {
        "governmentjobs": 0,
        "linkedin": 0,
        "google_jobs": 0,
        "indeed": 0,
    }
    with_comp = 0
    salary_lows: list[int] = []
    salary_highs: list[int] = []

    for row in rows:
        reg = row["region"]
        if reg in region_counts:
            region_counts[reg] += 1
        elif reg == STATEWIDE_REGION:
            statewide_count += 1

        src = row["source"]
        if src in source_counts:
            source_counts[src] += 1

        if row["salary_min_annual"] is not None:
            with_comp += 1
            salary_lows.append(int(row["salary_min_annual"]))
            salary_highs.append(int(row["salary_max_annual"] or row["salary_min_annual"]))

        for t in json.loads(row["topics_json"] or "[]"):
            if t in topic_counts:
                topic_counts[t] += 1

    bounds_min = 30000
    bounds_max = 400000
    if salary_lows and salary_highs:
        raw_min = min(salary_lows)
        raw_max = max(salary_highs)
        bounds_min = max(20000, (raw_min // 10000) * 10000)
        bounds_max = max(bounds_min + 50000, ((raw_max + 9999) // 10000) * 10000)

    from bot.crawlers.google_jobs import is_google_jobs_configured
    from bot.crawlers.indeed import is_indeed_configured

    return {
        "total_jobs": len(rows),
        "with_compensation": with_comp,
        "salary_bounds": {"min": bounds_min, "max": bounds_max},
        "regions": REGIONS,
        "statewide_region": STATEWIDE_REGION,
        "region_counts": region_counts,
        "statewide_count": statewide_count,
        "topics": TOPICS,
        "topic_counts": topic_counts,
        "source_counts": source_counts,
        "source_configured": {
            "governmentjobs": True,
            "linkedin": True,
            "google_jobs": is_google_jobs_configured(),
            "indeed": is_indeed_configured(),
        },
        "last_run": dict(last_run) if last_run else None,
        "recent_runs": [dict(r) for r in recent_runs],
    }

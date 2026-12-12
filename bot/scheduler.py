"""Weekly refresh scheduler using APScheduler (default: Mondays at 06:00 PT)."""

from __future__ import annotations

import logging
import os
from typing import Any, Optional
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from bot.runner import run_full_crawl

logger = logging.getLogger(__name__)

JOB_ID = "weekly_california_ig_crawl"

_scheduler: Optional[BackgroundScheduler] = None


def _schedule_config() -> tuple[str, int, int, str]:
    day_of_week = os.environ.get("CRAWL_DAY_OF_WEEK", "mon").strip().lower()
    hour = int(os.environ.get("CRAWL_HOUR", "6"))
    minute = int(os.environ.get("CRAWL_MINUTE", "0"))
    tz_name = os.environ.get("CRAWL_TIMEZONE", "America/Los_Angeles")
    return day_of_week, hour, minute, tz_name


def _weekly_job() -> None:
    logger.info("Executing scheduled weekly California IG job crawl...")
    run_full_crawl(trigger_type="weekly")


def start_scheduler() -> BackgroundScheduler:
    """Start the background weekly scheduler if not already running."""
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler

    day_of_week, hour, minute, tz_name = _schedule_config()
    tz = ZoneInfo(tz_name)
    scheduler = BackgroundScheduler(timezone=tz)
    trigger = CronTrigger(day_of_week=day_of_week, hour=hour, minute=minute, timezone=tz)
    scheduler.add_job(
        _weekly_job,
        trigger=trigger,
        id=JOB_ID,
        name="Weekly California Records & Information Governance Job Crawl",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info("Weekly scheduler active (%s %02d:%02d %s)", day_of_week, hour, minute, tz_name)
    return scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None


def get_schedule_info() -> dict[str, Any]:
    day_of_week, hour, minute, tz_name = _schedule_config()
    day_labels = {
        "mon": "Mondays",
        "tue": "Tuesdays",
        "wed": "Wednesdays",
        "thu": "Thursdays",
        "fri": "Fridays",
        "sat": "Saturdays",
        "sun": "Sundays",
    }
    ampm = "AM" if hour < 12 else "PM"
    hour12 = hour % 12 or 12
    tz_short = "PT" if tz_name == "America/Los_Angeles" else tz_name
    label = f"Weekly · {day_labels.get(day_of_week, day_of_week.title())} at {hour12}:{minute:02d} {ampm} {tz_short}"

    next_run_iso = None
    if _scheduler and _scheduler.running:
        job = _scheduler.get_job(JOB_ID)
        if job and job.next_run_time:
            next_run_iso = job.next_run_time.isoformat()

    return {
        "cadence": "weekly",
        "day_of_week": day_of_week,
        "hour": hour,
        "minute": minute,
        "timezone": tz_name,
        "label": label,
        "next_run_time": next_run_iso,
        "scheduler_active": bool(_scheduler and _scheduler.running),
    }

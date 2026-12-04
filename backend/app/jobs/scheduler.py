"""Single-instance APScheduler (`Asia/Kolkata`) orchestrating all background jobs."""

from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.jobs.forecast_jobs import run_forecast_ingestion_and_advisory_pipeline
from app.jobs.safety_jobs import (
    run_daily_advisory_dispatch_job,
    run_nightly_cleanup_job,
    run_overdue_trip_monitor_job,
)
from app.jobs.satellite_jobs import (
    run_cyclone_ingestion_job,
    run_daily_satellite_eo_pipeline,
)

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(
    timezone=ZoneInfo("Asia/Kolkata"),
    job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 60},
)


def register_jobs(target_scheduler: AsyncIOScheduler | None = None) -> None:
    """Register all periodic and cron jobs idempotently on the scheduler."""
    sched = target_scheduler or scheduler
    sched.add_job(
        run_forecast_ingestion_and_advisory_pipeline,
        trigger="interval",
        hours=3,
        id="forecast_pipeline_job",
        replace_existing=True,
    )
    sched.add_job(
        run_cyclone_ingestion_job,
        trigger="interval",
        minutes=30,
        id="cyclone_ingestion_job",
        replace_existing=True,
    )
    sched.add_job(
        run_daily_satellite_eo_pipeline,
        trigger="cron",
        hour=6,
        minute=0,
        id="satellite_daily_pipeline_job",
        replace_existing=True,
    )
    sched.add_job(
        run_daily_advisory_dispatch_job,
        trigger="interval",
        minutes=1,
        id="daily_advisory_dispatch_job",
        replace_existing=True,
    )
    sched.add_job(
        run_overdue_trip_monitor_job,
        trigger="interval",
        minutes=1,
        id="overdue_trip_monitor_job",
        replace_existing=True,
    )
    sched.add_job(
        run_nightly_cleanup_job,
        trigger="cron",
        hour=2,
        minute=30,
        id="nightly_cleanup_job",
        replace_existing=True,
    )


def start_scheduler() -> None:
    """Register jobs and start the single-instance scheduler if not already running."""
    register_jobs(scheduler)
    if not scheduler.running:
        scheduler.start()
        logger.info("APScheduler started (timezone=Asia/Kolkata).")


def shutdown_scheduler() -> None:
    """Shut down APScheduler cleanly on application exit."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("APScheduler stopped.")

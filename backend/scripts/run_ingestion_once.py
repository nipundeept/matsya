"""Manual CLI runner executing forecast, cyclone, and satellite EO ingestion cycles."""

from __future__ import annotations

import argparse
import asyncio
from typing import Any

from app.core.database import dispose_engine
from app.jobs.forecast_jobs import run_forecast_ingestion_and_advisory_pipeline
from app.jobs.satellite_jobs import (
    run_cyclone_ingestion_job,
    run_daily_satellite_eo_pipeline,
)


async def run_once(
    include_forecasts: bool = True,
    include_satellite: bool = True,
    include_cyclones: bool = True,
) -> dict[str, Any]:
    """Execute requested ingestion pipelines once and return summary metrics."""
    summary: dict[str, Any] = {}
    if include_forecasts:
        summary["forecasts"] = await run_forecast_ingestion_and_advisory_pipeline()
    if include_cyclones:
        summary["cyclones"] = await run_cyclone_ingestion_job()
    if include_satellite:
        summary["satellite"] = await run_daily_satellite_eo_pipeline()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run manual ingestion pipelines once.")
    parser.add_argument("--forecasts", action="store_true")
    parser.add_argument("--satellite", action="store_true")
    parser.add_argument("--cyclones", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()

    run_all = args.all or not (args.forecasts or args.satellite or args.cyclones)

    async def _run() -> None:
        res = await run_once(
            include_forecasts=run_all or args.forecasts,
            include_satellite=run_all or args.satellite,
            include_cyclones=run_all or args.cyclones,
        )
        print("Ingestion summary:", res)
        await dispose_engine()

    asyncio.run(_run())


if __name__ == "__main__":
    main()

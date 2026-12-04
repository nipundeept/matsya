"""Non-official Open-Meteo Marine fallback forecast adapter (`is_official=False`)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.ingestion.base import BaseDataAdapter, NormalizedForecastRecord

logger = logging.getLogger(__name__)

DEFAULT_KARNATAKA_COORDS: list[tuple[str, float, float]] = [
    ("KAR_MALPE", 13.35, 74.70),
    ("KAR_MANGALURU", 12.85, 74.83),
    ("KAR_KARWAR", 14.81, 74.12),
]


def _extract_site_coords(site: Any) -> tuple[str, float, float] | None:
    if isinstance(site, dict):
        code = site.get("code")
        lat = site.get("lat")
        lon = site.get("lon")
    else:
        code = getattr(site, "code", None)
        lat = getattr(site, "lat", None)
        lon = getattr(site, "lon", None)
    if code and lat is not None and lon is not None:
        return str(code), float(lat), float(lon)
    return None


class FallbackMarineAdapter(BaseDataAdapter):
    """Non-official Open-Meteo Marine API fallback adapter."""

    source_name = "OPEN_METEO_MARINE"
    is_official = False
    endpoint_url = "https://marine-api.open-meteo.com/v1/marine"

    def __init__(self, *, endpoint_url: str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if endpoint_url is not None:
            self.endpoint_url = endpoint_url

    async def fetch(
        self, sites: Sequence[Any] = (), **kwargs: Any
    ) -> list[NormalizedForecastRecord]:
        del kwargs
        return await self.fetch_forecasts(sites)

    async def fetch_forecasts(
        self, sites: Sequence[Any]
    ) -> list[NormalizedForecastRecord]:
        targets: list[tuple[str, float, float]] = []
        for s in sites:
            parsed = _extract_site_coords(s)
            if parsed is not None:
                targets.append(parsed)
        if not targets:
            targets = list(DEFAULT_KARNATAKA_COORDS)

        records: list[NormalizedForecastRecord] = []
        fetched_at = datetime.now(UTC)

        for site_code, lat, lon in targets:
            try:
                resp = await self._request_with_retry(
                    "GET",
                    str(self.endpoint_url),
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "hourly": "wave_height,wave_period,wind_wave_height,ocean_current_velocity",
                        "forecast_days": 3,
                        "timezone": "UTC",
                    },
                )
                payload = resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning(
                    "Fallback marine fetch failed for site=%s: %s",
                    site_code,
                    type(exc).__name__,
                )
                continue

            hourly = payload.get("hourly") or {}
            times = hourly.get("time") or []
            heights = hourly.get("wave_height") or []
            periods = hourly.get("wave_period") or []
            currents = hourly.get("ocean_current_velocity") or []

            # Sample 3-hourly slots (every 3rd hour).
            for idx in range(0, len(times), 3):
                raw_ts = str(times[idx])
                if raw_ts.endswith("Z"):
                    slot_start = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                else:
                    slot_start = datetime.fromisoformat(raw_ts).replace(tzinfo=UTC)
                slot_end = slot_start + timedelta(hours=3)
                wh = (
                    float(heights[idx])
                    if idx < len(heights) and heights[idx] is not None
                    else None
                )
                wp = (
                    float(periods[idx])
                    if idx < len(periods) and periods[idx] is not None
                    else None
                )
                if wp is not None and wp <= 0:
                    wp = None
                cs = (
                    float(currents[idx])
                    if idx < len(currents) and currents[idx] is not None
                    else None
                )
                records.append(
                    NormalizedForecastRecord(
                        site_code=site_code,
                        slot_start=slot_start,
                        slot_end=slot_end,
                        wave_height_m=wh,
                        wave_period_s=wp,
                        wind_speed_ms=None,
                        current_speed_ms=cs,
                        source=self.source_name,
                        is_official=False,
                        fetched_at=fetched_at,
                    )
                )
        return records

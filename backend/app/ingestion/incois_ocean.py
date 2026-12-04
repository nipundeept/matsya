"""Official INCOIS Ocean State Forecast (OSF) ingestion adapter."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.ingestion.base import (
    BaseDataAdapter,
    NormalizedForecastRecord,
    OfficialWarningRecord,
)

logger = logging.getLogger(__name__)


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _wind_to_ms(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    u = (unit or "m/s").strip().lower()
    if u in ("kt", "kts", "knot", "knots"):
        return round(value * 0.514444, 3)
    if u in ("km/h", "kmh", "kph"):
        return round(value / 3.6, 3)
    return value


class IncoisOceanAdapter(BaseDataAdapter):
    """Official INCOIS OSF marine forecast & high-wave warning adapter."""

    source_name = "INCOIS_OSF"
    is_official = True
    endpoint_url = "TODO: confirm official INCOIS Ocean State Forecast API/feed access method"

    def __init__(
        self,
        *,
        endpoint_url: str | None = None,
        warnings_url: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        if endpoint_url is not None:
            self.endpoint_url = endpoint_url
        self.warnings_url = warnings_url

    def _is_configured(self, url: str | None) -> bool:
        return bool(url and not url.startswith("TODO"))

    async def fetch(
        self, sites: Sequence[Any] = (), **kwargs: Any
    ) -> list[NormalizedForecastRecord]:
        del kwargs
        return await self.fetch_forecasts(sites)

    async def fetch_forecasts(
        self, sites: Sequence[Any]
    ) -> list[NormalizedForecastRecord]:
        if not self._is_configured(self.endpoint_url):
            logger.warning(
                "INCOIS_OSF endpoint unconfigured (%s); returning empty forecast list.",
                self.endpoint_url,
            )
            return []

        records: list[NormalizedForecastRecord] = []
        now = datetime.now(UTC)
        try:
            resp = await self._request_with_retry("GET", str(self.endpoint_url))
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("INCOIS_OSF fetch failed: %s", exc)
            return []

        entries = payload if isinstance(payload, list) else payload.get("forecasts", [])
        known_codes = {getattr(s, "code", None) for s in sites} if sites else None
        for item in entries:
            if not isinstance(item, dict):
                continue
            code = str(item.get("site_code") or item.get("code") or "")
            if not code or (known_codes is not None and code not in known_codes):
                continue
            slot_start_raw = item.get("slot_start")
            slot_end_raw = item.get("slot_end")
            slot_start = (
                datetime.fromisoformat(str(slot_start_raw).replace("Z", "+00:00"))
                if slot_start_raw
                else now
            )
            slot_end = (
                datetime.fromisoformat(str(slot_end_raw).replace("Z", "+00:00"))
                if slot_end_raw
                else slot_start + timedelta(hours=3)
            )
            records.append(
                NormalizedForecastRecord(
                    site_code=code,
                    slot_start=slot_start,
                    slot_end=slot_end,
                    wave_height_m=_to_float(item.get("wave_height_m")),
                    wave_period_s=_to_float(item.get("wave_period_s")),
                    wind_speed_ms=_wind_to_ms(
                        _to_float(item.get("wind_speed")), item.get("wind_unit")
                    ),
                    current_speed_ms=_to_float(item.get("current_speed_ms")),
                    source=self.source_name,
                    is_official=True,
                    fetched_at=now,
                )
            )
        return records

    async def fetch_high_wave_warnings(self) -> list[OfficialWarningRecord]:
        if not self._is_configured(self.warnings_url):
            return []
        try:
            resp = await self._request_with_retry("GET", str(self.warnings_url))
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("INCOIS warnings fetch failed: %s", exc)
            return []

        items = payload if isinstance(payload, list) else payload.get("warnings", [])
        now = datetime.now(UTC)
        warnings: list[OfficialWarningRecord] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            issued = (
                datetime.fromisoformat(str(item["issued_at"]).replace("Z", "+00:00"))
                if item.get("issued_at")
                else now
            )
            expires = (
                datetime.fromisoformat(str(item["expires_at"]).replace("Z", "+00:00"))
                if item.get("expires_at")
                else None
            )
            warnings.append(
                OfficialWarningRecord(
                    warning_id=str(item.get("warning_id") or item.get("id") or "INCOIS-WARN"),
                    source=self.source_name,
                    is_official=True,
                    severity=str(item.get("severity") or "HIGH"),
                    title=str(item.get("title") or "INCOIS High Wave Warning"),
                    affected_sites_or_geom=item.get("affected_sites_or_geom") or [],
                    issued_at=issued,
                    expires_at=expires,
                )
            )
        return warnings

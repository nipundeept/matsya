"""Official IMD cyclone & severe marine weather warning adapter (`is_official=True`)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.ingestion.base import BaseDataAdapter, OfficialWarningRecord

logger = logging.getLogger(__name__)


class ImdTrackPointData(BaseModel):
    point_time: datetime
    category: str
    wind_kt: float | None = None
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    cone_geojson: dict[str, Any] | None = None


class ImdCycloneBulletin(BaseModel):
    imd_id: str
    name: str
    category: str
    status: str
    advisory_text: str
    is_official: bool = True
    issued_at: datetime
    track_points: list[ImdTrackPointData] = Field(default_factory=list)


class ImdCycloneAdapter(BaseDataAdapter):
    """Official India Meteorological Department cyclone and severe weather adapter."""

    source_name = "IMD_CYCLONE"
    is_official = True
    endpoint_url = "TODO: confirm official IMD RSMC / cyclone CAP / severe weather feed"

    def __init__(self, *, endpoint_url: str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if endpoint_url is not None:
            self.endpoint_url = endpoint_url

    async def fetch(self, *args: Any, **kwargs: Any) -> list[OfficialWarningRecord]:
        del args, kwargs
        _cyclones, warnings = await self.fetch_active_cyclones_and_warnings()
        return warnings

    async def fetch_active_cyclones_and_warnings(
        self,
    ) -> tuple[list[ImdCycloneBulletin], list[OfficialWarningRecord]]:
        if not self.endpoint_url or self.endpoint_url.startswith("TODO"):
            logger.warning(
                "IMD_CYCLONE endpoint unconfigured (%s); returning empty bulletins.",
                self.endpoint_url,
            )
            return [], []

        try:
            resp = await self._request_with_retry("GET", str(self.endpoint_url))
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("IMD_CYCLONE fetch failed: %s", exc)
            return [], []

        now = datetime.now(UTC)
        cyclones: list[ImdCycloneBulletin] = []
        warnings: list[OfficialWarningRecord] = []

        raw_cyclones = payload.get("cyclones", []) if isinstance(payload, dict) else []
        for item in raw_cyclones:
            if not isinstance(item, dict):
                continue
            issued_at = (
                datetime.fromisoformat(str(item["issued_at"]).replace("Z", "+00:00"))
                if item.get("issued_at")
                else now
            )
            pts: list[ImdTrackPointData] = []
            for pt in item.get("track_points", []):
                pt_time = (
                    datetime.fromisoformat(str(pt["point_time"]).replace("Z", "+00:00"))
                    if pt.get("point_time")
                    else issued_at
                )
                pts.append(
                    ImdTrackPointData(
                        point_time=pt_time,
                        category=str(pt.get("category") or item.get("category") or "SYSTEM"),
                        wind_kt=float(pt["wind_kt"]) if pt.get("wind_kt") is not None else None,
                        lat=float(pt["lat"]),
                        lon=float(pt["lon"]),
                        cone_geojson=pt.get("cone_geojson"),
                    )
                )
            bulletin = ImdCycloneBulletin(
                imd_id=str(item["imd_id"]),
                name=str(item["name"]),
                category=str(item.get("category") or "DEPRESSION"),
                status=str(item.get("status") or "ACTIVE"),
                advisory_text=str(item.get("advisory_text") or ""),
                is_official=True,
                issued_at=issued_at,
                track_points=pts,
            )
            cyclones.append(bulletin)
            warnings.append(
                OfficialWarningRecord(
                    warning_id=bulletin.imd_id,
                    source=self.source_name,
                    is_official=True,
                    severity="CRITICAL",
                    title=f"IMD Cyclone {bulletin.name} ({bulletin.category})",
                    affected_sites_or_geom=item.get("affected_sites_or_geom") or [],
                    issued_at=issued_at,
                )
            )
        return cyclones, warnings

"""OpenStreetMap Overpass API adapter for coastal harbour and shelter candidates."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.ingestion.base import BaseDataAdapter

logger = logging.getLogger(__name__)
KARNATAKA_COAST_BBOX = (12.75, 74.05, 14.95, 75.05)  # (min_lat, min_lon, max_lat, max_lon)


class SafeLocationCandidate(BaseModel):
    name_en: str
    location_type: str
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    source: str = "OPENSTREETMAP_OVERPASS"
    is_official: bool = False
    tags: dict[str, Any] = Field(default_factory=dict)


class OsmPlacesAdapter(BaseDataAdapter):
    """Non-official OSM Overpass adapter for discovering coastal harbours and shelters."""

    source_name = "OPENSTREETMAP_OVERPASS"
    is_official = False
    endpoint_url = "https://overpass-api.de/api/interpreter"

    def __init__(self, *, endpoint_url: str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if endpoint_url is not None:
            self.endpoint_url = endpoint_url

    async def fetch(
        self, bbox: tuple[float, float, float, float] = KARNATAKA_COAST_BBOX, **kwargs: Any
    ) -> list[SafeLocationCandidate]:
        del kwargs
        return await self.fetch_coastal_harbours_and_shelters(bbox)

    async def fetch_coastal_harbours_and_shelters(
        self, bbox: tuple[float, float, float, float] = KARNATAKA_COAST_BBOX
    ) -> list[SafeLocationCandidate]:
        min_lat, min_lon, max_lat, max_lon = bbox
        query = (
            "[out:json][timeout:25];("
            f'node["harbour"]({min_lat},{min_lon},{max_lat},{max_lon});'
            f'way["harbour"]({min_lat},{min_lon},{max_lat},{max_lon});'
            f'node["leisure"="marina"]({min_lat},{min_lon},{max_lat},{max_lon});'
            f'node["amenity"="shelter"]({min_lat},{min_lon},{max_lat},{max_lon});'
            ");out center;"
        )
        try:
            resp = await self._request_with_retry(
                "POST", str(self.endpoint_url), data={"data": query}
            )
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("OSM Overpass fetch failed: %s", type(exc).__name__)
            return []

        candidates: list[SafeLocationCandidate] = []
        for el in payload.get("elements", []):
            tags = el.get("tags") or {}
            name = tags.get("name:en") or tags.get("name")
            if not name:
                continue
            center = el.get("center") or {}
            lat = el.get("lat") if el.get("lat") is not None else center.get("lat")
            lon = el.get("lon") if el.get("lon") is not None else center.get("lon")
            if lat is None or lon is None:
                continue
            loc_type = (
                "RELIEF_SHELTER"
                if tags.get("amenity") == "shelter"
                else "HARBOUR"
            )
            candidates.append(
                SafeLocationCandidate(
                    name_en=str(name),
                    location_type=loc_type,
                    lat=float(lat),
                    lon=float(lon),
                    source=self.source_name,
                    is_official=False,
                    tags=tags,
                )
            )
        return candidates

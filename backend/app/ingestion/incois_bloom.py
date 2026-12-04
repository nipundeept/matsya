"""Official INCOIS Algal Bloom Information Service (ABIS) bulletin adapter."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel

from app.ingestion.base import BaseDataAdapter

logger = logging.getLogger(__name__)


class IncoisBloomBulletin(BaseModel):
    site_code: str | None = None
    severity: str = "MODERATE"
    notice_text: str
    detected_at: datetime
    area_geojson: dict[str, Any] | None = None
    source: str = "INCOIS_ABIS"
    is_official: bool = True


class IncoisBloomAdapter(BaseDataAdapter):
    """Official INCOIS Algal Bloom Information Service adapter (informational only)."""

    source_name = "INCOIS_ABIS"
    is_official = True
    endpoint_url = "TODO: confirm INCOIS Algal Bloom Information Service access method"

    def __init__(self, *, endpoint_url: str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if endpoint_url is not None:
            self.endpoint_url = endpoint_url

    async def fetch(self, *args: Any, **kwargs: Any) -> list[IncoisBloomBulletin]:
        del args, kwargs
        return await self.fetch_bloom_bulletins()

    async def fetch_bloom_bulletins(self) -> list[IncoisBloomBulletin]:
        if not self.endpoint_url or self.endpoint_url.startswith("TODO"):
            logger.info("INCOIS_ABIS endpoint unconfigured; returning empty bloom list.")
            return []
        try:
            resp = await self._request_with_retry("GET", str(self.endpoint_url))
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("INCOIS_ABIS fetch failed: %s", type(exc).__name__)
            return []

        now = datetime.now(UTC)
        items = payload if isinstance(payload, list) else payload.get("bulletins", [])
        bulletins: list[IncoisBloomBulletin] = []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            detected = (
                datetime.fromisoformat(str(entry["detected_at"]).replace("Z", "+00:00"))
                if entry.get("detected_at")
                else now
            )
            bulletins.append(
                IncoisBloomBulletin(
                    site_code=entry.get("site_code"),
                    severity=str(entry.get("severity") or "MODERATE"),
                    notice_text=str(entry.get("notice_text") or ""),
                    detected_at=detected,
                    area_geojson=entry.get("area_geojson"),
                )
            )
        return bulletins

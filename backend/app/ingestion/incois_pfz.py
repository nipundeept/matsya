"""Official INCOIS Potential Fishing Zone (PFZ) bulletin adapter."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.ingestion.base import BaseDataAdapter

logger = logging.getLogger(__name__)


class PfzBulletinItem(BaseModel):
    site_code: str | None = None
    bulletin_date: date
    advisory_text: str
    geojson: dict[str, Any] | None = None
    source: str = "INCOIS_PFZ"
    is_official: bool = True


class PfzIngestionResult(BaseModel):
    available: bool
    official_portal_url: str
    advisories: list[PfzBulletinItem] = Field(default_factory=list)
    source: str = "INCOIS_PFZ"
    is_official: bool = True


class IncoisPfzAdapter(BaseDataAdapter):
    """Official INCOIS PFZ adapter with graceful unavailable fallback."""

    source_name = "INCOIS_PFZ"
    is_official = True
    endpoint_url = "TODO: confirm official INCOIS PFZ advisory access method"
    official_portal_url = "https://incois.gov.in/portal/pfz/pfz.jsp"

    def __init__(self, *, endpoint_url: str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if endpoint_url is not None:
            self.endpoint_url = endpoint_url

    async def fetch(self, *args: Any, **kwargs: Any) -> list[PfzBulletinItem]:
        del args, kwargs
        res = await self.fetch_pfz_advisories()
        return res.advisories

    async def fetch_pfz_advisories(self) -> PfzIngestionResult:
        if not self.endpoint_url or self.endpoint_url.startswith("TODO"):
            logger.info("INCOIS_PFZ endpoint unconfigured; returning unavailable status.")
            return PfzIngestionResult(
                available=False,
                official_portal_url=self.official_portal_url,
            )
        try:
            resp = await self._request_with_retry("GET", str(self.endpoint_url))
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("INCOIS_PFZ fetch failed: %s", type(exc).__name__)
            return PfzIngestionResult(
                available=False,
                official_portal_url=self.official_portal_url,
            )

        today = datetime.now(UTC).date()
        items: list[PfzBulletinItem] = []
        raw = payload if isinstance(payload, list) else payload.get("advisories", [])
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            b_date = (
                date.fromisoformat(str(entry["bulletin_date"]))
                if entry.get("bulletin_date")
                else today
            )
            items.append(
                PfzBulletinItem(
                    site_code=entry.get("site_code"),
                    bulletin_date=b_date,
                    advisory_text=str(entry.get("advisory_text") or ""),
                    geojson=entry.get("geojson"),
                )
            )
        return PfzIngestionResult(
            available=bool(items),
            official_portal_url=self.official_portal_url,
            advisories=items,
        )

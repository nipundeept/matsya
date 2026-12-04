# FILE:                  backend/app/ingestion/base.py
# PURPOSE:               Abstract base adapter interface and normalized domain records enforcing mandatory `source` and `is_official` provenance tagging.
# FEATURES:              Data freshness & provenance (F1, F2, F8-F15)
# TECH:                  `abc.ABC`, `pydantic.BaseModel`, `app/core/protocols.py` (`DataSourceAdapter`), `httpx.AsyncClient`.
# CONTENTS TO IMPLEMENT:
#   - `NormalizedForecastRecord(BaseModel)`: `site_code`, `slot_start`, `slot_end`, `wave_height_m`, `wave_period_s`, `wind_speed_ms`, `current_speed_ms`, `source`, `is_official`, `fetched_at`
#   - `OfficialWarningRecord(BaseModel)`: `warning_id`, `source`, `is_official=True`, `severity`, `title`, `affected_sites_or_geom`, `issued_at`, `expires_at`
#   - `EoGridRecord(BaseModel)`: `parameter`, `satellite_name`, `sensor_name`, `product_id`, `pass_timestamp`, `spatial_resolution_m`, `cloud_cover_pct`, `source_url`, `data_ref`
#   - `class BaseDataAdapter(ABC)`: `source_name: str`, `is_official: bool`, `async def health_check() -> bool`, `async def fetch(...)`
# INPUTS:                Raw external API/file payloads parsed by concrete subclasses.
# OUTPUTS:               Uniform, unit-normalized Pydantic records tagged with provenance.
# CONNECTS TO:           app/core/protocols.py, all `app/ingestion/*.py` adapters, app/advisory/quality.py, app/jobs/*.py.
# DATA NOTES:            Normalize all forecast metrics to standard SI units (`wave_height_m`, `wave_period_s`, `wind_speed_ms`, `current_speed_ms`) and UTC `TIMESTAMPTZ`.
# GOTCHAS:               Explicitly mark `is_official=False` for non-official fallback feeds so they are NEVER presented as INCOIS/IMD official advisories.
# TODO:                  1) Define normalized record schemas 2) Define `BaseDataAdapter` with shared `httpx` retry/timeout helper.

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

logger = logging.getLogger(__name__)


def _ensure_utc(dt: datetime) -> datetime:
    """Require a timezone-aware datetime and normalize it to UTC."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Datetime must be timezone-aware (naive datetimes are rejected).")
    return dt.astimezone(UTC)


class NormalizedForecastRecord(BaseModel):
    """Unit-normalized (SI) marine forecast slot tagged with mandatory provenance."""

    site_code: str = Field(min_length=1)
    slot_start: datetime
    slot_end: datetime
    wave_height_m: float | None = Field(default=None, ge=0.0)
    wave_period_s: float | None = Field(default=None, gt=0.0)
    wind_speed_ms: float | None = Field(default=None, ge=0.0)
    current_speed_ms: float | None = Field(default=None, ge=0.0)
    source: str = Field(min_length=1)
    is_official: bool
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("slot_start", "slot_end", "fetched_at")
    @classmethod
    def _validate_utc_datetimes(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _validate_slot_order(self) -> NormalizedForecastRecord:
        if self.slot_end <= self.slot_start:
            raise ValueError("slot_end must be strictly after slot_start.")
        return self


class OfficialWarningRecord(BaseModel):
    """Official INCOIS/IMD severe weather or high-wave warning record."""

    warning_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    is_official: Literal[True] = True
    severity: str = Field(min_length=1)
    title: str = Field(min_length=1)
    affected_sites_or_geom: list[str] | dict[str, Any]
    issued_at: datetime
    expires_at: datetime | None = None

    @field_validator("issued_at", "expires_at")
    @classmethod
    def _validate_utc_datetimes(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _validate_expiry(self) -> OfficialWarningRecord:
        if self.expires_at is not None and self.expires_at <= self.issued_at:
            raise ValueError("expires_at must be strictly after issued_at.")
        return self

#Eo stands for Earth Observation
class EoGridRecord(BaseModel):
    """Normalized satellite Earth Observation grid/tile metadata and data reference."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    parameter: str = Field(min_length=1)
    satellite_name: str = Field(min_length=1)
    sensor_name: str = Field(min_length=1)
    product_id: str = Field(min_length=1)
    pass_timestamp: datetime
    spatial_resolution_m: float = Field(gt=0.0)
    cloud_cover_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    source_url: str | None = None
    data_ref: Any = None
    source: str = ""
    is_official: bool = False

    @field_validator("pass_timestamp")
    @classmethod
    def _validate_pass_timestamp(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class BaseDataAdapter(ABC):
    """Abstract base adapter enforcing provenance metadata and shared HTTP retry/timeout logic."""

    source_name: str
    is_official: bool
    endpoint_url: str | None = None

    def __init__(
        self,
        *,
        timeout_s: float = 15.0,
        max_retries: int = 3,
        retry_backoff_s: float = 0.5,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not getattr(self, "source_name", None):
            raise ValueError(f"{type(self).__name__} must define a non-empty 'source_name'.")
        if not isinstance(getattr(self, "is_official", None), bool):
            raise ValueError(f"{type(self).__name__} must define boolean 'is_official'.")

        self.timeout_s = timeout_s
        self.max_retries = max(1, max_retries)
        self.retry_backoff_s = retry_backoff_s
        self._client = client
        self._owns_client = client is None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout_s)
            self._owns_client = True
        return self._client

    async def aclose(self) -> None:
        """Close the underlying AsyncClient if created by this adapter."""
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> BaseDataAdapter:
        self._get_client()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def _request_with_retry(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        """Execute an async HTTP request with timeout and exponential backoff on transient failures."""
        client = self._get_client()
        kwargs.setdefault("timeout", self.timeout_s)

        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                response = await client.request(method, url, **kwargs)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status != 429 and status < 500:
                    raise
                last_exc = exc
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc

            if attempt < self.max_retries - 1:
                delay = self.retry_backoff_s * (2**attempt)
                logger.warning(
                    "Retrying %s request for source=%s (attempt %d/%d) after %.2fs: %s",
                    method,
                    self.source_name,
                    attempt + 1,
                    self.max_retries,
                    delay,
                    type(last_exc).__name__,
                )
                await asyncio.sleep(delay)

        assert last_exc is not None
        raise last_exc

    async def health_check(self) -> bool:
        """Return True if the adapter endpoint is configured and reachable."""
        if not self.endpoint_url or self.endpoint_url.startswith("TODO"):
            return False
        try:
            response = await self._request_with_retry("GET", self.endpoint_url)
            return response.status_code < 400
        except httpx.HTTPError as exc:
            logger.warning("Health check failed for source=%s: %s", self.source_name, exc)
            return False

    @abstractmethod
    async def fetch(self, *args: Any, **kwargs: Any) -> Sequence[Any]:
        """Fetch and normalize records from the upstream data source."""


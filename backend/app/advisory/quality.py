# FILE:                  backend/app/advisory/quality.py
# PURPOSE:               Data freshness gate, physical range validation, and statistical anomaly detection protecting the safety engine from corrupt or stale feeds.
# FEATURES:              Data freshness & quality safeguard (F2)
# TECH:                  `numpy`, `scikit-learn` (`IsolationForest` or rolling z-score), `thresholds.yaml`, `MAX_FORECAST_AGE_H`.
# CONTENTS TO IMPLEMENT:
#   - `QualityReport(BaseModel)`: `is_valid: bool`, `status` (`HEALTHY`/`STALE`/`ANOMALOUS`/`ERROR`), `freshness_age_s: int`, `anomaly_score: float | None`, `failure_reasons: list[str]`
#   - `validate_freshness(fetched_at: datetime, now: datetime, max_age_hours: int) -> bool`
#   - `validate_physical_bounds(forecast: Forecast, bounds: QualityBoundsConfig) -> list[str]`
#   - `detect_anomalies(recent_series: Sequence[Forecast], candidate: Forecast, z_threshold: float) -> tuple[bool, float]`
#   - `async def evaluate_and_log_health(db: AsyncSession, source_name: str, forecasts: Sequence[Forecast], config: ThresholdConfig) -> dict[UUID, QualityReport]`
# INPUTS:                Ingested `Forecast` rows, `MAX_FORECAST_AGE_H` from `Settings`, `quality_bounds` from `thresholds.yaml`.
# OUTPUTS:               Per-forecast validity flags and persisted `DataSourceHealth` records; any failed check forces `NO_DATA` upstream.
# CONNECTS TO:           app/advisory/models.py, app/advisory/rules.py, app/jobs/forecast_jobs.py, config/thresholds.yaml.
# DATA NOTES:            `fetched_at` and `now` must both be timezone-aware UTC/IST `datetime` objects.
# GOTCHAS:               Never interpolate or fill missing metrics to pass validation; if data is stale, missing, or anomalous, fail closed to `NO_DATA`.
# TODO:                  1) Implement freshness check against `MAX_FORECAST_AGE_H` 2) Implement range validation from `thresholds.yaml`
#                        3) Implement rolling z-score / Isolation Forest anomaly check 4) Persist results to `data_source_health`.

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

import numpy as np
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import DataSourceHealth, Forecast, SourceHealthStatus
from app.advisory.rules import QualityBoundsConfig, ThresholdConfig, is_forecast_stale
from app.core.config import get_settings


class QualityReport(BaseModel):
    is_valid: bool
    status: SourceHealthStatus
    freshness_age_s: int
    anomaly_score: float | None = None
    failure_reasons: list[str] = Field(default_factory=list)


def validate_freshness(
    fetched_at: datetime, now: datetime, max_age_hours: int
) -> bool:
    """Return True when forecast age is within `max_age_hours`."""
    return not is_forecast_stale(fetched_at, now, max_age_hours)


def validate_physical_bounds(
    forecast: Forecast, bounds: QualityBoundsConfig
) -> list[str]:
    """Return failure reasons for any out-of-range physical forecast metric."""
    reasons: list[str] = []
    checks = [
        ("wave_height_m", forecast.wave_height_m, bounds.wave_height_m),
        ("wave_period_s", forecast.wave_period_s, bounds.wave_period_s),
        ("wind_speed_ms", forecast.wind_speed_ms, bounds.wind_speed_ms),
        ("current_speed_ms", forecast.current_speed_ms, bounds.current_speed_ms),
    ]
    for name, value, limit in checks:
        if value is not None and not (limit.min <= value <= limit.max):
            reasons.append(f"{name}={value} outside [{limit.min}, {limit.max}]")
    return reasons


def detect_anomalies(
    recent_series: Sequence[Forecast],
    candidate: Forecast,
    z_threshold: float = 3.5,
) -> tuple[bool, float]:
    """Compute rolling z-score across wave/wind/current metrics; return (is_anomalous, max_z)."""
    if len(recent_series) < 3:
        return False, 0.0

    max_z = 0.0
    for attr in ("wave_height_m", "wind_speed_ms", "current_speed_ms"):
        cand_val = getattr(candidate, attr, None)
        if cand_val is None:
            continue
        hist = [float(getattr(f, attr)) for f in recent_series if getattr(f, attr, None) is not None]
        if len(hist) < 3:
            continue
        arr = np.asarray(hist, dtype=float)
        std = float(np.std(arr))
        if std <= 1e-6:
            continue
        z = abs(float(cand_val) - float(np.mean(arr))) / std
        max_z = max(max_z, z)

    return max_z > z_threshold, round(max_z, 3)


async def evaluate_and_log_health(
    db: AsyncSession,
    source_name: str,
    forecasts: Sequence[Forecast],
    config: ThresholdConfig,
    *,
    now: datetime | None = None,
) -> dict[UUID, QualityReport]:
    """Validate forecasts for freshness, bounds, and anomalies, and log DataSourceHealth."""
    ref_now = now or datetime.now(UTC)
    max_age_h = get_settings().MAX_FORECAST_AGE_H
    reports: dict[UUID, QualityReport] = {}

    for fc in forecasts:
        fetched = fc.fetched_at if fc.fetched_at.tzinfo else fc.fetched_at.replace(tzinfo=UTC)
        age_s = max(0, int((ref_now - fetched).total_seconds()))
        reasons = validate_physical_bounds(fc, config.quality_bounds)
        fresh = validate_freshness(fetched, ref_now, max_age_h)
        is_anom, z_score = detect_anomalies(forecasts, fc)

        if not fresh:
            reasons.append("STALE_FORECAST")
        if is_anom:
            reasons.append(f"ANOMALOUS_Z={z_score}")

        if reasons and not fresh:
            status = SourceHealthStatus.STALE
        elif is_anom:
            status = SourceHealthStatus.ANOMALOUS
        elif reasons:
            status = SourceHealthStatus.ERROR
        else:
            status = SourceHealthStatus.HEALTHY

        is_valid = status == SourceHealthStatus.HEALTHY
        fc.is_valid = is_valid
        fc.anomaly_score = z_score
        reports[fc.id] = QualityReport(
            is_valid=is_valid,
            status=status,
            freshness_age_s=age_s,
            anomaly_score=z_score,
            failure_reasons=reasons,
        )

    worst_status = (
        SourceHealthStatus.HEALTHY
        if all(r.is_valid for r in reports.values())
        else next((r.status for r in reports.values() if not r.is_valid), SourceHealthStatus.ERROR)
    )
    avg_age = int(np.mean([r.freshness_age_s for r in reports.values()])) if reports else None
    db.add(
        DataSourceHealth(
            source_name=source_name,
            checked_at=ref_now,
            status=worst_status.value,
            freshness_age_s=avg_age,
            anomaly_flag=any(r.status == SourceHealthStatus.ANOMALOUS for r in reports.values()),
            details_jsonb={"evaluated": len(reports)},
        )
    )
    await db.flush()
    return reports


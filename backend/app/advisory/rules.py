"""Deterministic marine risk rules, threshold config, and site condition ratings."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from app.advisory.models import Forecast

__all__ = [
    "RiskLevel",
    "ReasonCode",
    "ConditionRating",
    "OfficialWarning",
    "QualityBoundsConfig",
    "RiskThresholdsConfig",
    "RatingWeightsConfig",
    "ThresholdConfig",
    "StatusResult",
    "RatingResult",
    "load_threshold_config",
    "worst_level",
    "is_forecast_stale",
    "evaluate_slot",
    "compute_site_rating",
]


class RiskLevel(StrEnum):
    GO = "GO"
    CAUTION = "CAUTION"
    NO_GO = "NO_GO"
    NO_DATA = "NO_DATA"


class ReasonCode(StrEnum):
    HIGH_WAVE = "HIGH_WAVE"
    STEEP_WAVE_PERIOD = "STEEP_WAVE_PERIOD"
    HIGH_WIND = "HIGH_WIND"
    STRONG_CURRENT = "STRONG_CURRENT"
    OFFICIAL_WARNING = "OFFICIAL_WARNING"
    CYCLONE_WARNING = "CYCLONE_WARNING"
    STALE_OR_MISSING_DATA = "STALE_OR_MISSING_DATA"
    ANOMALOUS_DATA = "ANOMALOUS_DATA"


class ConditionRating(StrEnum):
    CALM = "Calm"
    MODERATE = "Moderate"
    ROUGH = "Rough"
    UNAVAILABLE = "Unavailable"


class OfficialWarning(BaseModel):
    warning_id: str
    source: str
    is_official: bool = True
    severity: str = "HIGH"
    headline: str = ""
    site_id: str | None = None


class MetricBounds(BaseModel):
    min: float = 0.0
    max: float = 100.0


class MetricThreshold(BaseModel):
    caution_min: float
    no_go_min: float


class QualityBoundsConfig(BaseModel):
    wave_height_m: MetricBounds = Field(default_factory=lambda: MetricBounds(min=0.0, max=20.0))
    wave_period_s: MetricBounds = Field(default_factory=lambda: MetricBounds(min=1.0, max=30.0))
    wind_speed_ms: MetricBounds = Field(default_factory=lambda: MetricBounds(min=0.0, max=80.0))
    current_speed_ms: MetricBounds = Field(default_factory=lambda: MetricBounds(min=0.0, max=10.0))


class RiskThresholdsConfig(BaseModel):
    wave_height_m: MetricThreshold = Field(
        default_factory=lambda: MetricThreshold(caution_min=1.5, no_go_min=2.5)
    )
    wind_speed_ms: MetricThreshold = Field(
        default_factory=lambda: MetricThreshold(caution_min=8.0, no_go_min=13.0)
    )
    current_speed_ms: MetricThreshold = Field(
        default_factory=lambda: MetricThreshold(caution_min=1.0, no_go_min=1.8)
    )
    steep_wave_period_max_s: float = 6.0
    steep_wave_min_height_m: float = 1.2


class RatingWeightsConfig(BaseModel):
    wave_height: float = 0.45
    wave_period: float = 0.15
    wind_speed: float = 0.25
    site_exposure: float = 0.15
    calm_max: float = 0.35
    moderate_max: float = 0.65


class ThresholdConfig(BaseModel):
    """Externalizable threshold config (defaults used only when YAML contains TODOs)."""

    quality_bounds: QualityBoundsConfig = Field(default_factory=QualityBoundsConfig)
    risk_thresholds: RiskThresholdsConfig = Field(default_factory=RiskThresholdsConfig)
    rating_weights: RatingWeightsConfig = Field(default_factory=RatingWeightsConfig)


class StatusResult(BaseModel):
    level: RiskLevel
    reason_codes: list[ReasonCode] = Field(default_factory=list)
    source: str
    is_official: bool
    updated_at: datetime


class RatingResult(BaseModel):
    rating: ConditionRating
    score: float | None = None
    factors: dict[str, float] = Field(default_factory=dict)
    disclaimer: str = (
        "Sea conditions today, not a safety guarantee. Always follow official warnings."
    )


_LEVEL_PRIORITY: dict[RiskLevel, int] = {
    RiskLevel.GO: 0,
    RiskLevel.CAUTION: 1,
    RiskLevel.NO_GO: 2,
    RiskLevel.NO_DATA: 3,
}


def load_threshold_config(path: Path | None = None) -> ThresholdConfig:
    """Load `thresholds.yaml` when numeric values are populated; fall back cleanly on TODOs."""
    target = path or Path(__file__).resolve().parents[2] / "config" / "thresholds.yaml"
    if not target.exists():
        return ThresholdConfig()
    try:
        raw: Any = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except Exception:
        return ThresholdConfig()
    if not isinstance(raw, dict):
        return ThresholdConfig()

    def _is_numeric_dict(obj: Any) -> bool:
        return isinstance(obj, dict) and all(isinstance(v, (int, float)) for v in obj.values())

    rt_raw = raw.get("risk_thresholds")
    if isinstance(rt_raw, dict):
        cleaned: dict[str, Any] = {}
        for key in ("wave_height_m", "wind_speed_ms", "current_speed_ms"):
            if _is_numeric_dict(rt_raw.get(key)):
                cleaned[key] = rt_raw[key]
        if cleaned:
            return ThresholdConfig(risk_thresholds=RiskThresholdsConfig(**cleaned))
    return ThresholdConfig()


def worst_level(levels: Sequence[RiskLevel]) -> RiskLevel:
    """Aggregate multiple factor risk levels using worst-factor-wins precedence."""
    if not levels:
        return RiskLevel.NO_DATA
    if RiskLevel.NO_GO in levels:
        return RiskLevel.NO_GO
    if RiskLevel.NO_DATA in levels:
        return RiskLevel.NO_DATA
    if RiskLevel.CAUTION in levels:
        return RiskLevel.CAUTION
    return RiskLevel.GO


def is_forecast_stale(
    fetched_at: datetime,
    now: datetime,
    max_age_hours: int,
) -> bool:
    """Return True when forecast age exceeds `max_age_hours`."""
    fetched_utc = fetched_at if fetched_at.tzinfo else fetched_at.replace(tzinfo=UTC)
    now_utc = now if now.tzinfo else now.replace(tzinfo=UTC)
    return (now_utc - fetched_utc) > timedelta(hours=max_age_hours)


def _passes_quality_bounds(forecast: Forecast, bounds: QualityBoundsConfig) -> bool:
    checks = [
        (forecast.wave_height_m, bounds.wave_height_m),
        (forecast.wave_period_s, bounds.wave_period_s),
        (forecast.wind_speed_ms, bounds.wind_speed_ms),
        (forecast.current_speed_ms, bounds.current_speed_ms),
    ]
    for value, limit in checks:
        if value is not None and not (limit.min <= value <= limit.max):
            return False
    return True


def evaluate_slot(
    forecast: Forecast | None,
    quality_ok: bool,
    official_warnings: Sequence[OfficialWarning],
    thresholds: ThresholdConfig,
    *,
    exposure_factor: float = 1.0,
    now: datetime | None = None,
    max_forecast_age_h: int | None = None,
) -> StatusResult:
    """Deterministically evaluate Go / Caution / No-Go / No-Data for a 3-hour slot."""
    eval_time = now or datetime.now(UTC)

    # Active official IMD/INCOIS warnings or warning flags ALWAYS force NO_GO.
    has_official_warning = any(w.is_official for w in official_warnings) or (
        forecast is not None
        and (forecast.cyclone_warning_flag or forecast.incois_warning_flag)
    )
    if has_official_warning:
        reasons = [ReasonCode.OFFICIAL_WARNING]
        if forecast is not None and forecast.cyclone_warning_flag:
            reasons.append(ReasonCode.CYCLONE_WARNING)
        source = (
            official_warnings[0].source
            if official_warnings
            else (forecast.source if forecast is not None else "OFFICIAL_WARNING")
        )
        return StatusResult(
            level=RiskLevel.NO_GO,
            reason_codes=reasons,
            source=source,
            is_official=True,
            updated_at=forecast.fetched_at if forecast is not None else eval_time,
        )

    if forecast is None or not forecast.is_valid:
        return StatusResult(
            level=RiskLevel.NO_DATA,
            reason_codes=[ReasonCode.STALE_OR_MISSING_DATA],
            source="NONE" if forecast is None else forecast.source,
            is_official=False if forecast is None else forecast.is_official,
            updated_at=eval_time if forecast is None else forecast.fetched_at,
        )

    if not quality_ok or not _passes_quality_bounds(forecast, thresholds.quality_bounds):
        return StatusResult(
            level=RiskLevel.NO_DATA,
            reason_codes=[ReasonCode.ANOMALOUS_DATA],
            source=forecast.source,
            is_official=forecast.is_official,
            updated_at=forecast.fetched_at,
        )

    if max_forecast_age_h is not None and is_forecast_stale(
        forecast.fetched_at, eval_time, max_forecast_age_h
    ):
        return StatusResult(
            level=RiskLevel.NO_DATA,
            reason_codes=[ReasonCode.STALE_OR_MISSING_DATA],
            source=forecast.source,
            is_official=forecast.is_official,
            updated_at=forecast.fetched_at,
        )

    rt = thresholds.risk_thresholds
    levels: list[RiskLevel] = [RiskLevel.GO]
    reasons: list[ReasonCode] = []

    effective_wave = forecast.wave_height_m
    if effective_wave is not None:
        scaled_wave = effective_wave * max(exposure_factor, 0.5)
        if forecast.swell_height_m is not None:
            scaled_wave = max(scaled_wave, forecast.swell_height_m * max(exposure_factor, 0.5))
        if scaled_wave >= rt.wave_height_m.no_go_min:
            levels.append(RiskLevel.NO_GO)
            reasons.append(ReasonCode.HIGH_WAVE)
        elif scaled_wave >= rt.wave_height_m.caution_min:
            levels.append(RiskLevel.CAUTION)
            reasons.append(ReasonCode.HIGH_WAVE)

    if (
        forecast.wave_period_s is not None
        and forecast.wave_height_m is not None
        and forecast.wave_period_s <= rt.steep_wave_period_max_s
        and forecast.wave_height_m >= rt.steep_wave_min_height_m
    ):
        levels.append(RiskLevel.CAUTION)
        reasons.append(ReasonCode.STEEP_WAVE_PERIOD)

    if forecast.wind_speed_ms is not None:
        if forecast.wind_speed_ms >= rt.wind_speed_ms.no_go_min:
            levels.append(RiskLevel.NO_GO)
            reasons.append(ReasonCode.HIGH_WIND)
        elif forecast.wind_speed_ms >= rt.wind_speed_ms.caution_min:
            levels.append(RiskLevel.CAUTION)
            reasons.append(ReasonCode.HIGH_WIND)

    if forecast.current_speed_ms is not None:
        if forecast.current_speed_ms >= rt.current_speed_ms.no_go_min:
            levels.append(RiskLevel.NO_GO)
            reasons.append(ReasonCode.STRONG_CURRENT)
        elif forecast.current_speed_ms >= rt.current_speed_ms.caution_min:
            levels.append(RiskLevel.CAUTION)
            reasons.append(ReasonCode.STRONG_CURRENT)

    return StatusResult(
        level=worst_level(levels),
        reason_codes=reasons,
        source=forecast.source,
        is_official=forecast.is_official,
        updated_at=forecast.fetched_at,
    )


def compute_site_rating(
    forecast: Forecast | None,
    exposure_factor: float,
    weights: RatingWeightsConfig | None = None,
) -> RatingResult:
    """Compute deterministic Calm / Moderate / Rough site rating without any ML model."""
    cfg = weights or RatingWeightsConfig()
    if forecast is None or not forecast.is_valid or forecast.wave_height_m is None:
        return RatingResult(rating=ConditionRating.UNAVAILABLE, score=None, factors={})

    wave_norm = min((forecast.wave_height_m or 0.0) / 3.0, 1.0)
    wind_norm = min((forecast.wind_speed_ms or 0.0) / 15.0, 1.0)
    period_s = forecast.wave_period_s or 8.0
    period_norm = min(max((10.0 - period_s) / 6.0, 0.0), 1.0)
    exposure_norm = min(max((exposure_factor - 0.5) / 1.5, 0.0), 1.0)

    score = round(
        cfg.wave_height * wave_norm
        + cfg.wind_speed * wind_norm
        + cfg.wave_period * period_norm
        + cfg.site_exposure * exposure_norm,
        4,
    )
    if score <= cfg.calm_max:
        band = ConditionRating.CALM
    elif score <= cfg.moderate_max:
        band = ConditionRating.MODERATE
    else:
        band = ConditionRating.ROUGH

    return RatingResult(
        rating=band,
        score=score,
        factors={
            "wave_norm": round(wave_norm, 4),
            "wind_norm": round(wind_norm, 4),
            "period_norm": round(period_norm, 4),
            "exposure_norm": round(exposure_norm, 4),
        },
    )

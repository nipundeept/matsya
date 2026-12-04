"""Tests for deterministic advisory rules, staleness gates, ratings, and sites API."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from geoalchemy2 import WKTElement
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import Forecast, LandingSite, StatusCache
from app.advisory.rules import (
    ConditionRating,
    OfficialWarning,
    ReasonCode,
    RiskLevel,
    ThresholdConfig,
    compute_site_rating,
    evaluate_slot,
)


def _sample_forecast(
    *,
    wave_height_m: float | None = 0.8,
    wave_period_s: float | None = 8.0,
    wind_speed_ms: float | None = 4.0,
    current_speed_ms: float | None = 0.4,
    fetched_at: datetime | None = None,
    is_valid: bool = True,
    cyclone_warning_flag: bool = False,
    incois_warning_flag: bool = False,
) -> Forecast:
    now = datetime.now(UTC)
    return Forecast(
        id=uuid.uuid4(),
        site_id=uuid.uuid4(),
        source="INCOIS_OSF",
        is_official=True,
        slot_start=now,
        slot_end=now + timedelta(hours=3),
        wave_height_m=wave_height_m,
        wave_period_s=wave_period_s,
        wind_speed_ms=wind_speed_ms,
        current_speed_ms=current_speed_ms,
        fetched_at=fetched_at or now,
        is_valid=is_valid,
        cyclone_warning_flag=cyclone_warning_flag,
        incois_warning_flag=incois_warning_flag,
    )


def test_missing_forecast_returns_no_data() -> None:
    res = evaluate_slot(None, quality_ok=True, official_warnings=[], thresholds=ThresholdConfig())
    assert res.level == RiskLevel.NO_DATA
    assert ReasonCode.STALE_OR_MISSING_DATA in res.reason_codes


def test_stale_forecast_returns_no_data() -> None:
    now = datetime.now(UTC)
    stale_fc = _sample_forecast(fetched_at=now - timedelta(hours=15))
    res = evaluate_slot(
        stale_fc,
        quality_ok=True,
        official_warnings=[],
        thresholds=ThresholdConfig(),
        now=now,
        max_forecast_age_h=12,
    )
    assert res.level == RiskLevel.NO_DATA
    assert ReasonCode.STALE_OR_MISSING_DATA in res.reason_codes


def test_out_of_range_or_anomalous_forecast_yields_no_data() -> None:
    bad_fc = _sample_forecast(wave_height_m=45.0)
    res = evaluate_slot(
        bad_fc, quality_ok=True, official_warnings=[], thresholds=ThresholdConfig()
    )
    assert res.level == RiskLevel.NO_DATA
    assert ReasonCode.ANOMALOUS_DATA in res.reason_codes


def test_worst_factor_wins_aggregation() -> None:
    fc = _sample_forecast(wave_height_m=0.8, wind_speed_ms=9.5, current_speed_ms=2.2)
    res = evaluate_slot(
        fc, quality_ok=True, official_warnings=[], thresholds=ThresholdConfig()
    )
    assert res.level == RiskLevel.NO_GO
    assert ReasonCode.HIGH_WIND in res.reason_codes
    assert ReasonCode.STRONG_CURRENT in res.reason_codes


def test_official_warning_overrides_mild_metrics_to_no_go() -> None:
    calm_fc = _sample_forecast(wave_height_m=0.4, wind_speed_ms=2.0, current_speed_ms=0.2)
    warning = OfficialWarning(
        warning_id="IMD-001", source="IMD", is_official=True, severity="HIGH"
    )
    res = evaluate_slot(
        calm_fc, quality_ok=True, official_warnings=[warning], thresholds=ThresholdConfig()
    )
    assert res.level == RiskLevel.NO_GO
    assert ReasonCode.OFFICIAL_WARNING in res.reason_codes
    assert res.is_official is True


def test_site_rating_deterministic_and_includes_disclaimer() -> None:
    calm_fc = _sample_forecast(wave_height_m=0.5, wind_speed_ms=2.0, wave_period_s=10.0)
    rough_fc = _sample_forecast(wave_height_m=2.8, wind_speed_ms=14.0, wave_period_s=5.0)

    calm_res = compute_site_rating(calm_fc, exposure_factor=0.8)
    rough_res = compute_site_rating(rough_fc, exposure_factor=1.5)

    assert calm_res.rating == ConditionRating.CALM
    assert rough_res.rating == ConditionRating.ROUGH
    assert "not a safety guarantee" in calm_res.disclaimer


@pytest.mark.asyncio
async def test_landing_site_status_and_summary_etag(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    now = datetime.now(UTC)
    site = LandingSite(
        code="KAR_MALPE_TEST",
        name_en="Malpe Harbour",
        name_kn="ಮಲ್ಪೆ ಬಂದರು",
        district="Udupi",
        location=WKTElement("POINT(74.7000 13.3500)", srid=4326),
        exposure_factor=1.0,
    )
    db_session.add(site)
    await db_session.flush()

    db_session.add(
        StatusCache(
            site_id=site.id,
            slot_start=now - timedelta(minutes=15),
            slot_end=now + timedelta(hours=2, minutes=45),
            risk_level="CAUTION",
            reason_codes=["HIGH_WIND"],
            source="OPEN_METEO_MARINE",
            is_official=False,
            last_updated=now,
        )
    )
    await db_session.commit()

    list_resp = await async_client.get("/api/v1/sites", params={"lat": 13.35, "lon": 74.70})
    assert list_resp.status_code == 200
    assert any(s["code"] == "KAR_MALPE_TEST" for s in list_resp.json())

    status_resp = await async_client.get(f"/api/v1/sites/{site.id}/status", params={"lang": "kn"})
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert body["current_status"]["risk_level"] == "CAUTION"
    assert "disclaimer" in body

    sum_resp = await async_client.get(f"/api/v1/sites/{site.id}/summary", params={"lang": "en"})
    assert sum_resp.status_code == 200
    etag = sum_resp.headers["etag"]

    not_mod = await async_client.get(
        f"/api/v1/sites/{site.id}/summary",
        params={"lang": "en"},
        headers={"If-None-Match": etag},
    )
    assert not_mod.status_code == 304

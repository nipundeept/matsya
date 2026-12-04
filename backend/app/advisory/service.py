"""Application service for landing sites, safety status cache, and ratings."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import (
    DataSourceHealth,
    Forecast,
    LandingSite,
    SiteRating,
    StatusCache,
)
from app.advisory.rules import (
    ConditionRating,
    OfficialWarning,
    ReasonCode,
    RiskLevel,
    ThresholdConfig,
    compute_site_rating,
    evaluate_slot,
    is_forecast_stale,
    load_threshold_config,
)
from app.advisory.schemas import (
    OFFICIAL_WARNING_DISCLAIMER,
    RATING_DISCLAIMER,
    CompactSiteSummaryOut,
    DataSourceHealthOut,
    ForecastSlotOut,
    LandingSiteOut,
    SiteRatingOut,
    SiteStatusResponse,
    StatusSlotOut,
)
from app.core.config import get_settings
from app.core.dependencies import build_status_etag
from app.core.exceptions import NotFoundError

logger = logging.getLogger(__name__)

_REASON_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "HIGH_WAVE": "High sea waves forecast",
        "STEEP_WAVE_PERIOD": "Steep short-period waves",
        "HIGH_WIND": "Strong coastal winds",
        "STRONG_CURRENT": "Strong sea currents",
        "OFFICIAL_WARNING": "Active official marine warning",
        "CYCLONE_WARNING": "Active cyclone warning",
        "STALE_OR_MISSING_DATA": "Forecast data stale or missing",
        "ANOMALOUS_DATA": "Forecast failed quality validation",
    },
    "kn": {
        "HIGH_WAVE": "ಎತ್ತರದ ಸಮುದ್ರ ಅಲೆಗಳ ಮುನ್ಸೂಚನೆ",
        "STEEP_WAVE_PERIOD": "ಕಡಿದಾದ ಅಲೆಗಳ ಅವಧಿ",
        "HIGH_WIND": "ಬಲವಾದ ಕರಾವಳಿ ಗಾಳಿ",
        "STRONG_CURRENT": "ಬಲವಾದ ಸಮುದ್ರ ಪ್ರವಾಹ",
        "OFFICIAL_WARNING": "ಅಧಿಕೃತ ಸಮುದ್ರ ಎಚ್ಚರಿಕೆ ಜಾರಿಯಲ್ಲಿದೆ",
        "CYCLONE_WARNING": "ಚಂಡಮಾರುತ ಎಚ್ಚರಿಕೆ ಜಾರಿಯಲ್ಲಿದೆ",
        "STALE_OR_MISSING_DATA": "ಮುನ್ಸೂಚನೆ ಡೇಟಾ ಹಳೆಯದಾಗಿದೆ ಅಥವಾ ಲಭ್ಯವಿಲ್ಲ",
        "ANOMALOUS_DATA": "ಡೇಟಾ ಗುಣಮಟ್ಟ ಪರೀಕ್ಷೆ ವಿಫಲವಾಗಿದೆ",
    },
    "hi": {
        "HIGH_WAVE": "ऊंची समुद्री लहरों का पूर्वानुमान",
        "STEEP_WAVE_PERIOD": "तेज़ और छोटी अवधि की लहरें",
        "HIGH_WIND": "तेज़ तटीय हवाएं",
        "STRONG_CURRENT": "तेज़ समुद्री धाराएं",
        "OFFICIAL_WARNING": "आधिकारिक समुद्री चेतावनी सक्रिय है",
        "CYCLONE_WARNING": "चक्रवात चेतावनी सक्रिय है",
        "STALE_OR_MISSING_DATA": "पूर्वानुमान डेटा पुराना या अनुपलब्ध है",
        "ANOMALOUS_DATA": "पूर्वानुमान डेटा गुणवत्ता जांच विफल",
    },
}


@dataclass(frozen=True, slots=True)
class StatusTransitionEvent:
    site_id: UUID
    slot_start: datetime
    previous_level: str | None
    new_level: str
    reason_codes: list[str]


def _localize_reasons(codes: list[str], lang: str) -> list[str]:
    lang_map = _REASON_LABELS.get(lang) or _REASON_LABELS["en"]
    en_map = _REASON_LABELS["en"]
    return [lang_map.get(code, en_map.get(code, code)) for code in codes]


def _localized_site_name(site: LandingSite, lang: str) -> str:
    if lang == "kn" and site.name_kn:
        return site.name_kn
    if lang == "hi" and site.name_hi:
        return site.name_hi
    return site.name_en


class AdvisoryService:
    """Service layer for landing sites, 3-hour advisory statuses, forecasts, and ratings."""

    async def list_sites(
        self,
        db: AsyncSession,
        *,
        district: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        limit: int = 100,
    ) -> list[LandingSiteOut]:
        geom_col = cast(LandingSite.location, Geography) if False else LandingSite.location
        stmt = select(
            LandingSite,
            func.ST_Y(geom_col).label("lat"),
            func.ST_X(geom_col).label("lon"),
        ).where(LandingSite.is_active.is_(True))

        if district:
            stmt = stmt.where(LandingSite.district.ilike(district.strip()))

        if lat is not None and lon is not None:
            ref_point = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
            stmt = stmt.order_by(
                func.ST_Distance(cast(LandingSite.location, Geography), cast(ref_point, Geography))
            )
        else:
            stmt = stmt.order_by(LandingSite.district, LandingSite.name_en)

        stmt = stmt.limit(limit)
        rows = (await db.execute(stmt)).all()
        return [
            LandingSiteOut(
                id=site.id,
                code=site.code,
                name=site.name_en,
                name_en=site.name_en,
                name_kn=site.name_kn,
                name_hi=site.name_hi,
                district=site.district,
                state=site.state,
                harbor_type=site.harbor_type,
                lat=float(site_lat),
                lon=float(site_lon),
                exposure_factor=site.exposure_factor,
                hazard_radius_m=site.hazard_radius_m,
                is_active=site.is_active,
            )
            for site, site_lat, site_lon in rows
        ]

    async def get_site(self, db: AsyncSession, site_id: UUID) -> LandingSiteOut:
        stmt = select(
            LandingSite,
            func.ST_Y(LandingSite.location).label("lat"),
            func.ST_X(LandingSite.location).label("lon"),
        ).where(LandingSite.id == site_id)
        row = (await db.execute(stmt)).first()
        if row is None:
            raise NotFoundError("Landing site not found.", code="SITE_NOT_FOUND")
        site, site_lat, site_lon = row
        return LandingSiteOut(
            id=site.id,
            code=site.code,
            name=site.name_en,
            name_en=site.name_en,
            name_kn=site.name_kn,
            name_hi=site.name_hi,
            district=site.district,
            state=site.state,
            harbor_type=site.harbor_type,
            lat=float(site_lat),
            lon=float(site_lon),
            exposure_factor=site.exposure_factor,
            hazard_radius_m=site.hazard_radius_m,
            is_active=site.is_active,
        )

    async def get_site_status(
        self,
        db: AsyncSession,
        site_id: UUID,
        lang: str = "kn",
    ) -> SiteStatusResponse:
        site = await self.get_site(db, site_id)
        settings = get_settings()
        now = datetime.now(UTC)

        rows = list(
            await db.scalars(
                select(StatusCache)
                .where(StatusCache.site_id == site_id)
                .order_by(StatusCache.slot_start.asc())
                .limit(24)
            )
        )

        slots: list[StatusSlotOut] = []
        for row in rows:
            stale = is_forecast_stale(row.last_updated, now, settings.MAX_FORECAST_AGE_H)
            if stale:
                codes = [ReasonCode.STALE_OR_MISSING_DATA.value]
                risk_level = RiskLevel.NO_DATA.value
            else:
                codes = list(row.reason_codes or [])
                risk_level = row.risk_level

            slots.append(
                StatusSlotOut(
                    slot_start=row.slot_start,
                    slot_end=row.slot_end,
                    risk_level=risk_level,  # type: ignore[arg-type]
                    reasons_localized=_localize_reasons(codes, lang),
                    reason_codes=codes,
                    source=row.source,
                    is_official=row.is_official,
                    last_updated=row.last_updated,
                    disclaimer=OFFICIAL_WARNING_DISCLAIMER,
                )
            )

        if not slots:
            fallback_codes = [ReasonCode.STALE_OR_MISSING_DATA.value]
            current = StatusSlotOut(
                slot_start=now,
                slot_end=now + timedelta(hours=3),
                risk_level="NO_DATA",
                reasons_localized=_localize_reasons(fallback_codes, lang),
                reason_codes=fallback_codes,
                source="NONE",
                is_official=False,
                last_updated=now,
                disclaimer=OFFICIAL_WARNING_DISCLAIMER,
            )
            return SiteStatusResponse(
                site=site,
                current_status=current,
                slots_3day=[],
                last_updated=now,
                disclaimer=OFFICIAL_WARNING_DISCLAIMER,
            )

        current = next((s for s in slots if s.slot_end >= now), slots[0])
        return SiteStatusResponse(
            site=site,
            current_status=current,
            slots_3day=slots,
            last_updated=current.last_updated,
            disclaimer=OFFICIAL_WARNING_DISCLAIMER,
        )

    async def get_compact_summary(
        self,
        db: AsyncSession,
        site_id: UUID,
        lang: str = "kn",
    ) -> tuple[CompactSiteSummaryOut, str]:
        status_resp = await self.get_site_status(db, site_id, lang=lang)
        latest_rating = await db.scalar(
            select(SiteRating)
            .where(SiteRating.site_id == site_id)
            .order_by(SiteRating.slot_start.desc())
            .limit(1)
        )
        rating_val = (
            latest_rating.rating
            if latest_rating is not None and latest_rating.rating in ("Calm", "Moderate", "Rough")
            else None
        )
        short_reason = (
            status_resp.current_status.reasons_localized[0]
            if status_resp.current_status.reasons_localized
            else status_resp.current_status.risk_level
        )
        summary = CompactSiteSummaryOut(
            site_code=status_resp.site.code,
            site_name=status_resp.site.name_kn
            if lang == "kn" and status_resp.site.name_kn
            else status_resp.site.name,
            risk_level=status_resp.current_status.risk_level,
            short_reason=short_reason,
            rating=rating_val,  # type: ignore[arg-type]
            source=status_resp.current_status.source,
            is_official=status_resp.current_status.is_official,
            last_updated=status_resp.last_updated,
            disclaimer=OFFICIAL_WARNING_DISCLAIMER,
        )
        etag = build_status_etag(status_resp.last_updated, lang, status_resp.site.code)
        return summary, etag

    async def get_site_forecasts(
        self, db: AsyncSession, site_id: UUID
    ) -> list[ForecastSlotOut]:
        await self.get_site(db, site_id)
        rows = list(
            await db.scalars(
                select(Forecast)
                .where(Forecast.site_id == site_id)
                .order_by(Forecast.slot_start.asc())
                .limit(24)
            )
        )
        return [ForecastSlotOut.model_validate(row) for row in rows]

    async def get_site_rating(
        self, db: AsyncSession, site_id: UUID, lang: str = "kn"
    ) -> SiteRatingOut:
        await self.get_site(db, site_id)
        row = await db.scalar(
            select(SiteRating)
            .where(SiteRating.site_id == site_id)
            .order_by(SiteRating.slot_start.desc())
            .limit(1)
        )
        if row is None:
            raise NotFoundError("No site rating computed yet.", code="RATING_NOT_FOUND")
        return SiteRatingOut(
            site_id=row.site_id,
            slot_start=row.slot_start,
            rating=row.rating,  # type: ignore[arg-type]
            score=row.score,
            disclaimer=RATING_DISCLAIMER,
            computed_at=row.computed_at,
        )

    async def recompute_all_sites(
        self,
        db: AsyncSession,
        *,
        thresholds: ThresholdConfig | None = None,
        official_warnings: list[OfficialWarning] | None = None,
        now: datetime | None = None,
    ) -> list[StatusTransitionEvent]:
        """Evaluate latest forecast slots for all active landing sites and upsert cache."""
        cfg = thresholds or load_threshold_config()
        settings = get_settings()
        eval_now = now or datetime.now(UTC)
        warnings = official_warnings or []
        sites = list(
            await db.scalars(select(LandingSite).where(LandingSite.is_active.is_(True)))
        )

        transitions: list[StatusTransitionEvent] = []
        for site in sites:
            site_warnings = [w for w in warnings if w.site_id in (None, str(site.id))]
            forecasts = list(
                await db.scalars(
                    select(Forecast)
                    .where(Forecast.site_id == site.id)
                    .order_by(Forecast.slot_start.asc(), Forecast.fetched_at.desc())
                )
            )
            if not forecasts:
                continue

            # Deduplicate by slot_start (prefer official, then latest fetched_at).
            by_slot: dict[datetime, Forecast] = {}
            for fc in forecasts:
                existing = by_slot.get(fc.slot_start)
                if existing is None or (fc.is_official and not existing.is_official):
                    by_slot[fc.slot_start] = fc

            for slot_start, fc in by_slot.items():
                prev = await db.scalar(
                    select(StatusCache.risk_level).where(
                        StatusCache.site_id == site.id,
                        StatusCache.slot_start == slot_start,
                    )
                )
                status_res = evaluate_slot(
                    fc,
                    quality_ok=fc.is_valid,
                    official_warnings=site_warnings,
                    thresholds=cfg,
                    exposure_factor=site.exposure_factor,
                    now=eval_now,
                    max_forecast_age_h=settings.MAX_FORECAST_AGE_H,
                )
                reason_values = [r.value for r in status_res.reason_codes]
                stmt = (
                    pg_insert(StatusCache)
                    .values(
                        site_id=site.id,
                        slot_start=slot_start,
                        slot_end=fc.slot_end,
                        risk_level=status_res.level.value,
                        reason_codes=reason_values,
                        source=status_res.source,
                        is_official=status_res.is_official,
                        last_updated=status_res.updated_at,
                    )
                    .on_conflict_do_update(
                        constraint="uq_status_cache_site_slot",
                        set_={
                            "slot_end": fc.slot_end,
                            "risk_level": status_res.level.value,
                            "reason_codes": reason_values,
                            "source": status_res.source,
                            "is_official": status_res.is_official,
                            "last_updated": status_res.updated_at,
                        },
                    )
                )
                await db.execute(stmt)

                rating_res = compute_site_rating(fc, site.exposure_factor, cfg.rating_weights)
                if (
                    rating_res.rating != ConditionRating.UNAVAILABLE
                    and rating_res.score is not None
                ):
                    rating_stmt = (
                        pg_insert(SiteRating)
                        .values(
                            site_id=site.id,
                            slot_start=slot_start,
                            rating=rating_res.rating.value,
                            score=rating_res.score,
                            factors_jsonb=rating_res.factors,
                            computed_at=eval_now,
                        )
                        .on_conflict_do_update(
                            constraint="uq_site_ratings_site_slot",
                            set_={
                                "rating": rating_res.rating.value,
                                "score": rating_res.score,
                                "factors_jsonb": rating_res.factors,
                                "computed_at": eval_now,
                            },
                        )
                    )
                    await db.execute(rating_stmt)

                if status_res.level == RiskLevel.NO_GO and prev != RiskLevel.NO_GO.value:
                    transitions.append(
                        StatusTransitionEvent(
                            site_id=site.id,
                            slot_start=slot_start,
                            previous_level=prev,
                            new_level=status_res.level.value,
                            reason_codes=reason_values,
                        )
                    )

        await db.commit()
        return transitions

    async def get_data_source_health(self, db: AsyncSession) -> list[DataSourceHealthOut]:
        rows = list(
            await db.scalars(
                select(DataSourceHealth)
                .order_by(DataSourceHealth.checked_at.desc())
                .limit(50)
            )
        )
        return [DataSourceHealthOut.model_validate(row) for row in rows]

    async def notify_web_push_stub(
        self, site_id: UUID, event: StatusTransitionEvent
    ) -> None:
        logger.info(
            "Web push stub: site=%s slot=%s %s -> %s",
            site_id,
            event.slot_start.isoformat(),
            event.previous_level,
            event.new_level,
        )

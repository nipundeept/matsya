"""Scheduled Jobs 7-9: daily alerts, overdue trip monitor, and nightly cleanup."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import Forecast
from app.alerts.service import AlertService
from app.core.config import get_settings
from app.core.database import async_session_factory
from app.safety.service import TripService
from app.users.models import (
    LoginCodeStatus,
    NumberChangeRequest,
    NumberChangeStatus,
    User,
    WebsiteLoginCode,
)

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


@asynccontextmanager
async def _session_scope(db: AsyncSession | None):
    if db is not None:
        yield db
        return
    async with async_session_factory() as session:
        yield session


async def run_daily_advisory_dispatch_job(db: AsyncSession | None = None) -> int:
    """Job 7 (1 min): dispatch daily personalized advisories matching IST minute."""
    now_ist = datetime.now(IST)
    async with _session_scope(db) as session:
        count = await AlertService().dispatch_daily_due_alerts(session, now_ist)
        if count:
            logger.info("Dispatched %d daily advisories at %s", count, now_ist.isoformat())
        return count


async def run_overdue_trip_monitor_job(db: AsyncSession | None = None) -> dict[str, int]:
    """Job 8 (1 min): send fisherman overdue reminders and escalate past grace window."""
    settings = get_settings()
    now = datetime.now(UTC)
    async with _session_scope(db) as session:
        res = await TripService().process_overdue_trips(
            session, now=now, grace_minutes=settings.TRIP_GRACE_MINUTES
        )
        metrics = {
            "reminded": len(res.reminded_trip_ids),
            "escalated": len(res.escalated_trip_ids),
        }
        if metrics["reminded"] or metrics["escalated"]:
            logger.info("Overdue trip monitor: %s", metrics)
        return metrics


async def run_nightly_cleanup_job(db: AsyncSession | None = None) -> dict[str, int]:
    """Job 9 (nightly IST): expire auth codes, finalize cooling-off swaps, prune old data."""
    settings = get_settings()
    now = datetime.now(UTC)

    async with _session_scope(db) as session:
        # 1. Expire pending website login codes past expires_at.
        res_login = await session.execute(
            update(WebsiteLoginCode)
            .where(
                WebsiteLoginCode.status == LoginCodeStatus.PENDING.value,
                WebsiteLoginCode.expires_at < now,
            )
            .values(status=LoginCodeStatus.EXPIRED.value)
        )

        # 2. Expire old pending number-change requests.
        res_nc_exp = await session.execute(
            update(NumberChangeRequest)
            .where(
                NumberChangeRequest.status == NumberChangeStatus.PENDING.value,
                NumberChangeRequest.expires_at < now,
            )
            .values(status=NumberChangeStatus.EXPIRED.value)
        )

        # 3. Complete number-change requests whose cooling_off_until has elapsed.
        cooled = list(
            await session.scalars(
                select(NumberChangeRequest).where(
                    NumberChangeRequest.status == NumberChangeStatus.COOLING_OFF.value,
                    NumberChangeRequest.cooling_off_until <= now,
                )
            )
        )
        completed_swaps = 0
        for req in cooled:
            user = await session.get(User, req.user_id)
            if user is not None:
                user.phone_number = req.new_phone
                user.tokens_valid_after = now
            req.status = NumberChangeStatus.COMPLETED.value
            completed_swaps += 1

        # 4. Prune old forecasts (> 14 days).
        cutoff_fc = now - timedelta(days=14)
        res_fc = await session.execute(delete(Forecast).where(Forecast.fetched_at < cutoff_fc))
        await session.commit()

        # 5. Clean old cached TTS/STT audio files (> 7 days).
        audio_cutoff_ts = (now - timedelta(days=7)).timestamp()
        cache_dir = Path(settings.AUDIO_CACHE_DIR)

        def _prune_audio() -> int:
            removed = 0
            if not cache_dir.exists():
                return 0
            for f in cache_dir.glob("*.wav"):
                if f.is_file() and f.stat().st_mtime < audio_cutoff_ts:
                    f.unlink(missing_ok=True)
                    removed += 1
            return removed

        audio_removed = await asyncio.to_thread(_prune_audio)

        metrics = {
            "expired_login_codes": res_login.rowcount or 0,
            "expired_number_changes": res_nc_exp.rowcount or 0,
            "completed_number_changes": completed_swaps,
            "pruned_forecasts": res_fc.rowcount or 0,
            "removed_audio_files": audio_removed,
        }
        logger.info("Nightly cleanup complete: %s", metrics)
        return metrics

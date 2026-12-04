# FILE:                  backend/app/safety/trips.py
# PURPOSE:               Manages sea-trip return-time check-ins (start, extend, safe check-in) and overdue escalation from fisherman reminder to opted-in family alert.
# FEATURES:              Return-time check-in (F20)
# TECH:                  SQLAlchemy async queries, `TIMESTAMPTZ`, `TRIP_GRACE_MINUTES`, `MessagingProvider`, `advisory/templates.py`.
# CONTENTS TO IMPLEMENT:
#   - `class TripService`:
#     * `async def start_trip(db, user: User, data: TripStartIn) -> TripOut` (ensures at most one active trip per user or closes prior safely)
#     * `async def get_active_trip(db, user_id: UUID) -> TripOut | None`
#     * `async def extend_trip(db, user: User, trip_id: UUID, new_expected_return_at: datetime) -> TripOut`
#     * `async def checkin_safe(db, user: User, trip_id: UUID) -> TripOut` (sets `status="SAFE"`, `checked_in_at=now`)
#     * `async def process_overdue_trips(db, now: datetime, grace_minutes: int, messaging: MessagingProvider) -> tuple[int, int]`
#       (1. `ACTIVE`/`EXTENDED` past `deadline + TRIP_GRACE_MINUTES` -> send reminder to fisherman, set `OVERDUE_REMINDED`, `reminder_sent_at`;
#        2. `OVERDUE_REMINDED` past escalation delay without check-in -> alert ONLY `ACTIVE` opted-in emergency contacts, set `ESCALATED`, `escalated_at`)
# INPUTS:                Authenticated `User`, `TripStartIn`, `TRIP_GRACE_MINUTES` from `Settings`, current UTC/IST time.
# OUTPUTS:               Updated `Trip` records and deterministic template reminder/escalation messages.
# CONNECTS TO:           app/safety/models.py, app/users/models.py, app/advisory/templates.py, app/whatsapp/client.py, app/jobs/safety_jobs.py, app/safety/router.py.
# DATA NOTES:            Use `extended_until` as the effective deadline when present, otherwise `expected_return_at`.
# GOTCHAS:               Never escalate directly to family contacts without first sending the fisherman reminder and waiting the configured escalation buffer; only message `ACTIVE` opted-in contacts.
# TODO:                  1) Implement trip start/active/extend/checkin lifecycle 2) Implement two-stage `process_overdue_trips` state transitions with idempotent timestamps.

from app.safety.service import TripService

__all__ = ["TripService"]


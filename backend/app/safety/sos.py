# FILE:                  backend/app/safety/sos.py
# PURPOSE:               Handles one-tap SOS emergency broadcasts to opted-in contacts and false-alarm cancellation with mandatory safety disclaimers.
# FEATURES:              One-tap SOS (F16), Opt-in contact enforcement (F18), WhatsApp SOS menu (F24)
# TECH:                  PostGIS Point (`SRID 4326`), `MessagingProvider` (WhatsApp template + SMS fallback), `advisory/templates.py`, `AlertLog`.
# CONTENTS TO IMPLEMENT:
#   - `class SosService`:
#     * `async def trigger_sos(db, user: User, lat: float, lon: float, messaging: MessagingProvider) -> SosEventOut`
#       (persists `SosEvent`, queries ONLY `emergency_contacts` with `opt_in_status == "ACTIVE"`, builds GPS map link, sends preset localized SOS template, logs to `alert_log`)
#     * `async def cancel_sos(db, user: User, sos_id: UUID, messaging: MessagingProvider) -> SosEventOut`
#       (verifies ownership, marks `CANCELLED`, sends false-alarm cancellation notice to notified `ACTIVE` contacts)
# INPUTS:                Authenticated `User`, GPS `(lat, lon)`, active opted-in `EmergencyContact` rows, `MessagingProvider`.
# OUTPUTS:               `SosEvent` row, outbound WhatsApp/SMS alerts, and `SosEventOut` with cellular-coverage warning and EPIRB/VHF disclaimer.
# CONNECTS TO:           app/safety/models.py, app/users/models.py, app/advisory/templates.py, app/whatsapp/client.py, app/alerts/models.py.
# DATA NOTES:            Store `ST_SetSRID(ST_MakePoint(lon, lat), 4326)` in `sos_events.location`.
# GOTCHAS:               NEVER message `PENDING`, `DECLINED`, or `REVOKED` contacts. Always return explicit warning that cellular/data coverage is required and SOS is NOT a substitute for EPIRB/VHF.
# TODO:                  1) Implement `trigger_sos` filtering strictly on `opt_in_status == 'ACTIVE'` 2) Implement `cancel_sos` false-alarm broadcast 3) Attach localized disclaimers.

from app.safety.service import SosService

__all__ = ["SosService"]


# FILE:                  backend/app/safety/helplines.py
# PURPOSE:               Manages and serves official emergency helpline directory entries for tap-to-call Web UI and WhatsApp SOS menus.
# FEATURES:              Call Coast Guard or helpline (F17), Safe route helplines (F19), WhatsApp SOS menu (F24)
# TECH:                  SQLAlchemy async CRUD over `helplines`.
# CONTENTS TO IMPLEMENT:
#   - `class HelplineService`:
#     * `async def list_active_helplines(db, lang: str) -> list[HelplineOut]` (ordered by `display_order`)
#     * `async def upsert_helpline(db, data: HelplineAdminIn, helpline_id: UUID | None = None) -> HelplineOut` (admin-editable)
#     * `async def deactivate_helpline(db, helpline_id: UUID) -> None`
# INPUTS:                User language (`kn`/`en`/`hi`) or admin CRUD payload.
# OUTPUTS:               Localized `HelplineOut` records for tap-to-call `tel:` links and WhatsApp contact/button payloads.
# CONNECTS TO:           app/safety/models.py, app/safety/routing.py, app/safety/router.py, app/admin/router.py, app/whatsapp/flows_safety.py.
# DATA NOTES:            Helpline numbers come exclusively from verified seeds or `/admin` updates—never hardcoded defaults in Python.
# GOTCHAS:               The backend does not initiate phone calls; it only serves verified directory numbers.
# TODO:                  1) Implement localized read query 2) Implement admin create/update/deactivate methods.

from app.safety.service import HelplineService

__all__ = ["HelplineService"]


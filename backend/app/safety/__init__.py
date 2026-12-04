# FILE:                  backend/app/safety/__init__.py
# PURPOSE:               Public exports and Track 3 boundary marker for SOS emergencies, helplines, safe-location geo-routing, trip check-ins, and restricted geofences.
# FEATURES:              One-tap SOS (F16), Helplines (F17), Safe route (F19), Trip check-in (F20), Restricted-zone alert (F21)
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `router`, `SosService`, `SafeRoutingService`, `TripService`, `GeofenceService`, `HelplineService`
#   - `__all__` list
# INPUTS:                Submodules in `app/safety/`.
# OUTPUTS:               Clean import surface for `app/main.py`, `app/jobs/safety_jobs.py`, and `app/whatsapp/flows_safety.py`.
# CONNECTS TO:           app/safety/*.py.
# DATA NOTES:            Track 3 relies on PostGIS `SRID 4326` and strictly gates emergency broadcasts on opted-in `ACTIVE` contacts.
# GOTCHAS:               Every SOS and safe-route output must include regulatory disclaimers (not EPIRB/VHF; guidance, not navigation).
# TODO:                  1) Export `router` and Track 3 service classes.

from app.safety.router import router
from app.safety.routing import SafeRoutingService
from app.safety.service import GeofenceService, HelplineService, SosService, TripService

__all__ = [
    "router",
    "SosService",
    "SafeRoutingService",
    "TripService",
    "GeofenceService",
    "HelplineService",
]


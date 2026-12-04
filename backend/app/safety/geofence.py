# FILE:                  backend/app/safety/geofence.py
# PURPOSE:               Optional PostGIS geofence evaluator checking coordinates against authoritative restricted or protected marine zone polygons.
# FEATURES:              Restricted-zone alert (F21), Safe-route exclusion (F19)
# TECH:                  GeoAlchemy2 / PostGIS `ST_Intersects`, `ST_DWithin` over `restricted_zones` (`SRID 4326`).
# CONTENTS TO IMPLEMENT:
#   - `class GeofenceService`:
#     * `async def check_point(db, lat: float, lon: float, now: datetime | None = None) -> GeofenceCheckOut`
#       (counts active rows in `restricted_zones`; if 0 rows, returns `GeofenceCheckOut(in_restricted_zone=False, zones=[], dataset_populated=False)` cleanly;
#        otherwise runs `ST_Intersects(geom, ST_SetSRID(ST_MakePoint(lon, lat), 4326))` respecting `active_from`/`active_to`)
# INPUTS:                GPS `(lat, lon)`, `restricted_zones` PostGIS table.
# OUTPUTS:               `GeofenceCheckOut` indicating any overlapping authoritative zones.
# CONNECTS TO:           app/safety/models.py, app/safety/routing.py, app/safety/router.py.
# DATA NOTES:            Active only when dataset rows exist; never fabricate polygons.
# GOTCHAS:               Ensure `ST_MakePoint(lon, lat)` passes longitude first, latitude second.
# TODO:                  1) Implement empty-table short-circuit 2) Implement PostGIS `ST_Intersects` query with active time window filter.

from app.safety.service import GeofenceService

__all__ = ["GeofenceService"]


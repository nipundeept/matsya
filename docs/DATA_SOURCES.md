# External Data Sources & Adapter Catalog (`docs/DATA_SOURCES.md`)

All external feeds sit behind abstract `BaseDataAdapter` interfaces in `backend/app/ingestion/`. Every ingested record is tagged with `source` and `is_official: bool`, validated in `advisory/quality.py` (for forecasts), and recorded in `satellite_provenance` (for Earth Observation products).

> **Important:** Access endpoints, dataset IDs, and credentials marked `TODO` must be verified directly with the respective official or upstream providers before live ingestion. Nothing is hardcoded or invented in this scaffold.

---

## Summary of All 9 Data Sources

| # | Source Name | Adapter File | `is_official` | Access Method | License / Attribution | Update Cadence & Latency | Fallback Behavior |
|---|---|---|---|---|---|---|---|
| 1 | **INCOIS Ocean State Forecast (OSF)** | `backend/app/ingestion/incois_ocean.py` | `True` | `TODO: confirm` (official API/feed/partnership format) | `TODO: confirm INCOIS terms & attribution` | Scheduled every **3 hours**; latency `TODO: confirm` | Falls back to Source #2 (`FallbackMarineAdapter`, tagged `is_official=False`) or `NO_DATA` if stale/unavailable |
| 2 | **Non-Official Fallback Marine Forecast** | `backend/app/ingestion/fallback_marine.py` | `False` | `TODO: confirm` (e.g., open marine forecast API) | `TODO: confirm provider license (e.g., CC-BY / open API terms)` | Scheduled every **3 hours** (only when INCOIS unavailable) | If unavailable, stale (`> MAX_FORECAST_AGE_H`), or anomalous -> forces `NO_DATA` |
| 3 | **IMD Cyclone & Severe Weather Warnings** | `backend/app/ingestion/imd_cyclone.py` | `True` | `TODO: confirm` (IMD RSMC / CAP XML / GeoJSON bulletin feed) | `TODO: confirm IMD official bulletin attribution` | Polled every **30 minutes**; latency `TODO: confirm` | Logs `ERROR` to `data_source_health`; retains last active non-expired warning; never fabricates warnings |
| 4 | **INCOIS Potential Fishing Zone (PFZ)** | `backend/app/ingestion/incois_pfz.py` | `True` | `TODO: confirm` (INCOIS PFZ Karnataka sector bulletin/API) | `TODO: confirm INCOIS PFZ attribution` | Scheduled **daily**; unavailable under heavy cloud or monsoon ban | Returns empty payload + official INCOIS portal reference note (`F11`) |
| 5 | **INCOIS Algal Bloom Information Service (ABIS)** | `backend/app/ingestion/incois_bloom.py` | `True` | `TODO: confirm` (INCOIS ABIS bulletin feed) | `TODO: confirm INCOIS attribution` | Scheduled **daily**; latency `TODO: confirm` | Satellite bloom watch (`F15`) runs independently using Chl-a/SST anomalies and notes absence of official cross-ref |
| 6 | **NASA GIBS (WMTS / Tiles)** | `backend/app/ingestion/nasa_gibs.py` | `False` (NASA EOSDIS imagery) | `TODO: confirm` WMTS/XYZ layer IDs & tile matrix sets | NASA EOSDIS Earthdata open data policy (`TODO: confirm attribution string`) | Scheduled **daily**; near-real-time pass lag several hours (`TODO: confirm`) | Falls back to most recent available satellite pass date and records exact `pass_timestamp` in `satellite_provenance` |
| 7 | **Copernicus Marine Service** | `backend/app/ingestion/copernicus_marine.py` | `False` | `COPERNICUS_MARINE_USER` / `PASSWORD`; dataset IDs `TODO: confirm` | Copernicus Marine Service license (`TODO: confirm attribution`) | Scheduled **daily**; NRT processing lag (`TODO: confirm`) | Logs to `data_source_health`; skips EO derived layers cleanly without affecting `status_cache` |
| 8 | **ISRO MOSDAC** | `backend/app/ingestion/isro_mosdac.py` | `True` (ISRO EO) | `MOSDAC_USER` / `PASSWORD` (registration `TODO`); product IDs `TODO: confirm` | `TODO: confirm ISRO MOSDAC data policy & attribution` | Scheduled **daily** (Oceansat/INSAT passes); latency `TODO: confirm` | Degrades gracefully to NASA GIBS / Copernicus Marine; logs `data_source_health` |
| 9 | **OpenStreetMap / Overpass Places** | `backend/app/ingestion/osm_places.py` | `False` | `TODO: confirm` Overpass QL endpoint & rate limits | Open Database License (ODbL) — `© OpenStreetMap contributors` | **Offline / admin seeding only** (never queried live during SOS/routing) | Safe-route engine (`F19`) reads strictly from pre-seeded PostGIS `safe_locations` |

---

## Quality Gate & Provenance Rules

1. **Freshness & Anomaly Check (`F2`):** Every forecast batch passes through `backend/app/advisory/quality.py` (range validation, `MAX_FORECAST_AGE_H` staleness check, Isolation Forest / rolling z-score anomaly detection) and logs status to `data_source_health`.
2. **Satellite Provenance (`F14`):** Every EO artifact records `satellite_name`, `sensor_name`, `product_id`, `parameter`, `pass_timestamp`, `spatial_resolution_m`, `processing_timestamp`, `cloud_cover_pct`, and `source_url` in `satellite_provenance` for the `"satellite data used today"` endpoint.
3. **Cloud-Cover Honesty (`F15`):** When coastal satellite passes are obscured by clouds, `ocean_indicators` and `bloom_alerts` set `cloud_obscured=True` and emit `"no clear pass"` rather than interpolating missing pixels.

# Project Map — Fisher Safety App

This document is the master index of every folder and file in the **Fisher Safety App** repository. Each entry specifies the relative file path, its single-responsibility purpose, the feature IDs it serves (`F1`–`F26`), and the suggested **Hackathon Track Owner** so 3–5 teammates can work in parallel with minimal Git merge conflicts.

## Hackathon Track Ownership Legend

| Track ID | Track Name | Scope |
|---|---|---|
| **Track 1** | Core Advisory & Rules | Deterministic Go/Caution/No-Go engine, data quality gate, site condition rating, localized templates, daily & urgent alerts |
| **Track 2** | Space/EO & GIS | Satellite SST/Chl-a layers, ocean front detection, fish aggregation index, official PFZ, bloom watch, cyclone tracking, EO provenance |
| **Track 3** | Safety & Geo-Routing | One-tap SOS, emergency contact opt-in, helpline directory, safe-location routing (PostGIS + OSRM), trip check-in timer, restricted-zone geofencing |
| **Track 4** | WhatsApp & Voice/RAG | WhatsApp Cloud API webhook & FSM flows, Meta templates, Bhashini/open-source STT/TTS/translation, intent classifier, grounded `pgvector` + Anthropic RAG |
| **Track 5** | Platform, DB & Ingestion | Docker/Makefile, FastAPI app core, Alembic + PostGIS/pgvector schema, data source adapters, APScheduler jobs, admin routes, scripts, test harness |

---

## 1. Repository Root, Documentation & Frontend Placeholder

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `.env.example` | Environment variable template listing required secrets and settings without values | Platform, F1–F26 | Track 5: Platform, DB & Ingestion |
| `.gitignore` | Git ignore rules for Python, Docker volumes, audio cache, and local secrets | Platform | Track 5: Platform, DB & Ingestion |
| `Makefile` | Developer commands for `up`, `down`, `logs`, `migrate`, `seed`, `test`, `lint`, and `openapi` | Platform | Track 5: Platform, DB & Ingestion |
| `docker-compose.yml` | Local-first multi-container orchestration for Postgres+PostGIS+pgvector and FastAPI backend | Platform | Track 5: Platform, DB & Ingestion |
| `README.md` | Project overview, value proposition, quick-start guide, track workflow, and master architecture diagram | Documentation | Track 5: Platform, DB & Ingestion |
| `docs/PROJECT_MAP.md` | Master index of every file in the repository with purpose, feature IDs, and track owner | Documentation | Track 5: Platform, DB & Ingestion |
| `docs/ARCHITECTURE.md` | Detailed system architecture with three Mermaid.js diagrams, vertical slices, and dual-channel flows | Documentation | Track 5: Platform, DB & Ingestion |
| `docs/FEATURES.md` | Mapping of all 26 features (`F1`–`F26`) to backend modules, endpoints, and implementation status | Documentation | Track 5: Platform, DB & Ingestion |
| `docs/DATA_SOURCES.md` | Catalog of all 9 external data feeds, access methods (`TODO`), licenses, cadences, and fallbacks | Documentation, F2, F8–F15 | Track 2: Space/EO & GIS |
| `docs/SAFETY_PRINCIPLES.md` | Non-negotiable deterministic rules, `NO_DATA` fail-safe, asymmetric EO rules, and legal disclaimers | Documentation, F1–F26 | Track 1: Core Advisory & Rules |
| `docs/WHATSAPP_FLOWS.md` | WhatsApp FSM state transitions, interactive message formats, 24h window rules, and Meta template checklist | Documentation, F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `docs/assets/architecture.svg` | High-resolution 5-tier vector architecture diagram color-coded by Hackathon Track | Documentation | Track 5: Platform, DB & Ingestion |
| `frontend/README.md` | Mobile-first web app (future PWA) specification, required screens, UX rules, and OpenAPI integration notes | Web Client, F1–F21, F26 | Track 5: Platform, DB & Ingestion |

---

## 2. Backend Build, Database Migrations, Config & Seeds

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `backend/Dockerfile` | FastAPI backend container image including GDAL, GEOS, and PROJ system dependencies | Platform | Track 5: Platform, DB & Ingestion |
| `backend/db/Dockerfile` | PostgreSQL container image preconfigured with PostGIS and `pgvector` extensions | Platform | Track 5: Platform, DB & Ingestion |
| `backend/db/init_extensions.sql` | Database bootstrap script documenting `postgis` and `vector` extension creation | Platform | Track 5: Platform, DB & Ingestion |
| `backend/pyproject.toml` | Python 3.12 dependencies, `pytest` configuration, and `ruff` linter settings | Platform | Track 5: Platform, DB & Ingestion |
| `backend/alembic.ini` | Alembic migration runner configuration | Platform | Track 5: Platform, DB & Ingestion |
| `backend/openapi.yaml` | Exported OpenAPI specification placeholder for the `/api/v1` HTTP contract | Web Client, F1–F21, F26 | Track 5: Platform, DB & Ingestion |
| `backend/alembic/env.py` | Async Alembic migration environment importing all vertical-slice SQLAlchemy models | Platform | Track 5: Platform, DB & Ingestion |
| `backend/alembic/versions/0001_initial_schema.py` | Initial migration creating `postgis`/`vector` extensions, all 31 tables, spatial GIST & vector indexes | F1–F26 | Track 5: Platform, DB & Ingestion |
| `backend/config/thresholds.yaml` | Externalized threshold schema (`TODO` official INCOIS/IMD values) for safety rules and condition ratings | F1, F2, F12 | Track 1: Core Advisory & Rules |
| `backend/config/message_templates.yaml` | Deterministic localized templates (`kn`, `en`, `hi`) for status, alerts, SOS, check-ins, and disclaimers | F1, F3, F4, F16, F20 | Track 1: Core Advisory & Rules |
| `backend/config/whatsapp_meta_templates.yaml` | Meta WhatsApp template definitions (`kn`, `en`, `hi`) marked `TODO: Meta approval required` | F3, F4, F16, F18, F25, F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/config/intent_training.yaml` | Labeled multilingual (`kn`, `en`, `hi`) utterances for training the local intent classifier | F5, F23 | Track 4: WhatsApp & Voice/RAG |
| `backend/seeds/landing_sites.yaml` | Karnataka coastal landing sites seed schema (`TODO` verified coordinates and exposure scores) | F1, F12 | Track 1: Core Advisory & Rules |
| `backend/seeds/safe_locations.yaml` | Sheltered harbours, landing sites, and relief shelters seed schema (`TODO` verified coordinates) | F19 | Track 3: Safety & Geo-Routing |
| `backend/seeds/helplines.yaml` | Official marine helpline directory seed schema (`TODO` verified phone numbers) | F17, F19, F24 | Track 3: Safety & Geo-Routing |
| `backend/seeds/restricted_zones.yaml` | Optional authoritative restricted/protected marine zone polygons seed schema (`TODO` official polygons) | F21 | Track 3: Safety & Geo-Routing |

---

## 3. Backend Core Layer (`backend/app/core/` & Entrypoint)

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `backend/app/__init__.py` | Root application package marker and module boundary summary | Platform | Track 5: Platform, DB & Ingestion |
| `backend/app/main.py` | FastAPI app factory, lifespan setup, `/health`, CORS middleware, and router registration | Platform, F1–F26 | Track 5: Platform, DB & Ingestion |
| `backend/app/core/__init__.py` | Core infrastructure package exports | Platform | Track 5: Platform, DB & Ingestion |
| `backend/app/core/config.py` | `pydantic-settings` configuration reading all environment variables from `.env` | Platform, F1–F26 | Track 5: Platform, DB & Ingestion |
| `backend/app/core/database.py` | Async SQLAlchemy 2.0 engine, `async_sessionmaker`, `Base`, and `get_db` dependency | Platform | Track 5: Platform, DB & Ingestion |
| `backend/app/core/security.py` | JWT creation/verification, `X-Admin-API-Key` validation, and WhatsApp HMAC-SHA256 verification | F25, F26, Admin | Track 5: Platform, DB & Ingestion |
| `backend/app/core/dependencies.py` | FastAPI dependencies for authenticated user resolution and `ETag`/`Cache-Control` response helpers | F7, F26 | Track 5: Platform, DB & Ingestion |
| `backend/app/core/exceptions.py` | Domain exception classes and FastAPI global error handlers | Platform | Track 5: Platform, DB & Ingestion |
| `backend/app/core/protocols.py` | Abstract protocols for `MessagingProvider`, `STTProvider`, `TTSProvider`, `TranslationProvider`, `LandRouterProvider`, `DataSourceAdapter` | F3–F5, F19, Ingestion | Track 5: Platform, DB & Ingestion |

---

## 4. Track 1 — Core Advisory, Quality, Rating & Alerts (`backend/app/advisory/`, `backend/app/alerts/`)

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `backend/app/advisory/__init__.py` | Advisory domain package exports | F1, F2, F7, F12 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/models.py` | SQLAlchemy models for `landing_sites`, `forecasts`, `status_cache`, `site_ratings`, `data_source_health` | F1, F2, F12 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/schemas.py` | Pydantic v2 DTOs for sites, 3-hour status slots, compact offline summaries, ratings, and health | F1, F2, F7, F12 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/quality.py` | Range checks, `MAX_FORECAST_AGE_H` staleness gate, anomaly detection, and `data_source_health` logging | F2 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/rules.py` | Deterministic `GO`/`CAUTION`/`NO_GO`/`NO_DATA` rule engine with worst-factor-wins and official warning override | F1, F2 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/rating.py` | Deterministic weighted `Calm`/`Moderate`/`Rough` site condition scoring with disclaimer | F12 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/templates.py` | Localized template renderer (`kn` -> `en` -> `hi` fallback) with mandatory official warning disclaimers | F1, F3, F4 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/service.py` | Advisory orchestration, `status_cache` persistence, `ETag` generation, and stubbed web-push hook | F1, F2, F7, F12 | Track 1: Core Advisory & Rules |
| `backend/app/advisory/router.py` | `/api/v1/sites/*` and `/api/v1/health/sources` HTTP endpoints | F1, F2, F7, F12 | Track 1: Core Advisory & Rules |
| `backend/app/alerts/__init__.py` | Alerts domain package exports | F3, F4 | Track 1: Core Advisory & Rules |
| `backend/app/alerts/models.py` | SQLAlchemy models for `subscriptions` and `alert_log` with uniqueness constraints | F3, F4 | Track 1: Core Advisory & Rules |
| `backend/app/alerts/schemas.py` | Pydantic v2 schemas for subscription CRUD and alert history responses | F3, F4 | Track 1: Core Advisory & Rules |
| `backend/app/alerts/service.py` | Scheduled daily advisory dispatch and urgent `NO_GO`/official-warning alert fan-out via WhatsApp/SMS | F3, F4 | Track 1: Core Advisory & Rules |
| `backend/app/alerts/router.py` | `/api/v1/subscriptions` and `/api/v1/alerts/history` HTTP endpoints | F3, F4 | Track 1: Core Advisory & Rules |

---

## 5. Track 2 — Space, Earth Observation & GIS (`backend/app/satellite/`)

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `backend/app/satellite/__init__.py` | Satellite & EO domain package exports | F8–F15 | Track 2: Space/EO & GIS |
| `backend/app/satellite/models.py` | SQLAlchemy models for `satellite_provenance`, `ocean_indicators`, `ocean_fronts`, `fish_aggregation_zones`, `pfz_advisories`, `bloom_alerts`, `cyclones`, `cyclone_track_points` | F8–F15 | Track 2: Space/EO & GIS |
| `backend/app/satellite/schemas.py` | Pydantic v2 GeoJSON and EO indicator schemas with provenance and copy-rule caveats | F8–F15 | Track 2: Space/EO & GIS |
| `backend/app/satellite/layers.py` | SST and chlorophyll-a raster tiles/GeoJSON generation and per-site seasonal anomalies | F8 | Track 2: Space/EO & GIS |
| `backend/app/satellite/fronts.py` | Gradient-based ocean front detection (Sobel / Cayula-Cornillon) producing GeoJSON front lines | F9 | Track 2: Space/EO & GIS |
| `backend/app/satellite/fish_index.py` | Heuristic fish aggregation index (distance, bearing, confidence) and official INCOIS PFZ display/fallback | F10, F11 | Track 2: Space/EO & GIS |
| `backend/app/satellite/bloom.py` | Informational algal bloom candidate detector with cloud-cover `"no clear pass"` handling (never alters risk status) | F15 | Track 2: Space/EO & GIS |
| `backend/app/satellite/cyclones.py` | Official IMD cyclone bulletin parser, storm track GeoJSON, and cloud-imagery overlay | F13 | Track 2: Space/EO & GIS |
| `backend/app/satellite/provenance.py` | EO metadata recorder and `"satellite data used today"` query service | F14 | Track 2: Space/EO & GIS |
| `backend/app/satellite/router.py` | `/api/v1/satellite/*` endpoints for layers, fronts, fish zones, PFZ, blooms, cyclones, and provenance | F8–F15 | Track 2: Space/EO & GIS |

---

## 6. Track 3 — Safety, Contacts, Geo-Routing & Check-In (`backend/app/safety/` & `backend/app/users/`)

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `backend/app/safety/__init__.py` | Safety & emergency domain package exports | F16–F21 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/models.py` | SQLAlchemy models for `safe_locations`, `restricted_zones`, `helplines`, `trips`, `sos_events`, `safe_route_requests` | F16–F21 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/schemas.py` | Pydantic v2 schemas for SOS, safe routes, safe locations, trips, geofences, and helplines | F16–F21 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/sos.py` | One-tap SOS broadcast to `ACTIVE` opted-in contacts, false-alarm cancellation, and safety disclaimers | F16 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/routing.py` | Hazard evaluation, PostGIS nearest safe harbour/shelter query, GeoJSON line, and pluggable OSRM routing | F19 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/trips.py` | Trip check-in lifecycle (`start`, `extend`, `checkin`) and overdue reminder-to-family escalation logic | F20 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/geofence.py` | Optional PostGIS restricted-zone geofence checker returning empty cleanly when unpopulated | F21 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/helplines.py` | Official helpline directory query and admin management service | F17 | Track 3: Safety & Geo-Routing |
| `backend/app/safety/router.py` | `/api/v1/safety/*` endpoints for SOS, safe route, safe locations, trips, geofence, and helplines | F16–F21 | Track 3: Safety & Geo-Routing |
| `backend/app/users/__init__.py` | User identity & contacts package exports | F18, F22, F25, F26 | Track 3: Safety & Geo-Routing |
| `backend/app/users/models.py` | SQLAlchemy models for `users`, `emergency_contacts`, `number_change_requests`, `website_login_codes` | F18, F22, F25, F26 | Track 3: Safety & Geo-Routing |
| `backend/app/users/schemas.py` | Pydantic v2 schemas for user profile, contact opt-in CRUD, WhatsApp web login, and JWT tokens | F18, F25, F26 | Track 3: Safety & Geo-Routing |
| `backend/app/users/service.py` | User lifecycle, emergency contact `YES` opt-in workflow, two-sided number change, and web login verification | F18, F22, F25, F26 | Track 3: Safety & Geo-Routing |
| `backend/app/users/router.py` | `/api/v1/auth/*` and `/api/v1/users/*` HTTP endpoints | F18, F25, F26 | Track 3: Safety & Geo-Routing |

---

## 7. Track 4 — WhatsApp Channel, Voice Assistant & Grounded RAG (`backend/app/whatsapp/`, `backend/app/voice_rag/`)

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `backend/app/whatsapp/__init__.py` | WhatsApp channel package exports | F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/models.py` | SQLAlchemy models for `whatsapp_sessions` (FSM context JSONB) and `whatsapp_message_log` (`wa_message_id` dedup) | F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/schemas.py` | Pydantic v2 schemas for Meta Cloud API webhook events and interactive buttons/lists/templates | F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/client.py` | WhatsApp Cloud API client + Twilio SMS fallback implementing `MessagingProvider` and 24h window guard | F3, F4, F16, F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/templates.py` | Loader and payload builder for `whatsapp_meta_templates.yaml` with `TODO` Meta approval checks | F3, F4, F16, F18, F25, F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/state_machine.py` | Conversation FSM orchestrating states and cross-state text, voice note, and GPS pin routing | F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/flows_onboarding.py` | Guided `NEW_USER` onboarding flow and `WEB_LOGIN_CODE` one-time verification matching | F22, F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/flows_safety.py` | Safety Q&A (`status_cache`), interactive SOS menu, contact `YES` opt-in, and safe-route pin flow | F16–F20, F23, F24 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/flows_account.py` | Language/site/schedule updates, unsubscribe, and two-sided phone number change with cooling-off period | F25 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/whatsapp/webhook.py` | `GET` and `POST` `/webhooks/whatsapp` handler with HMAC verification, deduplication, and fast `200 OK` | F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/__init__.py` | Voice & grounded RAG package exports | F5, F6, F23 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/models.py` | SQLAlchemy models for `rag_documents`, `rag_chunks` (`pgvector`), `chat_sessions`, `chat_messages` | F5, F6 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/schemas.py` | Pydantic v2 schemas for voice query, STT, TTS, and cited RAG chat responses | F5, F6 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/speech.py` | Bhashini STT/TTS/translation client + AI4Bharat IndicConformer / IndicTrans2 fallbacks + audio cache | F5 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/intent.py` | `scikit-learn` multilingual intent classifier trained on `intent_training.yaml` | F5, F23 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/rag.py` | `sentence-transformers` + `pgvector` retrieval + Anthropic grounded Q&A with mandatory citations | F6 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/service.py` | Unified voice/text assistant pipeline isolating deterministic status/SOS queries from RAG | F5, F6, F23 | Track 4: WhatsApp & Voice/RAG |
| `backend/app/voice_rag/router.py` | `/api/v1/assistant/*` HTTP endpoints for voice, STT, TTS, cached audio, and RAG chat | F5, F6 | Track 4: WhatsApp & Voice/RAG |

---

## 8. Track 5 — External Data Adapters, Scheduled Jobs, Admin, Scripts & Tests

| File Path | Purpose | Features | Hackathon Track Owner |
|---|---|---|---|
| `backend/app/ingestion/__init__.py` | Data ingestion adapter package exports | F1–F4, F8–F15, F19 | Track 5: Platform, DB & Ingestion |
| `backend/app/ingestion/base.py` | Abstract `DataSourceAdapter` tagging all ingested records with `source` and `is_official` | F1, F2, F8–F15 | Track 5: Platform, DB & Ingestion |
| `backend/app/ingestion/incois_ocean.py` | INCOIS Ocean State Forecast adapter (`is_official=True`, `TODO` access method) | F1, F2, F12 | Track 5: Platform, DB & Ingestion |
| `backend/app/ingestion/fallback_marine.py` | Non-official marine forecast fallback adapter (`is_official=False`) | F1, F2 | Track 5: Platform, DB & Ingestion |
| `backend/app/ingestion/imd_cyclone.py` | IMD cyclone and severe weather warning bulletin adapter (`is_official=True`) | F4, F13 | Track 5: Platform, DB & Ingestion |
| `backend/app/ingestion/incois_pfz.py` | INCOIS Potential Fishing Zone bulletin adapter (`is_official=True`, graceful fallback) | F11 | Track 2: Space/EO & GIS |
| `backend/app/ingestion/incois_bloom.py` | INCOIS Algal Bloom Information Service bulletin adapter (`is_official=True`) | F15 | Track 2: Space/EO & GIS |
| `backend/app/ingestion/nasa_gibs.py` | NASA GIBS WMTS/tile adapter for SST, chlorophyll-a, and cloud imagery | F8, F13, F14 | Track 2: Space/EO & GIS |
| `backend/app/ingestion/copernicus_marine.py` | Copernicus Marine Service NetCDF/xarray SST and chlorophyll-a adapter | F8–F10, F14, F15 | Track 2: Space/EO & GIS |
| `backend/app/ingestion/isro_mosdac.py` | ISRO MOSDAC ocean/meteorological satellite product adapter | F8, F13, F14 | Track 2: Space/EO & GIS |
| `backend/app/ingestion/osm_places.py` | OpenStreetMap / Overpass adapter for seeding sheltered harbours and relief locations | F19 | Track 3: Safety & Geo-Routing |
| `backend/app/jobs/__init__.py` | Background jobs package exports | F1–F4, F8–F15, F20 | Track 5: Platform, DB & Ingestion |
| `backend/app/jobs/scheduler.py` | Single-instance APScheduler (`Asia/Kolkata`) configuration registering all 9 periodic/chained jobs | F1–F4, F8–F15, F20 | Track 5: Platform, DB & Ingestion |
| `backend/app/jobs/forecast_jobs.py` | Jobs 1–3: 3h forecast ingestion -> status & site rating computation -> urgent alert dispatch | F1–F4, F12 | Track 5: Platform, DB & Ingestion |
| `backend/app/jobs/satellite_jobs.py` | Jobs 4–6: daily EO ingestion -> fronts, fish index & bloom detection; 30-min cyclone ingestion | F8–F15 | Track 5: Platform, DB & Ingestion |
| `backend/app/jobs/safety_jobs.py` | Jobs 7–9: 1-min daily advisory dispatch, 1-min overdue trip monitor, nightly cleanup | F3, F20, F25, F26 | Track 5: Platform, DB & Ingestion |
| `backend/app/admin/__init__.py` | Admin endpoints package exports | Admin, F17 | Track 5: Platform, DB & Ingestion |
| `backend/app/admin/router.py` | `X-Admin-API-Key` protected endpoints for ingestion, alerts, RAG indexing, helplines CRUD, and DB seeding | Admin, F6, F17 | Track 5: Platform, DB & Ingestion |
| `backend/scripts/__init__.py` | CLI helper scripts package marker | Platform | Track 5: Platform, DB & Ingestion |
| `backend/scripts/seed_db.py` | Loads YAML seeds (`landing_sites`, `safe_locations`, `helplines`, `restricted_zones`) into Postgres/PostGIS | F1, F17, F19, F21 | Track 5: Platform, DB & Ingestion |
| `backend/scripts/ingest_rag_docs.py` | Chunks, embeds, and indexes official documents into `rag_documents` and `rag_chunks` | F6 | Track 4: WhatsApp & Voice/RAG |
| `backend/scripts/train_intent_classifier.py` | Trains and serializes the `scikit-learn` multilingual intent classifier from `intent_training.yaml` | F5, F23 | Track 4: WhatsApp & Voice/RAG |
| `backend/scripts/run_ingestion_once.py` | Executes a single manual ingestion + computation cycle for local development | F1–F4, F8–F15 | Track 5: Platform, DB & Ingestion |
| `backend/scripts/simulate_whatsapp_webhook.py` | Sends signed mock Meta webhook events (text, voice note, location pin) to local backend | F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/scripts/export_openapi.py` | Exports FastAPI OpenAPI schema to `backend/openapi.yaml` for frontend integration | Web Client | Track 5: Platform, DB & Ingestion |
| `backend/tests/__init__.py` | Test suite package marker | Testing | Track 5: Platform, DB & Ingestion |
| `backend/tests/conftest.py` | Async PostGIS + `pgvector` test DB fixture, HTTP client fixture, and mocked external providers | Testing | Track 5: Platform, DB & Ingestion |
| `backend/tests/test_advisory_rules.py` | Tests for `NO_DATA` staleness/missingness, worst-factor-wins, official warning `NO_GO` override, and site rating | F1, F2, F12 | Track 1: Core Advisory & Rules |
| `backend/tests/test_satellite_eo.py` | Tests for synthetic SST front detection, cloud-masked bloom `"no clear pass"`, risk isolation, and PFZ fallback | F9–F11, F15 | Track 2: Space/EO & GIS |
| `backend/tests/test_safety_routing.py` | Tests for hazard detection, safe-location routing, overdue trip reminder-to-family escalation, and SOS opt-in | F16, F18–F21 | Track 3: Safety & Geo-Routing |
| `backend/tests/test_whatsapp_fsm.py` | Tests for WhatsApp FSM onboarding, SOS menu, safe-route pin, two-sided number change, and web login | F19, F22–F26 | Track 4: WhatsApp & Voice/RAG |
| `backend/tests/test_templates_and_api.py` | Tests for localized template fallback (`kn` -> `en` -> `hi`), `/health`, `ETag`, and `/api/v1` OpenAPI validity | F1, F7 | Track 5: Platform, DB & Ingestion |

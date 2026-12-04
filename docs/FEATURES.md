# Feature Matrix — Fisher Safety App (`F1`–`F26`)

Every feature below is scaffolded across both the **Web App REST API (`/api/v1`)** and the **WhatsApp Channel (`/webhooks/whatsapp`)**, backed by shared domain services.

| ID | Feature | Primary Module(s) | Web API Endpoint(s) | WhatsApp Support | Implementation Status |
|---|---|---|---|---|---|
| **F1** | **Site-wise safety status** (`GO`/`CAUTION`/`NO_GO`/`NO_DATA`, 3-hour slots, 2–3 days, localized reasons + provenance) | `advisory/rules.py`, `advisory/service.py`, `advisory/templates.py` | `GET /api/v1/sites`, `GET /api/v1/sites/{id}/status`, `GET /api/v1/sites/{id}/forecasts` | Text or voice note reply with `source` & `last_updated` | Scaffolded — Ready for Implementation |
| **F2** | **Data freshness & quality safeguard** (range checks, `MAX_FORECAST_AGE_H`, anomaly detection -> `NO_DATA`) | `advisory/quality.py`, `advisory/models.py` (`data_source_health`) | `GET /api/v1/health/sources` | Emits localized `NO_DATA` when stale/missing | Scaffolded — Ready for Implementation |
| **F3** | **Automatic daily messages** (scheduled IST alert: status, reason, next warning, fish hint, bloom note) | `alerts/service.py`, `jobs/safety_jobs.py` | `GET/POST/PATCH/DELETE /api/v1/subscriptions`, `GET /api/v1/alerts/history` | Meta-approved template + Twilio SMS fallback | Scaffolded — Ready for Implementation |
| **F4** | **Urgent alerts** (immediate dispatch on `NO_GO` transition or new official warning) | `alerts/service.py`, `jobs/forecast_jobs.py`, `jobs/satellite_jobs.py` | `GET /api/v1/alerts/history` (push hook stubbed) | Meta-approved urgent template + SMS fallback | Scaffolded — Ready for Implementation |
| **F5** | **Voice assistant** (`kn`/`en`/`hi`; `kok` stretch, `tcy` roadmap; Bhashini + AI4Bharat fallbacks) | `voice_rag/speech.py`, `voice_rag/intent.py`, `voice_rag/service.py` | `POST /api/v1/assistant/voice`, `/stt`, `/tts`, `GET /audio/{id}` | Voice notes in, voice note or text out | Scaffolded — Ready for Implementation |
| **F6** | **RAG chatbot** (official INCOIS/ban/CRZ/welfare/helpline Q&A with citations; no weather opinions) | `voice_rag/rag.py`, `scripts/ingest_rag_docs.py` | `POST /api/v1/assistant/chat` | Shared RAG engine via `SAFETY_QA` | Scaffolded — Ready for Implementation |
| **F7** | **Low-bandwidth backend support** (compact payload, `ETag`, `Cache-Control`, `last_updated`, push stub) | `advisory/router.py`, `core/dependencies.py`, `advisory/service.py` | `GET /api/v1/sites/{id}/summary` | Concise ~3-line replies, interactive buttons/lists | Scaffolded — Ready for Implementation |
| **F8** | **Satellite ocean layers** (SST & Chl-a raster tiles/GeoJSON + per-site anomalies) | `satellite/layers.py`, `ingestion/copernicus_marine.py`, `nasa_gibs.py` | `GET /api/v1/satellite/layers`, `/layers/{param}/geojson`, `/indicators/{id}` | Site ocean summary in Q&A | Scaffolded — Ready for Implementation |
| **F9** | **Ocean front detection** (Sobel / Cayula-Cornillon SST gradient -> GeoJSON `"front detected"`) | `satellite/fronts.py` | `GET /api/v1/satellite/fronts` | Referenced in fish/ocean Q&A | Scaffolded — Ready for Implementation |
| **F10** | **Fish aggregation index** (heuristic centroid, distance, bearing, confidence; non-official) | `satellite/fish_index.py` | `GET /api/v1/satellite/fish-zones/{id}` | `"Where are fish likely?"` + daily hint | Scaffolded — Ready for Implementation |
| **F11** | **Official PFZ display** (INCOIS PFZ or clean empty + official portal reference note) | `satellite/fish_index.py`, `ingestion/incois_pfz.py` | `GET /api/v1/satellite/pfz` | Included when querying fishing zones | Scaffolded — Ready for Implementation |
| **F12** | **Site conditions rating** (deterministic `Calm`/`Moderate`/`Rough` + `"conditions today, not a guarantee"`) | `advisory/rating.py`, `advisory/service.py` | `GET /api/v1/sites/{id}/rating` | Included in site status summary | Scaffolded — Ready for Implementation |
| **F13** | **Cyclone & storm tracking** (official IMD bulletins, track GeoJSON, cloud overlay) | `satellite/cyclones.py`, `ingestion/imd_cyclone.py`, `nasa_gibs.py` | `GET /api/v1/satellite/cyclones` | Triggers F4 urgent warnings + status summary | Scaffolded — Ready for Implementation |
| **F14** | **Satellite data provenance** (satellite/sensor, product ID, pass time, resolution, processing time) | `satellite/provenance.py` | `GET /api/v1/satellite/provenance/today` | Available on data-source inquiry | Scaffolded — Ready for Implementation |
| **F15** | **Bloom watch** (`"possible bloom detected by satellite"` / `"no clear pass"`; never alters risk) | `satellite/bloom.py`, `ingestion/incois_bloom.py` | `GET /api/v1/satellite/blooms` | `"Is there a bloom?"` + daily note | Scaffolded — Ready for Implementation |
| **F16** | **One-tap SOS** (GPS + map link to `ACTIVE` opted-in contacts, cancel flow, EPIRB/VHF warning) | `safety/sos.py` | `POST /api/v1/safety/sos`, `POST /api/v1/safety/sos/{id}/cancel` | Direct trigger/cancel in `SOS_MENU` | Scaffolded — Ready for Implementation |
| **F17** | **Call Coast Guard or helpline** (admin-editable official tap-to-call numbers) | `safety/helplines.py`, `admin/router.py` | `GET /api/v1/safety/helplines`, `/admin/helplines` | Helpline cards/buttons in `SOS_MENU` | Scaffolded — Ready for Implementation |
| **F18** | **Emergency contacts management** (add triggers opt-in; `ACTIVE` only after `YES` reply) | `users/service.py`, `whatsapp/flows_safety.py` | `GET/POST /api/v1/users/me/contacts`, `DELETE .../contacts/{id}` | Add/list/remove + inbound `YES` opt-in | Scaffolded — Ready for Implementation |
| **F19** | **Route to a safer location** (hazard check, nearest valid safe harbour/shelter, GeoJSON, OSRM, `"guidance, not navigation"`) | `safety/routing.py` | `POST /api/v1/safety/route`, `GET /api/v1/safety/safe-locations` | Share GPS location pin -> concise route + map link | Scaffolded — Ready for Implementation |
| **F20** | **Return-time check-in** (start, extend, check-in; overdue -> reminder -> family escalation) | `safety/trips.py`, `jobs/safety_jobs.py` | `POST /api/v1/safety/trips`, `GET .../active`, `POST .../extend`, `.../checkin` | Check-in commands & overdue WhatsApp alerts | Scaffolded — Ready for Implementation |
| **F21** | **Restricted-zone alert (optional)** (PostGIS geofence check; empty cleanly if unpopulated) | `safety/geofence.py` | `GET /api/v1/safety/geofence/check` | Included in safe-route hazard checks | Scaffolded — Ready for Implementation |
| **F22** | **Sign-up via WhatsApp** (phone-keyed profile, language, home site, alert time, explicit consent) | `whatsapp/flows_onboarding.py`, `users/service.py` | N/A (WhatsApp native) | Guided interactive `NEW_USER` flow | Scaffolded — Ready for Implementation |
| **F23** | **Safety Q&A on WhatsApp** (text/voice site + slot queries from `status_cache` + provenance) | `whatsapp/flows_safety.py`, `voice_rag/service.py` | N/A (Web uses `/api/v1/sites` & `/assistant`) | Text & voice note Q&A from any state | Scaffolded — Ready for Implementation |
| **F24** | **SOS menu on WhatsApp** (helplines, contacts, safe route, SOS trigger/cancel) | `whatsapp/flows_safety.py` | N/A (Web uses Safety Hub `/api/v1/safety/*`) | Interactive `SOS_MENU` buttons/list | Scaffolded — Ready for Implementation |
| **F25** | **Account changes on WhatsApp** (name/ID, language, site, schedule, unsubscribe, 2-sided number swap) | `whatsapp/flows_account.py`, `users/service.py` | `GET/PATCH /api/v1/users/me` | Interactive `ACCOUNT_MENU` + `NUMBER_CHANGE_2FA` | Scaffolded — Ready for Implementation |
| **F26** | **Website login via WhatsApp** (`"Login with WhatsApp"` deep-link code matched in bot -> JWT) | `users/service.py`, `whatsapp/flows_onboarding.py` | `POST /api/v1/auth/whatsapp/start`, `GET .../status/{id}`, `POST /refresh`, `/logout` | Matches one-time code in chat | Scaffolded — Ready for Implementation |

---

## Explicitly Out of Scope (Not Scaffolded)

- Shoreline erosion mapping
- Livelihood tools (catch logs, market prices, scheme finder UI, seasonal ban calendar)
- Community features (crowd reports, cooperative dashboards)
- Storm-cell nowcasting
- Satellite wind/altimeter overrides
- Satellite rainfall flags

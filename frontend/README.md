# Fisher Safety App — Frontend Specification (`frontend/README.md`)

> **Status:** Placeholder specification only. The client is a **mobile-first, browser-based web app** (installable as a PWA later) whose **frontend framework is not yet decided**. Native mobile apps (Android/iOS) are explicitly out of scope.

---

## 1. Architectural Role & Backend Integration

- **Dual-Channel Peer:** The web app is the visual, map-enabled companion to the WhatsApp channel. Both channels talk to the exact same backend domain logic and safety rules.
- **API Contract:** Consume the versioned HTTP API under `/api/v1` documented in `backend/openapi.yaml` (generated via `make openapi`).
- **Authentication (F26):** Authenticate using the **"Login with WhatsApp"** deep-link flow:
  1. Web app calls `/api/v1/auth/whatsapp/start` to obtain a one-time code and `wa.me` deep link.
  2. Fisherman taps the link and sends the prefilled message in WhatsApp.
  3. Web app polls `/api/v1/auth/whatsapp/status` until verified, receiving a short-lived JWT access/refresh token pair.
- **Zero Client-Side Safety Logic:** Never compute `GO` / `CAUTION` / `NO_GO` status, site ratings, or safe-route hazard checks in the browser. Always render deterministic backend outputs alongside their `source`, `is_official` badge, and `last_updated` timestamp.

---

## 2. Required Screens

1. **Onboarding & WhatsApp Login (`F22`, `F26`)**
   - Language selector (**Kannada `kn` first**, English `en`, Hindi `hi`), home landing-site picker, and one-tap `"Login with WhatsApp"` deep link.
2. **Home — Traffic-Light Status (`F1`, `F7`, `F12`)**
   - Large, unmistakable `GO` / `CAUTION` / `NO_GO` / `NO_DATA` card for the selected Karnataka landing site.
   - Plain-language localized reasons, `Calm`/`Moderate`/`Rough` condition rating (`"conditions today, not a guarantee"`), prominent `last_updated` timestamp, `source`, and `"Follow official warnings"` disclaimer.
3. **Landing Site Detail (`F1`, `F8`, `F12`)**
   - Today + next 2–3 days in **3-hour time slots**, detailed wave/wind/current reasons, and per-site satellite ocean indicators (SST, chlorophyll-a, anomalies).
4. **Interactive Marine Map (`F8`–`F11`, `F13`, `F15`, `F19`, `F21`)**
   - Landing sites, SST & chlorophyll-a raster/GeoJSON layers, ocean front lines (`"front detected"`), fish aggregation candidate zones (explicitly marked non-official), official INCOIS PFZ overlay (or portal note if unavailable), algal bloom watch (`"possible bloom detected by satellite"` / `"no clear pass"`), cyclone tracks & satellite cloud overlay, safe harbours/shelters, and optional restricted zones.
5. **Voice & Text Assistant (`F5`, `F6`)**
   - Browser microphone recording (`MediaRecorder`) -> `/api/v1/assistant/voice`, audio playback for TTS replies, and text chat with source citations for official document Q&A.
6. **Safety Hub (`F16`–`F21`)**
   - **One-Tap SOS** (with confirmation/false-alarm cancel and cellular-coverage + EPIRB/VHF disclaimer).
   - **Safe-Route Guidance** (accepts browser GPS, highlights hazard exposure, renders GeoJSON guidance line to nearest safe harbour/shelter, `"guidance, not navigation"`).
   - **Return-Time Check-In Timer** (start trip, extend return time, mark safe return).
   - **Emergency Contacts** (add/remove, displays `PENDING` vs `ACTIVE` opt-in status).
   - **Tap-to-Call Helplines** (`tel:` links and WhatsApp buttons from `/api/v1/safety/helplines`).
7. **Settings (`F3`, `F25`)**
   - Language preference, home landing site, daily alert schedule, and notification preferences.
8. **Satellite Provenance — "Data Used Today" (`F14`)**
   - Transparent table/cards showing satellite/sensor name, product ID, pass timestamp, spatial resolution, and processing time.

---

## 3. UX & Engineering Requirements

- **Kannada-First i18n:** Default UI language is Kannada (`kn`), with seamless switching to English (`en`) and Hindi (`hi`) (Konkani `kok` stretch, Tulu `tcy` roadmap).
- **Outdoor Sunlight Readability:** High-contrast palette, bold typography, clear icons alongside color (never rely on color alone for accessibility), and large touch targets (`>= 48px`) suitable for wet hands on a boat or jetty.
- **Low-Bandwidth & Offline Resilience (`F7`):**
  - Use the compact `/api/v1/sites/{site_id}/summary` endpoint with `ETag` / `If-None-Match` conditional requests.
  - Cache the last-known status locally (`localStorage` / IndexedDB) and display a prominent `"Last updated: ..."` banner whenever offline or stale.
- **Browser Audio:** Support recording short voice queries and playing backend-synthesized Kannada/English/Hindi audio clips.
- **PWA Readiness:** Structure assets so a Web App Manifest and Service Worker can be added cleanly for home-screen installation and offline shell caching.

---

## 4. Open Decisions (Deferred to Frontend Team)

1. **Framework Choice:** e.g., React + Vite + TypeScript, Next.js, SvelteKit, or Vue/Nuxt.
2. **Map Library:** e.g., MapLibre GL JS or Leaflet for GeoJSON + WMTS/XYZ raster layers.
3. **PWA Scope:** Basic installable manifest + app shell vs. full Workbox background sync and tile caching.
4. **Web Push Provider:** Voluntary Web Push (`VAPID`) integration against the backend's stubbed push hook.

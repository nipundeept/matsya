# Matsya Coastal Safety (`fisherman-app`)

![System Architecture](docs/assets/architecture.svg)

A **voice-first, multilingual** marine safety and advisory platform for small-scale fishermen on the **Karnataka & West Coast**, supporting both a **React + Vite + Tailwind Web App** (`/api/v1` REST + OpenAPI) and **WhatsApp** (Meta Cloud API webhook + interactive conversation engine) over a single shared core of deterministic safety rules and domain services.

---

## Key Capabilities

1. **Landing-Site & 3-Hour Slot Advisories (`GO` / `CAUTION` / `NO_GO` / `NO_DATA`):** Deterministic sea-condition classification per landing site across today and the next 3 days, plus compact `ETag` low-bandwidth summaries.
2. **Multilingual Web App & Voice Assistant (`en`, `hi`, `kn`, `ml`, `ta`):** High-contrast daylight UI (`frontend/`) with Bhashini/local STT/TTS audio support and cited `pgvector` + Anthropic grounded RAG responses.
3. **Family & Fleet Safety:** PostGIS restricted-zone geofence checks, safest-harbour routing, trip check-in timers with overdue escalation, and one-tap SOS alerts to opted-in emergency contacts and coastal helplines (`1554`).
4. **Earth Observation & Provenance:** SST, chlorophyll-a, ocean fronts, fish aggregation hints, algal bloom watch, and IMD cyclone tracks isolated from deterministic safety rules.

---

## Quick-Start Workflow

### 1. Environment & Database
```bash
cp .env.example .env
docker compose up -d --wait db
```

### 2. Migrate, Seed & Run Initial Ingestion
```bash
cd backend
../.venv/bin/python -m alembic upgrade head
../.venv/bin/python -m scripts.seed_db --with-samples
../.venv/bin/python -m scripts.ingest_rag_docs --dir ../docs --source-org MATSYA --doc-type SAFETY_GUIDE --language en
../.venv/bin/python -m scripts.run_ingestion_once --all
../.venv/bin/python -m scripts.export_openapi
```

### 3. Run Backend & Frontend Locally
**Backend (single-worker for APScheduler):**
```bash
cd backend
../.venv/bin/uvicorn app.main:app --reload --port 8000 --workers 1
```

**Frontend (Vite dev server on `http://localhost:5173`):**
```bash
cd frontend
npm install
npm run dev
```

*(Alternatively, run `docker compose up -d --build` to launch `db` on `:5432` and `backend` on `:8000`.)*

### 4. Verification Commands
```bash
# Backend lint & tests
cd backend
../.venv/bin/python -m ruff check .
../.venv/bin/python -m pytest -v

# Frontend TypeScript & Vite production build
cd ../frontend
npm run build
```

---

## Documentation Index

- [`docs/PROJECT_MAP.md`](docs/PROJECT_MAP.md) — File-by-file ownership index.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 5-tier architecture diagrams.
- [`docs/FEATURES.md`](docs/FEATURES.md) — Features `F1`–`F26` mapped to modules and endpoints.
- [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) — External marine & EO feeds and fallbacks.
- [`docs/SAFETY_PRINCIPLES.md`](docs/SAFETY_PRINCIPLES.md) — Deterministic rules, `NO_DATA` fail-safe, and disclaimers.
- [`docs/WHATSAPP_FLOWS.md`](docs/WHATSAPP_FLOWS.md) — WhatsApp FSM states and templates.
- [`frontend/README.md`](frontend/README.md) — Frontend specification.

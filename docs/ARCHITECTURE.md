# System Architecture — Fisher Safety App

![System Architecture](assets/architecture.svg)

## 1. Architectural Overview & Vertical Slice Strategy

The **Fisher Safety App** backend is structured around **vertical feature slices** backed by a minimal shared infrastructure layer (`backend/app/core/`). This eliminates monolithic `models.py`, `schemas.py`, `services.py`, and `routes.py` bottlenecks so up to five hackathon tracks can implement, migrate, and test independently in parallel.

- **Two Channels, One Core:** Both the **Mobile-First Web App** (`/api/v1/*`) and the **WhatsApp Channel** (`/webhooks/whatsapp`) invoke the exact same domain services (`advisory/`, `alerts/`, `satellite/`, `safety/`, `users/`, `voice_rag/`). Neither channel embeds separate safety rules.
- **Local-First Docker Boot:** PostgreSQL 16 (with PostGIS `SRID 4326` and `pgvector`) plus the single-worker FastAPI + APScheduler container boot locally via `docker-compose.yml` with zero mandatory paid cloud services.

---

## 2. Diagram A — Full System & Channel Topology

```mermaid
flowchart TB
    subgraph T1["Tier 1: User Channels"]
        WEB["Mobile-First Web App (PWA)<br/>frontend/README.md"]
        WA["WhatsApp Cloud API<br/>Meta Webhook + Interactive UI"]
        SMS["Twilio SMS Fallback<br/>Critical Alerts Backup"]
    end

    subgraph T2["Tier 2: FastAPI Edge Gateway (backend/app/main.py)"]
        V1["/api/v1/* Routers<br/>backend/openapi.yaml"]
        WH["/webhooks/whatsapp<br/>backend/app/whatsapp/webhook.py"]
        ADM["/admin/*<br/>backend/app/admin/router.py"]
        HLTH["/health<br/>DB & Scheduler Probe"]
    end

    subgraph T3["Tier 3: Vertical Domain Modules"]
        subgraph TR1["Track 1: Advisory & Alerts"]
            ADV["backend/app/advisory/<br/>quality.py • rules.py • rating.py • templates.py • service.py"]
            ALT["backend/app/alerts/<br/>service.py • models.py"]
        end
        subgraph TR2["Track 2: Space/EO & GIS"]
            SAT["backend/app/satellite/<br/>layers.py • fronts.py • fish_index.py<br/>bloom.py • cyclones.py • provenance.py"]
        end
        subgraph TR3["Track 3: Safety & Identity"]
            SAF["backend/app/safety/<br/>sos.py • routing.py • trips.py<br/>geofence.py • helplines.py"]
            USR["backend/app/users/<br/>service.py • models.py (Auth, Contacts, 2FA Swap)"]
        end
        subgraph TR4["Track 4: WhatsApp & Voice/RAG"]
            WAF["backend/app/whatsapp/<br/>state_machine.py • flows_*.py • client.py • templates.py"]
            RAG["backend/app/voice_rag/<br/>speech.py • intent.py • rag.py • service.py"]
        end
    end

    subgraph T4["Tier 4: Track 5 Orchestration & External Adapters"]
        JOB["backend/app/jobs/<br/>scheduler.py (APScheduler, Asia/Kolkata, 1 Worker)<br/>forecast_jobs.py • satellite_jobs.py • safety_jobs.py"]
        ING["backend/app/ingestion/<br/>incois_ocean • fallback_marine • imd_cyclone<br/>incois_pfz • incois_bloom • nasa_gibs<br/>copernicus_marine • isro_mosdac • osm_places"]
    end

    subgraph T5["Tier 5: Persistence & Local Volumes"]
        PG[("PostgreSQL 16 + PostGIS (SRID 4326)<br/>31 Domain Tables, GIST Indexes")]
        PGV[("pgvector Extension<br/>rag_documents & rag_chunks (VECTOR)")]
        VOL["Docker Volumes & YAML Config<br/>audio_cache • config/*.yaml • seeds/*.yaml"]
    end

    WEB --> V1
    WA <--> WH
    ALT --> SMS
    SAF --> SMS

    V1 --> ADV & ALT & SAT & SAF & USR & RAG
    WH --> WAF
    ADM --> JOB & RAG & SAF

    WAF --> ADV & SAF & USR & RAG
    RAG --> ADV & SAT & SAF

    ING --> JOB
    JOB --> ADV & ALT & SAT & SAF & USR

    ADV & ALT & SAT & SAF & USR & WAF --> PG
    RAG --> PGV
    RAG --> VOL
    ADV & WAF --> VOL
```

---

## 3. Diagram B — Safety-Critical Decision & Isolation Pipeline

This pipeline enforces the architectural isolation between **deterministic official safety evaluation** (`Track 1`), **informational satellite EO** (`Track 2`), and **grounded LLM Q&A** (`Track 4`):

```mermaid
flowchart LR
    INCOIS["INCOIS Ocean Forecast<br/>(is_official = true)"] --> QGATE["advisory/quality.py (F2)<br/>Range Check • MAX_FORECAST_AGE_H<br/>Isolation Forest / Z-Score"]
    FALL["Fallback Marine Forecast<br/>(is_official = false)"] --> QGATE
    IMD["IMD Cyclone & Warnings<br/>(is_official = true)"] --> RULES

    QGATE -->|Valid| RULES["advisory/rules.py (F1)<br/>Deterministic Worst-Factor Engine<br/>ZERO LLM"]
    QGATE -->|Stale / Missing / Anomalous| NODATA["NO_DATA<br/>Fail-Safe"]

    RULES --> SCACHE[("status_cache<br/>GO / CAUTION / NO_GO / NO_DATA<br/>source, is_official, last_updated")]
    NODATA --> SCACHE

    EO["Satellite Grids (F8–F15)<br/>SST, Chl-a, Fronts, Fish Index, Bloom"] -->|Asymmetric Rule:<br/>Info or Raise Caution Only<br/>Bloom NEVER alters status| EOSTORE[("ocean_* / bloom_alerts<br/>satellite_provenance")]

    SCACHE --> TMPL["advisory/templates.py (F3, F4)<br/>Deterministic kn/en/hi Templates"]
    EOSTORE -->|Informational Hint / Note| TMPL

    DOCS["Official Docs<br/>INCOIS, CRZ, Bans, Schemes"] --> VEC[("pgvector<br/>rag_chunks")]
    VEC --> LLM["voice_rag/rag.py (F6)<br/>Anthropic SDK<br/>Citations Only — No Status Write"]
    SCACHE -->|Read-Only Quote| VSVC["voice_rag/service.py (F5, F23)<br/>Sea Queries Bypass LLM"]
    LLM --> VSVC
```

---

## 4. Diagram C — WhatsApp Conversation State Machine

```mermaid
stateDiagram-v2
    [*] --> NEW_USER: First Inbound Message (F22)
    NEW_USER --> IDLE_MENU: Language + Home Site + Alert Time + Consent Saved

    IDLE_MENU --> SAFETY_QA: Text / Voice Note Status or EO Query (F23)
    SAFETY_QA --> IDLE_MENU: Reply Sent (status_cache / RAG + Citations)

    IDLE_MENU --> SOS_MENU: SOS Button / Keyword (F24)
    SOS_MENU --> AWAITING_SAFE_ROUTE_PIN: Select "Route to Safer Location" (F19)
    SOS_MENU --> IDLE_MENU: Helpline Viewed / Contacts Managed / SOS Triggered or Cancelled (F16-F18)
    AWAITING_SAFE_ROUTE_PIN --> IDLE_MENU: GPS Pin Received -> Safe Route + Helplines

    IDLE_MENU --> ACCOUNT_MENU: Settings Button (F25)
    ACCOUNT_MENU --> NUMBER_CHANGE_2FA: Select "Change Phone Number"
    NUMBER_CHANGE_2FA --> IDLE_MENU: Old+New Codes Confirmed + Cooling-Off Scheduled
    ACCOUNT_MENU --> IDLE_MENU: Language / Site / Schedule / Unsubscribe Updated

    IDLE_MENU --> WEB_LOGIN_CODE: Deep-Link One-Time Code (F26)
    NEW_USER --> WEB_LOGIN_CODE: Deep-Link Code During Onboarding
    WEB_LOGIN_CODE --> IDLE_MENU: Code Verified -> Web JWT Session Activated
```

---

## 5. Tech Stack Rationale

| Concern | Choice | Why |
|---|---|---|
| **Web & Async Runtime** | Python 3.12, FastAPI, Uvicorn, Pydantic v2 | High-throughput async webhook handling (`< 5s` Meta requirement), typed DTOs, automatic OpenAPI 3.1 generation for the future web app. |
| **Spatial & Vector DB** | PostgreSQL 16 + PostGIS + `pgvector` | Single operational database supporting `SRID 4326` GIST spatial queries (`ST_Distance`, `ST_Intersects` for routing & geofences) alongside `VECTOR(EMBEDDING_DIM)` RAG retrieval. |
| **Scheduling** | APScheduler (single instance, `Asia/Kolkata`) | Zero extra broker infrastructure (no Redis/Celery needed for local laptop boot), chained forecast->rules->alert execution. |
| **Earth Observation** | `xarray`, `netCDF4`, `rasterio`, `shapely`, `scikit-image`, `pyproj` | Native NetCDF/GeoTIFF grid handling, Sobel/Cayula-Cornillon front detection, WGS84 geodesic bearings, and GeoJSON vectorization. |
| **Voice & Grounded RAG** | Bhashini + AI4Bharat fallbacks, `scikit-learn`, `sentence-transformers`, `anthropic` | Kannada-first speech & translation with open-source fallbacks, local low-latency intent classification, and strictly cited official-document answers. |

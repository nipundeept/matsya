# Safety Principles & Architectural Guardrails (`docs/SAFETY_PRINCIPLES.md`)

Because small-scale fishermen rely on this system for life-safety decisions at sea, the **Fisher Safety App** enforces strict, auditable safety invariants across every layer of the codebase.

---

## 1. Non-Negotiable Safety Principles

### 1.1 Deterministic Safety Engine (`ZERO LLM`)
- `GO`, `CAUTION`, `NO_GO`, and `NO_DATA` risk levels (`F1`) are computed **strictly** by deterministic rules in `backend/app/advisory/rules.py` against externalized thresholds in `backend/config/thresholds.yaml`.
- Worst-factor-wins aggregation applies across wave height, steep wave period, wind speed, and current speed.
- Active official IMD or INCOIS warnings **always** override mild local forecast metrics and force `NO_GO`.
- **An LLM NEVER decides, overrides, modifies, or estimates safety levels.**

### 1.2 Fail-Safe `NO_DATA`
- Missing forecast rows, forecasts older than `MAX_FORECAST_AGE_H`, physically out-of-range measurements, or statistical anomalies flagged by `advisory/quality.py` (`F2`) **must yield `NO_DATA`**.
- The system **never** guesses, averages past days, or interpolates missing marine forecasts to produce a `GO` or `CAUTION` rating.
- Both write-time (`recompute_all_sites`) and read-time (`get_site_status`, `flows_safety.py`) enforce staleness checks.

### 1.3 Mandatory Provenance on Every Status
- Every status payload, compact summary, and WhatsApp Q&A response exposes:
  - `source` (e.g., `INCOIS_OSF`, `IMD`, or fallback source name)
  - `is_official` boolean flag (`True` only for verified official government feeds)
  - `last_updated` timestamp (`TIMESTAMPTZ`, displayed in `Asia/Kolkata` for users)

### 1.4 Asymmetric Satellite Rule
- Satellite Earth Observation indicators (`F8`–`F15`: SST, chlorophyll-a, ocean fronts, fish aggregation index, algal bloom watch, cloud imagery) are **informational** or may **only raise caution**—they can **never** downgrade an existing `NO_GO` or `CAUTION` status or make rough conditions look safer.
- Specifically, **Algal Bloom Watch (`F15`) is strictly informational** and **never alters `GO` / `CAUTION` / `NO_GO`**.
- Required copy rules:
  - Ocean fronts (`F9`): `"front detected"`, never `"fish are here"`.
  - Fish aggregation index (`F10`): explicitly labeled non-official heuristic advisory, never a catch guarantee.
  - Algal bloom watch (`F15`): `"possible bloom detected by satellite"`, and `"no clear pass"` when clouds obscure observation.
  - Site condition rating (`F12`): deterministic weighted scoring (`Calm`/`Moderate`/`Rough`, no ML), always paired with `"conditions today, not a guarantee"`.

### 1.5 Grounded LLM Usage (`F6`)
- The LLM (Anthropic SDK in `backend/app/voice_rag/rag.py`) is restricted strictly to **RAG retrieval and plain-language explanation over indexed official documents** (INCOIS advisories, seasonal fishing-ban notifications, CRZ rules, fisheries welfare schemes, official helplines) with mandatory source citations.
- Sea-condition and *"Can I go out?"* queries are intercepted by `voice_rag/intent.py` and `voice_rag/service.py` to quote the stored deterministic status from `status_cache`—never generating LLM weather opinions.

### 1.6 Template-Only Alerts & Escalations (`F3`, `F4`, `F16`, `F20`)
- Daily advisories (`F3`), urgent `NO_GO`/cyclone warnings (`F4`), SOS broadcasts (`F16`), and overdue trip reminders/escalations (`F20`) use **deterministic localized templates** (`backend/config/message_templates.yaml` and `whatsapp_meta_templates.yaml`)—never LLM-generated text.

### 1.7 Regulatory & Operational Disclaimers
- **Every advisory (`F1`, `F3`, `F4`, `F23`):** Includes `"Follow official warnings"` (localized).
- **One-tap SOS (`F16`):** Explicitly warns that cellular/data coverage is required and that SOS is **not a substitute for a marine distress beacon (EPIRB/VHF)**.
- **Route to a safer location (`F19`):** Includes official helpline numbers and states `"guidance, not navigation"`—never a substitute for certified marine charts or navigation instruments.

---

## 2. Privacy, Consent & Anti-Abuse Invariants

1. **WhatsApp Opt-In Consent (`F22`):** First-contact onboarding captures explicit consent timestamps (`consent_phone_at`, `consent_location_at`) before storing location or sending scheduled messages.
2. **Emergency Contact Opt-In (`F18`):** Adding an emergency contact creates a `PENDING` record and sends a consent request; the contact becomes `ACTIVE` **only after replying `YES`**. `PENDING`, `DECLINED`, and `REVOKED` contacts never receive SOS (`F16`) or overdue trip (`F20`) alerts.
3. **Two-Sided Phone Number Change (`F25`):** Requires confirmation codes from **both** the old and new numbers, enforces a `NUMBER_CHANGE_COOLING_OFF_H` cooling-off period, and sends a final security notice to the old number.
4. **No Invented Constants:** All safety thresholds, helpline numbers, site coordinates, restricted-zone polygons, and external API endpoints remain `TODO` until verified against official authorities.

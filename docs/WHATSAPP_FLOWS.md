# WhatsApp Conversation Flows & Meta Compliance (`docs/WHATSAPP_FLOWS.md`)

The WhatsApp channel (`backend/app/whatsapp/`) shares the exact same domain services as the Web App (`/api/v1`) and is designed for low-literacy, Kannada-first fishermen on small mobile screens.

---

## 1. UX & Platform Rules

- **Concise Replies:** Keep text replies to **~3 short lines**; prefer **interactive reply buttons** (up to 3 buttons) and **interactive list messages** (up to 10 rows per section) over free-text prompts.
- **Voice-First & Any-State Resilience:** Fishermen can send **free text**, **voice notes** (`.ogg`/`.opus` transcribed via Bhashini / AI4Bharat STT), or **GPS location pins** from **any** FSM state. Global interrupts handle `YES` contact opt-in (`F18`), `"Login with WhatsApp"` one-time codes (`F26`), and emergency GPS pins (`F16`/`F19`) without trapping the user inside an earlier menu.
- **24-Hour Customer Service Window:**
  - Free-form text, voice notes, and interactive buttons/lists are valid **only within 24 hours** of the user's `whatsapp_sessions.last_inbound_at`.
  - Business-initiated outbound messages outside the 24-hour window (`F3` daily alerts, `F4` urgent warnings, `F16` SOS to contacts, `F18` contact opt-in invite, `F20` overdue trip alerts) **must** use **Meta-approved templates** (with Twilio SMS fallback when WhatsApp delivery fails).
- **Webhook Security & Idempotency (`whatsapp/webhook.py`):**
  - `GET /webhooks/whatsapp` validates `hub.verify_token`.
  - `POST /webhooks/whatsapp` verifies `X-Hub-Signature-256` HMAC against `WHATSAPP_APP_SECRET`, deduplicates by unique `wa_message_id` in `whatsapp_message_log`, dispatches FSM processing in background tasks with an independent DB session, and returns `200 OK` immediately.

---

## 2. State Machine States & Transitions

| State | Handler Module | Purpose & Transitions |
|---|---|---|
| `NEW_USER` | `flows_onboarding.py` (`F22`) | Triggered on first inbound message. Guides through: (1) Language (`kn`/`en`/`hi`), (2) Home landing site (district-grouped list), (3) Daily alert time (`Asia/Kolkata`), (4) Explicit phone & location consent -> creates `Subscription` -> `IDLE_MENU`. |
| `IDLE_MENU` | `state_machine.py` | Main interactive menu offering quick buttons: **Sea Status**, **SOS / Safe Route**, **Settings**. Also accepts free text, voice notes, or GPS pins directly. |
| `SAFETY_QA` | `flows_safety.py`, `voice_rag/service.py` (`F5`, `F6`, `F23`) | Answers site-wise/3-hour-slot status from `status_cache` (`source` + `last_updated`, or localized `NO_DATA`), fish aggregation (`F10`), bloom watch (`F15`), or official-doc RAG with citations (`F6`). Replies in text or synthesized TTS voice note when input was voice. |
| `SOS_MENU` | `flows_safety.py` (`F16`–`F20`, `F24`) | Interactive SOS menu: **(1) Call Coast Guard / Helpline**, **(2) Manage Emergency Contacts**, **(3) Route to Safer Location** (-> `AWAITING_SAFE_ROUTE_PIN`), plus **Direct SOS Trigger / Cancel**. |
| `AWAITING_SAFE_ROUTE_PIN` | `flows_safety.py` (`F19`) | Prompts user to share their WhatsApp GPS location pin; computes hazard exposure and nearest valid safe harbour/shelter (`status != NO_GO` and outside `restricted_zones`), replies with bearing, distance, map link, helplines, and `"guidance, not navigation"`. |
| `ACCOUNT_MENU` | `flows_account.py` (`F25`) | Interactive list to update display name/ID, language, home site, daily alert schedule, unsubscribe, or initiate phone number change (-> `NUMBER_CHANGE_2FA`). |
| `NUMBER_CHANGE_2FA` | `flows_account.py`, `users/service.py` (`F25`) | Collects new number, requires confirmation codes from **both old and new numbers**, enforces `NUMBER_CHANGE_COOLING_OFF_H`, and sends final security notice to the old number. |
| `WEB_LOGIN_CODE` | `flows_onboarding.py`, `users/service.py` (`F26`) | Matches one-time code from web `"Login with WhatsApp"` deep link, verifies `website_login_codes`, and activates the Web App JWT session. |

---

## 3. Meta Template Submission Checklist (`whatsapp_meta_templates.yaml`)

> **Status:** All templates below are currently marked **`TODO: Meta approval required`**. Meta Business Verification must be completed before production template sends.

| Template Key | Use Case | Feature(s) | Supported Languages | Status |
|---|---|---|---|---|
| `daily_status_advisory` | Scheduled daily site status, reason, next warning, fish hint, bloom note | F3 | `kn`, `en`, `hi` | `TODO: Meta approval required` |
| `urgent_marine_warning` | Immediate `NO_GO` transition or official IMD/INCOIS cyclone/wave warning | F4 | `kn`, `en`, `hi` | `TODO: Meta approval required` |
| `sos_emergency_alert` | Broadcast to `ACTIVE` opted-in emergency contacts with GPS map link (and cancel follow-up) | F16 | `kn`, `en`, `hi` | `TODO: Meta approval required` |
| `emergency_contact_opt_in` | Opt-in request sent when a fisherman adds a contact (`Reply YES to accept`) | F18 | `kn`, `en`, `hi` | `TODO: Meta approval required` |
| `trip_overdue_escalation` | Escalation alert to `ACTIVE` family contacts past `TRIP_GRACE_MINUTES` + reminder buffer | F20 | `kn`, `en`, `hi` | `TODO: Meta approval required` |
| `phone_number_change_confirm` | Confirmation code & final security notice for two-sided number change | F25 | `kn`, `en`, `hi` | `TODO: Meta approval required` |
| `web_login_confirmation` | Confirmation reply when one-time web login code is matched | F26 | `kn`, `en`, `hi` | `TODO: Meta approval required` |

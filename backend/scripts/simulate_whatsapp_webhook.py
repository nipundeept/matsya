# FILE:                  backend/scripts/simulate_whatsapp_webhook.py
# PURPOSE:               Developer CLI tool sending HMAC-signed mock Meta WhatsApp webhook payloads (text, voice note, location pin) to the local backend.
# FEATURES:              WhatsApp channel local testing (F22-F26)
# TECH:                  `httpx`, `hmac`, `hashlib`, `WHATSAPP_APP_SECRET`.
# CONTENTS TO IMPLEMENT:
#   - `build_text_payload(phone, text, wa_message_id)`
#   - `build_audio_payload(phone, media_id, wa_message_id)`
#   - `build_location_payload(phone, lat, lon, wa_message_id)`
#   - `sign_payload(raw_bytes: bytes, app_secret: str) -> str` (`sha256=...`)
#   - `main()` CLI sending signed `POST http://localhost:8000/webhooks/whatsapp`
# INPUTS:                CLI flags (`--phone`, `--type text|audio|location`, `--text`, `--lat`, `--lon`) and `WHATSAPP_APP_SECRET`.
# OUTPUTS:               HTTP response status and body from local `/webhooks/whatsapp`.
# CONNECTS TO:           app/whatsapp/webhook.py, app/core/security.py.
# DATA NOTES:            Allows full local testing of onboarding, Q&A, SOS menu, safe-route pin, and web login without a public ngrok tunnel or Meta approval.
# GOTCHAS:               Generate unique `wa_message_id` per invocation unless specifically testing deduplication.
# TODO:                  1) Implement Meta webhook JSON builders 2) Compute `X-Hub-Signature-256` header 3) Post to local FastAPI server.

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import time
import uuid
from typing import Any

import httpx

from app.core.config import get_settings


def _base_payload(phone: str, msg_obj: dict[str, Any]) -> dict[str, Any]:
    digits = phone.lstrip("+")
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "LOCAL_SIM_ENTRY",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "LOCAL_PHONE_ID"},
                            "contacts": [{"wa_id": digits}],
                            "messages": [msg_obj],
                        },
                    }
                ],
            }
        ],
    }


def build_text_payload(
    phone: str, text: str, wa_message_id: str | None = None
) -> dict[str, Any]:
    return _base_payload(
        phone,
        {
            "from": phone.lstrip("+"),
            "id": wa_message_id or f"wamid.{uuid.uuid4().hex}",
            "timestamp": str(int(time.time())),
            "type": "text",
            "text": {"body": text},
        },
    )


def build_audio_payload(
    phone: str, media_id: str, wa_message_id: str | None = None
) -> dict[str, Any]:
    return _base_payload(
        phone,
        {
            "from": phone.lstrip("+"),
            "id": wa_message_id or f"wamid.{uuid.uuid4().hex}",
            "timestamp": str(int(time.time())),
            "type": "audio",
            "audio": {"id": media_id, "mime_type": "audio/ogg; codecs=opus"},
        },
    )


def build_location_payload(
    phone: str, lat: float, lon: float, wa_message_id: str | None = None
) -> dict[str, Any]:
    return _base_payload(
        phone,
        {
            "from": phone.lstrip("+"),
            "id": wa_message_id or f"wamid.{uuid.uuid4().hex}",
            "timestamp": str(int(time.time())),
            "type": "location",
            "location": {"latitude": lat, "longitude": lon},
        },
    )


def sign_payload(raw_bytes: bytes, app_secret: str) -> str:
    """Compute Meta X-Hub-Signature-256 header value."""
    digest = hmac.new(app_secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate Meta WhatsApp webhook locally.")
    parser.add_argument("--phone", required=True)
    parser.add_argument("--type", choices=["text", "audio", "location"], default="text")
    parser.add_argument("--text", default="Hello")
    parser.add_argument("--media-id", default="mock-media-1")
    parser.add_argument("--lat", type=float, default=13.35)
    parser.add_argument("--lon", type=float, default=74.70)
    parser.add_argument("--url", default="http://localhost:8000/webhooks/whatsapp")
    args = parser.parse_args()

    if args.type == "text":
        payload = build_text_payload(args.phone, args.text)
    elif args.type == "audio":
        payload = build_audio_payload(args.phone, args.media_id)
    else:
        payload = build_location_payload(args.phone, args.lat, args.lon)

    raw_bytes = json.dumps(payload).encode("utf-8")
    secret = get_settings().WHATSAPP_APP_SECRET or "local-dev-secret"
    headers = {
        "Content-Type": "application/json",
        "X-Hub-Signature-256": sign_payload(raw_bytes, secret),
    }
    resp = httpx.post(args.url, content=raw_bytes, headers=headers, timeout=10.0)
    print(f"Status: {resp.status_code} | Body: {resp.text}")


if __name__ == "__main__":
    main()


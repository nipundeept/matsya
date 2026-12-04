# FILE:                  backend/app/whatsapp/__init__.py
# PURPOSE:               Public exports and Track 4 boundary marker for WhatsApp Cloud API integration, Meta templates, and conversation FSM.
# FEATURES:              WhatsApp sign-up (F22), Safety Q&A (F23), SOS menu (F24), Account changes (F25), Web login (F26)
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `webhook_router`, `WhatsAppCloudClient`, `TwilioSmsFallback`, `WhatsAppStateMachine`
#   - `__all__` list
# INPUTS:                Submodules in `app/whatsapp/`.
# OUTPUTS:               Clean import surface for `app/main.py`, `app/alerts/service.py`, `app/safety/sos.py`, and `app/safety/trips.py`.
# CONNECTS TO:           app/whatsapp/*.py.
# DATA NOTES:            Enforces Meta 24-hour customer service window and approved-template rules.
# GOTCHAS:               Never allow Track 4 handlers to compute safety status directly; always call Track 1/2/3 services.
# TODO:                  1) Export `webhook_router`, `WhatsAppCloudClient`, and `WhatsAppStateMachine`.

from app.whatsapp.client import TwilioMessagingAdapter, TwilioSmsFallback
from app.whatsapp.state_machine import WhatsAppStateMachine
from app.whatsapp.webhook import router as webhook_router

__all__ = [
    "webhook_router",
    "TwilioMessagingAdapter",
    "TwilioSmsFallback",
    "WhatsAppStateMachine",
]


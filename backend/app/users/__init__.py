# FILE:                  backend/app/users/__init__.py
# PURPOSE:               Public exports for fisherman user identity, emergency contacts, phone-number change, and WhatsApp-based web authentication.
# FEATURES:              Emergency contacts (F18), WhatsApp sign-up (F22), Account changes (F25), Website login via WhatsApp (F26)
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `router`, `UserService`, `User`, `EmergencyContact`
#   - `__all__` list
# INPUTS:                Submodules in `app/users/`.
# OUTPUTS:               Clean import surface for `app/main.py`, `app/core/dependencies.py`, `app/safety/`, and `app/whatsapp/`.
# CONNECTS TO:           app/users/*.py.
# DATA NOTES:            User identity is anchored on E.164 WhatsApp phone number.
# GOTCHAS:               Never expose OTP/login code hashes in schemas or logs.
# TODO:                  1) Export `router`, `UserService`, `User`, and `EmergencyContact`.

from typing import Any

from app.users.models import EmergencyContact, User

__all__ = [
    "router",
    "UserService",
    "User",
    "EmergencyContact",
]


def __getattr__(name: str) -> Any:
    if name == "router":
        from app.users.router import router

        return router
    if name == "UserService":
        from app.users.service import UserService

        return UserService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


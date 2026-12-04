# FILE:                  backend/app/core/__init__.py
# PURPOSE:               Public exports for the thin shared core infrastructure layer (config, DB, security, dependencies, exceptions, protocols).
# FEATURES:              Shared infrastructure across all 5 Hackathon Tracks
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `Settings`, `get_settings`, `Base`, `get_db`, `async_session_factory`, `get_current_user`, `require_admin_api_key`
#   - `__all__` list
# INPUTS:                Core submodules.
# OUTPUTS:               Clean import surface for vertical feature slices.
# CONNECTS TO:           app/core/config.py, app/core/database.py, app/core/security.py, app/core/dependencies.py, app/core/protocols.py.
# DATA NOTES:            Keep `core/` strictly limited to cross-cutting plumbing—never place domain business logic here.
# GOTCHAS:               Prevent circular imports between `core/` and domain slices by keeping domain models out of `core/`.
# TODO:                  1) Export core symbols and define `__all__`.

from typing import Any

from app.core.config import Settings, get_settings
from app.core.database import Base, async_session_factory, get_db

__all__ = [
    "Settings",
    "get_settings",
    "Base",
    "get_db",
    "async_session_factory",
    "get_current_user",
    "require_admin_api_key",
]


def __getattr__(name: str) -> Any:
    if name in ("get_current_user", "require_admin_api_key"):
        from app.core import dependencies

        return getattr(dependencies, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# FILE:                  backend/app/advisory/__init__.py
# PURPOSE:               Public exports and Track 1 boundary marker for deterministic marine safety advisories, quality gates, ratings, and templates.
# FEATURES:              Site-wise status (F1), Data freshness & quality safeguard (F2), Low-bandwidth support (F7), Site conditions rating (F12)
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `RiskLevel`, `advisory_router`, `AdvisoryService`, `evaluate_slot`
#   - `__all__` list
# INPUTS:                Submodules inside `app/advisory/`.
# OUTPUTS:               Clean import surface for `app/main.py`, `app/jobs/`, `app/whatsapp/`, and `app/voice_rag/`.
# CONNECTS TO:           app/advisory/rules.py, app/advisory/service.py, app/advisory/router.py.
# DATA NOTES:            Track 1 owns all deterministic safety status computation—satellite modules and LLMs NEVER write directly to `status_cache`.
# GOTCHAS:               Keep imports lazy or minimal if Alembic imports `advisory/models.py` directly.
# TODO:                  1) Export `router`, `AdvisoryService`, `RiskLevel`, and `evaluate_slot`.

from app.advisory.router import router
from app.advisory.rules import RiskLevel, evaluate_slot
from app.advisory.service import AdvisoryService

advisory_router = router

__all__ = [
    "RiskLevel",
    "router",
    "advisory_router",
    "AdvisoryService",
    "evaluate_slot",
]


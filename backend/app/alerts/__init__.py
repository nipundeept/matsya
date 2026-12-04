# FILE:                  backend/app/alerts/__init__.py
# PURPOSE:               Public exports for alert subscriptions and scheduled/urgent outbound notification dispatch.
# FEATURES:              Automatic daily messages (F3), Urgent alerts (F4)
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `router`, `AlertService`, `Subscription`, `AlertLog`
#   - `__all__` list
# INPUTS:                Submodules in `app/alerts/`.
# OUTPUTS:               Clean import surface for `app/main.py`, `app/jobs/`, and `app/admin/`.
# CONNECTS TO:           app/alerts/models.py, app/alerts/service.py, app/alerts/router.py.
# DATA NOTES:            Belongs to Track 1 (Advisory & Alerting).
# GOTCHAS:               All outbound alerts must use deterministic templates—never LLM text.
# TODO:                  1) Export `router` and `AlertService`.

from app.alerts.models import AlertLog, Subscription
from app.alerts.router import router
from app.alerts.service import AlertService

__all__ = [
    "router",
    "AlertService",
    "Subscription",
    "AlertLog",
]


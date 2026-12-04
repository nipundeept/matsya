# FILE:                  backend/app/advisory/rating.py
# PURPOSE:               Deterministic weighted scoring engine producing `Calm` / `Moderate` / `Rough` site condition ratings without any ML model.
# FEATURES:              Site conditions rating (F12)
# TECH:                  Pure Python weighted arithmetic over `thresholds.yaml` weights and static `landing_sites.exposure_factor`.
# CONTENTS TO IMPLEMENT:
#   - `ConditionRating(str, Enum)`: `CALM = "Calm"`, `MODERATE = "Moderate"`, `ROUGH = "Rough"`, `UNAVAILABLE = "Unavailable"`
#   - `RatingResult(BaseModel)`: `rating: ConditionRating`, `score: float | None`, `factors: dict[str, float]`, `disclaimer: str` (`"conditions today, not a guarantee"`)
#   - `compute_site_rating(forecast: Forecast | None, exposure_factor: float, weights: RatingWeightsConfig) -> RatingResult`
# INPUTS:                Valid forecast metrics (wave height, wave period, wind speed), static `exposure_factor`, and `rating_weights` from `thresholds.yaml`.
# OUTPUTS:               `RatingResult` persisted to `site_ratings` and displayed alongside F1 status.
# CONNECTS TO:           app/advisory/models.py, app/advisory/service.py, app/jobs/forecast_jobs.py, config/thresholds.yaml.
# DATA NOTES:            Must always pair with `"conditions today, not a guarantee"` localized disclaimer.
# GOTCHAS:               Do NOT use an ML model for F12; if forecast is missing or invalid, return `UNAVAILABLE` cleanly rather than guessing.
# TODO:                  1) Normalize wave height, wave period, wind speed, and exposure using `RatingWeightsConfig` 2) Compute weighted sum and band to `Calm`/`Moderate`/`Rough`.

from app.advisory.rules import ConditionRating, RatingResult, compute_site_rating

__all__ = [
    "ConditionRating",
    "RatingResult",
    "compute_site_rating",
]


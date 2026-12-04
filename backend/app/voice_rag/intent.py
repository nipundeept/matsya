# FILE:                  backend/app/voice_rag/intent.py
# PURPOSE:               Multilingual intent classifier routing user queries between deterministic safety/EO lookups and grounded RAG knowledge retrieval.
# FEATURES:              Voice assistant (F5), Safety Q&A on WhatsApp (F23)
# TECH:                  `scikit-learn` TF-IDF + LogisticRegression/LinearSVC pipeline trained from `backend/config/intent_training.yaml`, optional keyword guardrails.
# CONTENTS TO IMPLEMENT:
#   - `IntentLabel(str, Enum)`: `STATUS_CHECK`, `BLOOM_QUERY`, `FISH_ZONE_QUERY`, `SOS`, `SAFE_ROUTE`, `ACCOUNT_ACTION`, `GENERAL_RAG`
#   - `IntentPrediction(BaseModel)`: `intent: IntentLabel`, `confidence: float`, `extracted_site_hint: str | None`, `extracted_time_hint: str | None`
#   - `class IntentClassifier`:
#     * `load_model(artifact_path: Path)` (loads serialized scikit-learn pipeline; falls back to keyword/regex rules if artifact not yet trained)
#     * `predict(text: str, lang: str | None = None) -> IntentPrediction`
#     * `extract_site_and_time_entities(text: str, known_sites: Sequence[LandingSite]) -> tuple[UUID | None, datetime | None]`
# INPUTS:                Transcribed or typed user text (`kn`, Romanized `kn`, `en`, `hi`), trained model artifact from `scripts/train_intent_classifier.py`.
# OUTPUTS:               `IntentPrediction` used by `voice_rag/service.py` and `whatsapp/state_machine.py`.
# CONNECTS TO:           backend/config/intent_training.yaml, backend/scripts/train_intent_classifier.py, app/voice_rag/service.py, app/whatsapp/state_machine.py.
# DATA NOTES:            Must recognize sea-condition queries ("Can I go out at Malpe tomorrow 6 AM?") as `STATUS_CHECK` so they NEVER fall through to generative LLM guessing.
# GOTCHAS:               Emergency `SOS` keywords in `kn`/`en`/`hi` should use high-recall rule overrides alongside ML confidence thresholds.
# TODO:                  1) Implement model loader with keyword fallback 2) Implement `predict` and site/time slot entity extraction.

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel

logger = logging.getLogger(__name__)
_IST = ZoneInfo("Asia/Kolkata")

_SOS_KEYWORDS = (
    "sos",
    "mayday",
    "emergency",
    "help me",
    "sinking",
    "capsizing",
    "rescue",
    "drifting",
    "ತುರ್ತು",
    "ಅಪಾಯ",
    "ಸಹಾಯ",
    "ಮುಳುಗುತ್ತಿದೆ",
    "sahaya",
    "apaya",
    "mulugtide",
    "एसओएस",
    "आपातकाल",
    "बचाव",
    "डूब रही",
    "इंजन",
    "अधिक",
    "ಸಹಾಯ",
    "ಎಂಜಿನ್",
    "അടിയന്തര",
    "രക്ഷിക്കൂ",
    "எஞ்சின்",
    "அவசர",
    "உதவி",
    "1554",
    "coast guard",
    "engine fail",
    "helpline",
)

_STATUS_KEYWORDS = (
    "can i go",
    "safe to go",
    "go fishing",
    "go out",
    "sea condition",
    "wave",
    "waves",
    "wind",
    "weather",
    "cyclone",
    "storm",
    "go or no-go",
    "hogabahuda",
    "samudra",
    "alegalu",
    "ಹೋಗಬಹುದಾ",
    "ಸಮುದ್ರ",
    "ಅಲೆಗಳು",
    "ಚಂಡಮಾರುತ",
    "हवा",
    "तूफान",
    "सुरक्षित",
    "लहरें",
    "समुद्र",
    "मौसम",
    "കടൽ",
    "തിരമാല",
    "കാറ്റ്",
    "കാലാവസ്ഥ",
    "ചുഴലിക്കാറ്റ്",
    "கடல்",
    "அலை",
    "காற்று",
    "வானிலை",
    "புயல்",
)

_BLOOM_KEYWORDS = ("bloom", "algae", "algal", "red tide", "ಪಾಚಿ", "paachi", "शैवाल", "ब्लूम")
_FISH_KEYWORDS = ("fish", "pfz", "fishing zone", "chlorophyll", "ಮೀನು", "meenu", "मछली", "पीएफजेड", "മത്സ്യം", "மீன்")
_ROUTE_KEYWORDS = (
    "safe route",
    "harbour",
    "harbor",
    "shelter",
    "dock",
    "border",
    "geofence",
    "restricted",
    "ಬಂದರು",
    "ಆಶ್ರಯ",
    "ಗಡಿ",
    "daari",
    "बंदरगाह",
    "आश्रय",
    "सीमा",
    "ഹാർബർ",
    "അതിർത്തി",
    "துறைமுகம்",
    "எல்லை",
)
_ACCOUNT_KEYWORDS = (
    "change",
    "switch",
    "unsubscribe",
    "language",
    "alert time",
    "phone number",
    "emergency contact",
    "ಬದಲಾಯಿಸಿ",
    "ಭಾಷೆ",
    "ನಿಲ್ಲಿಸಿ",
    "बदलें",
    "भाषा",
)


class IntentLabel(StrEnum):
    STATUS_CHECK = "status_check"
    BLOOM_QUERY = "bloom_query"
    FISH_ZONE_QUERY = "fish_zone_query"
    SOS = "sos"
    SAFE_ROUTE = "safe_route"
    ACCOUNT_ACTION = "account_action"
    GENERAL_RAG = "general_rag"


class IntentPrediction(BaseModel):
    intent: IntentLabel
    confidence: float
    extracted_site_hint: str | None = None
    extracted_time_hint: str | None = None


class IntentClassifier:
    """Multilingual intent classifier with SOS/safety keyword guardrails."""

    def __init__(self) -> None:
        self._pipeline: Any = None

    def load_model(self, artifact_path: Path) -> bool:
        """Load serialized scikit-learn pipeline if present; otherwise use keyword fallback."""
        if not artifact_path.exists():
            logger.info("Intent model artifact not found at %s; using keyword rules.", artifact_path)
            self._pipeline = None
            return False
        try:
            import joblib

            self._pipeline = joblib.load(artifact_path)
            return True
        except Exception as exc:
            logger.warning("Failed to load intent artifact %s: %s", artifact_path, exc)
            self._pipeline = None
            return False

    def predict(self, text: str, lang: str | None = None) -> IntentPrediction:
        del lang
        lowered = text.lower().strip()
        time_hint = _extract_time_hint(text)

        # High-recall emergency guardrail overrides ML thresholds.
        if any(kw in lowered for kw in _SOS_KEYWORDS):
            return IntentPrediction(
                intent=IntentLabel.SOS,
                confidence=0.99,
                extracted_time_hint=time_hint,
            )

        # Deterministic sea-condition queries must never fall through to generative RAG.
        if any(kw in lowered for kw in _STATUS_KEYWORDS):
            return IntentPrediction(
                intent=IntentLabel.STATUS_CHECK,
                confidence=0.92,
                extracted_time_hint=time_hint,
            )

        if self._pipeline is not None:
            try:
                probs = self._pipeline.predict_proba([text])[0]
                classes = list(self._pipeline.classes_)
                best_idx = max(range(len(probs)), key=lambda i: float(probs[i]))
                label = IntentLabel(str(classes[best_idx]))
                return IntentPrediction(
                    intent=label,
                    confidence=float(probs[best_idx]),
                    extracted_time_hint=time_hint,
                )
            except Exception as exc:
                logger.warning("ML intent prediction failed (%s); using keyword fallback.", exc)

        if any(kw in lowered for kw in _ROUTE_KEYWORDS):
            intent, conf = IntentLabel.SAFE_ROUTE, 0.85
        elif any(kw in lowered for kw in _BLOOM_KEYWORDS):
            intent, conf = IntentLabel.BLOOM_QUERY, 0.85
        elif any(kw in lowered for kw in _FISH_KEYWORDS):
            intent, conf = IntentLabel.FISH_ZONE_QUERY, 0.85
        elif any(kw in lowered for kw in _ACCOUNT_KEYWORDS):
            intent, conf = IntentLabel.ACCOUNT_ACTION, 0.80
        else:
            intent, conf = IntentLabel.GENERAL_RAG, 0.70

        return IntentPrediction(
            intent=intent,
            confidence=conf,
            extracted_time_hint=time_hint,
        )

    def extract_site_and_time_entities(
        self, text: str, known_sites: Sequence[Any]
    ) -> tuple[UUID | None, datetime | None]:
        """Match a landing site name/code and simple IST time hint from user text."""
        lowered = text.lower()
        matched_site_id: UUID | None = None
        for site in known_sites:
            candidates = [
                getattr(site, "code", None),
                getattr(site, "name_en", None),
                getattr(site, "name_kn", None),
                getattr(site, "name_hi", None),
            ]
            if any(c and str(c).lower() in lowered for c in candidates):
                matched_site_id = getattr(site, "id", None)
                break

        parsed_dt = _parse_time_hint(text)
        return matched_site_id, parsed_dt


def _extract_time_hint(text: str) -> str | None:
    match = re.search(
        r"\b(tomorrow|today|naale|ivattu|ನಾಳೆ|ಇಂದು|कल|आज|\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b",
        text,
        flags=re.IGNORECASE,
    )
    return match.group(0) if match else None


def _parse_time_hint(text: str) -> datetime | None:
    lowered = text.lower()
    now_ist = datetime.now(_IST)
    target_date = now_ist.date()
    if any(k in lowered for k in ("tomorrow", "naale", "ನಾಳೆ", "कल")):
        target_date = target_date + timedelta(days=1)

    hour_match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lowered)
    if hour_match:
        hour = int(hour_match.group(1))
        minute = int(hour_match.group(2) or 0)
        ampm = hour_match.group(3)
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        return datetime.combine(target_date, time(hour, minute), tzinfo=_IST).astimezone(UTC)

    if any(k in lowered for k in ("tomorrow", "today", "naale", "ivattu", "ನಾಳೆ", "ಇಂದು", "कल", "आज")):
        return datetime.combine(target_date, time(6, 0), tzinfo=_IST).astimezone(UTC)
    return None


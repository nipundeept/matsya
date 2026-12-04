# FILE:                  backend/app/advisory/templates.py
# PURPOSE:               Deterministic localized message and reason-code template renderer supporting Kannada (`kn`), English (`en`), and Hindi (`hi`).
# FEATURES:              Site-wise status (F1), Automatic daily messages (F3), Urgent alerts (F4), SOS/Check-in/Route copy (F16, F19, F20)
# TECH:                  PyYAML loader reading `backend/config/message_templates.yaml` with strict fallback chain `kn` -> `en` -> `hi`.
# CONTENTS TO IMPLEMENT:
#   - `SUPPORTED_LANGUAGES = ("kn", "en", "hi")`
#   - `TemplateCatalog`: cached loader for `message_templates.yaml`
#   - `render_template(key: str, lang: str, context: dict[str, Any]) -> str` (applies fallback chain and appends required disclaimer)
#   - `localize_reason_codes(codes: Sequence[ReasonCode], lang: str) -> list[str]`
#   - `get_disclaimer(disclaimer_key: str, lang: str) -> str`
# INPUTS:                Template key, user preferred language (`kn`/`en`/`hi`), `ReasonCode` list, and structured context values.
# OUTPUTS:               Localized plain-language strings ready for REST API responses, WhatsApp messages, and TTS synthesis.
# CONNECTS TO:           backend/config/message_templates.yaml, app/advisory/service.py, app/alerts/service.py, app/safety/sos.py, app/whatsapp/flows_safety.py.
# DATA NOTES:            Default language is `kn` (Kannada); fallback order if a specific translation key is missing must be predictable (`requested` -> `en` -> `kn`).
# GOTCHAS:               NEVER pass template outputs through an LLM to rewrite safety alerts or disclaimers; format placeholders safely to avoid `KeyError`.
# TODO:                  1) Implement YAML catalog loader 2) Implement `render_template`, `localize_reason_codes`, and `get_disclaimer` with safe fallback.

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.advisory.rules import ReasonCode
from app.advisory.service import _REASON_LABELS

SUPPORTED_LANGUAGES = ("kn", "en", "hi")
_DEFAULT_TEMPLATES_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "message_templates.yaml"
)


class _SafeFormatDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"


class TemplateCatalog:
    """Cached loader for localized deterministic message templates."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.disclaimers: dict[str, dict[str, str]] = data.get("disclaimers", {})
        self.templates: dict[str, dict[str, str]] = data.get("templates", {})

    @classmethod
    @lru_cache(maxsize=4)
    def load(cls, path: Path | None = None) -> TemplateCatalog:
        target = path or _DEFAULT_TEMPLATES_PATH
        if not target.exists():
            return cls({})
        data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        return cls(data if isinstance(data, dict) else {})


def _pick_lang(mapping: dict[str, str], lang: str) -> str:
    for candidate in (lang, "en", "kn", "hi"):
        val = mapping.get(candidate)
        if val:
            return val
    return ""


def get_disclaimer(disclaimer_key: str, lang: str = "kn") -> str:
    """Return a localized disclaimer string with predictable language fallback."""
    catalog = TemplateCatalog.load()
    return _pick_lang(catalog.disclaimers.get(disclaimer_key, {}), lang)


def localize_reason_codes(
    codes: Sequence[ReasonCode | str], lang: str = "kn"
) -> list[str]:
    """Convert ReasonCode enums/strings into localized human-readable phrases."""
    labels = _REASON_LABELS.get(lang, _REASON_LABELS["en"])
    out: list[str] = []
    for code in codes:
        key = code.value if isinstance(code, ReasonCode) else str(code)
        out.append(labels.get(key, key))
    return out


def render_template(
    key: str,
    lang: str = "kn",
    context: dict[str, Any] | None = None,
    *,
    disclaimer_key: str | None = None,
) -> str:
    """Render a deterministic localized template safely without raising KeyError."""
    catalog = TemplateCatalog.load()
    raw = _pick_lang(catalog.templates.get(key, {}), lang)
    if not raw:
        raw = f"[{key}]"
    rendered = raw.format_map(_SafeFormatDict(context or {}))
    if disclaimer_key:
        disc = get_disclaimer(disclaimer_key, lang)
        if disc:
            rendered = f"{rendered}\n{disc}"
    return rendered


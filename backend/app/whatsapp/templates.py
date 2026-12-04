# FILE:                  backend/app/whatsapp/templates.py
# PURPOSE:               Loads Meta-approved WhatsApp template definitions (`whatsapp_meta_templates.yaml`) and builds positional variable payloads.
# FEATURES:              Daily messages (F3), Urgent alerts (F4), SOS (F16), Contact opt-in (F18), Number change (F25), Web login (F26)
# TECH:                  PyYAML loader over `backend/config/whatsapp_meta_templates.yaml`.
# CONTENTS TO IMPLEMENT:
#   - `MetaTemplateSpec(BaseModel)`: `meta_template_name`, `category`, `approval_status`, `languages`
#   - `load_meta_templates() -> dict[str, MetaTemplateSpec]`
#   - `build_template_components(template_name: str, lang: str, variables: list[str]) -> dict[str, Any]`
#   - `is_template_approved(template_name: str) -> bool` (checks explicit approval status; logs warning in local dev if `TODO: Meta approval required`)
# INPUTS:                `backend/config/whatsapp_meta_templates.yaml`, template name, language (`kn`/`en`/`hi`), parameter list.
# OUTPUTS:               Meta Cloud API `template` payload dictionary.
# CONNECTS TO:           backend/config/whatsapp_meta_templates.yaml, app/whatsapp/client.py, app/alerts/service.py.
# DATA NOTES:            All templates start with `approval_status: TODO: Meta approval required` until Meta Business verification passes.
# GOTCHAS:               Meta strictly matches language locale codes (`kn`, `en`, `hi`) and parameter count; mismatched counts fail API validation.
# TODO:                  1) Implement YAML catalog loader 2) Validate parameter count against template placeholders before API call.

# FILE:                  backend/app/whatsapp/templates.py
# PURPOSE:               Loads Meta-approved WhatsApp template definitions (`whatsapp_meta_templates.yaml`) and builds positional variable payloads.
# FEATURES:              Daily messages (F3), Urgent alerts (F4), SOS (F16), Contact opt-in (F18), Number change (F25), Web login (F26)
# TECH:                  PyYAML loader over `backend/config/whatsapp_meta_templates.yaml`.
# CONNECTS TO:           backend/config/whatsapp_meta_templates.yaml, app/whatsapp/client.py, app/alerts/service.py.
#
# GOTCHAS:               Meta strictly matches language locale codes (`kn`, `en`, `hi`) and parameter count; mismatched
#                        counts fail API validation. Parameter values may not contain newlines, tabs or runs of
#                        spaces (Meta rejects them), so they are normalised here.

"""Meta WhatsApp template catalog: loading, validation, rendering and payload building."""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.exceptions import ValidationDomainError

logger = logging.getLogger(__name__)

__all__ = [
    "APPROVED_STATUS",
    "DEFAULT_CATALOG_PATH",
    "MetaTemplateSpec",
    "TemplateButtonSpec",
    "TemplateLanguageSpec",
    "build_template_components",
    "clear_template_cache",
    "get_template_spec",
    "is_template_approved",
    "load_meta_templates",
    "render_template_text",
]

# The only approval_status value that unlocks sending. Everything else (including
# "TODO: Meta approval required", PENDING, REJECTED) is treated as not approved.
APPROVED_STATUS = "APPROVED"

# backend/app/whatsapp/templates.py -> parents[2] == backend/
DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "whatsapp_meta_templates.yaml"

TemplateLang = Literal["kn", "en", "hi"]

_PLACEHOLDER = re.compile(r"\{\{\s*(\d+)\s*\}\}")
_WHITESPACE_RUN = re.compile(r"\s+")


# --------------------------------------------------------------------------------------
# Catalog models
# --------------------------------------------------------------------------------------
class _CatalogModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TemplateButtonSpec(_CatalogModel):
    """A quick-reply button. `payload` is returned in the webhook as `interactive_id`."""

    text: str = Field(min_length=1, max_length=25)
    payload: str = Field(min_length=1, max_length=256)


class TemplateLanguageSpec(_CatalogModel):
    body_text: str = Field(min_length=1, max_length=1024)
    buttons: list[TemplateButtonSpec] = Field(default_factory=list, max_length=3)


class MetaTemplateSpec(_CatalogModel):
    meta_template_name: str = Field(pattern=r"^[a-z0-9_]{1,512}$")
    category: Literal["UTILITY", "AUTHENTICATION"]
    approval_status: str = Field(min_length=1)
    languages: dict[TemplateLang, TemplateLanguageSpec] = Field(min_length=1)
    # Ordered variable names. len(variables) is the required positional parameter count.
    variables: list[str] = Field(default_factory=list)
    # Critical templates may fall back to SMS (see CompositeMessagingProvider).
    critical: bool = False

    @model_validator(mode="after")
    def _check_placeholders_and_buttons(self) -> MetaTemplateSpec:
        expected = set(range(1, len(self.variables) + 1))
        reference_payloads: list[str] | None = None

        for lang, spec in self.languages.items():
            found = {int(n) for n in _PLACEHOLDER.findall(spec.body_text)}
            if found != expected:
                raise ValueError(
                    f"[{lang}] placeholders {sorted(found)} do not match the "
                    f"{len(self.variables)} declared variables (expected {sorted(expected)})."
                )
            stripped = spec.body_text.strip()
            if _PLACEHOLDER.match(stripped) or re.search(r"\{\{\s*\d+\s*\}\}$", stripped):
                raise ValueError(f"[{lang}] body_text may not start or end with a variable (Meta rule).")

            payloads = [b.payload for b in spec.buttons]
            if reference_payloads is None:
                reference_payloads = payloads
            elif payloads != reference_payloads:
                raise ValueError(f"[{lang}] button payloads must be identical across languages.")
        return self


# --------------------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------------------
@lru_cache(maxsize=4)
def _load_catalog(path_str: str) -> dict[str, MetaTemplateSpec]:
    """Read and validate the YAML once per path. A broken catalog fails fast with RuntimeError."""
    path = Path(path_str)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"Cannot read WhatsApp template catalog at {path}: {type(exc).__name__}") from exc

    entries = raw.get("templates") if isinstance(raw, dict) else None
    if not isinstance(entries, dict) or not entries:
        raise RuntimeError(f"{path} must contain a non-empty top-level `templates:` mapping.")

    catalog: dict[str, MetaTemplateSpec] = {}
    for key, value in entries.items():
        try:
            catalog[str(key)] = MetaTemplateSpec.model_validate(value)
        except ValidationError as exc:
            raise RuntimeError(f"Invalid WhatsApp template {key!r}: {exc}") from exc
    return catalog


def load_meta_templates(path: Path | str | None = None) -> dict[str, MetaTemplateSpec]:
    """Return the validated catalog keyed by catalog key (a fresh dict; specs are immutable)."""
    return dict(_load_catalog(str(path or DEFAULT_CATALOG_PATH)))


def clear_template_cache() -> None:
    """Drop the cached catalog (tests, or after editing the YAML in a running process)."""
    _load_catalog.cache_clear()


def get_template_spec(template_name: str) -> MetaTemplateSpec:
    spec = load_meta_templates().get(template_name)
    if spec is None:
        raise ValidationDomainError(
            f"Unknown WhatsApp template '{template_name}'.",
            code="UNKNOWN_TEMPLATE",
            details={"template": template_name},
        )
    return spec


# --------------------------------------------------------------------------------------
# Parameter handling
# --------------------------------------------------------------------------------------
def _clean_param(value: str) -> str:
    """Meta rejects newlines, tabs and 4+ consecutive spaces inside parameter values."""
    return _WHITESPACE_RUN.sub(" ", str(value)).strip()


def _resolve(
    template_name: str, lang: str, variables: list[str] | tuple[str, ...]
) -> tuple[MetaTemplateSpec, TemplateLanguageSpec, list[str]]:
    spec = get_template_spec(template_name)

    lang_spec = spec.languages.get(lang)  # type: ignore[call-overload]
    if lang_spec is None:
        raise ValidationDomainError(
            f"Template '{template_name}' has no '{lang}' version.",
            code="TEMPLATE_LANGUAGE_MISSING",
            details={"template": template_name, "available": sorted(spec.languages)},
        )

    if len(variables) != len(spec.variables):
        raise ValidationDomainError(
            f"Template '{template_name}' needs {len(spec.variables)} parameters, got {len(variables)}.",
            code="TEMPLATE_PARAM_COUNT",
            details={"template": template_name, "expected": spec.variables},
        )

    params = [_clean_param(v) for v in variables]
    empty = [spec.variables[i] for i, v in enumerate(params) if not v]
    if empty:
        # Meta rejects empty parameters, so fail before the network call.
        raise ValidationDomainError(
            f"Template '{template_name}' received empty parameters.",
            code="TEMPLATE_PARAM_EMPTY",
            details={"template": template_name, "empty": empty},
        )
    return spec, lang_spec, params


# --------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------
def build_template_components(template_name: str, lang: str, variables: list[str]) -> dict[str, Any]:
    """Return the Meta Cloud API `template` object: name, language and body/button components."""
    spec, lang_spec, params = _resolve(template_name, lang, variables)

    components: list[dict[str, Any]] = []
    if params:
        components.append(
            {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}
        )
    for index, button in enumerate(lang_spec.buttons):
        components.append(
            {
                "type": "button",
                "sub_type": "quick_reply",
                "index": str(index),
                "parameters": [{"type": "payload", "payload": button.payload}],
            }
        )

    template: dict[str, Any] = {"name": spec.meta_template_name, "language": {"code": lang}}
    if components:
        template["components"] = components
    return template


def render_template_text(template_name: str, lang: str, variables: list[str]) -> str:
    """Fill the body text locally (used for the SMS fallback). Same validation as the API payload."""
    _, lang_spec, params = _resolve(template_name, lang, variables)
    return _PLACEHOLDER.sub(lambda m: params[int(m.group(1)) - 1], lang_spec.body_text)


def is_template_approved(template_name: str) -> bool:
    """True only when `approval_status` is exactly APPROVED. Unknown templates are not approved."""
    spec = load_meta_templates().get(template_name)
    if spec is None:
        logger.warning("WhatsApp template '%s' is not in the catalog.", template_name)
        return False

    status = spec.approval_status.strip()
    if status.upper() == APPROVED_STATUS:
        return True
    if status.upper().startswith("TODO"):
        logger.warning("WhatsApp template '%s' is awaiting Meta approval (%s).", template_name, status)
    else:
        logger.info("WhatsApp template '%s' is not approved (status=%s).", template_name, status)
    return False
# FILE:                  backend/app/core/protocols.py
# PURPOSE:               Shared typing `Protocol` interfaces decoupling domain services from concrete external messaging, speech, translation, routing, and data providers.
# FEATURES:              Channel & provider abstraction for F3-F5, F16, F18-F20, F22-F26, Ingestion
# TECH:                  Python `typing.Protocol`, `runtime_checkable`, Pydantic/dataclass DTOs.
# CONTENTS TO IMPLEMENT:
#   - `class MessagingProvider(Protocol)`: `send_text(to, body)`, `send_interactive_buttons(...)`, `send_interactive_list(...)`, `send_template(to, template_name, lang, params)`, `send_audio(...)`
#   - `class STTProvider(Protocol)`: `transcribe(audio_bytes: bytes, mime_type: str, lang_hint: str | None) -> TranscriptResult`
#   - `class TTSProvider(Protocol)`: `synthesize(text: str, lang: str) -> AudioResult`
#   - `class TranslationProvider(Protocol)`: `translate(text: str, source_lang: str, target_lang: str) -> str`
#   - `class LandRouterProvider(Protocol)`: `compute_route(origin_lat, origin_lon, dest_lat, dest_lon) -> RouteGeometryResult`
#   - `class DataSourceAdapter(Protocol)`: `source_name: str`, `is_official: bool`, `fetch(...) -> Sequence[Any]`
# INPUTS:                Implemented by `whatsapp/client.py`, `voice_rag/speech.py`, `safety/routing.py`, and `ingestion/*.py`.
# OUTPUTS:               Swappable, mockable interfaces for production and `pytest` suites.
# CONNECTS TO:           app/whatsapp/client.py, app/voice_rag/speech.py, app/safety/routing.py, app/ingestion/base.py, tests/conftest.py.
# DATA NOTES:            All `DataSourceAdapter` outputs must carry `source` and `is_official` metadata.
# GOTCHAS:               Keep protocols asynchronous (`async def`) so network-bound clients never block the FastAPI event loop.
# TODO:                  1) Define minimal input/output DTOs and `Protocol` classes for all 6 external provider boundaries.
# FILE:                  backend/app/core/protocols.py
# PURPOSE:               Shared typing `Protocol` interfaces decoupling domain services from concrete external messaging,
#                        speech, translation, routing, and data providers.
# FEATURES:              Channel & provider abstraction for F3-F5, F16, F18-F20, F22-F26, Ingestion
# TECH:                  Python `typing.Protocol`, `runtime_checkable`, frozen dataclass DTOs.
# CONNECTS TO:           app/whatsapp/client.py, app/voice_rag/speech.py, app/safety/routing.py, app/ingestion/base.py,
#                        tests/conftest.py.
#
# DATA NOTES:            All `DataSourceAdapter` outputs must carry `source` and `is_official` metadata
#                        (use `SourcedRecord`, or any object exposing `source` and `is_official` attributes).
# GOTCHAS:               Every I/O method is `async def` so network-bound clients never block the FastAPI event loop.
#                        `runtime_checkable` only verifies that members exist (not signatures or async-ness),
#                        so keep contract tests in tests/ for each implementation.

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

__all__ = [
    # DTOs
    "SendResult",
    "InteractiveButton",
    "ListRow",
    "ListSection",
    "TranscriptResult",
    "AudioResult",
    "RouteGeometryResult",
    "SourcedRecord",
    # Protocols (the six specified boundaries)
    "MessagingProvider",
    "STTProvider",
    "TTSProvider",
    "TranslationProvider",
    "LandRouterProvider",
    "DataSourceAdapter",
    # Protocols (small additions)
    "SMSProvider",
    "EmbeddingProvider",
]


# --------------------------------------------------------------------------------------
# DTOs
# --------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class SendResult:
    """Outcome of handing a message to a delivery provider."""

    provider: str
    message_id: str | None = None
    accepted: bool = True
    error: str | None = None


@dataclass(frozen=True, slots=True)
class InteractiveButton:
    """A reply button (WhatsApp: max 3 buttons, title max 20 chars)."""

    id: str
    title: str


@dataclass(frozen=True, slots=True)
class ListRow:
    id: str
    title: str
    description: str | None = None


@dataclass(frozen=True, slots=True)
class ListSection:
    title: str
    rows: Sequence[ListRow]


@dataclass(frozen=True, slots=True)
class TranscriptResult:
    text: str
    lang: str | None = None
    confidence: float | None = None
    provider: str | None = None


@dataclass(frozen=True, slots=True)
class AudioResult:
    audio_bytes: bytes
    mime_type: str
    lang: str
    duration_s: float | None = None
    cache_path: str | None = None


@dataclass(frozen=True, slots=True)
class RouteGeometryResult:
    """Land route. `coordinates` are (longitude, latitude) pairs, i.e. GeoJSON order."""

    coordinates: Sequence[tuple[float, float]]
    distance_m: float
    duration_s: float
    provider: str | None = None


@dataclass(frozen=True, slots=True)
class SourcedRecord:
    """Envelope every `DataSourceAdapter` should return so provenance is never lost."""

    source: str
    is_official: bool
    payload: Any
    fetched_at: datetime = field(default_factory=lambda: datetime.now(UTC))


# --------------------------------------------------------------------------------------
# Protocols (specified in the file header)
# --------------------------------------------------------------------------------------
@runtime_checkable
class MessagingProvider(Protocol):
    """Chat-channel delivery (implemented by app/whatsapp/client.py).

    Free-form sends (text, interactive, audio) need `session_last_inbound_at` to prove the 24h window is open.
    """

    async def send_text(
        self, to: str, body: str, session_last_inbound_at: datetime | None = None
    ) -> SendResult: ...

    async def send_interactive_buttons(
        self,
        to: str,
        body: str,
        buttons: Sequence[InteractiveButton],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult: ...

    async def send_interactive_list(
        self,
        to: str,
        body: str,
        button_label: str,
        sections: Sequence[ListSection],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult: ...

    async def send_template(
        self,
        to: str,
        template_name: str,
        lang: str,
        params: Sequence[str],
    ) -> SendResult: ...

    async def send_audio(
        self,
        to: str,
        audio_bytes: bytes,
        mime_type: str,
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        """Implementations upload the bytes to the provider's media API, then send by media id."""
        ...

    async def download_media(self, media_id: str) -> tuple[bytes, str]:
        """Fetch an inbound media object (e.g. a voice note). Returns (bytes, mime_type)."""
        ...

@runtime_checkable
class STTProvider(Protocol):
    """Speech-to-text (Sarvam AI / AI4Bharat IndicConformer)."""

    async def transcribe(
        self,
        audio_bytes: bytes,
        mime_type: str,
        lang_hint: str | None,
    ) -> TranscriptResult: ...


@runtime_checkable
class TTSProvider(Protocol):
    """Text-to-speech (Sarvam AI)."""

    async def synthesize(self, text: str, lang: str) -> AudioResult: ...


@runtime_checkable
class TranslationProvider(Protocol):
    """Text translation (Sarvam AI / IndicTrans2)."""

    async def translate(self, text: str, source_lang: str, target_lang: str) -> str: ...


@runtime_checkable
class LandRouterProvider(Protocol):
    """Land routing to the nearest safe point (OSRM)."""

    async def compute_route(
        self,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
    ) -> RouteGeometryResult: ...


@runtime_checkable
class DataSourceAdapter(Protocol):
    """Ingestion adapter for weather / EO / official-bulletin sources (INCOIS, IMD, Copernicus, MOSDAC, ...).

    Each returned record must carry `source` and `is_official` (prefer `SourcedRecord`).
    The `fetch` parameters are adapter-specific (bbox, time range, variable, ...), hence `*args/**kwargs`.
    """

    source_name: str
    is_official: bool

    async def fetch(self, *args: Any, **kwargs: Any) -> Sequence[Any]: ...


# --------------------------------------------------------------------------------------
# Small additions (not in the header spec; delete if unwanted)
# --------------------------------------------------------------------------------------
@runtime_checkable
class SMSProvider(Protocol):
    """SMS fallback delivery (Twilio)."""

    async def send_sms(self, to: str, body: str) -> SendResult: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Text embeddings for the RAG pipeline. `dimension` must equal `Settings.EMBEDDING_DIM`."""

    dimension: int

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]: ...
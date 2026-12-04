"""Pydantic v2 schemas for voice STT/TTS, RAG indexing, search, and cited chat."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

SupportedRagLanguage = Literal["kn", "ml", "ta", "te", "hi", "en"]


class _SchemaBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True)


class SttResponseOut(_SchemaBase):
    transcript: str
    detected_language: str
    provider: str


class TtsRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    text: str = Field(min_length=1, max_length=4000)
    language: SupportedRagLanguage


class TtsResponseOut(_SchemaBase):
    audio_id: str
    audio_url: str
    mime_type: str
    provider: str


class CitationOut(_SchemaBase):
    document_id: UUID
    title: str
    source_org: str
    source_url: str | None = None
    excerpt: str


class RagDocumentCreateIn(BaseModel):
    """Payload to ingest and chunk an official document into the RAG corpus."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    title: str = Field(min_length=1, max_length=255)
    source_org: str = Field(min_length=1, max_length=100)
    doc_type: str = Field(min_length=1, max_length=64)
    language: SupportedRagLanguage
    content: str = Field(min_length=1)
    source_url: str | None = Field(default=None, max_length=512)
    published_at: datetime | None = None
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class RagDocumentOut(_SchemaBase):
    id: UUID
    title: str
    source_org: str
    doc_type: str
    language: SupportedRagLanguage
    source_url: str | None = None
    published_at: datetime | None = None
    indexed_at: datetime
    content_hash: str
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class RagSearchQueryIn(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    query: str = Field(min_length=1, max_length=1000)
    language: SupportedRagLanguage | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class RagSearchResultOut(_SchemaBase):
    chunk_id: UUID
    document_id: UUID
    title: str
    source_org: str
    source_url: str | None = None
    content: str
    similarity: float
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class ChatQueryIn(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    query: str = Field(min_length=1, max_length=2000)
    language: SupportedRagLanguage | None = None
    site_id: UUID | None = None
    session_id: UUID | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)


class ChatAnswerOut(_SchemaBase):
    session_id: UUID
    answer: str
    intent: str
    transcript: str | None = None
    citations: list[CitationOut] = Field(default_factory=list)
    is_deterministic_status: bool
    audio_url: str | None = None
    disclaimer: str | None = None

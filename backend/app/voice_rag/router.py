"""FastAPI router for voice assistant, STT, TTS, cached audio, and RAG chat."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse

from app.core.dependencies import DbSession, get_optional_user
from app.core.exceptions import ValidationDomainError
from app.users.models import User
from app.voice_rag.schemas import (
    ChatAnswerOut,
    ChatQueryIn,
    RagDocumentCreateIn,
    RagDocumentOut,
    RagSearchQueryIn,
    RagSearchResultOut,
    SttResponseOut,
    TtsRequestIn,
    TtsResponseOut,
)
from app.voice_rag.service import VoiceRagAssistantService

MIN_AUDIO_BYTES = 1000
MAX_AUDIO_BYTES = 5 * 1024 * 1024

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])
service = VoiceRagAssistantService()
OptionalUser = Annotated[User | None, Depends(get_optional_user)]


@router.post("/voice", response_model=ChatAnswerOut)
async def voice_query(
    db: DbSession,
    user: OptionalUser,
    file: UploadFile = File(...),
    lang_hint: str | None = Form(default=None),
    site_id: UUID | None = Form(default=None),
    session_id: UUID | None = Form(default=None),
    lat: float | None = Form(default=None),
    lon: float | None = Form(default=None),
    want_tts_reply: bool = Form(default=True),
) -> ChatAnswerOut:
    """Transcribe uploaded audio and return a grounded assistant response."""
    audio_bytes = await file.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise ValidationDomainError("Audio file exceeds 5 MB limit.", code="AUDIO_TOO_LARGE")
    if len(audio_bytes) < MIN_AUDIO_BYTES:
        raise ValidationDomainError(
            "Audio clip is too short or silent. Please hold and speak for at least 1 second.",
            code="AUDIO_TOO_SHORT",
        )
    return await service.handle_voice_query(
        db,
        audio_bytes,
        file.content_type or "audio/webm",
        filename=file.filename,
        lang_hint=lang_hint,
        user=user,
        site_id=site_id,
        session_id=session_id,
        lat=lat,
        lon=lon,
        want_tts_reply=want_tts_reply,
    )


@router.post("/stt", response_model=SttResponseOut)
async def speech_to_text(
    file: UploadFile = File(...),
    lang_hint: str | None = Form(default=None),
) -> SttResponseOut:
    """Transcribe an uploaded audio clip."""
    audio_bytes = await file.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise ValidationDomainError("Audio file exceeds 5 MB limit.", code="AUDIO_TOO_LARGE")
    if len(audio_bytes) < MIN_AUDIO_BYTES:
        raise ValidationDomainError(
            "Audio clip is too short or silent. Please speak for at least 1 second.",
            code="AUDIO_TOO_SHORT",
        )
    return await service.transcribe_audio(
        audio_bytes,
        file.content_type or "audio/webm",
        lang_hint=lang_hint,
        filename=file.filename,
    )


@router.post("/tts", response_model=TtsResponseOut)
async def text_to_speech(body: TtsRequestIn) -> TtsResponseOut:
    """Synthesize speech audio and return a cache URL."""
    return await service.synthesize_speech(body.text, body.language)


@router.get("/audio/{audio_id}")
async def get_audio(audio_id: str) -> FileResponse:
    """Serve cached synthesized audio safely by validated hex identifier."""
    path = service.resolve_cached_audio(audio_id)
    return FileResponse(
        path=path,
        media_type="audio/wav",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.post("/chat", response_model=ChatAnswerOut)
async def chat_query(
    body: ChatQueryIn,
    db: DbSession,
    user: OptionalUser,
) -> ChatAnswerOut:
    """Answer a text query via deterministic safety services or grounded RAG."""
    lang = body.language or (user.language if user is not None else "kn")
    return await service.handle_text_query(
        db,
        body.query,
        lang=lang,
        channel="WEB",
        user=user,
        site_id=body.site_id,
        session_id=body.session_id,
        lat=body.lat,
        lon=body.lon,
        with_tts=False,
    )


@router.post("/documents", response_model=RagDocumentOut, status_code=201)
async def ingest_rag_document(
    body: RagDocumentCreateIn,
    db: DbSession,
) -> RagDocumentOut:
    """Chunk, embed, and store an official RAG document."""
    return await service.ingest_document(db, body)


@router.post("/search", response_model=list[RagSearchResultOut])
async def search_rag(
    body: RagSearchQueryIn,
    db: DbSession,
) -> list[RagSearchResultOut]:
    """Run pgvector cosine similarity search across indexed RAG chunks."""
    return await service.search_chunks(
        db, body.query, language=body.language, top_k=body.top_k
    )

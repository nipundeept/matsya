"""Regression tests for Voice Guide precision, live DB grounding, sanitization, and 5 languages."""

from __future__ import annotations

import io
import wave
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from geoalchemy2 import WKTElement
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import Forecast, LandingSite, StatusCache
from app.services.sarvam_service import (
    SarvamNotConfiguredError,
    SarvamService,
    clean_answer_for_display,
    clean_text_for_tts,
)
from app.voice_rag.schemas import RagDocumentCreateIn
from app.voice_rag.service import VoiceRagAssistantService
from app.voice_rag.speech import SpeechPipeline, TranscriptResult


def _make_wav_bytes(duration_bytes: int = 1600) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x01\x00" * (duration_bytes // 2))
    return buf.getvalue()


def test_sanitizers_strip_think_markdown_and_chunk_jargon() -> None:
    raw = (
        "<think>Let me analyze the chunks.</think>\n"
        "## **Wave Advisory** [1]\n"
        "Based on the provided document chunk #2, waves are 2.4 m.\n"
        "- Wear a lifejacket!\n"
        "See https://example.com/internal for details."
    )
    display = clean_answer_for_display(raw)
    assert "<think>" not in display
    assert "**" not in display
    assert "##" not in display
    assert "[1]" not in display
    assert "chunk" not in display.lower()

    tts_text = clean_text_for_tts(raw)
    assert "https://" not in tts_text
    assert "*" not in tts_text
    assert "#" not in tts_text


@pytest.mark.asyncio
async def test_live_db_context_and_zero_chunk_leakage(
    db_session: AsyncSession,
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    site = LandingSite(
        code="KAR_VOICE_TEST",
        name_en="Karwar Test Bay",
        name_kn="ಕಾರವಾರ ಟೆಸ್ಟ್",
        name_hi="कारवार टेस्ट",
        district="Uttara Kannada",
        location=WKTElement("POINT(74.12 14.81)", srid=4326),
        is_active=True,
    )
    db_session.add(site)
    await db_session.flush()

    db_session.add_all(
        [
            StatusCache(
                site_id=site.id,
                slot_start=now,
                slot_end=now + timedelta(hours=3),
                risk_level="CAUTION",
                reason_codes=["HIGH_WAVE"],
                source="INCOIS_OSF",
                is_official=True,
                last_updated=now,
            ),
            Forecast(
                site_id=site.id,
                slot_start=now,
                slot_end=now + timedelta(hours=3),
                wave_height_m=2.1,
                wind_speed_ms=9.0,
                swell_height_m=1.4,
                source="INCOIS_OSF",
                is_official=True,
                fetched_at=now,
            ),
        ]
    )
    await db_session.commit()

    captured_prompts: list[str] = []

    async def _fake_chat(self, *, system_prompt: str, user_prompt: str, max_tokens: int = 350) -> str:
        del self, system_prompt, max_tokens
        captured_prompts.append(user_prompt)
        return "<think>checking</think>**CAUTION**: Waves near Karwar Test Bay are 2.1 m. Return early."

    monkeypatch.setattr(SarvamService, "chat_completion", _fake_chat)

    resp = await async_client.post(
        "/api/v1/assistant/chat",
        json={
            "query": "Can I go out from Karwar Test Bay today?",
            "language": "en",
            "lat": 14.81,
            "lon": 74.12,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "CAUTION" in data["answer"]
    assert "2.1" in data["answer"]
    assert "<think>" not in data["answer"]
    assert "**" not in data["answer"]
    assert "chunk" not in data["answer"].lower()
    assert "document_id" not in data["answer"].lower()
    assert captured_prompts and "2.1 m" in captured_prompts[0]


@pytest.mark.asyncio
async def test_offline_fallback_never_dumps_raw_chunk_text(
    db_session: AsyncSession,
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    svc = VoiceRagAssistantService()
    await svc.ingest_document(
        db_session,
        RagDocumentCreateIn(
            title="Distress Guide",
            source_org="Indian Coast Guard",
            doc_type="SAFETY_GUIDE",
            language="en",
            content="Always dial Indian Coast Guard 1554 or VHF Channel 16 during an emergency.",
        ),
    )

    monkeypatch.setattr(
        SarvamService,
        "chat_completion",
        AsyncMock(side_effect=SarvamNotConfiguredError("unset")),
    )
    monkeypatch.setattr(VoiceRagAssistantService, "_answer_with_gemini", AsyncMock(return_value=None))
    monkeypatch.setattr(VoiceRagAssistantService, "_answer_with_anthropic", AsyncMock(return_value=None))

    for lang in ("en", "hi", "kn", "ml", "ta"):
        resp = await async_client.post(
            "/api/v1/assistant/chat",
            json={"query": "My engine failed, emergency help!", "language": lang},
        )
        assert resp.status_code == 200
        ans = resp.json()["answer"]
        assert "1554" in ans
        assert "chunk" not in ans.lower()
        assert "/api/v1/" not in ans


@pytest.mark.asyncio
async def test_cross_lingual_search_matches_english_docs(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    svc = VoiceRagAssistantService()
    await svc.ingest_document(
        db_session,
        RagDocumentCreateIn(
            title="Cyclone Storm Action Manual",
            source_org="IMD",
            doc_type="SAFETY_GUIDE",
            language="en",
            content="During a cyclone warning, haul nets immediately and steer to a sheltered harbour.",
        ),
    )
    monkeypatch.setattr(
        SarvamService,
        "translate_text",
        AsyncMock(return_value="cyclone storm warning harbour"),
    )
    hits = await svc.search_chunks(db_session, "चक्रवात चेतावनी", language="hi", top_k=3)
    assert hits
    assert any("Cyclone" in h.title for h in hits)


@pytest.mark.asyncio
@pytest.mark.parametrize("lang", ["en", "hi", "kn", "ml", "ta"])
async def test_voice_endpoint_all_five_languages_and_short_audio_rejection(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: object,
    lang: str,
) -> None:
    short_resp = await async_client.post(
        "/api/v1/assistant/voice",
        files={"file": ("short.wav", b"RIFF1234", "audio/wav")},
        data={"lang_hint": lang},
    )
    assert short_resp.status_code == 422

    monkeypatch.setattr(
        SpeechPipeline,
        "transcribe_audio",
        AsyncMock(
            return_value=TranscriptResult(
                text="Is the sea safe today?",
                language=lang,
                confidence=0.95,
                provider="sarvam",
            )
        ),
    )
    monkeypatch.setattr(
        SpeechPipeline,
        "synthesize_speech_with_provider",
        AsyncMock(return_value=("a1b2c3d4e5f67890", tmp_path, "sarvam")),
    )
    monkeypatch.setattr(
        SarvamService,
        "chat_completion",
        AsyncMock(return_value="GO advisory: Waves are calm at 1.2 meters today."),
    )

    wav_bytes = _make_wav_bytes(1600)
    resp = await async_client.post(
        "/api/v1/assistant/voice",
        files={"file": ("query.wav", wav_bytes, "audio/wav")},
        data={"lang_hint": lang, "lat": "14.81", "lon": "74.12", "want_tts_reply": "true"},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["transcript"] == "Is the sea safe today?"
    assert "1.2 meters" in payload["answer"]
    assert payload["audio_url"] == "/api/v1/assistant/audio/a1b2c3d4e5f67890"

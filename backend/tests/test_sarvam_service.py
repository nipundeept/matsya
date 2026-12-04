"""Unit tests for Sarvam AI service, speech pipeline, and 5-language TTS endpoint."""

from __future__ import annotations

import base64
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import AsyncClient

import app.services.sarvam_service as sarvam_mod
import app.voice_rag.speech as speech_mod
from app.services.sarvam_service import (
    SarvamNotConfiguredError,
    SarvamService,
    from_sarvam_lang,
    to_sarvam_lang,
)
from app.voice_rag.speech import SpeechPipeline


def _empty_sarvam_settings(tmp_path: str = "./data/audio_cache") -> SimpleNamespace:
    return SimpleNamespace(
        SARVAM_API_KEY=None,
        SARVAM_CHAT_MODEL="sarvam-105b",
        SARVAM_STT_MODEL="saaras:v3",
        SARVAM_TTS_MODEL="bulbul:v3",
        DEFAULT_LANGUAGE="kn",
        AUDIO_CACHE_DIR=tmp_path,
    )


def test_language_code_mapping() -> None:
    assert to_sarvam_lang("en") == "en-IN"
    assert to_sarvam_lang("hi") == "hi-IN"
    assert to_sarvam_lang("kn") == "kn-IN"
    assert to_sarvam_lang("ml") == "ml-IN"
    assert to_sarvam_lang("ta") == "ta-IN"
    assert from_sarvam_lang("ml-IN") == "ml"
    assert from_sarvam_lang("kn-IN") == "kn"


@pytest.mark.asyncio
async def test_sarvam_missing_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sarvam_mod, "get_settings", lambda: _empty_sarvam_settings())
    svc = SarvamService()
    with pytest.raises(SarvamNotConfiguredError):
        await svc.chat_completion(system_prompt="sys", user_prompt="hello")


@pytest.mark.asyncio
async def test_sarvam_service_methods_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_wav = b"RIFF\x24\x00\x00\x00WAVEfmt "
    fake_client = MagicMock()
    fake_client.chat.completions = AsyncMock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Stay safe on shore."))]
        )
    )
    fake_client.speech_to_text.transcribe = AsyncMock(
        return_value=SimpleNamespace(transcript="Wave height?", language_code="kn-IN")
    )
    fake_client.text_to_speech.convert = AsyncMock(
        return_value=SimpleNamespace(audios=[base64.b64encode(fake_wav).decode("ascii")])
    )
    fake_client.text.translate = AsyncMock(
        return_value=SimpleNamespace(translated_text="ಸುರಕ್ಷಿತ ವಲಯ")
    )

    svc = SarvamService()
    monkeypatch.setattr(svc, "_get_client", lambda: fake_client)

    reply = await svc.chat_completion(system_prompt="sys", user_prompt="hi")
    assert reply == "Stay safe on shore."

    transcript, lang = await svc.transcribe_audio(fake_wav, lang_hint="kn")
    assert transcript == "Wave height?"
    assert lang == "kn"

    audio_bytes = await svc.synthesize_speech("Hello", "ml")
    assert audio_bytes == fake_wav

    translated = await svc.translate_text("Safe zone", "en", "kn")
    assert translated == "ಸುರಕ್ಷಿತ ವಲಯ"


@pytest.mark.asyncio
async def test_speech_pipeline_falls_back_gracefully(monkeypatch: pytest.MonkeyPatch) -> None:
    empty = _empty_sarvam_settings()
    monkeypatch.setattr(sarvam_mod, "get_settings", lambda: empty)
    monkeypatch.setattr(speech_mod, "get_settings", lambda: empty)
    pipeline = SpeechPipeline()
    stt = await pipeline.transcribe_audio(b"RIFF\x24\x00\x00\x00WAVE", "audio/wav", "ta")
    assert stt.provider == "offline_fallback"
    assert stt.language == "ta"

    translated = await pipeline.translate_text("Harbour open", "en", "ml")
    assert translated == "Harbour open"


@pytest.mark.asyncio
@pytest.mark.parametrize("lang", ["en", "hi", "kn", "ml", "ta"])
async def test_tts_endpoint_accepts_all_five_languages(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: object,
    lang: str,
) -> None:
    monkeypatch.setattr(
        speech_mod,
        "get_settings",
        lambda: SimpleNamespace(SARVAM_API_KEY="test", AUDIO_CACHE_DIR=str(tmp_path)),
    )
    monkeypatch.setattr(
        SarvamService,
        "synthesize_speech",
        AsyncMock(return_value=b"RIFF\x24\x00\x00\x00WAVEfmt "),
    )
    resp = await async_client.post(
        "/api/v1/assistant/tts",
        json={"text": "Sea status check", "language": lang},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["audio_url"].startswith("/api/v1/assistant/audio/")
    assert data["mime_type"] == "audio/wav"

# FILE:                  backend/app/voice_rag/speech.py
# PURPOSE:               Speech-to-Text (STT), Text-to-Speech (TTS), and translation pipeline using Sarvam AI (`sarvamai`) with offline fallbacks and audio cache.
# FEATURES:              Voice assistant (F5), WhatsApp voice notes (F23)
# TECH:                  `sarvamai` (Sarvam AI Saaras STT, Bulbul TTS, Mayura/Sarvam Translate), `ffmpeg` (ogg/opus <-> wav), `AUDIO_CACHE_DIR`.

from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from app.core.config import get_settings
from app.services.sarvam_service import SarvamNotConfiguredError, SarvamService

logger = logging.getLogger(__name__)

# Minimal valid silent 8kHz mono 8-bit PCM WAV header (44 bytes) for offline fallback.
_SILENT_WAV_BYTES = (
    b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00"
    b"\x01\x00\x01\x00\x40\x1f\x00\x00\x40\x1f\x00\x00"
    b"\x01\x00\x08\x00data\x00\x00\x00\x00"
)


class TranscriptResult(BaseModel):
    text: str
    language: str
    confidence: float = 1.0
    provider: str = "offline_fallback"


class AudioResult(BaseModel):
    audio_id: str
    path: Path
    mime_type: str = "audio/wav"
    provider: str = "offline_fallback"


class SarvamSttProvider:
    """Sarvam AI Saaras Speech-to-Text provider."""

    def __init__(self, sarvam: SarvamService | None = None) -> None:
        self._sarvam = sarvam or SarvamService()

    async def transcribe(
        self,
        audio_bytes: bytes,
        mime_type: str,
        lang_hint: str | None = None,
        filename: str | None = None,
    ) -> TranscriptResult:
        transcript, detected = await self._sarvam.transcribe_audio(
            audio_bytes,
            mime_type=mime_type,
            lang_hint=lang_hint,
            filename=filename,
        )
        return TranscriptResult(
            text=transcript,
            language=detected,
            confidence=0.95,
            provider="sarvam",
        )


class IndicConformerSttFallback:
    """Local/offline STT fallback when Sarvam AI is unavailable."""

    async def transcribe(
        self,
        audio_bytes: bytes,
        mime_type: str,
        lang_hint: str | None = None,
        filename: str | None = None,
    ) -> TranscriptResult:
        del audio_bytes, mime_type, filename
        lang = lang_hint or get_settings().DEFAULT_LANGUAGE
        return TranscriptResult(
            text="[offline audio transcript unavailable without Sarvam AI key]",
            language=lang,
            confidence=0.0,
            provider="offline_fallback",
        )


class SarvamTtsProvider:
    """Sarvam AI Bulbul Text-to-Speech provider."""

    def __init__(self, sarvam: SarvamService | None = None) -> None:
        self._sarvam = sarvam or SarvamService()

    async def synthesize(self, text: str, lang: str) -> bytes:
        return await self._sarvam.synthesize_speech(text, lang)


class LocalTtsFallback:
    """Offline fallback emitting a valid silent WAV placeholder."""

    async def synthesize(self, text: str, lang: str) -> bytes:
        del text, lang
        return _SILENT_WAV_BYTES


class SarvamTranslationProvider:
    """Sarvam AI text translation provider."""

    def __init__(self, sarvam: SarvamService | None = None) -> None:
        self._sarvam = sarvam or SarvamService()

    async def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        return await self._sarvam.translate_text(text, source_lang, target_lang)


class IndicTrans2Fallback:
    """Offline translation fallback (pass-through when Sarvam AI is unavailable)."""

    async def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        del source_lang, target_lang
        return text


async def _normalize_to_wav(audio_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    """Convert WhatsApp .ogg/.opus or browser .webm audio to 16kHz mono WAV via ffmpeg."""
    if "wav" in (mime_type or "").lower():
        return audio_bytes, "audio/wav"
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "wav",
            "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate(input=audio_bytes)
        if proc.returncode == 0 and stdout:
            return stdout, "audio/wav"
    except FileNotFoundError:
        logger.debug("ffmpeg binary not available; passing original audio bytes.")
    return audio_bytes, mime_type


class SpeechPipeline:
    """Unified STT, TTS (with AUDIO_CACHE_DIR caching), and translation pipeline."""

    def __init__(
        self,
        *,
        stt_primary: Any | None = None,
        stt_fallback: Any | None = None,
        tts_primary: Any | None = None,
        tts_fallback: Any | None = None,
        translator_primary: Any | None = None,
        translator_fallback: Any | None = None,
    ) -> None:
        self._stt_primary = stt_primary or SarvamSttProvider()
        self._stt_fallback = stt_fallback or IndicConformerSttFallback()
        self._tts_primary = tts_primary or SarvamTtsProvider()
        self._tts_fallback = tts_fallback or LocalTtsFallback()
        self._translator_primary = translator_primary or SarvamTranslationProvider()
        self._translator_fallback = translator_fallback or IndicTrans2Fallback()

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str,
        lang_hint: str | None = None,
        filename: str | None = None,
    ) -> TranscriptResult:
        processed_bytes, actual_mime = await _normalize_to_wav(audio_bytes, mime_type)
        effective_filename = "audio.wav" if actual_mime == "audio/wav" else filename
        try:
            return await self._stt_primary.transcribe(
                processed_bytes,
                actual_mime,
                lang_hint,
                filename=effective_filename,
            )
        except TypeError:
            return await self._stt_primary.transcribe(processed_bytes, actual_mime, lang_hint)
        except (SarvamNotConfiguredError, RuntimeError, httpx.HTTPError, Exception) as exc:
            logger.info("Primary STT unavailable (%s); using fallback.", type(exc).__name__)
            return await self._stt_fallback.transcribe(processed_bytes, actual_mime, lang_hint)

    async def synthesize_speech_with_provider(
        self, text: str, lang: str
    ) -> tuple[str, Path, str]:
        cache_dir = Path(get_settings().AUDIO_CACHE_DIR)
        audio_id = hashlib.sha256(f"{lang}:{text}".encode()).hexdigest()[:32]
        audio_path = cache_dir / f"{audio_id}.wav"

        if audio_path.exists():
            provider = "sarvam" if get_settings().SARVAM_API_KEY else "offline_fallback"
            return audio_id, audio_path, provider

        provider = "sarvam"
        try:
            audio_bytes = await self._tts_primary.synthesize(text, lang)
        except (SarvamNotConfiguredError, RuntimeError, httpx.HTTPError, Exception) as exc:
            logger.info("Primary TTS unavailable (%s); using fallback.", type(exc).__name__)
            audio_bytes = await self._tts_fallback.synthesize(text, lang)
            provider = "offline_fallback"

        def _write() -> None:
            cache_dir.mkdir(parents=True, exist_ok=True)
            audio_path.write_bytes(audio_bytes)

        await asyncio.to_thread(_write)
        return audio_id, audio_path, provider

    async def synthesize_speech(self, text: str, lang: str) -> tuple[str, Path]:
        audio_id, audio_path, _ = await self.synthesize_speech_with_provider(text, lang)
        return audio_id, audio_path

    async def translate_text(
        self, text: str, source_lang: str, target_lang: str
    ) -> str:
        if source_lang == target_lang or not text.strip():
            return text
        try:
            return await self._translator_primary.translate(text, source_lang, target_lang)
        except (SarvamNotConfiguredError, RuntimeError, httpx.HTTPError, Exception) as exc:
            logger.info("Primary translator unavailable (%s); using fallback.", type(exc).__name__)
            return await self._translator_fallback.translate(text, source_lang, target_lang)

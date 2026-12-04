"""Sarvam AI async service for multilingual chat, STT, TTS, and translation."""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import re
import wave
from typing import Any

from sarvamai import AsyncSarvamAI

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_LANG_TO_SARVAM: dict[str, str] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "ta": "ta-IN",
    "te": "te-IN",
    "en-in": "en-IN",
    "hi-in": "hi-IN",
    "kn-in": "kn-IN",
    "ml-in": "ml-IN",
    "ta-in": "ta-IN",
    "te-in": "te-IN",
}

_SARVAM_TO_LANG: dict[str, str] = {
    "en-IN": "en",
    "hi-IN": "hi",
    "kn-IN": "kn",
    "ml-IN": "ml",
    "ta-IN": "ta",
    "te-IN": "te",
}

_THINK_BLOCK_RE = re.compile(r"<think>[\s\S]*?</think>", flags=re.IGNORECASE)
_THINK_DANGLING_RE = re.compile(r"<think>[\s\S]*$", flags=re.IGNORECASE)
_CITATION_BRACKET_RE = re.compile(r"\[\s*(?:\d+|chunk\s*#?\d+|doc\s*#?\d+)\s*\]", flags=re.I)
_CHUNK_REF_RE = re.compile(
    r"\b(?:based on|according to)\s+(?:the\s+)?(?:provided\s+)?(?:document\s+)?chunk\b[^.!\n]*[.!\n]?",
    flags=re.IGNORECASE,
)
_MD_HEADING_RE = re.compile(r"(?m)^\s{0,3}#{1,6}\s*")
_URL_RE = re.compile(r"https?://\S+")


class SarvamNotConfiguredError(RuntimeError):
    """Raised when SARVAM_API_KEY is missing."""


def to_sarvam_lang(lang: str | None) -> str:
    """Convert a 2-letter or BCP-47 language code to Sarvam BCP-47 format."""
    if not lang:
        return "unknown"
    return _LANG_TO_SARVAM.get(lang.strip().lower(), "en-IN")


def from_sarvam_lang(code: str | None, default: str = "en") -> str:
    """Convert a Sarvam BCP-47 language code back to a 2-letter app language code."""
    if not code:
        return default
    return _SARVAM_TO_LANG.get(code, code.split("-")[0].lower())


def clean_answer_for_display(text: str) -> str:
    """Strip <think> blocks, markdown formatting, and internal chunk artifacts."""
    cleaned = _THINK_BLOCK_RE.sub("", text)
    cleaned = _THINK_DANGLING_RE.sub("", cleaned)
    cleaned = _CHUNK_REF_RE.sub("", cleaned)
    cleaned = _CITATION_BRACKET_RE.sub("", cleaned)
    cleaned = _MD_HEADING_RE.sub("", cleaned)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    # Remove leading bullet markers while keeping numbered steps readable
    cleaned = re.sub(r"(?m)^\s*[-*•]\s+", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


def clean_text_for_tts(text: str) -> str:
    """Prepare sanitized plain spoken text suitable for Sarvam Bulbul TTS."""
    cleaned = clean_answer_for_display(text)
    cleaned = _URL_RE.sub("", cleaned)
    cleaned = re.sub(r"[*_#~<>|{}\[\]]", " ", cleaned)
    cleaned = cleaned.replace("km/h", "kilometers per hour")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _split_tts_chunks(text: str, max_chars: int = 450) -> list[str]:
    """Split spoken text cleanly at sentence boundaries within TTS character limits."""
    cleaned = clean_text_for_tts(text)
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(sentence), max_chars):
                chunks.append(sentence[i : i + max_chars].strip())
        elif not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= max_chars:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks


def _concatenate_wav_chunks(wav_chunks: list[bytes]) -> bytes:
    """Concatenate one or more WAV byte payloads into a single valid WAV stream."""
    if not wav_chunks:
        return b""
    if len(wav_chunks) == 1:
        return wav_chunks[0]

    frames: list[bytes] = []
    params: tuple[int, int, int, int, str, str] | None = None
    for wav_bytes in wav_chunks:
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as w_in:
                if params is None:
                    params = w_in.getparams()
                elif (w_in.getnchannels(), w_in.getsampwidth(), w_in.getframerate()) != (
                    params[0],
                    params[1],
                    params[2],
                ):
                    return wav_chunks[0]
                frames.append(w_in.readframes(w_in.getnframes()))
        except wave.Error:
            return wav_chunks[0]

    if params is None:
        return wav_chunks[0]

    out_buf = io.BytesIO()
    with wave.open(out_buf, "wb") as w_out:
        w_out.setnchannels(params[0])
        w_out.setsampwidth(params[1])
        w_out.setframerate(params[2])
        for chunk_frames in frames:
            w_out.writeframes(chunk_frames)
    return out_buf.getvalue()


def _infer_audio_format(mime_type: str, filename: str | None = None) -> tuple[str, str]:
    """Return (extension, Sarvam input_audio_codec) for browser/WhatsApp uploads."""
    lowered = f"{mime_type or ''} {filename or ''}".lower()
    if "wav" in lowered:
        return "wav", "wav"
    if "ogg" in lowered or "opus" in lowered:
        return "ogg", "ogg"
    if "m4a" in lowered or "mp4" in lowered or "aac" in lowered:
        return "m4a", "mp4"
    if "mp3" in lowered or "mpeg" in lowered:
        return "mp3", "mp3"
    return "webm", "webm"


class SarvamService:
    """Async client wrapper around the official ``sarvamai`` Python SDK."""

    _CALL_TIMEOUT_S = 18.0
    _TRANSLATE_TIMEOUT_S = 8.0

    def _get_client(self) -> AsyncSarvamAI:
        settings = get_settings()
        if not settings.SARVAM_API_KEY:
            raise SarvamNotConfiguredError("SARVAM_API_KEY is not configured.")
        return AsyncSarvamAI(
            api_subscription_key=settings.SARVAM_API_KEY,
            timeout=self._CALL_TIMEOUT_S,
        )

    async def chat_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 900,
    ) -> str:
        """Generate a multilingual response via Sarvam Chat Completions."""
        settings = get_settings()
        client = self._get_client()
        model_name = settings.SARVAM_CHAT_MODEL
        is_reasoning_model = model_name == "sarvam-105b"
        budget = min(max(max_tokens, 900), 1400) if is_reasoning_model else min(max_tokens, 400)
        attempts = (budget, 1400) if (is_reasoning_model and budget < 1400) else (budget,)
        for attempt_tokens in attempts:
            kwargs: dict[str, Any] = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": attempt_tokens,
                "temperature": 0.2,
            }
            if is_reasoning_model:
                kwargs["reasoning_effort"] = "low"
            try:
                response: Any = await asyncio.wait_for(
                    client.chat.completions(**kwargs),
                    timeout=self._CALL_TIMEOUT_S,
                )
            except TypeError:
                kwargs.pop("reasoning_effort", None)
                kwargs.pop("temperature", None)
                response = await asyncio.wait_for(
                    client.chat.completions(**kwargs),
                    timeout=self._CALL_TIMEOUT_S,
                )
            except Exception as exc:
                logger.warning("Sarvam chat completion failed: %s", exc)
                raise

            choices = getattr(response, "choices", None) or []
            if not choices or not getattr(choices[0], "message", None):
                raise RuntimeError("Sarvam chat completion returned empty choices.")
            content = choices[0].message.content
            if content:
                cleaned = clean_answer_for_display(str(content))
                if cleaned:
                    return cleaned
        raise RuntimeError("Sarvam chat completion returned empty content.")

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str = "audio/wav",
        lang_hint: str | None = None,
        filename: str | None = None,
    ) -> tuple[str, str]:
        """Transcribe audio using Sarvam Saaras STT and return (transcript, short_lang)."""
        settings = get_settings()
        client = self._get_client()
        ext, codec = _infer_audio_format(mime_type, filename)
        clean_mime = (mime_type or f"audio/{ext}").split(";")[0].strip() or f"audio/{ext}"
        try:
            response = await asyncio.wait_for(
                client.speech_to_text.transcribe(
                    file=(f"audio.{ext}", audio_bytes, clean_mime),
                    model=settings.SARVAM_STT_MODEL,
                    mode="transcribe",
                    language_code=to_sarvam_lang(lang_hint) if lang_hint else "unknown",
                    input_audio_codec=codec,
                ),
                timeout=self._CALL_TIMEOUT_S,
            )
        except Exception as exc:
            logger.warning("Sarvam STT failed (%s, mime=%s): %s", codec, clean_mime, exc)
            raise
        transcript = (response.transcript or "").strip()
        detected = from_sarvam_lang(response.language_code, default=lang_hint or "en")
        return transcript, detected

    async def synthesize_speech(self, text: str, lang: str) -> bytes:
        """Synthesize concise spoken WAV audio via Sarvam Bulbul TTS in a single fast request."""
        settings = get_settings()
        client = self._get_client()
        target_lang = to_sarvam_lang(lang)
        if target_lang == "unknown":
            target_lang = "en-IN"

        chunks = _split_tts_chunks(text, max_chars=350)
        if not chunks:
            raise ValueError("Cannot synthesize empty TTS text.")

        spoken_chunk = chunks[0]
        try:
            response = await asyncio.wait_for(
                client.text_to_speech.convert(
                    text=spoken_chunk,
                    language_code=target_lang,
                    speaker="shubh",
                    model=settings.SARVAM_TTS_MODEL,
                    pace=0.95,
                    speech_sample_rate=22050,
                    enable_preprocessing=True,
                    output_audio_codec="wav",
                ),
                timeout=self._CALL_TIMEOUT_S,
            )
        except TypeError:
            response = await asyncio.wait_for(
                client.text_to_speech.convert(
                    text=spoken_chunk,
                    language_code=target_lang,
                    speaker="shubh",
                    model=settings.SARVAM_TTS_MODEL,
                    output_audio_codec="wav",
                ),
                timeout=self._CALL_TIMEOUT_S,
            )
        except Exception as exc:
            logger.warning("Sarvam TTS failed (lang=%s): %s", target_lang, exc)
            raise

        if not getattr(response, "audios", None):
            raise RuntimeError("Sarvam TTS returned no audio chunks.")
        return base64.b64decode(response.audios[0])

    async def translate_text(
        self, text: str, source_lang: str, target_lang: str
    ) -> str:
        """Translate text between Indian languages and English via Sarvam AI."""
        src = to_sarvam_lang(source_lang) if source_lang else "auto"
        tgt = to_sarvam_lang(target_lang)
        if tgt == "unknown":
            tgt = "en-IN"
        if src == tgt:
            return text
        client = self._get_client()
        try:
            response = await asyncio.wait_for(
                client.text.translate(
                    input=text,
                    source_language_code=src,
                    target_language_code=tgt,
                ),
                timeout=self._TRANSLATE_TIMEOUT_S,
            )
        except Exception as exc:
            logger.warning("Sarvam translation failed (%s->%s): %s", src, tgt, exc)
            raise
        return (response.translated_text or text).strip()

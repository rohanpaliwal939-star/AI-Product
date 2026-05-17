"""
Text-to-Speech (Hindi).

Primary  : Bhashini TTS (free, Government of India).
Fallback : gTTS (Google Translate TTS) — free, no API key, needs only
           network access. Used when Bhashini credentials are absent OR
           Bhashini errors out.

synthesize() returns raw audio bytes (or None if every option failed, so
the caller can fall back to sending a text reply instead of a voice note).
"""

from typing import Optional

import httpx

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)


def _bhashini_tts(text: str) -> Optional[bytes]:
    """Call Bhashini TTS. Returns None on any problem so we can fall back."""
    try:
        import base64

        payload = {
            "pipelineTasks": [
                {
                    "taskType": "tts",
                    "config": {
                        "language": {"sourceLanguage": "hi"},
                        "gender": "female",
                    },
                }
            ],
            "inputData": {"input": [{"source": text}]},
        }
        headers = {
            "Authorization": settings.BHASHINI_INFERENCE_API_KEY,
            "userID": settings.BHASHINI_USER_ID,
            "ulcaApiKey": settings.BHASHINI_API_KEY,
        }
        resp = httpx.post(
            settings.BHASHINI_CONFIG_URL,
            json=payload,
            headers=headers,
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
        audio_b64 = data["pipelineResponse"][0]["audio"][0]["audioContent"]
        return base64.b64decode(audio_b64)
    except Exception as exc:  # noqa: BLE001
        log.warning("Bhashini TTS failed, will fall back: %s", exc)
        return None


def _gtts_tts(text: str) -> Optional[bytes]:
    """Local-ish fallback using gTTS. Free, no key. Returns MP3 bytes."""
    try:
        import io

        from gtts import gTTS

        buf = io.BytesIO()
        gTTS(text=text, lang="hi").write_to_fp(buf)
        return buf.getvalue()
    except Exception as exc:  # noqa: BLE001
        log.error("gTTS TTS failed: %s", exc)
        return None


def synthesize(text: str) -> Optional[bytes]:
    """
    Convert Hindi text to speech audio bytes.

    Tries Bhashini first (if configured), then gTTS. Returns None if both
    fail — caller should then just send the text reply.
    """
    if settings.bhashini_enabled:
        audio = _bhashini_tts(text)
        if audio:
            return audio
        log.info("Falling back to gTTS for TTS")

    return _gtts_tts(text)

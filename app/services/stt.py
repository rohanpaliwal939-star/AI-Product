"""
Speech-to-Text (Hindi).

Primary  : Bhashini ASR (free, Government of India).
Fallback : faster-whisper running locally (no key, works offline) — used
           automatically when Bhashini credentials are absent OR Bhashini
           errors out (it is sometimes unreliable).

transcribe() always returns a string; on total failure it returns "" so
the caller can decide what to tell the farmer.
"""

import base64
from typing import Optional

import httpx

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

# faster-whisper model is loaded once and cached, because loading it is the
# slow part. "tiny" keeps memory + cold-start small for Render's free tier.
_whisper_model = None


def _bhashini_transcribe(audio_bytes: bytes) -> Optional[str]:
    """Call Bhashini ASR. Returns None on any problem so we can fall back."""
    try:
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
        payload = {
            "pipelineTasks": [
                {
                    "taskType": "asr",
                    "config": {"language": {"sourceLanguage": "hi"}},
                }
            ],
            "inputData": {"audio": [{"audioContent": audio_b64}]},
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
        # Bhashini nests the transcript under pipelineResponse -> output.
        return (
            data["pipelineResponse"][0]["output"][0]["source"].strip()
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("Bhashini STT failed, will fall back: %s", exc)
        return None


def _whisper_transcribe(audio_bytes: bytes) -> str:
    """Local Hindi transcription with faster-whisper. No network, no key."""
    global _whisper_model
    try:
        import tempfile

        from faster_whisper import WhisperModel

        if _whisper_model is None:
            log.info("Loading faster-whisper 'tiny' model (one-time)...")
            _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")

        with tempfile.NamedTemporaryFile(suffix=".ogg") as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            segments, _ = _whisper_model.transcribe(tmp.name, language="hi")
            return "".join(seg.text for seg in segments).strip()
    except Exception as exc:  # noqa: BLE001
        log.error("faster-whisper STT failed: %s", exc)
        return ""


def transcribe(audio_bytes: bytes) -> str:
    """
    Transcribe Hindi speech to text.

    Tries Bhashini first (if configured), then faster-whisper. Always
    returns a string ("" means we couldn't transcribe at all).
    """
    if settings.bhashini_enabled:
        text = _bhashini_transcribe(audio_bytes)
        if text:
            return text
        log.info("Falling back to local faster-whisper for STT")

    return _whisper_transcribe(audio_bytes)

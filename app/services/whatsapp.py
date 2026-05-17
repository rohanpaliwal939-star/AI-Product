"""
WhatsApp Cloud API client (Meta).

Free for up to 1000 conversations/month. We only need three operations:
  - download an incoming voice note (two-step: get media URL, then bytes)
  - send a text message
  - send a voice note (upload audio -> get media id -> send)

Every function logs and swallows errors; a WhatsApp outage must never
crash the webhook (WhatsApp would just retry and double-process).
"""

from typing import Optional

import httpx

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)


def _base_url() -> str:
    return f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}"


def _auth_headers() -> dict:
    return {"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"}


def download_media(media_id: str) -> Optional[bytes]:
    """Download an incoming media file (e.g. a voice note) by its media id."""
    try:
        # Step 1: media id -> temporary download URL.
        meta = httpx.get(
            f"{_base_url()}/{media_id}",
            headers=_auth_headers(),
            timeout=30.0,
        )
        meta.raise_for_status()
        media_url = meta.json()["url"]

        # Step 2: fetch the actual bytes (same bearer token required).
        media = httpx.get(media_url, headers=_auth_headers(), timeout=30.0)
        media.raise_for_status()
        return media.content
    except Exception as exc:  # noqa: BLE001
        log.error("Failed to download media %s: %s", media_id, exc)
        return None


def send_text(to: str, body: str) -> bool:
    """Send a plain text WhatsApp message. Returns True on success."""
    try:
        resp = httpx.post(
            f"{_base_url()}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages",
            headers={**_auth_headers(), "Content-Type": "application/json"},
            json={
                "messaging_product": "whatsapp",
                "to": to,
                "type": "text",
                "text": {"body": body},
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001
        log.error("Failed to send text to %s: %s", to, exc)
        return False


def _upload_audio(audio_bytes: bytes, mime_type: str = "audio/mpeg") -> Optional[str]:
    """Upload audio to WhatsApp, returning the media id needed to send it."""
    try:
        resp = httpx.post(
            f"{_base_url()}/{settings.WHATSAPP_PHONE_NUMBER_ID}/media",
            headers=_auth_headers(),
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": ("reply.mp3", audio_bytes, mime_type)},
            timeout=60.0,
        )
        resp.raise_for_status()
        return resp.json()["id"]
    except Exception as exc:  # noqa: BLE001
        log.error("Failed to upload audio: %s", exc)
        return None


def send_voice(to: str, audio_bytes: bytes, mime_type: str = "audio/mpeg") -> bool:
    """
    Send audio as a WhatsApp voice note.

    Returns True on success. On any failure the caller should fall back to
    a text message so the farmer still gets the answer.
    """
    media_id = _upload_audio(audio_bytes, mime_type)
    if media_id is None:
        return False
    try:
        resp = httpx.post(
            f"{_base_url()}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages",
            headers={**_auth_headers(), "Content-Type": "application/json"},
            json={
                "messaging_product": "whatsapp",
                "to": to,
                "type": "audio",
                "audio": {"id": media_id},
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001
        log.error("Failed to send voice to %s: %s", to, exc)
        return False

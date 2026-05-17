"""
WhatsApp webhook routes.

GET  /webhook  -> Meta Cloud API verification handshake (one-time setup).
POST /webhook  -> incoming messages. We return 200 *immediately* and do the
                  slow work (download audio, STT, LLM, TTS, send) in a
                  FastAPI background task, because WhatsApp retries the
                  delivery if we take longer than ~20 seconds.
"""

from fastapi import APIRouter, BackgroundTasks, Request, Response

from app.core.config import settings
from app.core.logging import get_logger
from app.services import llm, stt, tts, whatsapp
from app.services.db import get_or_create_farmer, get_session, log_message
from app.services.onboarding import (
    QUESTIONS,
    farmer_context,
    handle_turn,
    is_complete,
)

router = APIRouter()
log = get_logger(__name__)


@router.get("/webhook")
def verify_webhook(request: Request) -> Response:
    """
    Meta calls this once with hub.* query params when you save the webhook
    in the Meta dashboard. We echo back hub.challenge only if the verify
    token matches the one we configured.
    """
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
        log.info("Webhook verified by Meta")
        return Response(content=challenge or "", media_type="text/plain")

    log.warning("Webhook verification failed (bad token or mode)")
    return Response(content="Verification failed", status_code=403)


@router.post("/webhook")
async def receive_webhook(
    request: Request, background_tasks: BackgroundTasks
) -> dict:
    """
    Acknowledge fast (return 200), process in the background.

    We parse just enough here to find the sender + message, then hand off.
    """
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        return {"status": "ignored"}

    parsed = _extract_message(payload)
    if parsed is not None:
        background_tasks.add_task(_process_message, parsed)

    # Always 200 so WhatsApp does not retry / duplicate the message.
    return {"status": "received"}


def _extract_message(payload: dict) -> dict | None:
    """
    Pull the first message out of WhatsApp's nested webhook envelope.

    Returns a small dict {from, type, text?, media_id?} or None if this
    payload has no user message (e.g. it's a delivery/status event).
    """
    try:
        value = payload["entry"][0]["changes"][0]["value"]
        messages = value.get("messages")
        if not messages:
            return None  # status update, not an inbound message
        msg = messages[0]
        sender = msg["from"]
        msg_type = msg["type"]

        if msg_type == "text":
            return {
                "from": sender,
                "type": "text",
                "text": msg["text"]["body"],
            }
        if msg_type == "audio":
            return {
                "from": sender,
                "type": "voice",
                "media_id": msg["audio"]["id"],
            }
        # Other types (image, location, ...) — politely ignore for now.
        return {"from": sender, "type": "unsupported"}
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not parse webhook payload: %s", exc)
        return None


def _process_message(parsed: dict) -> None:
    """
    The actual work, run in a background task so the webhook returns fast.

    Flow:
      1. Resolve the inbound text (transcribe if it was a voice note).
      2. If the farmer is still onboarding -> run the state machine.
      3. Otherwise -> ask the LLM for cattle-feed advice.
      4. Reply with voice (if the farmer sent voice) else text.
      5. Log everything to SQLite.
    """
    sender = parsed["from"]
    incoming_was_voice = parsed["type"] == "voice"

    # --- 1. Resolve inbound text ---
    if parsed["type"] == "text":
        user_text = parsed["text"]
    elif parsed["type"] == "voice":
        audio = whatsapp.download_media(parsed["media_id"])
        user_text = stt.transcribe(audio) if audio else ""
        if not user_text:
            whatsapp.send_text(
                sender,
                "माफ़ करें, आपकी आवाज़ समझ नहीं पाया। कृपया दोबारा बोलें "
                "या लिखकर भेजें।",
            )
            return
    else:
        whatsapp.send_text(
            sender,
            "अभी मैं सिर्फ़ टेक्स्ट और वॉइस मैसेज समझ सकता हूँ। कृपया "
            "अपना सवाल लिखकर या बोलकर भेजें।",
        )
        return

    with get_session() as session:
        farmer = get_or_create_farmer(session, sender)
        msg_type = "voice" if incoming_was_voice else "text"
        log_message(session, farmer, "user", user_text, msg_type)

        # --- 2. Onboarding vs 3. Advisor ---
        if not is_complete(farmer):
            # A truly new farmer (no name yet, blank first turn): greet with
            # the first question instead of consuming their message.
            if farmer.name is None and not user_text.strip():
                reply = QUESTIONS["ask_name"]
            else:
                reply, _completed = handle_turn(session, farmer, user_text)
        else:
            context = farmer_context(session, farmer)
            reply = llm.get_advice(user_text, context)

        log_message(session, farmer, "assistant", reply, msg_type)

    # --- 4. Reply (voice in -> voice out, text in -> text out) ---
    _send_reply(sender, reply, voice=incoming_was_voice)


def _send_reply(sender: str, reply: str, voice: bool) -> None:
    """Send the reply, falling back to text if voice synthesis fails."""
    if voice:
        audio = tts.synthesize(reply)
        if audio and whatsapp.send_voice(sender, audio):
            return
        log.info("Voice reply failed; falling back to text")
    whatsapp.send_text(sender, reply)

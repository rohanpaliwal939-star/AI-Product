"""
Tests for the webhook verification handshake and payload parsing.

No real network calls — we use FastAPI's TestClient.
"""

from fastapi.testclient import TestClient

from app.api.webhook import _extract_message
from app.main import app

client = TestClient(app)


def test_webhook_verification_success():
    resp = client.get(
        "/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-verify-token",
            "hub.challenge": "12345",
        },
    )
    assert resp.status_code == 200
    assert resp.text == "12345"


def test_webhook_verification_wrong_token():
    resp = client.get(
        "/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "WRONG",
            "hub.challenge": "12345",
        },
    )
    assert resp.status_code == 403


def test_health_endpoint():
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_extract_text_message():
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "919999999999",
                                    "type": "text",
                                    "text": {"body": "नमस्ते"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    parsed = _extract_message(payload)
    assert parsed == {
        "from": "919999999999",
        "type": "text",
        "text": "नमस्ते",
    }


def test_extract_voice_message():
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "919999999999",
                                    "type": "audio",
                                    "audio": {"id": "MEDIA123"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    parsed = _extract_message(payload)
    assert parsed["type"] == "voice"
    assert parsed["media_id"] == "MEDIA123"


def test_extract_status_event_returns_none():
    """Delivery/read status callbacks have no 'messages' key -> ignored."""
    payload = {
        "entry": [{"changes": [{"value": {"statuses": [{"status": "read"}]}}]}]
    }
    assert _extract_message(payload) is None


def test_post_webhook_returns_200_fast():
    """The POST must always 200 so WhatsApp does not retry."""
    resp = client.post("/webhook", json={"entry": []})
    assert resp.status_code == 200
    assert resp.json()["status"] in ("received", "ignored")

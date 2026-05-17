"""
Tests for the LLM service.

We NEVER hit the real Gemini API. We either:
  - rely on the no-key fallback path, or
  - monkeypatch the google.generativeai SDK with a fake.
"""

import sys
import types

from app.services import llm


def _install_fake_genai(monkeypatch, model_cls):
    """Register a fake google.generativeai (plus its parent package).

    `import google.generativeai` first imports the parent `google`
    package, so we must stub that too or the import fails.
    """
    fake_google = types.ModuleType("google")
    fake_genai = types.ModuleType("google.generativeai")
    fake_genai.configure = lambda **_k: None
    fake_genai.GenerativeModel = model_cls
    fake_google.generativeai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.generativeai", fake_genai)


def test_fallback_when_no_api_key(monkeypatch):
    """With no GEMINI_API_KEY, get_advice returns the safe Hindi fallback."""
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", "", raising=False)
    reply = llm.get_advice("मेरी गाय को क्या खिलाऊँ?", "नाम: रमेश")
    assert "उपलब्ध नहीं" in reply  # the fallback string


def test_mocked_gemini_success(monkeypatch):
    """A fake google.generativeai returns a canned Hindi answer."""

    class FakeResponse:
        text = "अपनी गाय को रोज़ बरसीम और थोड़ा दाना मिश्रण दें।"

    class FakeModel:
        def __init__(self, *_a, **_k):
            pass

        def generate_content(self, _prompt):
            return FakeResponse()

    _install_fake_genai(monkeypatch, FakeModel)
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", "fake-key", raising=False)

    reply = llm.get_advice("मेरी गाय को क्या खिलाऊँ?", "नाम: रमेश; पशु: गाय")
    assert "बरसीम" in reply


def test_mocked_gemini_failure_falls_back(monkeypatch):
    """If the SDK raises, we still return the safe fallback, never crash."""

    class BoomModel:
        def __init__(self, *_a, **_k):
            pass

        def generate_content(self, _prompt):
            raise RuntimeError("API down")

    _install_fake_genai(monkeypatch, BoomModel)
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", "fake-key", raising=False)

    reply = llm.get_advice("सवाल", "")
    assert "उपलब्ध नहीं" in reply

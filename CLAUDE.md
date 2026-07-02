# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A free-tier WhatsApp AI agent that gives Indian farmers cattle-feed advice in Hindi, by text or voice note. FastAPI backend (deployed on Render free tier via `render.yaml`), WhatsApp Cloud API for messaging, Gemini 2.5 Flash for advice, SQLite for storage. `website/` is a separate plain-HTML static marketing site (no build step) used for Meta business verification.

## Commands

```bash
pip install -r requirements.txt          # install deps
uvicorn app.main:app --reload --port 8000  # run locally (expose with ngrok for Meta webhook)
pytest -q                                # run all tests
pytest tests/test_onboarding.py -q       # run one test file
pytest tests/test_onboarding.py::test_name -q  # run a single test
```

Config comes from environment variables (`.env` locally, loaded via python-dotenv; Render dashboard in production). See `.env.example` for the full list. Everything degrades gracefully when credentials are missing — the app must never crash the webhook.

## Architecture

Message flow (the whole app is this one pipeline):

1. Meta POSTs to `/webhook` (`app/api/webhook.py`). The handler returns 200 **immediately** and does all real work in a FastAPI background task — WhatsApp retries delivery if the response takes ~20s, so nothing slow may run in the request path.
2. Voice notes are downloaded via `services/whatsapp.py` and transcribed by `services/stt.py`.
3. Routing is decided by `farmer.onboarding_step`: farmers not yet `"done"` go through the onboarding state machine (`services/onboarding.py`); onboarded farmers go to the LLM advisor (`services/llm.py`) with their profile serialized as Hindi context by `farmer_context()`.
4. Reply modality mirrors input: voice in → voice out (`services/tts.py`), text in → text out, with fallback to text if synthesis fails.
5. Every user/assistant message is logged to the `conversations` table.

### Fallback-chain pattern (used everywhere)

Every external service has a free/offline fallback and service functions **return safe values instead of raising**:

- STT: Bhashini ASR → faster-whisper (local, "tiny" model); `transcribe()` returns `""` on total failure
- TTS: Bhashini → gTTS
- LLM: Gemini → static Hindi fallback message; `get_advice()` never raises
- Bhashini is enabled only when all three of its credentials are set (`settings.bhashini_enabled`)

Heavy SDKs (`google.generativeai`, `faster_whisper`) are imported **lazily inside functions** so tests and offline runs don't need them and cold-start stays fast. Keep `requirements.txt` minimal — every package adds cold-start time on Render's free tier.

### Onboarding state machine

`services/onboarding.py` walks a new phone number through six Hindi questions (name → cattle type → breed → age → milk yield → lactation stage). State is `farmer.onboarding_step` in SQLite, so farmers can resume days later. Unparseable answers re-ask the same question without advancing. The parsing helpers (`parse_cattle_type`, `parse_age_months`, etc.) are pure functions — no DB — precisely so they're unit-testable; keep new parsers that way.

### Database

Three tables in `app/models/models.py`: `Farmer` (one per phone number, carries onboarding state), `Cattle` (one farmer → many, though onboarding only fills the "primary" one), `Conversation` (full message log). Access goes through the helper functions in `services/db.py` (`get_session()` context manager commits/rolls back) — don't pass raw SQLAlchemy sessions around outside that module's helpers. SQLite needs `check_same_thread=False` because background tasks run on a different thread.

## Tests

Tests never call real APIs — WhatsApp/Bhashini/Gemini are mocked and `tests/conftest.py` sets env vars (throwaway SQLite file, empty API keys) **before any app module is imported** so the code takes its fallback paths. Preserve that import-order constraint when adding fixtures. Tables are dropped and recreated before every test.

## User-facing language

All farmer-facing strings (questions, error nudges, fallback replies, the LLM system prompt) are in simple, rural Hindi (Devanagari) — not formal/Sanskritised Hindi. The LLM system prompt in `services/llm.py` deliberately never diagnoses illness; it refers sick animals to a vet. Keep both properties when editing prompts or messages.

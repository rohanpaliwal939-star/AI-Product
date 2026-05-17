# 🐄 Farmer Cattle-Feed Voice Agent (Free Tier)

A WhatsApp AI agent that helps Indian farmers get **cattle-feed advice in
Hindi** — by text **or** voice note. Built to run at **zero infrastructure
cost** using only free tiers.

| Piece            | Service                          | Cost                         |
|------------------|----------------------------------|------------------------------|
| Backend          | FastAPI on **Render free tier**  | Free                         |
| Messaging        | **WhatsApp Cloud API** (Meta)    | Free ≤ 1000 convos/month     |
| Speech (Hindi)   | **Bhashini** (Govt of India)     | Free                         |
| Speech fallback  | faster-whisper + gTTS            | Free, runs locally           |
| LLM              | **Gemini 1.5 Flash**             | Free (15 RPM, 1M tokens/day) |
| Database         | **SQLite** (file)                | Free                         |

> If Bhashini credentials are missing or Bhashini is down, the app
> **automatically falls back** to local faster-whisper (speech→text) and
> gTTS (text→speech). It keeps working with zero paid services.

---

## How it works

1. Farmer sends a WhatsApp message (text or voice note).
2. Voice notes are transcribed to Hindi text (Bhashini → whisper fallback).
3. **New numbers** are walked through a short Hindi onboarding
   (name → cattle type → breed → age → milk yield → lactation stage),
   one question per turn. Progress is saved, so they can resume anytime.
4. Once onboarded, questions go to **Gemini 1.5 Flash** with an expert
   Hindi cattle-feed system prompt (knows berseem, jowar, bajra, maize
   fodder, mustard/cottonseed cake, GNC, mineral mixture; season-aware;
   refers sickness to a vet — never diagnoses).
5. The reply is sent back as **voice** (if they sent voice) or **text**.
6. Every message is logged to SQLite for later quality review.

---

## Project structure

```
app/
  api/        FastAPI routes (webhook)
  services/   whatsapp, stt, tts, llm, db, onboarding
  models/     SQLAlchemy models
  core/       config, logging
tests/        pytest (onboarding, webhook, mocked LLM)
requirements.txt
.env.example
render.yaml   one-click Render deploy
```

---

## 1. Get your free credentials

### a) WhatsApp Cloud API (Meta) — free ≤ 1000 conversations/month

1. Go to <https://developers.facebook.com/> and log in.
2. **My Apps → Create App → Business** type.
3. Add the **WhatsApp** product to the app.
4. In **WhatsApp → API Setup** you get:
   - a **temporary access token** → `WHATSAPP_TOKEN`
     (for production, create a permanent System User token under
     **Business Settings → Users → System Users**).
   - the test **Phone number ID** → `WHATSAPP_PHONE_NUMBER_ID`
5. Add your own phone as a recipient to test for free.
6. `WHATSAPP_VERIFY_TOKEN` is a string **you invent**. You will paste the
   same string into the Meta webhook config (next section).

### b) Bhashini (Government of India language API) — free

1. Register at <https://bhashini.gov.in/> (use the "ULCA / Sign up" flow).
2. Create a user and generate API credentials:
   - `BHASHINI_USER_ID`
   - `BHASHINI_API_KEY` (the ULCA API key)
   - `BHASHINI_INFERENCE_API_KEY` (the inference authorization value)
3. *(Optional — if you skip Bhashini entirely, the app uses
   faster-whisper + gTTS automatically. Leave these blank.)*

### c) Google Gemini API key — free, no billing

1. Go to <https://aistudio.google.com/>.
2. Click **Get API key → Create API key**.
3. Copy it into `GEMINI_API_KEY`. The free tier (15 requests/min,
   1M tokens/day) is plenty for a pilot.

---

## 2. Run locally with ngrok

```bash
# 1. Install deps (a venv is recommended)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
#   …edit .env and fill in the values from step 1

# 3. Run the API
uvicorn app.main:app --reload --port 8000

# 4. In another terminal, expose it publicly (free)
#    Install ngrok from https://ngrok.com/ (free account)
ngrok http 8000
#    -> copy the https URL it prints, e.g. https://abcd-12-34.ngrok-free.app
```

**Point Meta at your webhook:**

1. In the Meta app dashboard: **WhatsApp → Configuration → Edit**.
2. **Callback URL**: `https://<your-ngrok-url>/webhook`
3. **Verify token**: the exact string you put in `WHATSAPP_VERIFY_TOKEN`.
4. Click **Verify and save** (this triggers `GET /webhook`).
5. **Subscribe** to the `messages` webhook field.
6. Send a WhatsApp message to your test number — you should get a reply.

---

## 3. Deploy to Render (free tier)

This repo includes `render.yaml` for a one-click Blueprint deploy.

1. Push this repo to GitHub.
2. Go to <https://render.com/> → **New + → Blueprint**.
3. Select your repo. Render reads `render.yaml` and creates a free web
   service.
4. In the service's **Environment** tab, fill in every secret from
   step 1 (they are marked `sync: false` so they are never committed).
5. Deploy. Your public URL is `https://<service-name>.onrender.com`.
6. Set the Meta **Callback URL** to
   `https://<service-name>.onrender.com/webhook` and verify (as in
   step 2).

**Free-tier caveats**

- The instance **sleeps after ~15 min idle** and cold-starts (~30–60s) on
  the next request. WhatsApp retries delivery, so messages are not lost —
  the first reply after a sleep is just slower.
- SQLite is on **ephemeral disk**; data resets if the instance is
  recreated. Fine for a pilot. Attach a Render persistent disk later for
  durability.

---

## 4. Run the tests

```bash
pip install -r requirements.txt
pytest -q
```

Tests **never call real APIs** — WhatsApp/Bhashini/Gemini are mocked and a
temporary throwaway SQLite file is used. They cover:

- onboarding state-machine transitions (incl. resume + invalid input)
- webhook verification handshake + payload parsing
- LLM service with mocked Gemini (success, failure, no-key fallback)

---

## Notes

- Dependencies are kept deliberately minimal — every package adds
  cold-start time on Render's free tier.
- All external calls have graceful fallbacks; an outage degrades the
  experience but never crashes the webhook.
- This is the **first iteration / foundation** — multi-animal support,
  richer profiles, and analytics dashboards come later.

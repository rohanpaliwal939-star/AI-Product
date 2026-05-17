"""
Onboarding state machine (Hindi).

A brand-new phone number is walked through six questions, one per turn:

  ask_name        -> farmer.name
  ask_cattle_type -> cattle.type   (गाय / भैंस)
  ask_breed       -> cattle.breed
  ask_age         -> cattle.age_months
  ask_milk_yield  -> cattle.current_milk_yield_liters
  ask_lactation   -> cattle.lactation_stage
  done            -> profile complete, route to advisor

Progress lives in farmer.onboarding_step (persisted to SQLite), so if the
farmer stops replying and comes back days later, we resume on the exact
question they were on.

The parsing helpers here are pure functions (no DB) so they are easy to
unit-test.
"""

from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.models.models import Cattle, Farmer
from app.services.db import get_or_create_primary_cattle

# Ordered list of steps. STEPS[i] -> STEPS[i+1].
STEPS = [
    "ask_name",
    "ask_cattle_type",
    "ask_breed",
    "ask_age",
    "ask_milk_yield",
    "ask_lactation",
    "done",
]

# The Hindi question shown for each step.
QUESTIONS = {
    "ask_name": "नमस्ते! मैं आपका पशु आहार सलाहकार हूँ। 🐄\nसबसे पहले बताइए, आपका नाम क्या है?",
    "ask_cattle_type": "आपके पास कौन सा पशु है — गाय या भैंस?",
    "ask_breed": "उसकी नस्ल क्या है? (जैसे: साहीवाल, गिर, मुर्रा, HF, जर्सी)\nपता न हो तो लिखें: पता नहीं",
    "ask_age": "पशु की उम्र कितनी है? (साल या महीने में बताइए, जैसे: 3 साल)",
    "ask_milk_yield": "अभी यह पशु एक दिन में कितना दूध देता है? (लीटर में, जैसे: 8)",
    "ask_lactation": (
        "पशु अभी किस अवस्था में है? नीचे से एक चुनें:\n"
        "1. दूध नहीं दे रहा (सूखा)\n"
        "2. हाल ही में ब्याया (शुरुआती)\n"
        "3. बीच की अवस्था\n"
        "4. दूध कम हो रहा (अंतिम)"
    ),
}

COMPLETION_MESSAGE = (
    "धन्यवाद! 🙏 आपकी जानकारी सेव कर ली गई है।\n"
    "अब आप पशु के चारे-दाने के बारे में कोई भी सवाल हिंदी में पूछ सकते हैं — "
    "लिखकर या वॉइस मैसेज भेजकर।"
)


def is_complete(farmer: Farmer) -> bool:
    """True once the farmer has finished onboarding."""
    return farmer.onboarding_step == "done"


def _next_step(current: str) -> str:
    idx = STEPS.index(current)
    return STEPS[min(idx + 1, len(STEPS) - 1)]


# --- Pure parsing helpers (unit-tested directly) ---------------------------


def parse_cattle_type(text: str) -> Optional[str]:
    """Map a free-text Hindi/English answer to 'cow' or 'buffalo'."""
    t = text.strip().lower()
    if any(k in t for k in ["भैंस", "bhains", "buffalo", "भेंस"]):
        return "buffalo"
    if any(k in t for k in ["गाय", "gaay", "gay", "cow", "गाई"]):
        return "cow"
    return None


def parse_age_months(text: str) -> Optional[int]:
    """
    Parse an age answer into months.

    Understands "3 साल" / "3 years" (-> 36) and "8 महीने" / "8 months".
    A bare number is treated as years (most farmers answer in years).
    """
    t = text.strip().lower()
    num = _first_number(t)
    if num is None:
        return None
    if any(k in t for k in ["महीन", "month", "mahin", "mah"]):
        return int(num)
    # "साल" / "year" / bare number -> years
    return int(num * 12)


def parse_milk_yield(text: str) -> Optional[float]:
    """Parse litres/day as a float. Rejects negatives / nonsense."""
    num = _first_number(text)
    if num is None or num < 0:
        return None
    return float(num)


def parse_lactation_stage(text: str) -> Optional[str]:
    """Map the menu choice (number or words) to a canonical stage."""
    t = text.strip().lower()
    if t.startswith("1") or any(k in t for k in ["सूखा", "नहीं दे", "dry"]):
        return "dry"
    if t.startswith("2") or any(k in t for k in ["शुरुआती", "हाल", "ब्याया", "early"]):
        return "early"
    if t.startswith("3") or any(k in t for k in ["बीच", "मध्य", "mid"]):
        return "mid"
    if t.startswith("4") or any(k in t for k in ["अंतिम", "कम हो", "late"]):
        return "late"
    return None


def _first_number(text: str) -> Optional[float]:
    """Return the first number found in a string, or None."""
    import re

    m = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(m.group()) if m else None


# --- Main turn handler -----------------------------------------------------


def handle_turn(
    session: Session, farmer: Farmer, user_text: str
) -> Tuple[str, bool]:
    """
    Advance the onboarding state machine by one user message.

    Returns (reply_text, completed_now). `completed_now` is True only on
    the turn where onboarding finishes, so the caller can immediately hand
    off to the advisor if appropriate.

    On an unparseable answer we re-ask the SAME question (state does not
    advance) with a short nudge.
    """
    step = farmer.onboarding_step
    text = user_text.strip()

    if step == "ask_name":
        if not text:
            return "कृपया अपना नाम लिखें।", False
        farmer.name = text
        farmer.onboarding_step = "ask_cattle_type"
        return QUESTIONS["ask_cattle_type"], False

    cattle: Cattle = get_or_create_primary_cattle(session, farmer)

    if step == "ask_cattle_type":
        value = parse_cattle_type(text)
        if value is None:
            return "कृपया बताइए — गाय या भैंस?", False
        cattle.type = value
        farmer.onboarding_step = "ask_breed"
        return QUESTIONS["ask_breed"], False

    if step == "ask_breed":
        cattle.breed = text or "पता नहीं"
        farmer.onboarding_step = "ask_age"
        return QUESTIONS["ask_age"], False

    if step == "ask_age":
        months = parse_age_months(text)
        if months is None:
            return "उम्र अंकों में बताइए, जैसे: 3 साल या 8 महीने।", False
        cattle.age_months = months
        farmer.onboarding_step = "ask_milk_yield"
        return QUESTIONS["ask_milk_yield"], False

    if step == "ask_milk_yield":
        yield_l = parse_milk_yield(text)
        if yield_l is None:
            return "दूध की मात्रा लीटर में अंकों से बताइए, जैसे: 8", False
        cattle.current_milk_yield_liters = yield_l
        farmer.onboarding_step = "ask_lactation"
        return QUESTIONS["ask_lactation"], False

    if step == "ask_lactation":
        stage = parse_lactation_stage(text)
        if stage is None:
            return "कृपया 1, 2, 3 या 4 में से एक नंबर भेजें।", False
        cattle.lactation_stage = stage
        farmer.onboarding_step = "done"
        return COMPLETION_MESSAGE, True

    # Already done — caller should not have routed here, but be safe.
    return COMPLETION_MESSAGE, False


def farmer_context(session: Session, farmer: Farmer) -> str:
    """Build a short Hindi profile string to give the LLM context."""
    cattle = (
        session.query(Cattle)
        .filter(Cattle.farmer_id == farmer.id)
        .order_by(Cattle.id.asc())
        .first()
    )
    if cattle is None:
        return f"नाम: {farmer.name or 'अज्ञात'}"
    type_hi = {"cow": "गाय", "buffalo": "भैंस"}.get(cattle.type, cattle.type)
    stage_hi = {
        "dry": "सूखा (दूध नहीं)",
        "early": "शुरुआती",
        "mid": "मध्य",
        "late": "अंतिम",
    }.get(cattle.lactation_stage, cattle.lactation_stage)
    return (
        f"नाम: {farmer.name or 'अज्ञात'}; "
        f"पशु: {type_hi}; नस्ल: {cattle.breed}; "
        f"उम्र: {cattle.age_months} महीने; "
        f"दूध: {cattle.current_milk_yield_liters} लीटर/दिन; "
        f"अवस्था: {stage_hi}"
    )

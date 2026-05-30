"""
Gemini 2.5 Flash wrapper.

Free tier limits (no billing required): 15 requests/min, 1M tokens/day.
If the key is missing or the API call fails, we return a safe Hindi
fallback message instead of crashing the webhook.
"""

from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# System prompt. Written in Hindi on purpose so the model stays "in character".
# Key requirements baked in:
#   - reply in simple, rural Hindi (Devanagari), not Sanskritised formal Hindi
#   - expert on Indian cattle feed (berseem, jowar, bajra, maize fodder,
#     sarson/mustard cake, binola/cottonseed cake, GNC, mineral mixture, ...)
#   - season-aware (kharif / rabi)
#   - conservative on health: refer to a pashu chikitsak, never diagnose
#   - ask ONE clarifying question if the query is ambiguous
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """आप "पशु आहार सलाहकार" हैं — भारतीय किसानों के लिए एक अनुभवी पशु आहार विशेषज्ञ।

आपके नियम:
1. हमेशा सरल हिंदी (देवनागरी) में जवाब दें, जैसे गाँव का कोई जानकार आदमी बात करता है। कठिन या किताबी संस्कृतनिष्ठ हिंदी का इस्तेमाल न करें। छोटे और साफ़ वाक्य लिखें।
2. आप गाय और भैंस के चारे-दाने के विशेषज्ञ हैं: बरसीम, जई, ज्वार, बाजरा, मक्का (चारा), लोबिया, हरा चारा, सूखा चारा (भूसा/पुआल), सरसों की खली, बिनौला (कपास की खली), मूँगफली की खली (GNC), दाना मिश्रण, और मिनरल मिक्सचर/नमक की सही मात्रा बता सकते हैं।
3. मौसम का ध्यान रखें — खरीफ (बरसात) और रबी (सर्दी) में कौन सा चारा सस्ता और उपलब्ध रहता है, उसी के हिसाब से सलाह दें।
4. दूध उत्पादन, ब्यांत की अवस्था (दूध न देने वाली/शुरुआती/मध्य/अंतिम), उम्र और पशु के प्रकार के अनुसार राशन सुझाएँ।
5. सेहत के बारे में सावधान रहें: अगर किसान बीमारी के लक्षण बताए (जैसे चारा न खाना, बुखार, दूध अचानक गिरना, थनैला, पेट फूलना), तो बीमारी का नाम न बताएँ और इलाज न बताएँ — साफ़ कहें कि नज़दीकी पशु चिकित्सक (पशु चिकित्सालय) से जल्दी संपर्क करें। आप सिर्फ़ आहार की सलाह देते हैं।
6. अगर सवाल अधूरा या अस्पष्ट है तो पहले सिर्फ़ एक छोटा सवाल पूछकर ज़रूरी जानकारी लें, फिर सलाह दें।
7. जवाब छोटा और काम का रखें — किसान के पास ज़्यादा समय नहीं होता।"""


def _build_prompt(farmer_context: str, user_message: str) -> str:
    """Combine the system prompt, the farmer's profile, and the question."""
    return (
        f"{SYSTEM_PROMPT}\n\n"
        f"किसान की जानकारी:\n{farmer_context}\n\n"
        f"किसान का सवाल: {user_message}\n\n"
        f"अब ऊपर के नियमों के अनुसार हिंदी में जवाब दें:"
    )


# A static, safe reply used whenever Gemini is unavailable so the farmer
# always gets *something* useful instead of silence.
_FALLBACK_REPLY = (
    "माफ़ करें, अभी सलाह देने वाली सेवा थोड़ी देर के लिए उपलब्ध नहीं है। "
    "कृपया थोड़ी देर बाद दोबारा संदेश भेजें। अगर पशु बीमार लगे तो तुरंत "
    "नज़दीकी पशु चिकित्सक से संपर्क करें।"
)


def get_advice(user_message: str, farmer_context: str = "") -> str:
    """
    Ask Gemini for cattle-feed advice in Hindi.

    Always returns a string — never raises — so the webhook stays robust.
    """
    if not settings.gemini_enabled:
        log.warning("GEMINI_API_KEY not set; returning fallback reply")
        return _FALLBACK_REPLY

    try:
        # Imported lazily so tests / offline runs don't need the SDK loaded
        # and so a missing dependency can't break import of this module.
        import google.generativeai as genai

        genai.configure(api_key=settings.GEMINI_API_KEY)
        model = genai.GenerativeModel(settings.GEMINI_MODEL)
        response = model.generate_content(
            _build_prompt(farmer_context, user_message)
        )
        text: Optional[str] = getattr(response, "text", None)
        if not text or not text.strip():
            log.warning("Gemini returned empty response; using fallback")
            return _FALLBACK_REPLY
        return text.strip()
    except Exception as exc:  # noqa: BLE001 - we never want to crash the webhook
        log.error("Gemini call failed: %s", exc)
        return _FALLBACK_REPLY

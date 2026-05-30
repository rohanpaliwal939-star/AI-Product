"""
Central configuration.

All settings are read from environment variables (loaded from a local
".env" file in development via python-dotenv). Nothing here is secret in
the code itself — secrets live only in the environment.
"""

import os

from dotenv import load_dotenv

# Load .env if present. On Render the variables come from the dashboard
# instead, and load_dotenv() simply does nothing when there's no file.
load_dotenv()


class Settings:
    """Typed accessors for every config value the app needs."""

    # --- WhatsApp (Meta Cloud API) ---
    WHATSAPP_TOKEN: str = os.getenv("WHATSAPP_TOKEN", "")
    WHATSAPP_PHONE_NUMBER_ID: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    WHATSAPP_VERIFY_TOKEN: str = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    # Meta Graph API version used for all WhatsApp endpoints.
    WHATSAPP_API_VERSION: str = os.getenv("WHATSAPP_API_VERSION", "v21.0")

    # --- Bhashini ---
    BHASHINI_API_KEY: str = os.getenv("BHASHINI_API_KEY", "")
    BHASHINI_USER_ID: str = os.getenv("BHASHINI_USER_ID", "")
    BHASHINI_INFERENCE_API_KEY: str = os.getenv("BHASHINI_INFERENCE_API_KEY", "")
    # Bhashini's public pipeline-config endpoint.
    BHASHINI_CONFIG_URL: str = os.getenv(
        "BHASHINI_CONFIG_URL",
        "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline",
    )

    # --- Gemini ---
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # --- Storage ---
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./cattle_feed.db")

    @property
    def bhashini_enabled(self) -> bool:
        """True only if all Bhashini credentials are present.

        When False the app transparently uses the offline fallbacks
        (faster-whisper for STT, gTTS for TTS) so the agent keeps working
        even without — or during an outage of — Bhashini.
        """
        return bool(
            self.BHASHINI_API_KEY
            and self.BHASHINI_USER_ID
            and self.BHASHINI_INFERENCE_API_KEY
        )

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.GEMINI_API_KEY)


settings = Settings()

"""
Shared test fixtures.

IMPORTANT: we set environment variables *before* any app module is
imported, so the app uses an isolated temporary SQLite file and never
touches real credentials. No test in this suite hits a real external API —
WhatsApp / Bhashini / Gemini are all mocked.
"""

import os
import tempfile

# A throwaway DB file just for the test run.
_tmp_db = os.path.join(tempfile.gettempdir(), "test_cattle_feed.db")
if os.path.exists(_tmp_db):
    os.remove(_tmp_db)

os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db}"
os.environ["WHATSAPP_VERIFY_TOKEN"] = "test-verify-token"
# Deliberately leave Gemini / Bhashini creds empty so the code takes its
# fallback paths unless a test explicitly patches them.
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("BHASHINI_API_KEY", None)

import pytest  # noqa: E402

from app.services.db import _SessionLocal, init_db  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    """Recreate tables before every test for full isolation."""
    from app.models.models import Base
    from app.services.db import _engine

    Base.metadata.drop_all(_engine)
    init_db()
    yield


@pytest.fixture
def session():
    """A raw DB session for tests that exercise the DB directly."""
    s = _SessionLocal()
    try:
        yield s
        s.commit()
    finally:
        s.close()

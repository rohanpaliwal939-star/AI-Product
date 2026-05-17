"""
Database access helpers.

SQLite is file-based, so there is no server to run and no cost. We expose
a small set of functions instead of leaking SQLAlchemy sessions all over
the codebase — this keeps the rest of the app simple to read.
"""

from contextlib import contextmanager
from typing import Iterator, Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.logging import get_logger
from app.models.models import Base, Cattle, Conversation, Farmer

log = get_logger(__name__)

# check_same_thread=False is required because FastAPI background tasks may
# touch the SQLite connection from a different thread than the request.
_engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False}
    if settings.DATABASE_URL.startswith("sqlite")
    else {},
)
_SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """Create tables if they don't exist. Safe to call on every startup."""
    Base.metadata.create_all(_engine)
    log.info("Database initialised at %s", settings.DATABASE_URL)


@contextmanager
def get_session() -> Iterator[Session]:
    """Context-managed session that commits on success, rolls back on error."""
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# --- Farmer helpers ---------------------------------------------------------


def get_or_create_farmer(session: Session, phone_number: str) -> Farmer:
    """Return the farmer for a phone number, creating a blank one if new."""
    farmer = (
        session.query(Farmer)
        .filter(Farmer.phone_number == phone_number)
        .one_or_none()
    )
    if farmer is None:
        farmer = Farmer(phone_number=phone_number, onboarding_step="ask_name")
        session.add(farmer)
        session.flush()  # assigns farmer.id without ending the transaction
        log.info("Created new farmer for %s", phone_number)
    return farmer


def get_primary_cattle(session: Session, farmer: Farmer) -> Optional[Cattle]:
    """The first (currently only) animal we collect during onboarding."""
    return (
        session.query(Cattle)
        .filter(Cattle.farmer_id == farmer.id)
        .order_by(Cattle.id.asc())
        .first()
    )


def get_or_create_primary_cattle(session: Session, farmer: Farmer) -> Cattle:
    cattle = get_primary_cattle(session, farmer)
    if cattle is None:
        cattle = Cattle(farmer_id=farmer.id)
        session.add(cattle)
        session.flush()
    return cattle


# --- Conversation logging ---------------------------------------------------


def log_message(
    session: Session,
    farmer: Farmer,
    role: str,
    content: str,
    message_type: str = "text",
) -> None:
    """Persist every message so we can audit LLM quality later."""
    session.add(
        Conversation(
            farmer_id=farmer.id,
            role=role,
            content=content,
            message_type=message_type,
        )
    )

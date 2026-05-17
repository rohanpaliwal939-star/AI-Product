"""
SQLAlchemy models.

Three tables:
  - Farmer        : one row per WhatsApp phone number
  - Cattle        : the animals a farmer owns (one farmer -> many cattle)
  - Conversation  : every message in/out, so we can review LLM quality later

The Farmer table also carries the onboarding state machine fields so a
half-finished onboarding can resume exactly where the farmer left off.
"""

from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class Farmer(Base):
    __tablename__ = "farmers"

    id = Column(Integer, primary_key=True)
    phone_number = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # --- Onboarding state machine ---
    # Which question we are currently waiting on. See services/onboarding.py
    # for the list of valid steps. "done" means the profile is complete and
    # all further messages go to the advisor flow.
    onboarding_step = Column(String, default="ask_name", nullable=False)

    cattle = relationship(
        "Cattle", back_populates="farmer", cascade="all, delete-orphan"
    )
    conversations = relationship(
        "Conversation", back_populates="farmer", cascade="all, delete-orphan"
    )


class Cattle(Base):
    __tablename__ = "cattle"

    id = Column(Integer, primary_key=True)
    farmer_id = Column(Integer, ForeignKey("farmers.id"), nullable=False)

    type = Column(String, nullable=True)  # "cow" / "buffalo"
    breed = Column(String, nullable=True)
    age_months = Column(Integer, nullable=True)
    current_milk_yield_liters = Column(Float, nullable=True)
    # "dry" / "early" / "mid" / "late"
    lactation_stage = Column(String, nullable=True)

    farmer = relationship("Farmer", back_populates="cattle")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True)
    farmer_id = Column(Integer, ForeignKey("farmers.id"), nullable=False)

    role = Column(String, nullable=False)  # "user" / "assistant"
    content = Column(String, nullable=False)
    message_type = Column(String, default="text")  # "text" / "voice"
    timestamp = Column(DateTime, default=datetime.utcnow)

    farmer = relationship("Farmer", back_populates="conversations")

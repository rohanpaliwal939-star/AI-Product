"""
Tests for the onboarding state machine.

Covers: pure parsers, a full happy-path walk through all six steps, and
that an unparseable answer re-asks the same step (state does not advance).
"""

from app.services.db import get_or_create_farmer
from app.services.onboarding import (
    handle_turn,
    is_complete,
    parse_age_months,
    parse_cattle_type,
    parse_lactation_stage,
    parse_milk_yield,
)


# --- Pure parser tests ------------------------------------------------------


def test_parse_cattle_type():
    assert parse_cattle_type("गाय") == "cow"
    assert parse_cattle_type("मेरे पास भैंस है") == "buffalo"
    assert parse_cattle_type("buffalo") == "buffalo"
    assert parse_cattle_type("cow") == "cow"
    assert parse_cattle_type("बकरी") is None


def test_parse_age_months():
    assert parse_age_months("3 साल") == 36
    assert parse_age_months("8 महीने") == 8
    assert parse_age_months("2") == 24  # bare number -> years
    assert parse_age_months("पता नहीं") is None


def test_parse_milk_yield():
    assert parse_milk_yield("8") == 8.0
    assert parse_milk_yield("12.5 लीटर") == 12.5
    assert parse_milk_yield("कुछ नहीं") is None
    assert parse_milk_yield("-3") is None


def test_parse_lactation_stage():
    assert parse_lactation_stage("1") == "dry"
    assert parse_lactation_stage("2") == "early"
    assert parse_lactation_stage("बीच की अवस्था") == "mid"
    assert parse_lactation_stage("4") == "late"
    assert parse_lactation_stage("xyz") is None


# --- State machine walk -----------------------------------------------------


def test_full_onboarding_happy_path(session):
    farmer = get_or_create_farmer(session, "919999999999")
    assert farmer.onboarding_step == "ask_name"

    reply, done = handle_turn(session, farmer, "रमेश")
    assert farmer.name == "रमेश"
    assert farmer.onboarding_step == "ask_cattle_type"
    assert done is False

    handle_turn(session, farmer, "भैंस")
    assert farmer.onboarding_step == "ask_breed"

    handle_turn(session, farmer, "मुर्रा")
    assert farmer.onboarding_step == "ask_age"

    handle_turn(session, farmer, "4 साल")
    assert farmer.onboarding_step == "ask_milk_yield"

    handle_turn(session, farmer, "10 लीटर")
    assert farmer.onboarding_step == "ask_lactation"

    reply, done = handle_turn(session, farmer, "3")
    assert farmer.onboarding_step == "done"
    assert done is True
    assert is_complete(farmer)

    # Verify the cattle row was populated correctly.
    cattle = farmer.cattle[0]
    assert cattle.type == "buffalo"
    assert cattle.breed == "मुर्रा"
    assert cattle.age_months == 48
    assert cattle.current_milk_yield_liters == 10.0
    assert cattle.lactation_stage == "mid"


def test_invalid_answer_does_not_advance(session):
    farmer = get_or_create_farmer(session, "918888888888")
    handle_turn(session, farmer, "सीता")  # name -> moves to cattle_type

    step_before = farmer.onboarding_step
    reply, done = handle_turn(session, farmer, "मुझे नहीं पता")
    # Unparseable cattle type -> stays on the same step, asks again.
    assert farmer.onboarding_step == step_before
    assert done is False
    assert "गाय या भैंस" in reply


def test_resume_from_persisted_step(session):
    """Simulate the farmer leaving mid-onboarding and coming back."""
    farmer = get_or_create_farmer(session, "917777777777")
    handle_turn(session, farmer, "गीता")
    handle_turn(session, farmer, "गाय")
    assert farmer.onboarding_step == "ask_breed"

    # New "session": re-fetch the same farmer; step must be preserved.
    farmer2 = get_or_create_farmer(session, "917777777777")
    assert farmer2.onboarding_step == "ask_breed"
    handle_turn(session, farmer2, "साहीवाल")
    assert farmer2.onboarding_step == "ask_age"

from datetime import date

import pytest

from app.agents.parser import parse_request
from app.models import TripRequest
from tests.fakes import FakeLLM

TODAY = date(2026, 12, 1)
FULL = TripRequest(
    destination="Goa", start_date=date(2027, 1, 10), end_date=date(2027, 1, 14), budget_inr=50000
)


def test_complete_request_needs_no_follow_up():
    llm = FakeLLM(FULL.model_copy(update={"diet": "vegetarian"}))
    r = parse_request("5 days in Goa from Jan 10, 50k, veg", llm, today=TODAY)
    assert r.complete and r.question is None
    assert r.request.origin == "Hyderabad" and r.request.travellers == 1  # defaults kept
    assert "2026-12-01" in llm.messages[0][1]  # model is told today's date for relative dates
    assert llm.messages[1] == ("human", "5 days in Goa from Jan 10, 50k, veg")


def test_missing_fields_produce_one_question():
    r = parse_request("I want to go to Tokyo", FakeLLM(TripRequest(destination="Tokyo")), today=TODAY)
    assert r.missing == ["start_date", "end_date", "budget_inr"]
    assert r.question == "Could you tell me your travel dates and your total budget in ₹?"


def test_question_when_everything_is_missing():
    r = parse_request("hi", FakeLLM(TripRequest()), today=TODAY)
    assert r.missing == ["destination", "start_date", "end_date", "budget_inr"]
    assert r.question == (
        "Could you tell me where you'd like to go, your travel dates and your total budget in ₹?"
    )


def test_question_when_only_budget_is_missing():
    r = parse_request("Goa Jan 10-14", FakeLLM(FULL.model_copy(update={"budget_inr": None})), today=TODAY)
    assert r.question == "Could you tell me your total budget in ₹?"


def test_follow_up_answer_keeps_earlier_details():
    draft = TripRequest(destination="Tokyo", start_date=date(2027, 4, 1), end_date=date(2027, 4, 5))
    r = parse_request("budget 1.5L", FakeLLM(TripRequest(budget_inr=150000)), draft=draft, today=TODAY)
    assert r.complete
    assert r.request.destination == "Tokyo" and r.request.budget_inr == 150000


def test_null_or_empty_model_values_do_not_wipe_the_draft():
    draft = FULL.model_copy(update={"interests": ["beaches"], "diet": "vegan"})
    new = TripRequest(destination=None, interests=[], diet=None)  # model "set" them to empty
    r = parse_request("ok", FakeLLM(new), draft=draft, today=TODAY)
    assert r.request.destination == "Goa" and r.request.interests == ["beaches"] and r.request.diet == "vegan"


def test_new_values_overwrite_the_draft():
    r = parse_request("make it Kerala", FakeLLM(TripRequest(destination="Kerala")), draft=FULL, today=TODAY)
    assert r.request.destination == "Kerala" and r.complete


def test_past_or_reversed_dates_are_asked_again():
    llm = FakeLLM(
        TripRequest(destination="Paris", start_date=date(2026, 6, 1), end_date=date(2026, 5, 1), budget_inr=1)
    )
    r = parse_request("Paris last June", llm, today=TODAY)
    assert r.request.start_date is None and r.request.end_date is None
    assert r.question == "Could you tell me your travel dates?"


def test_end_before_start_clears_only_end_date():
    bad = FULL.model_copy(update={"end_date": date(2027, 1, 5)})
    r = parse_request("Goa", FakeLLM(bad), today=TODAY)
    assert r.request.start_date == date(2027, 1, 10) and r.request.end_date is None
    assert r.missing == ["end_date"]


def test_trip_starting_today_is_allowed():
    same_day = FULL.model_copy(update={"start_date": TODAY, "end_date": TODAY})
    assert parse_request("day trip today", FakeLLM(same_day), today=TODAY).complete


def test_model_errors_are_not_swallowed():
    with pytest.raises(ConnectionError):
        parse_request("Goa", FakeLLM(error=ConnectionError("ollama down")), today=TODAY)

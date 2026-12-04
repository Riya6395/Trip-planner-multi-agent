from datetime import date

import pytest

from app.agents.parser import parse_request, with_context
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
    assert (
        r.question
        == "Could you tell me your travel dates (start date and number of days) and your total budget in ₹?"
    )


def test_question_when_everything_is_missing():
    r = parse_request("hi", FakeLLM(TripRequest()), today=TODAY)
    assert r.missing == ["destination", "start_date", "end_date", "budget_inr"]
    assert r.question == (
        "Could you tell me where you'd like to go, your travel dates (start date and number of days) and your total budget in ₹?"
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
    assert r.question == "Could you tell me your travel dates (start date and number of days)?"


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


# --- follow-up answers that only make sense in context (bug: "10 jun 2027" was ignored) ---


GOA_30K = TripRequest(destination="Goa", budget_inr=30000)


def test_follow_up_prompt_tells_the_model_what_is_known_and_asked():
    prompt = with_context("10 jun 2027", GOA_30K)
    assert prompt.splitlines() == [
        "Already known: destination=Goa, budget_inr=30000",
        "We just asked the traveller for: start_date, end_date",
        "Traveller's reply: 10 jun 2027",
    ]
    assert with_context("Goa trip", None) == "Goa trip"  # first message: no context


def test_reported_conversation_completes():
    """goa 30k → '10 jun 2027' → '5 days' used to loop on the same question forever."""
    llm = FakeLLM(TripRequest(start_date=date(2027, 6, 10)))
    r = parse_request("10 jun 2027", llm, draft=GOA_30K, today=TODAY)
    assert "Traveller's reply: 10 jun 2027" in llm.messages[1][1]
    assert r.request.start_date == date(2027, 6, 10) and r.missing == ["end_date"]
    assert r.question == "Could you tell me how many days you'll travel (or your last day)?"

    r = parse_request("5 days", FakeLLM(TripRequest()), draft=r.request, today=TODAY)  # model returns nothing
    assert r.complete and r.request.end_date == date(2027, 6, 14)  # code fallback for the duration


@pytest.mark.parametrize(
    ("reply", "end"),
    [
        ("5 days", date(2027, 6, 14)),
        ("1 day", date(2027, 6, 10)),
        ("4 nights", date(2027, 6, 14)),
        ("a week", date(2027, 6, 16)),
        ("for 10 Days please", date(2027, 6, 19)),
    ],
)
def test_duration_replies_set_the_end_date(reply, end):
    draft = GOA_30K.model_copy(update={"start_date": date(2027, 6, 10)})
    assert parse_request(reply, FakeLLM(TripRequest()), draft=draft, today=TODAY).request.end_date == end


def test_duration_without_start_date_still_asks():
    r = parse_request("5 days", FakeLLM(TripRequest()), draft=GOA_30K, today=TODAY)
    assert r.request.end_date is None and r.missing == ["start_date", "end_date"]


def test_model_end_date_is_not_overridden_by_duration_text():
    draft = GOA_30K.model_copy(update={"start_date": date(2027, 6, 10)})
    r = parse_request(
        "till 12 jun, 5 days max", FakeLLM(TripRequest(end_date=date(2027, 6, 12))), draft=draft, today=TODAY
    )
    assert r.request.end_date == date(2027, 6, 12)


def test_only_start_missing_asks_for_start():
    r = parse_request("x", FakeLLM(TripRequest(end_date=date(2027, 6, 14))), draft=GOA_30K, today=TODAY)
    assert r.question == "Could you tell me your start date?"


# --- where the traveller flies from (bug: "From Delhi to Goa" stayed Hyderabad) ---


@pytest.mark.parametrize(
    ("message", "origin"),
    [
        ("From Delhi to Goa, 10 Jan 2027", "Delhi"),
        ("flying out of Mumbai to Dubai", "Mumbai"),
        ("Bangalore to Dubai in March", "Bangalore"),
        ("new delhi to goa", "New Delhi"),
        ("Goa from 10 jan 2027 for 3 days", "Hyderabad"),  # "from" + a date is not a city
        ("I want to go to Tokyo", "Hyderabad"),
        ("from next monday", "Hyderabad"),
    ],
)
def test_origin_fallback_when_model_misses_it(message, origin):
    r = parse_request(message, FakeLLM(TripRequest(destination="Goa")), today=TODAY)
    assert r.request.origin == origin


def test_model_origin_wins_over_fallback():
    r = parse_request("from Delhi", FakeLLM(TripRequest(origin="Chennai")), today=TODAY)
    assert r.request.origin == "Chennai"


def test_follow_up_can_change_origin():
    draft = GOA_30K.model_copy(update={"start_date": date(2027, 6, 10), "end_date": date(2027, 6, 14)})
    r = parse_request("from Pune", FakeLLM(TripRequest()), draft=draft, today=TODAY)
    assert r.request.origin == "Pune" and r.request.destination == "Goa" and r.complete


def test_destination_named_as_origin_is_ignored():
    r = parse_request("from goa to goa", FakeLLM(TripRequest(destination="Goa")), today=TODAY)
    assert r.request.origin == "Hyderabad"


def test_an_interest_is_never_taken_as_the_destination():
    llm = FakeLLM(TripRequest(destination="lakes", interests=["lakes"], budget_inr=30000))
    r = parse_request("30k, we like lakes", llm, TripRequest(destination="Bhimtal"), today=date(2026, 12, 1))
    assert r.request.destination == "Bhimtal" and r.request.budget_inr == 30000

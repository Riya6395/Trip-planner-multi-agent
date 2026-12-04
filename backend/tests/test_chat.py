"""Chat agent: explore freely (greetings, weather, questions); plan only after a yes."""

from contextlib import asynccontextmanager
from datetime import date

import pytest
from langchain_core.messages import AIMessage

from app.agents.chat import CONFIRM, GREETING, NO, QUESTION, WEATHER, YES, chat_turn, weather_text
from app.models import TripRequest
from tests.fakes import FakeLLM, FakeTools

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 1)
FULL = TripRequest(
    destination="Bhimtal", start_date=date(2027, 6, 12), end_date=date(2027, 6, 14), budget_inr=30000
)
WEATHER_DAYS = {
    "days": [
        {"date": "2027-06-12", "condition": "sunny", "temp_c": 24, "rain_chance": 0.2},
        {"date": "2027-06-13", "condition": "rain", "temp_c": 22, "rain_chance": 0.6},
    ]
}


def factory(tools):
    @asynccontextmanager
    async def open_tools():
        yield tools

    return open_tools


async def turn(message, draft=None, llm=None, tools=None, awaiting=False):
    return await chat_turn(message, draft, llm or FakeLLM(), factory(tools or FakeTools()), awaiting, TODAY)


@pytest.mark.parametrize("text", ["hi", "Hey there!", "hello", "good morning", "thanks a lot", "namaste"])
def test_greetings_are_recognised(text):
    assert GREETING.match(text)


@pytest.mark.parametrize("text", ["hey I want to go to Goa", "hi, Delhi to Manali 5 days", "highlands trip"])
def test_greeting_words_inside_a_real_request_are_not_small_talk(text):
    assert not GREETING.match(text)


def test_yes_no_weather_and_question_patterns():
    assert YES.match("yes please") and YES.match("Sure, go ahead!") and YES.match("plan it")
    assert not YES.match("yes but make it 4 days")  # a change, not a plain yes
    assert NO.match("not yet") and NO.match("No, wait")
    assert WEATHER.search("what's the weather there on 15 June") and WEATHER.search("will it be rainy?")
    assert QUESTION.search("is Bhimtal good for kids?") and not QUESTION.search("3 days, 30k")


async def test_hi_gets_a_friendly_reply_without_the_model():
    llm = FakeLLM(error=AssertionError("model must not be called"))
    r = await turn("hi", llm=llm)
    assert r.action == "answer" and r.reply.startswith("Hi!") and r.question is None
    r = await turn("thanks", FULL, llm=llm)  # with a full trip known, offer to plan
    assert r.action == "confirm" and r.reply.endswith(CONFIRM)


async def test_weather_question_uses_the_tool_and_keeps_the_trip_unchanged():
    tools = FakeTools({"get_weather": WEATHER_DAYS})
    llm = FakeLLM(TripRequest(start_date=date(2027, 6, 12)))  # "...there on 12 June"
    draft = TripRequest(destination="Bhimtal")
    r = await turn("what's the weather there on 12 June?", draft, llm, tools)
    assert tools.calls == [("get_weather", {"city": "Bhimtal", "start": "2027-06-12", "end": "2027-06-14"})]
    assert r.action == "answer" and r.request == draft  # exploring doesn't change the dates
    assert r.reply == "Weather in Bhimtal: 12 Jun ☀ sunny 24°C, 13 Jun 🌧 rain 22°C. Pack an umbrella."


async def test_weather_names_the_place_when_none_was_set_and_handles_unknown_or_missing_places():
    tools = FakeTools({"get_weather": WEATHER_DAYS})
    r = await turn("weather in Bhimtal?", None, FakeLLM(TripRequest(destination="Bhimtal")), tools)
    assert r.request.destination == "Bhimtal" and tools.calls[0][1]["start"] == "2026-12-01"
    bad = FakeTools(errors={"get_weather": "No data for 'Atlantis'. Mock data covers: Goa."})
    r = await turn("weather in Atlantis", None, FakeLLM(TripRequest(destination="Atlantis")), bad)
    assert (
        r.reply == "I couldn't get the weather for Atlantis: No data for 'Atlantis'. Mock data covers: Goa."
    )
    r = await turn("how is the weather", None, FakeLLM(TripRequest()))
    assert r.reply == "Which place should I check the weather for?"


async def test_questions_get_an_answer_and_details_are_still_collected():
    llm = FakeLLM(
        [TripRequest(destination="Bhimtal"), AIMessage("Yes, the lake is calm and boating is fun.")]
    )
    r = await turn("Is Bhimtal good for kids?", None, llm)
    assert r.action == "answer" and r.reply == "Yes, the lake is calm and boating is fun."
    assert r.request.destination == "Bhimtal" and "budget_inr" in r.missing
    assert "Bhimtal" in llm.calls[1][0][1]  # the answer sees what we know so far


async def test_trip_details_ask_for_whats_missing_then_ask_before_planning():
    r = await turn(
        "Bhimtal from Kashipur", None, FakeLLM(TripRequest(destination="Bhimtal", origin="Kashipur"))
    )
    assert r.action == "ask" and r.question.startswith("Could you tell me") and r.reply == r.question
    r = await turn("12 Jun 2027 for 3 days, 30k", r.request, FakeLLM(FULL))
    assert r.action == "confirm" and r.reply == CONFIRM and not r.missing


async def test_yes_plans_no_waits_and_a_change_asks_again():
    llm = FakeLLM(error=AssertionError("yes/no need no model"))
    assert (await turn("yes please", FULL, llm, awaiting=True)).action == "plan"
    r = await turn("not yet", FULL, llm, awaiting=True)
    assert r.action == "answer" and "plan it" in r.reply
    r = await turn("make it 50k", FULL, FakeLLM(TripRequest(budget_inr=50000)), awaiting=True)
    assert r.action == "confirm" and r.request.budget_inr == 50000
    # "yes" without a pending question, or with details still missing, does not start planning
    partial = TripRequest(destination="Goa")
    assert (
        await turn("yes", partial, FakeLLM([TripRequest(), AIMessage("Great!")]), awaiting=True)
    ).action != "plan"


async def test_model_failure_propagates_for_the_api_to_report():
    with pytest.raises(ConnectionError):
        await turn("Goa in May", None, FakeLLM(error=ConnectionError("ollama down")))


def test_weather_text_dry_days():
    days = [{"date": "2027-01-10", "condition": "cloudy", "temp_c": 28, "rain_chance": 0.1}]
    assert weather_text("Goa", days) == "Weather in Goa: 10 Jan ☁ cloudy 28°C. Looks dry."


async def test_weather_finds_the_place_even_when_the_model_skips_it():
    tools = FakeTools({"get_weather": WEATHER_DAYS})
    r = await turn("what is the weather in bhimtal?", None, FakeLLM(TripRequest()), tools)
    assert tools.calls[0][1]["city"] == "Bhimtal" and r.topic == "weather"
    assert r.request.destination == "Bhimtal"  # remembered, so "there" works next


async def test_and_on_a_date_right_after_weather_is_a_weather_follow_up():
    tools = FakeTools({"get_weather": WEATHER_DAYS})
    draft = TripRequest(destination="Bhimtal")
    llm = FakeLLM(TripRequest(start_date=date(2027, 6, 12)))
    r = await chat_turn("and on 12 June 2027?", draft, llm, factory(tools), today=TODAY, last_topic="weather")
    assert r.reply.startswith("Weather in Bhimtal") and tools.calls[0][1]["start"] == "2027-06-12"
    # without the weather context the same words are just a question
    llm = FakeLLM([TripRequest(start_date=date(2027, 6, 12)), AIMessage("June is lovely there.")])
    assert (await turn("and on 12 June 2027?", draft, llm)).reply == "June is lovely there."


async def test_answers_see_only_what_the_traveller_said_not_defaults():
    llm = FakeLLM([TripRequest(), AIMessage("Sure!")])
    await turn("any tips?", TripRequest(destination="Goa"), llm)
    facts = llm.calls[1][0][1]
    assert "Goa" in facts and "Hyderabad" not in facts and "travellers" not in facts


@pytest.mark.parametrize(
    "text, expected",
    [
        ("weather in 31 dec", date(2026, 12, 31)),
        ("weather on Dec 31st?", date(2026, 12, 31)),
        ("and on 12 June 2027?", date(2027, 6, 12)),
        ("weather on 5 jan", date(2027, 1, 5)),  # already past this year: next January
        ("weather tomorrow", date(2026, 12, 2)),
        ("weather in goa", None),
        ("weather on 31 feb", None),  # not a real date
    ],
)
def test_date_in_reads_the_date_from_the_message(text, expected):
    from app.agents.chat import date_in

    assert date_in(text, TODAY) == expected


async def test_weather_on_a_named_date_uses_that_date_not_today_or_the_trip():
    tools = FakeTools({"get_weather": WEATHER_DAYS})
    trip = TripRequest(destination="Goa", start_date=date(2027, 1, 10), end_date=date(2027, 1, 14))
    await turn("weather in 31 dec", trip, FakeLLM(trip), tools)  # the model missed the date
    assert tools.calls[0][1] == {"city": "Goa", "start": "2026-12-31", "end": "2027-01-02"}


async def test_exploring_follows_the_latest_place_but_a_complete_trip_stays_put():
    tools = FakeTools({"get_weather": WEATHER_DAYS})
    r = await turn("weather in bhimtal?", TripRequest(destination="Goa"), FakeLLM(TripRequest()), tools)
    assert r.request.destination == "Bhimtal"  # so "and on 12 June?" asks about Bhimtal next
    r = await turn(
        "weather in bhimtal?", FULL.model_copy(update={"destination": "Goa"}), FakeLLM(TripRequest()), tools
    )
    assert r.request.destination == "Goa"

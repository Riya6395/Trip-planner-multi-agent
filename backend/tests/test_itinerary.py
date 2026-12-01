from datetime import date, timedelta

import pytest

from app.agents.itinerary import (
    DraftDay,
    ItineraryDraft,
    build_prompt,
    ground,
    itinerary_agent,
    rule_based_plan,
)
from app.tools import travel
from tests.conftest import GOA, runtime, state_for
from tests.fakes import FakeLLM, FakeTools

pytestmark = pytest.mark.anyio

PLACES = travel.search_places("Goa", ["beaches", "history"]).places
DAYS = [date(2027, 1, 10) + timedelta(days=i) for i in range(4)]
SUNNY = dict.fromkeys(DAYS, "sunny")


def draft(*days):
    return ItineraryDraft(days=[DraftDay(places=list(d)) for d in days])


def test_grounding_keeps_real_places_and_drops_invented_ones():
    d = draft(["Baga Beach", "Hidden Unicorn Cove"], ["fort aguada "], ["Se Cathedral"], ["Palolem Beach"])
    plans, warnings = ground(d, DAYS, SUNNY, PLACES, travellers=2)
    assert [a.name for a in plans[0].activities] == ["Baga Beach"]
    assert plans[1].activities[0].name == "Fort Aguada"  # case and spaces forgiven
    assert warnings == ["Itinerary agent: dropped 'Hidden Unicorn Cove' (not in place search results)"]


def test_grounding_removes_repeats_and_caps_per_day():
    many = [p.name for p in PLACES[:6]]
    plans, _ = ground(draft(many, [many[0]], [], []), DAYS, SUNNY, PLACES, 1)
    assert len(plans[0].activities) == 4
    assert many[0] not in [a.name for a in plans[1].activities]  # repeat replaced by rules


def test_missing_days_are_filled_by_rules():
    plans, warnings = ground(draft(["Baga Beach"]), DAYS, SUNNY, PLACES, 1)
    assert len(plans) == 4 and all(p.activities for p in plans)
    assert sum("filled by rules" in w for w in warnings) == 3


def test_outdoor_place_on_rainy_day_is_flagged():
    weather = {**SUNNY, DAYS[0]: "rain"}
    _, warnings = ground(
        draft(["Baga Beach"], ["Se Cathedral"], ["Fort Aguada"], ["Palolem Beach"]), DAYS, weather, PLACES, 1
    )
    assert "Itinerary agent: outdoor 'Baga Beach' on rainy 2027-01-10" in warnings


def test_day_cost_is_per_traveller():
    plans, _ = ground(draft(["Dudhsagar Falls Jeep Safari"], [], [], []), DAYS, SUNNY, PLACES, travellers=3)
    assert plans[0].cost_inr == 9000


def test_rule_based_plan_prefers_indoor_when_raining():
    rainy = dict.fromkeys(DAYS, "rain")
    plans = rule_based_plan(DAYS, rainy, PLACES, 1)
    assert not plans[0].activities[0].outdoor
    names = [a.name for p in plans for a in p.activities]
    assert len(names) == len(set(names))  # nothing repeated across days


def test_prompt_lists_days_weather_and_matches():
    prompt = build_prompt(DAYS[:1], {DAYS[0]: "rain"}, PLACES, ["beaches"])
    assert "Day 1: 2027-01-10, rain" in prompt
    assert "- Baga Beach | Calangute | beach | outdoor | ₹0 | [match]" in prompt


async def test_agent_uses_model_draft(mcp_tools):
    llm = FakeLLM(draft(["Baga Beach"], ["Fort Aguada"], ["Se Cathedral"], ["Palolem Beach"]))
    out = await itinerary_agent(state_for(GOA), runtime(mcp_tools, llm))
    assert [d.activities[0].name for d in out["days"]] == [
        "Baga Beach",
        "Fort Aguada",
        "Se Cathedral",
        "Palolem Beach",
    ]
    assert "exactly 4 days" in llm.messages[0][1]


async def test_agent_falls_back_when_model_fails(mcp_tools):
    out = await itinerary_agent(state_for(GOA), runtime(mcp_tools, FakeLLM(error=ValueError("bad json"))))
    assert len(out["days"]) == 4 and all(d.activities for d in out["days"])
    assert out["warnings"] == ["Itinerary agent: model failed (ValueError), used rules"]


async def test_agent_survives_place_search_failure():
    tools = FakeTools(errors={"search_places": "down"})
    out = await itinerary_agent(state_for(GOA), runtime(tools, FakeLLM()))
    assert out == {"days": [], "warnings": ["Itinerary agent: search_places: down"]}

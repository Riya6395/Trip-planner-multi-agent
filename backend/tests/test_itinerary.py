from datetime import date, timedelta

import pytest

from app.agents.itinerary import (
    DraftDay,
    ItineraryDraft,
    build_prompt,
    fix_rain,
    ground,
    itinerary_agent,
    per_day_limit,
    rule_based_plan,
    trim_to_budget,
)
from app.models import DayPlan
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


def test_grounding_accepts_names_copied_with_the_rest_of_the_list_row():
    d = draft(
        ["Baga Beach | Calangute", "Fort Aguada | Candolim | fort | outdoor | ₹0"],
        ["Hidden Cove | Goa"],
        [],
        [],
    )
    plans, warnings = ground(d, DAYS, SUNNY, PLACES, travellers=1)
    assert [a.name for a in plans[0].activities] == ["Baga Beach", "Fort Aguada"]
    assert (
        "Itinerary agent: dropped 'Hidden Cove | Goa' (not in place search results)" in warnings
    )  # still grounded


def test_grounding_removes_repeats_and_caps_per_day():
    many = [p.name for p in PLACES[:6]]
    plans, _ = ground(draft(many, [many[0]], [], []), DAYS, SUNNY, PLACES, 1)
    assert len(plans[0].activities) == 3  # 12 places over 4 days → at most 3 a day
    assert many[0] not in [a.name for a in plans[1].activities]  # repeat replaced by rules


def test_missing_days_are_filled_by_rules():
    plans, warnings = ground(draft(["Baga Beach"]), DAYS, SUNNY, PLACES, 1)
    assert len(plans) == 4 and all(p.activities for p in plans)
    assert sum("filled by rules" in w for w in warnings) == 3


def test_grounding_leaves_rain_check_to_critic():
    weather = {**SUNNY, DAYS[0]: "rain"}
    plans, warnings = ground(
        draft(["Baga Beach"], ["Se Cathedral"], ["Fort Aguada"], ["Palolem Beach"]), DAYS, weather, PLACES, 1
    )
    assert plans[0].weather == "rain" and plans[0].activities[0].outdoor
    assert warnings == []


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


# --- critic feedback (phase 4) ---


PAID = [p for p in PLACES if p.name in ("Dudhsagar Falls Jeep Safari", "Goan Cooking Class")]


def plans_with(*days_places, weather="sunny"):
    return [_plan(d, ps, weather) for d, ps in zip(DAYS, days_places, strict=False)]


def _plan(d, ps, weather):
    return DayPlan(date=d, weather=weather, activities=list(ps), cost_inr=sum(p.cost_inr for p in ps))


def test_trim_swaps_priciest_paid_place_for_free_one():
    plans, warnings = trim_to_budget(plans_with(PAID[:1], PAID[1:]), PLACES, cap_inr=2500, travellers=1)
    names = [a.name for p in plans for a in p.activities]
    assert "Dudhsagar Falls Jeep Safari" not in names and "Goan Cooking Class" in names
    assert sum(p.cost_inr for p in plans) <= 2500
    assert warnings[0].startswith("Itinerary agent: swapped 'Dudhsagar Falls Jeep Safari' for free")


def test_trim_drops_when_no_free_place_is_left():
    plans, warnings = trim_to_budget(plans_with(PAID), PAID, cap_inr=0, travellers=1)
    assert plans[0].activities == [] and plans[0].cost_inr == 0
    assert len(warnings) == 2 and all("dropped" in w for w in warnings)


def test_trim_keeps_rainy_days_indoor():
    plans, _ = trim_to_budget(plans_with(PAID[:1], weather="rain"), PLACES, cap_inr=0, travellers=1)
    assert plans[0].activities and not plans[0].activities[0].outdoor


def test_trim_does_nothing_when_already_under_cap():
    original = plans_with(PAID)
    assert trim_to_budget(original, PLACES, cap_inr=10**6, travellers=1) == (original, [])


def test_prompt_includes_reviewer_feedback_and_cap():
    prompt = build_prompt(DAYS[:1], SUNNY, PLACES, [], ["2027-01-10: 'Baga Beach' is outdoor"], 4000)
    assert "A reviewer rejected your last plan. Fix these problems:" in prompt
    assert "- 2027-01-10: 'Baga Beach' is outdoor" in prompt and "under ₹4,000" in prompt
    assert "reviewer" not in build_prompt(DAYS[:1], SUNNY, PLACES, [])


async def test_agent_applies_activity_cap_from_critic(mcp_tools):
    state = state_for(GOA)
    state["allocation"]["activities"] = 0
    llm = FakeLLM(draft(["Dudhsagar Falls Jeep Safari"], ["Goan Cooking Class"], [], []))
    out = await itinerary_agent(state, runtime(mcp_tools, llm))
    assert sum(d.cost_inr for d in out["days"]) == 0
    assert "under ₹0" in llm.messages[1][1]


# --- spreading and rain repair ---


@pytest.mark.parametrize(
    ("places", "days", "expected"), [(12, 5, 2), (12, 4, 3), (12, 2, 4), (3, 5, 1), (0, 3, 1)]
)
def test_per_day_limit_spreads_places_over_days(places, days, expected):
    assert per_day_limit(places, days, most=4) == expected


def test_five_day_trip_has_no_empty_day():
    days = [DAYS[0] + timedelta(days=i) for i in range(5)]
    greedy = draft(*[[p.name for p in PLACES[i * 3 : i * 3 + 3]] for i in range(5)])  # 3 a day uses up 12
    plans, _ = ground(greedy, days, dict.fromkeys(days, "sunny"), PLACES, 1)
    assert all(p.activities for p in plans)


BEACH = next(p for p in PLACES if p.name == "Baga Beach")
FORT = next(p for p in PLACES if p.name == "Fort Aguada")


def test_fix_rain_swaps_outdoor_for_unused_indoor():
    plans, warnings = fix_rain(plans_with([BEACH], weather="rain"), PLACES, travellers=1)
    assert not plans[0].activities[0].outdoor
    assert warnings[0].startswith("Itinerary agent: moved 2027-01-10 from outdoor 'Baga Beach' to indoor")


def test_fix_rain_drops_outdoor_when_no_indoor_left_but_keeps_one_activity():
    only_outdoor = [BEACH, FORT]
    plans, warnings = fix_rain(plans_with(only_outdoor, weather="rain"), only_outdoor, travellers=1)
    assert len(plans[0].activities) == 1  # never leaves the day empty
    assert "dropped outdoor 'Baga Beach'" in warnings[0]


def test_fix_rain_leaves_dry_days_alone():
    original = plans_with([BEACH, FORT])
    assert fix_rain(original, PLACES, travellers=1) == (original, [])


async def test_agent_repairs_rain_only_on_a_revision(mcp_tools):
    monsoon = GOA.model_copy(update={"start_date": date(2027, 7, 1), "end_date": date(2027, 7, 4)})
    outdoor = draft(["Baga Beach"], ["Fort Aguada"], ["Palolem Beach"], ["Anjuna Flea Market"])
    first = await itinerary_agent(state_for(monsoon), runtime(mcp_tools, FakeLLM(outdoor)))
    assert any(a.outdoor for d in first["days"] for a in d.activities)  # first pass: raw model plan

    revision = state_for(monsoon, feedback={"itinerary": ["rain problems"]})
    out = await itinerary_agent(revision, runtime(mcp_tools, FakeLLM(outdoor)))
    assert not any(a.outdoor for d in out["days"] if d.weather == "rain" for a in d.activities)

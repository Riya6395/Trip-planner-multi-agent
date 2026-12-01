from datetime import date, datetime

import pytest

from app.agents.budget import budget_agent, summarise
from app.models import DayPlan, FlightOption, HotelChoice, HotelOption
from tests.conftest import GOA, state_for

pytestmark = pytest.mark.anyio


def test_within_budget():
    s = summarise(100000, flights_inr=30000, hotel_inr=20000, activities_inr=5000, food_inr=12000)
    assert s.total_inr == 67000 and s.remaining_inr == 33000 and s.within_budget and s.suggestion is None


def test_over_budget_names_biggest_cost():
    s = summarise(50000, flights_inr=10000, hotel_inr=40000, activities_inr=2000, food_inr=5000)
    assert not s.within_budget and s.remaining_inr == -7000
    assert s.suggestion == "Over budget by ₹7,000: the hotel is the biggest cost; pick a cheaper hotel."


def test_exactly_on_budget_is_within():
    assert summarise(1000, 1000, 0, 0, 0).within_budget


def full_state(**overrides):
    t = datetime(2027, 1, 10)
    f = FlightOption(
        airline="X",
        flight_no="X1",
        origin="A",
        destination="B",
        depart=t,
        arrive=t,
        stops=0,
        price_inr=4000,
        source="t",
    )
    h = HotelChoice(
        hotel=HotelOption(name="H", area="A", rating=4, price_per_night_inr=5000, source="t"),
        nights=3,
        rooms=1,
        total_inr=15000,
    )
    day = DayPlan(date=date(2027, 1, 10), weather="sunny", activities=[], cost_inr=1000)
    state = state_for(overrides.pop("request", GOA), outbound=f, inbound=f, hotel=h, days=[day, day])
    return {**state, **overrides}


async def test_agent_adds_up_every_part():
    out = await budget_agent(full_state(), None)
    b = out["budget"]
    assert (b.flights_inr, b.hotel_inr, b.activities_inr) == (16000, 15000, 2000)
    assert b.food_inr == 1500 * 4 * 2  # Goa food/day × 4 days × 2 travellers
    assert b.total_inr == 45000 and out["warnings"] == []


async def test_agent_warns_about_missing_parts():
    out = await budget_agent(full_state(outbound=None, hotel=None), None)
    assert out["warnings"] == [
        "Budget agent: total excludes missing flights",
        "Budget agent: total excludes the hotel (none chosen)",
    ]


async def test_agent_leaves_over_budget_to_the_critic():
    small = GOA.model_copy(update={"budget_inr": 20000})
    out = await budget_agent(full_state(request=small), None)
    assert not out["budget"].within_budget and out["budget"].suggestion.startswith("Over budget")
    assert out["warnings"] == []  # the critic reports it (and tries to fix it)

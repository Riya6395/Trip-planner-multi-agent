from datetime import date

import pytest

from app.agents.hotel import hotel_agent, pick_hotel, rooms_needed
from app.models import HotelOption
from tests.conftest import GOA, runtime, state_for
from tests.fakes import FakeTools

pytestmark = pytest.mark.anyio


def hotel(name, rating, price):
    return HotelOption(name=name, area="X", rating=rating, price_per_night_inr=price, source="test")


@pytest.mark.parametrize(("travellers", "rooms"), [(1, 1), (2, 1), (3, 2), (4, 2), (5, 3)])
def test_rooms_needed(travellers, rooms):
    assert rooms_needed(travellers) == rooms


def test_best_rated_within_budget():
    choice, warning = pick_hotel(
        [hotel("lux", 4.9, 9000), hotel("good", 4.5, 3000), hotel("ok", 4.0, 1000)],
        nights=3,
        rooms=1,
        max_total_inr=10000,
    )
    assert choice.hotel.name == "good" and choice.total_inr == 9000 and warning is None


def test_cheaper_wins_a_rating_tie():
    choice, _ = pick_hotel([hotel("a", 4.5, 3000), hotel("b", 4.5, 2000)], 1, 1, 10000)
    assert choice.hotel.name == "b"


def test_cheapest_with_warning_when_nothing_fits():
    choice, warning = pick_hotel(
        [hotel("a", 4.5, 5000), hotel("b", 4.0, 4000)], nights=2, rooms=2, max_total_inr=1000
    )
    assert choice.hotel.name == "b" and choice.total_inr == 16000 and "over the ₹1,000" in warning


def test_no_hotels():
    assert pick_hotel([], 1, 1, 1000) == (None, "no hotels found")


async def test_agent_picks_hotel_for_trip(mcp_tools):
    out = await hotel_agent(state_for(GOA), runtime(mcp_tools))
    assert out["hotel"].nights == 3 and out["hotel"].rooms == 1
    assert out["hotel"].total_inr <= 35000 and out["warnings"] == []
    assert len(out["hotel_options"]) == 5  # all offered to the user at approval


async def test_day_trip_needs_no_hotel():
    tools = FakeTools()
    req = GOA.model_copy(update={"end_date": date(2027, 1, 10)})
    assert await hotel_agent(state_for(req), runtime(tools)) == {"hotel": None}
    assert tools.calls == []


async def test_agent_survives_tool_failure():
    out = await hotel_agent(state_for(GOA), runtime(FakeTools(errors={"search_hotels": "down"})))
    assert out == {"hotel": None, "warnings": ["Hotel agent: search_hotels: down"]}

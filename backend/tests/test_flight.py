from datetime import datetime

import pytest

from app.agents.flight import flight_agent, pick_flight
from app.models import FlightOption
from tests.conftest import GOA, runtime, state_for
from tests.fakes import FakeTools

pytestmark = pytest.mark.anyio


def flight(no, price, stops=0):
    t = datetime(2027, 1, 10, 6)
    return FlightOption(
        airline="X",
        flight_no=no,
        origin="A",
        destination="B",
        depart=t,
        arrive=t,
        stops=stops,
        price_inr=price,
        source="test",
    )


def test_prefers_non_stop_within_budget_even_if_pricier():
    choice, warning = pick_flight([flight("cheap-1stop", 3000, 1), flight("nonstop", 4500)], 2, 10000)
    assert choice.flight_no == "nonstop" and warning is None


def test_cheapest_with_warning_when_nothing_fits():
    choice, warning = pick_flight([flight("a", 9000), flight("b", 7000)], 2, 10000)
    assert choice.flight_no == "b"
    assert warning == "cheapest flight b costs ₹14,000, over the ₹10,000 flight budget"


def test_budget_limit_is_inclusive():
    choice, warning = pick_flight([flight("exact", 5000)], 2, 10000)
    assert choice.flight_no == "exact" and warning is None


def test_no_options():
    assert pick_flight([], 1, 10000) == (None, "no flights found")


async def test_agent_books_both_legs(mcp_tools):
    out = await flight_agent(state_for(GOA), runtime(mcp_tools))
    assert out["outbound"].origin == "Hyderabad" and out["outbound"].destination == "Goa"
    assert out["inbound"].origin == "Goa" and out["inbound"].depart.date() == GOA.end_date
    assert out["outbound"].stops == 0 and out["warnings"] == []


async def test_agent_warns_on_tiny_budget(mcp_tools):
    out = await flight_agent(state_for(GOA.model_copy(update={"budget_inr": 5000})), runtime(mcp_tools))
    assert out["outbound"].price_inr == 3300  # cheapest
    assert len(out["warnings"]) == 2 and "over the" in out["warnings"][0]


async def test_agent_survives_tool_failure():
    out = await flight_agent(state_for(GOA), runtime(FakeTools(errors={"search_flights": "timeout"})))
    assert out["outbound"] is None and out["inbound"] is None
    assert out["warnings"][0] == "Flight agent (outbound): search_flights: timeout"


async def test_agent_offers_all_options_for_approval(mcp_tools):
    out = await flight_agent(state_for(GOA), runtime(mcp_tools))
    assert len(out["outbound_options"]) == 4 and len(out["inbound_options"]) == 4
    assert out["outbound"] in out["outbound_options"]

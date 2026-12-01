import pytest
from langgraph.graph import END

from app.agents.supervisor import SPECIALISTS, route_after_supervisor, supervisor_agent
from app.models import TripRequest
from tests.conftest import GOA, runtime
from tests.fakes import FakeTools

pytestmark = pytest.mark.anyio


async def test_splits_budget_and_confirms_city(mcp_tools):
    out = await supervisor_agent({"request": GOA}, runtime(mcp_tools))
    assert out["city"].city == "Goa"
    assert out["allocation"] == {"flights": 40000, "hotel": 35000, "daily": 25000}
    assert sum(out["allocation"].values()) <= GOA.budget_inr


async def test_unsupported_destination_stops_with_warning(mcp_tools):
    req = GOA.model_copy(update={"destination": "Atlantis"})
    out = await supervisor_agent({"request": req}, runtime(mcp_tools))
    assert "city" not in out and "Mock data covers" in out["warnings"][0]
    assert route_after_supervisor(out) == END


async def test_incomplete_request_is_rejected_without_tool_calls():
    tools = FakeTools()
    out = await supervisor_agent({"request": TripRequest(destination="Goa")}, runtime(tools))
    assert out["warnings"] == ["Supervisor: request is missing start_date, end_date, budget_inr"]
    assert tools.calls == []


async def test_tool_server_down_is_reported():
    out = await supervisor_agent(
        {"request": GOA}, runtime(FakeTools(errors={"get_city_info": "unreachable"}))
    )
    assert "unreachable" in out["warnings"][0]


def test_routes_to_all_specialists_when_ok():
    assert route_after_supervisor({"city": object()}) == SPECIALISTS == ["flight", "hotel", "weather"]

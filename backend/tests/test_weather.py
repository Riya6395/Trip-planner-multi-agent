from datetime import date

import pytest

from app.agents.weather import weather_agent
from tests.conftest import GOA, runtime, state_for
from tests.fakes import FakeTools

pytestmark = pytest.mark.anyio


async def test_dry_season_has_no_warnings(mcp_tools):
    out = await weather_agent(state_for(GOA), runtime(mcp_tools))
    assert len(out["weather"]) == 4 and out["warnings"] == []


async def test_rainy_days_are_flagged(mcp_tools):
    monsoon = GOA.model_copy(update={"start_date": date(2027, 7, 1), "end_date": date(2027, 7, 4)})
    out = await weather_agent(state_for(monsoon), runtime(mcp_tools))
    rainy = [d.date.isoformat() for d in out["weather"] if d.condition == "rain"]
    assert rainy and out["warnings"] == [f"Weather agent: rain expected on {', '.join(rainy)}"]


async def test_sends_trip_dates_to_tool():
    tools = FakeTools(results={"get_weather": {"days": []}})
    await weather_agent(state_for(GOA), runtime(tools))
    assert tools.calls == [("get_weather", {"city": "Goa", "start": "2027-01-10", "end": "2027-01-13"})]


async def test_survives_tool_failure():
    out = await weather_agent(state_for(GOA), runtime(FakeTools(errors={"get_weather": "down"})))
    assert out == {"weather": [], "warnings": ["Weather agent: get_weather: down"]}

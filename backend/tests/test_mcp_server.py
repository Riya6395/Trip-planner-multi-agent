import pytest

from app.tools.mcp_server import TOOLS

pytestmark = pytest.mark.anyio

EXPECTED = {"get_city_info", "search_flights", "search_hotels", "get_weather", "search_places"}


async def test_lists_all_travel_tools_with_descriptions(mcp_tools):
    listed = (await mcp_tools.client.list_tools()).tools
    assert {t.name for t in listed} == EXPECTED == {f.__name__ for f in TOOLS}
    assert all(t.description for t in listed)  # the agent-facing docs come from docstrings


async def test_tools_have_input_schemas(mcp_tools):
    tools = {t.name: t for t in (await mcp_tools.client.list_tools()).tools}
    assert set(tools["search_flights"].input_schema["required"]) == {"origin", "destination", "date"}


async def test_returns_structured_content(mcp_tools):
    result = await mcp_tools.client.call_tool("get_city_info", {"city": "Paris"})
    assert not result.is_error
    assert result.structured_content["currency"] == "EUR"


async def test_input_errors_reach_the_caller_with_message(mcp_tools):
    result = await mcp_tools.client.call_tool("get_city_info", {"city": "Atlantis"})
    assert result.is_error and "Mock data covers" in result.content[0].text


async def test_unexpected_errors_are_hidden(mcp_tools, monkeypatch):
    from app.tools import travel

    def boom(city):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(travel, "_city", boom)
    result = await mcp_tools.client.call_tool("get_city_info", {"city": "Paris"})
    assert result.is_error and "secret" not in result.content[0].text


# --- mock vs real data source (phase 9) ---


def test_mock_source_uses_mock_tools(monkeypatch):
    from app.config import settings
    from app.tools import travel
    from app.tools.mcp_server import implementation

    monkeypatch.setattr(settings, "data_source", "mock")
    assert implementation("get_weather") is travel.get_weather


def test_real_source_swaps_only_weather_and_places(monkeypatch):
    from app.config import settings
    from app.tools import real, travel
    from app.tools.mcp_server import implementation

    monkeypatch.setattr(settings, "data_source", "real")
    assert implementation("get_weather") is real.get_weather
    assert implementation("search_places") is real.search_places
    assert implementation("search_flights") is travel.search_flights  # no free flight API

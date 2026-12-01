"""Weather agent over A2A: real protocol round trips against the service, in-process over HTTP."""

import logging

import httpx
import pytest

from app.a2a_services.client import A2AError, ask_weather_agent
from app.a2a_services.weather import create_app
from app.agents.weather import weather_agent
from app.config import settings
from tests.conftest import GOA, runtime, state_for
from tests.fakes import FakeTools

pytestmark = pytest.mark.anyio
URL = "http://weather.test"


@pytest.fixture
async def http():
    logging.getLogger("a2a").setLevel(logging.CRITICAL)  # expected error paths log tracebacks
    transport = httpx.ASGITransport(app=create_app(URL))
    async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
        yield client


async def test_agent_card_describes_the_skill(http):
    card = (await http.get("/.well-known/agent-card.json")).json()
    assert card["name"] == "Weather agent"
    assert card["supportedInterfaces"][0] == {
        "url": URL,
        "protocolBinding": "JSONRPC",
        "protocolVersion": "1.0",
    }
    assert card["skills"][0]["id"] == "daily_weather"


async def test_round_trip_returns_daily_weather(http):
    out = await ask_weather_agent(URL, "Goa", "2027-01-10", "2027-01-11", http=http)
    assert [d["date"] for d in out["days"]] == ["2027-01-10", "2027-01-11"]
    assert {d["condition"] for d in out["days"]} <= {"sunny", "cloudy", "rain"}


@pytest.mark.parametrize(
    ("city", "start", "message"),
    [("Atlantis", "2027-01-10", "No data for 'Atlantis'"), ("Goa", "soon", "Invalid isoformat string")],
)
async def test_bad_requests_come_back_as_errors(http, city, start, message):
    with pytest.raises(A2AError, match=message):
        await ask_weather_agent(URL, city, start, "2027-01-11", http=http)


async def test_unreachable_agent_is_a_clear_error():
    def refuse(request):
        raise httpx.ConnectError("refused")

    async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as http:
        with pytest.raises(A2AError, match="weather agent unreachable"):
            await ask_weather_agent("http://nowhere.test", "Goa", "2027-01-10", "2027-01-11", http=http)


async def test_graph_weather_agent_uses_a2a_when_configured(http, monkeypatch):
    from app.agents import weather as weather_module

    async def via_test_client(url, **args):
        return await ask_weather_agent(url, **args, http=http)

    monkeypatch.setattr(settings, "weather_agent_url", URL)
    monkeypatch.setattr(weather_module, "ask_weather_agent", via_test_client)
    tools = FakeTools()  # must not be used
    out = await weather_agent(state_for(GOA), runtime(tools))
    assert len(out["weather"]) == 4 and tools.calls == []


async def test_graph_weather_agent_reports_a2a_failure(monkeypatch):
    from app.agents import weather as weather_module

    async def down(url, **args):
        raise A2AError("weather agent unreachable (ConnectError)")

    monkeypatch.setattr(settings, "weather_agent_url", URL)
    monkeypatch.setattr(weather_module, "ask_weather_agent", down)
    out = await weather_agent(state_for(GOA), runtime(FakeTools()))
    assert out == {"weather": [], "warnings": ["Weather agent: weather agent unreachable (ConnectError)"]}

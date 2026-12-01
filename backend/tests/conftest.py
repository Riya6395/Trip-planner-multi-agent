from datetime import date
from types import SimpleNamespace

import pytest

from app.graph.state import Deps
from app.models import TripRequest
from app.tools import travel
from app.tools.client import open_tools
from app.tools.mcp_server import server


@pytest.fixture(autouse=True)
def offline_settings(monkeypatch):
    """Tests never depend on the developer's .env: fixed mock data, local tools, no live APIs."""
    from app.config import settings

    monkeypatch.setattr(settings, "data_source", "mock")
    monkeypatch.setattr(settings, "weather_agent_url", None)
    monkeypatch.setattr(settings, "openweather_api_key", None)
    monkeypatch.setattr(settings, "langfuse_public_key", None)
    monkeypatch.setattr(settings, "langfuse_secret_key", None)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def mcp_tools():
    """Real MCP client talking to the real travel server, in-process (no subprocess)."""
    async with open_tools(server) as tools:
        yield tools


GOA = TripRequest(
    destination="Goa",
    start_date=date(2027, 1, 10),
    end_date=date(2027, 1, 13),
    travellers=2,
    budget_inr=100000,
    interests=["beaches", "history"],
)


def state_for(request: TripRequest = GOA, **extra) -> dict:
    """State as the supervisor leaves it, so a specialist agent can run on its own."""
    city = travel.get_city_info(request.destination)
    allocation = {
        "flights": int(request.budget_inr * 0.4),
        "hotel": int(request.budget_inr * 0.35),
        "daily": int(request.budget_inr * 0.25),
    }
    return {"request": request, "city": city, "allocation": allocation, "warnings": [], **extra}


def runtime(tools=None, llm=None):
    return SimpleNamespace(context=Deps(tools=tools, llm=llm))

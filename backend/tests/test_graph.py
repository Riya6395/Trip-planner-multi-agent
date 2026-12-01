from datetime import date

import pytest

from app.agents.itinerary import DraftDay, ItineraryDraft
from app.graph.build import graph, run_plan
from tests.conftest import GOA
from tests.fakes import FakeLLM, FakeTools

pytestmark = pytest.mark.anyio

DRAFT = ItineraryDraft(
    days=[
        DraftDay(places=["Baga Beach"]),
        DraftDay(places=["Fort Aguada"]),
        DraftDay(places=["Se Cathedral"]),
        DraftDay(places=["Palolem Beach"]),
    ]
)


def test_graph_shape():
    g = graph.get_graph()
    assert set(g.nodes) == {
        "__start__",
        "supervisor",
        "flight",
        "hotel",
        "weather",
        "itinerary",
        "budget",
        "__end__",
    }
    edges = {(e.source, e.target) for e in g.edges}
    assert {("flight", "itinerary"), ("hotel", "itinerary"), ("weather", "itinerary")} <= edges


async def test_full_plan_over_mcp(mcp_tools):
    plan = await run_plan(GOA, mcp_tools, FakeLLM(DRAFT))
    assert plan.outbound and plan.inbound and plan.hotel
    assert len(plan.weather) == 4 and len(plan.days) == 4
    assert plan.budget.within_budget and plan.budget.total_inr <= GOA.budget_inr
    assert plan.warnings == []


async def test_unsupported_city_stops_after_supervisor():
    tools = FakeTools(errors={"get_city_info": "No data for 'Atlantis'"})
    plan = await run_plan(GOA.model_copy(update={"destination": "Atlantis"}), tools, FakeLLM())
    assert [name for name, _ in tools.calls] == ["get_city_info"]
    assert plan.days == [] and plan.budget is None and "Atlantis" in plan.warnings[0]


async def test_model_failure_still_gives_full_plan(mcp_tools):
    plan = await run_plan(GOA, mcp_tools, FakeLLM(error=ConnectionError("ollama down")))
    assert len(plan.days) == 4 and plan.budget is not None
    assert plan.warnings == ["Itinerary agent: model failed (ConnectionError), used rules"]


async def test_warnings_from_parallel_agents_are_all_kept(mcp_tools):
    monsoon_poor = GOA.model_copy(
        update={"start_date": date(2027, 7, 1), "end_date": date(2027, 7, 4), "budget_inr": 5000}
    )
    plan = await run_plan(monsoon_poor, mcp_tools, FakeLLM(DRAFT))
    sources = {w.split(":")[0].split(" (")[0] for w in plan.warnings}
    assert {"Flight agent", "Hotel agent", "Weather agent", "Budget agent"} <= sources

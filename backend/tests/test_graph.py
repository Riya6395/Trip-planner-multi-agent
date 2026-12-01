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
        "approval",
        "itinerary",
        "budget",
        "critic",
        "revise_flight",
        "revise_hotel",
        "revise_itinerary",
        "__end__",
    }
    edges = {(e.source, e.target) for e in g.edges}
    assert {
        ("flight", "approval"),
        ("hotel", "approval"),
        ("weather", "approval"),
        ("approval", "itinerary"),
    } <= edges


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
    assert {"Flight agent", "Hotel agent", "Weather agent"} <= sources
    assert len(plan.warnings) == len(set(plan.warnings))  # repeats from revision rounds removed
    assert not plan.review.passed and "over budget" in plan.review.issues[0]


# --- critic loop ---

INDOOR = ItineraryDraft(
    days=[
        DraftDay(places=["Basilica of Bom Jesus"]),
        DraftDay(places=["Se Cathedral"]),
        DraftDay(places=["Goa State Museum"]),
        DraftDay(places=["Mangueshi Temple"]),
    ]
)
EXPENSIVE = ItineraryDraft(
    days=[
        DraftDay(places=["Dudhsagar Falls Jeep Safari"]),
        DraftDay(places=["Goan Cooking Class"]),
        DraftDay(places=["Spice Plantation Tour"]),
        DraftDay(places=["Baga Beach"]),
    ]
)


async def test_clean_plan_passes_first_time(mcp_tools):
    plan = await run_plan(GOA, mcp_tools, FakeLLM(DRAFT))
    assert plan.review.passed and plan.review.rounds == 0 and plan.review.history == []


async def test_rainy_outdoor_plan_is_fixed_by_code_without_a_critic_round(mcp_tools):
    monsoon = GOA.model_copy(
        update={"start_date": date(2027, 7, 1), "end_date": date(2027, 7, 4), "budget_inr": 200000}
    )
    llm = FakeLLM(DRAFT)  # the model's draft is all outdoor
    plan = await run_plan(monsoon, mcp_tools, llm)
    assert plan.review.passed and plan.review.rounds == 0 and len(llm.calls) == 1
    assert not any(a.outdoor for d in plan.days if d.weather == "rain" for a in d.activities)
    assert any("to indoor" in w for w in plan.warnings)


async def test_activity_overspend_sends_itinerary_back_with_feedback(mcp_tools, monkeypatch):
    from app.agents import critic

    monkeypatch.setattr(critic, "MAX_ROUNDS", 3)  # flights and hotel get cut first; activities third
    tight = GOA.model_copy(update={"budget_inr": 35000})
    llm = FakeLLM([EXPENSIVE, EXPENSIVE])
    plan = await run_plan(tight, mcp_tools, llm)
    assert any("itinerary agent" in h for h in plan.review.history)
    revision_prompt = llm.calls[-1][1][1]
    assert "A reviewer rejected your last plan" in revision_prompt and "under ₹" in revision_prompt


async def test_over_budget_is_cut_by_biggest_costs_in_turn(mcp_tools):
    plan = await run_plan(GOA.model_copy(update={"budget_inr": 50000}), mcp_tools, FakeLLM(EXPENSIVE))
    assert plan.review.passed and plan.review.rounds == 2
    assert [h.split(":")[0] for h in plan.review.history] == ["Round 1", "Round 2"]
    assert "flight agent" in plan.review.history[0] and "hotel agent" in plan.review.history[1]
    assert plan.budget.within_budget


async def test_stops_after_max_rounds_and_reports_what_is_left(mcp_tools):
    paris = GOA.model_copy(update={"destination": "Paris", "travellers": 1, "budget_inr": 90000})
    plan = await run_plan(paris, mcp_tools, FakeLLM(DRAFT))
    assert plan.review.rounds == 2 and not plan.review.passed
    assert any("over budget" in i for i in plan.review.issues)

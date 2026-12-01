import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents.approval import apply_decision, approval_node, approval_request
from app.agents.hotel import pick_hotel
from app.graph.build import SERDE, build_graph, plan_from_state
from app.graph.state import Deps
from app.tools import travel
from tests.conftest import GOA, state_for
from tests.fakes import FakeLLM
from tests.test_graph import DRAFT

pytestmark = pytest.mark.anyio

HOTELS = travel.search_hotels("Goa", GOA.start_date, GOA.end_date).hotels


def paused_state():
    choice, _ = pick_hotel(HOTELS, nights=3, rooms=1, max_total_inr=35000)
    return state_for(GOA, hotel=choice, hotel_options=HOTELS, interactive=True)


def test_request_is_json_safe_and_lists_options():
    req = approval_request(paused_state())
    assert req["hotel"]["hotel"]["name"] == "Panjim Inn Heritage"
    assert len(req["hotel_options"]) == 5 and req["hotel_options"][0]["name"] == "Taj Fort Aguada Resort"
    assert req["outbound"] is None and req["weather"] == []


def test_approve_keeps_agent_choice():
    assert apply_decision(paused_state(), {"approve": True}) == {
        "history": ["You approved the flights and hotel"]
    }


def test_choosing_another_hotel_reprices_and_protects_it():
    out = apply_decision(paused_state(), {"hotel": "Taj Fort Aguada Resort"})
    assert out["hotel"].hotel.name == "Taj Fort Aguada Resort"
    assert out["hotel"].total_inr == 18500 * 3 and out["hotel"].nights == 3
    assert out["cost_cut"] == ["hotel"]  # the critic will not swap the user's hotel to save money


def test_unknown_hotel_is_ignored_with_warning():
    out = apply_decision(paused_state(), {"hotel": "Hotel California"})
    assert "hotel" not in out and "not one of the offered hotels" in out["warnings"][0]


def test_node_does_nothing_when_not_interactive():
    assert approval_node({**paused_state(), "interactive": False}) == {}


async def test_graph_pauses_and_resumes_with_users_hotel(mcp_tools):
    graph = build_graph(checkpointer=InMemorySaver(serde=SERDE))
    config = {"configurable": {"thread_id": "t1"}}
    deps = Deps(tools=mcp_tools, llm=FakeLLM(DRAFT))
    await graph.ainvoke({"request": GOA, "warnings": [], "interactive": True}, config, context=deps)
    snap = await graph.aget_state(config)
    assert snap.next == ("approval",) and snap.interrupts  # paused before the itinerary
    assert "days" not in snap.values

    await graph.ainvoke(Command(resume={"hotel": "Taj Fort Aguada Resort"}), config, context=deps)
    plan = plan_from_state((await graph.aget_state(config)).values)
    assert plan.hotel.hotel.name == "Taj Fort Aguada Resort"
    assert len(plan.days) == 4 and "You chose Taj Fort Aguada Resort" in plan.review.history
    assert "revise_hotel" not in " ".join(plan.review.history)  # the user's hotel was kept

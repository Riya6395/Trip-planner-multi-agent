"""The trip-planning graph.

supervisor → (flight | hotel | weather in parallel) → approval → itinerary → budget → critic
critic → revise_<agent> → budget → critic   (at most MAX_ROUNDS times), else END

approval pauses for the user only when state["interactive"] is set (needs a checkpointer).
"""

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app import models
from app.agents.approval import approval_node
from app.agents.budget import budget_agent
from app.agents.critic import FIXERS, critic_agent, route_after_critic
from app.agents.flight import flight_agent
from app.agents.hotel import hotel_agent
from app.agents.itinerary import itinerary_agent
from app.agents.supervisor import SPECIALISTS, route_after_supervisor, supervisor_agent
from app.agents.weather import weather_agent
from app.graph.state import Deps, PlanState, Tools
from app.graph.tracking import tracked
from app.guardrails.output import guard
from app.models import TripPlan, TripRequest
from app.observability import tracing_callbacks, track_usage

# Checkpoints may only load our own plan models back (explicit allow-list, no arbitrary classes).
SERDE = JsonPlusSerializer(
    allowed_msgpack_modules=[
        ("app.models", name)
        for name, obj in vars(models).items()
        if isinstance(obj, type) and issubclass(obj, BaseModel) and obj.__module__ == "app.models"
    ]
)

AGENTS = {"flight": flight_agent, "hotel": hotel_agent, "itinerary": itinerary_agent}


def build_graph(checkpointer=None):
    g = StateGraph(PlanState, context_schema=Deps)
    nodes = {
        "supervisor": supervisor_agent,
        "flight": flight_agent,
        "hotel": hotel_agent,
        "weather": weather_agent,
        "approval": approval_node,
        "itinerary": itinerary_agent,
        "budget": budget_agent,
        "critic": critic_agent,
        **{f"revise_{name}": AGENTS[name] for name in FIXERS},
    }
    for name, fn in nodes.items():
        g.add_node(name, tracked(name, fn))  # every step is logged with its status (see tracking.py)
    # Separate nodes for revisions: the first-pass join (all three specialists → itinerary)
    # must not fire again when only one agent re-runs.
    for name in FIXERS:
        g.add_edge(f"revise_{name}", "budget")

    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", route_after_supervisor, [*SPECIALISTS, END])
    g.add_edge(SPECIALISTS, "approval")  # waits for all three
    g.add_edge("approval", "itinerary")
    g.add_edge("itinerary", "budget")
    g.add_edge("budget", "critic")
    g.add_conditional_edges("critic", route_after_critic, [*(f"revise_{n}" for n in FIXERS), END])
    return g.compile(checkpointer=checkpointer)


graph = build_graph()  # one-shot planning (no pause); the API builds a checkpointed one for approvals


async def run_plan(request: TripRequest, tools: Tools, llm: BaseChatModel) -> TripPlan:
    with track_usage() as usage:
        state = await graph.ainvoke(
            {"request": request, "warnings": []},
            {"callbacks": tracing_callbacks(), "run_name": "plan_trip"},
            context=Deps(tools=tools, llm=llm),
        )
    return plan_from_state(state).model_copy(update={"usage": usage})


def plan_from_state(state: dict) -> TripPlan:
    state = {**state, "warnings": list(dict.fromkeys(state.get("warnings", [])))}  # re-runs can repeat one
    return guard(TripPlan(**{k: v for k, v in state.items() if k in TripPlan.model_fields}))

"""The trip-planning graph.

supervisor → (flight | hotel | weather in parallel) → itinerary → budget → critic
critic → revise_<agent> → budget → critic   (at most MAX_ROUNDS times), else END
"""

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from app.agents.budget import budget_agent
from app.agents.critic import FIXERS, critic_agent, route_after_critic
from app.agents.flight import flight_agent
from app.agents.hotel import hotel_agent
from app.agents.itinerary import itinerary_agent
from app.agents.supervisor import SPECIALISTS, route_after_supervisor, supervisor_agent
from app.agents.weather import weather_agent
from app.graph.state import Deps, PlanState, Tools
from app.models import TripPlan, TripRequest

AGENTS = {"flight": flight_agent, "hotel": hotel_agent, "itinerary": itinerary_agent}


def build_graph():
    g = StateGraph(PlanState, context_schema=Deps)
    g.add_node("supervisor", supervisor_agent)
    g.add_node("flight", flight_agent)
    g.add_node("hotel", hotel_agent)
    g.add_node("weather", weather_agent)
    g.add_node("itinerary", itinerary_agent)
    g.add_node("budget", budget_agent)
    g.add_node("critic", critic_agent)
    # Separate nodes for revisions: the first-pass join (all three specialists → itinerary)
    # must not fire again when only one agent re-runs.
    for name in FIXERS:
        g.add_node(f"revise_{name}", AGENTS[name])
        g.add_edge(f"revise_{name}", "budget")

    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", route_after_supervisor, [*SPECIALISTS, END])
    g.add_edge(SPECIALISTS, "itinerary")  # waits for all three
    g.add_edge("itinerary", "budget")
    g.add_edge("budget", "critic")
    g.add_conditional_edges("critic", route_after_critic, [*(f"revise_{n}" for n in FIXERS), END])
    return g.compile()


graph = build_graph()


async def run_plan(request: TripRequest, tools: Tools, llm: BaseChatModel) -> TripPlan:
    state = await graph.ainvoke({"request": request, "warnings": []}, context=Deps(tools=tools, llm=llm))
    state["warnings"] = list(dict.fromkeys(state["warnings"]))  # re-run agents can repeat a warning
    return TripPlan(**{k: v for k, v in state.items() if k in TripPlan.model_fields})

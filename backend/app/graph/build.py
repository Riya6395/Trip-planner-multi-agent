"""The trip-planning graph: supervisor → (flight | hotel | weather in parallel) → itinerary → budget."""

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from app.agents.budget import budget_agent
from app.agents.flight import flight_agent
from app.agents.hotel import hotel_agent
from app.agents.itinerary import itinerary_agent
from app.agents.supervisor import SPECIALISTS, route_after_supervisor, supervisor_agent
from app.agents.weather import weather_agent
from app.graph.state import Deps, PlanState, Tools
from app.models import TripPlan, TripRequest


def build_graph():
    g = StateGraph(PlanState, context_schema=Deps)
    g.add_node("supervisor", supervisor_agent)
    g.add_node("flight", flight_agent)
    g.add_node("hotel", hotel_agent)
    g.add_node("weather", weather_agent)
    g.add_node("itinerary", itinerary_agent)
    g.add_node("budget", budget_agent)

    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", route_after_supervisor, [*SPECIALISTS, END])
    g.add_edge(SPECIALISTS, "itinerary")  # waits for all three
    g.add_edge("itinerary", "budget")
    g.add_edge("budget", END)
    return g.compile()


graph = build_graph()


async def run_plan(request: TripRequest, tools: Tools, llm: BaseChatModel) -> TripPlan:
    state = await graph.ainvoke({"request": request, "warnings": []}, context=Deps(tools=tools, llm=llm))
    return TripPlan(**{k: v for k, v in state.items() if k in TripPlan.model_fields})

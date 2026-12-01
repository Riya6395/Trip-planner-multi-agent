"""Baseline for comparison: ONE agent with all the same MCP tools, no specialists, no grounding, no critic.

It answers with names (flight numbers, hotel, places per day); we then look those names up in what the
tools returned, so invented names stay visible to the evals instead of being silently fixed.
"""

import json
from datetime import timedelta

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel, Field

from app.agents.budget import summarise
from app.agents.hotel import rooms_needed
from app.graph.state import Tools
from app.models import (
    CityInfo,
    DayPlan,
    FlightSearch,
    HotelChoice,
    HotelSearch,
    Place,
    PlaceSearch,
    TripPlan,
    TripRequest,
    WeatherReport,
)
from app.observability import tracing_callbacks, track_usage
from app.tools.client import ToolCallError

MAX_STEPS = 8

SYSTEM = """You are a travel planner with tools. Plan the whole trip yourself:
1. Look up the city, flights (there and back), hotels, weather and places with the tools.
2. Pick flights and a hotel that fit the budget, and 2-3 places per day (indoor places on rainy days).
When you have what you need, stop calling tools and say you are done."""


class AnswerDay(BaseModel):
    places: list[str] = Field(description="Exact place names copied from search_places results")


class SingleAgentAnswer(BaseModel):
    outbound_flight_no: str | None = Field(None, description="flight_no from search_flights, e.g. 'QP 1327'")
    inbound_flight_no: str | None = Field(None, description="flight_no of the return flight")
    hotel_name: str | None = Field(None, description="Exact hotel name from search_hotels")
    days: list[AnswerDay] = Field(default_factory=list, description="One entry per trip day, in order")


def _trip_text(r: TripRequest) -> str:
    return (
        f"Plan a trip from {r.origin} to {r.destination}, {r.start_date} to {r.end_date}, "
        f"{r.travellers} traveller(s), total budget ₹{r.budget_inr:,}, interests: {', '.join(r.interests) or 'none'}."
    )


async def _tool_loop(r: TripRequest, tools: Tools, llm: BaseChatModel) -> tuple[list, dict[str, list[dict]]]:
    """Let the model call tools until it stops. Returns the conversation and every tool result by tool name."""
    messages = [SystemMessage(SYSTEM), HumanMessage(_trip_text(r))]
    results: dict[str, list[dict]] = {}
    model = llm.bind_tools(await tools.specs())
    for _ in range(MAX_STEPS):
        ai: AIMessage = await model.ainvoke(messages)
        messages.append(ai)
        if not ai.tool_calls:
            break
        for call in ai.tool_calls:
            try:
                out = await tools.call(call["name"], **call["args"])
                results.setdefault(call["name"], []).append(out)
                content = json.dumps(out)
            except (ToolCallError, TypeError) as e:
                content = f"Error: {e}"
            messages.append(ToolMessage(content=content, tool_call_id=call["id"]))
    return messages, results


async def run_single_agent(r: TripRequest, tools: Tools, llm: BaseChatModel) -> TripPlan:
    with track_usage() as usage:
        messages, results = await _tool_loop(r, tools, llm)
        n_days = (r.end_date - r.start_date).days + 1
        messages.append(
            HumanMessage(
                f"Now give your final choices. Copy flight numbers, the hotel name and place names exactly as the "
                f"tools returned them. Give exactly {n_days} days with 2-3 place names each; no descriptions."
            )
        )
        answer: SingleAgentAnswer = await llm.with_structured_output(
            SingleAgentAnswer, method="json_schema"
        ).ainvoke(messages, {"callbacks": tracing_callbacks(), "run_name": "single_agent"})
        plan = await _to_plan(r, answer, results, tools)
    return plan.model_copy(update={"usage": usage})


async def _to_plan(
    r: TripRequest, a: SingleAgentAnswer, results: dict[str, list[dict]], tools: Tools
) -> TripPlan:
    warnings = []
    flights = {
        f.flight_no: f
        for raw in results.get("search_flights", [])
        for f in FlightSearch.model_validate(raw).flights
    }
    hotels = {
        h.name: h for raw in results.get("search_hotels", []) for h in HotelSearch.model_validate(raw).hotels
    }
    places = {
        p.name.lower(): p
        for raw in results.get("search_places", [])
        for p in PlaceSearch.model_validate(raw).places
    }

    # Facts the agent did not choose: fetched by us so every plan is measured the same way.
    try:
        city = CityInfo.model_validate(await tools.call("get_city_info", city=r.destination))
        weather = WeatherReport.model_validate(
            await tools.call(
                "get_weather", city=r.destination, start=r.start_date.isoformat(), end=r.end_date.isoformat()
            )
        ).days
    except ToolCallError as e:
        return TripPlan(request=r, warnings=[f"Supervisor: cannot plan this trip. {e}"])

    nights = (r.end_date - r.start_date).days
    hotel = None
    if a.hotel_name in hotels and nights:
        h = hotels[a.hotel_name]
        rooms = rooms_needed(r.travellers)
        hotel = HotelChoice(
            hotel=h, nights=nights, rooms=rooms, total_inr=h.price_per_night_inr * nights * rooms
        )
    elif nights:
        warnings.append(f"Single agent: hotel '{a.hotel_name}' was not in the search results")

    rain = {w.date: w.condition for w in weather}
    days = []
    for i in range((r.end_date - r.start_date).days + 1):
        day = r.start_date + timedelta(days=i)
        acts = []
        for name in a.days[i].places if i < len(a.days) else []:
            p = places.get(name.strip().lower())
            if p is None:  # kept, so the grounding eval counts it as invented
                warnings.append(f"Single agent: '{name}' (not in place search results)")
                p = Place(
                    name=name,
                    area="?",
                    category="unknown",
                    tags=[],
                    cost_inr=0,
                    hours=0,
                    outdoor=False,
                    source="llm:invented",
                )
            acts.append(p)
        days.append(
            DayPlan(
                date=day,
                weather=rain.get(day, "unknown"),
                activities=acts,
                cost_inr=sum(p.cost_inr for p in acts) * r.travellers,
            )
        )

    out, back = flights.get(a.outbound_flight_no or ""), flights.get(a.inbound_flight_no or "")
    budget = summarise(
        r.budget_inr,
        flights_inr=sum(f.price_inr for f in (out, back) if f) * r.travellers,
        hotel_inr=hotel.total_inr if hotel else 0,
        activities_inr=sum(d.cost_inr for d in days),
        food_inr=city.food_per_day_inr * len(days) * r.travellers,
    )
    return TripPlan(
        request=r,
        outbound=out,
        inbound=back,
        hotel=hotel,
        weather=weather,
        days=days,
        budget=budget,
        warnings=warnings,
    )

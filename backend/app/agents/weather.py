"""Weather agent: daily forecast for the trip, so the itinerary can avoid outdoor plans on rainy days."""

from langgraph.runtime import Runtime

from app.graph.state import Deps, PlanState
from app.models import WeatherReport
from app.tools.client import ToolCallError


async def weather_agent(state: PlanState, runtime: Runtime[Deps]) -> dict:
    r = state["request"]
    try:
        raw = await runtime.context.tools.call(
            "get_weather", city=state["city"].city, start=r.start_date.isoformat(), end=r.end_date.isoformat()
        )
    except ToolCallError as e:
        return {"weather": [], "warnings": [f"Weather agent: {e}"]}
    days = WeatherReport.model_validate(raw).days
    rainy = [d.date.isoformat() for d in days if d.condition == "rain"]
    return {
        "weather": days,
        "warnings": [f"Weather agent: rain expected on {', '.join(rainy)}"] if rainy else [],
    }

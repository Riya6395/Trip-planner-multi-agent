"""Weather agent: daily forecast for the trip, so the itinerary can avoid outdoor plans on rainy days.

Runs locally through the MCP tool, or - when WEATHER_AGENT_URL is set - asks the separate Weather
agent service over A2A (Agent-to-Agent protocol).
"""

from langgraph.runtime import Runtime

from app.a2a_services.client import A2AError, ask_weather_agent
from app.config import settings
from app.graph.state import Deps, PlanState
from app.graph.tracing import traced
from app.models import WeatherReport
from app.tools.client import ToolCallError


async def weather_agent(state: PlanState, runtime: Runtime[Deps]) -> dict:
    r = state["request"]
    args = {"city": state["city"].city, "start": r.start_date.isoformat(), "end": r.end_date.isoformat()}
    try:
        if settings.weather_agent_url:
            raw = await traced(
                "a2a", "weather-agent", args, ask_weather_agent(settings.weather_agent_url, **args)
            )
        else:
            raw = await runtime.context.tools.call("get_weather", **args)
    except (ToolCallError, A2AError) as e:
        return {"weather": [], "warnings": [f"Weather agent: {e}"]}
    days = WeatherReport.model_validate(raw).days
    rainy = [d.date.isoformat() for d in days if d.condition == "rain"]
    return {
        "weather": days,
        "warnings": [f"Weather agent: rain expected on {', '.join(rainy)}"] if rainy else [],
    }

"""Supervisor: checks the request, confirms we can plan for the destination, splits the budget."""

from langgraph.graph import END
from langgraph.runtime import Runtime

from app.graph.state import Deps, PlanState
from app.models import REQUIRED, CityInfo
from app.tools.client import ToolCallError

# Share of the total budget each part of the trip may use.
ALLOCATION = {"flights": 0.40, "hotel": 0.35, "daily": 0.25}
SPECIALISTS = ["flight", "hotel", "weather"]


async def supervisor_agent(state: PlanState, runtime: Runtime[Deps]) -> dict:
    r = state["request"]
    missing = [f for f in REQUIRED if getattr(r, f) is None]
    if missing:
        return {"warnings": [f"Supervisor: request is missing {', '.join(missing)}"]}
    try:
        city = CityInfo.model_validate(await runtime.context.tools.call("get_city_info", city=r.destination))
    except ToolCallError as e:
        return {"warnings": [f"Supervisor: cannot plan this trip. {e}"]}
    return {"city": city, "allocation": {k: int(r.budget_inr * share) for k, share in ALLOCATION.items()}}


def route_after_supervisor(state: PlanState) -> list[str] | str:
    # Fan out to the specialists in parallel, or stop if the supervisor rejected the request.
    return SPECIALISTS if "city" in state else END

"""Flight agent: picks an outbound and a return flight that fit the flight budget."""

from langgraph.runtime import Runtime

from app.graph.state import Deps, PlanState
from app.models import FlightOption, FlightSearch
from app.tools.client import ToolCallError


def pick_flight(
    options: list[FlightOption], travellers: int, max_total_inr: int
) -> tuple[FlightOption | None, str | None]:
    """Fewest stops, then cheapest, within budget. If nothing fits, cheapest with a warning."""
    if not options:
        return None, "no flights found"
    fits = [f for f in options if f.price_inr * travellers <= max_total_inr]
    if fits:
        return min(fits, key=lambda f: (f.stops, f.price_inr)), None
    cheapest = min(options, key=lambda f: f.price_inr)
    return cheapest, (
        f"cheapest flight {cheapest.flight_no} costs ₹{cheapest.price_inr * travellers:,}, "
        f"over the ₹{max_total_inr:,} flight budget"
    )


async def flight_agent(state: PlanState, runtime: Runtime[Deps]) -> dict:
    r, city = state["request"], state["city"].city
    per_leg = state["allocation"]["flights"] // 2
    legs = {"outbound": (r.origin, city, r.start_date), "inbound": (city, r.origin, r.end_date)}
    out, warnings = {}, []
    for leg, (origin, destination, day) in legs.items():
        try:
            raw = await runtime.context.tools.call(
                "search_flights",
                origin=origin,
                destination=destination,
                date=day.isoformat(),
                travellers=r.travellers,
            )
            search = FlightSearch.model_validate(raw)
            out[f"{leg}_options"] = search.flights  # offered to the user at the approval step
            out[leg], warning = pick_flight(search.flights, r.travellers, per_leg)
        except ToolCallError as e:
            out[leg], warning = None, str(e)
        if warning:
            warnings.append(f"Flight agent ({leg}): {warning}")
    return {**out, "warnings": warnings}

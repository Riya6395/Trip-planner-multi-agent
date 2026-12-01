"""Hotel agent: picks the best-rated hotel that fits the hotel budget."""

import math

from langgraph.runtime import Runtime

from app.graph.state import Deps, PlanState
from app.models import HotelChoice, HotelOption, HotelSearch
from app.tools.client import ToolCallError


def rooms_needed(travellers: int) -> int:
    return math.ceil(travellers / 2)


def pick_hotel(
    hotels: list[HotelOption], nights: int, rooms: int, max_total_inr: int
) -> tuple[HotelChoice | None, str | None]:
    """Highest rating (then cheaper) within budget. If nothing fits, cheapest with a warning."""
    if not hotels:
        return None, "no hotels found"

    def total(h: HotelOption) -> int:
        return h.price_per_night_inr * nights * rooms

    fits = [h for h in hotels if total(h) <= max_total_inr]
    best = max(fits, key=lambda h: (h.rating, -h.price_per_night_inr)) if fits else None
    warning = None
    if not best:
        best = min(hotels, key=total)
        warning = (
            f"cheapest hotel {best.name} costs ₹{total(best):,}, over the ₹{max_total_inr:,} hotel budget"
        )
    return HotelChoice(hotel=best, nights=nights, rooms=rooms, total_inr=total(best)), warning


async def hotel_agent(state: PlanState, runtime: Runtime[Deps]) -> dict:
    r = state["request"]
    nights = (r.end_date - r.start_date).days
    if nights == 0:
        return {"hotel": None}  # day trip
    try:
        raw = await runtime.context.tools.call(
            "search_hotels",
            city=state["city"].city,
            check_in=r.start_date.isoformat(),
            check_out=r.end_date.isoformat(),
        )
    except ToolCallError as e:
        return {"hotel": None, "warnings": [f"Hotel agent: {e}"]}
    hotels = HotelSearch.model_validate(raw).hotels
    choice, warning = pick_hotel(hotels, nights, rooms_needed(r.travellers), state["allocation"]["hotel"])
    return {
        "hotel": choice,
        "hotel_options": hotels,  # offered to the user at the approval step
        "warnings": [f"Hotel agent: {warning}"] if warning else [],
    }

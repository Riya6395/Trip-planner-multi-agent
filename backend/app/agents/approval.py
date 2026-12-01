"""Human-in-the-loop: pause after flights and hotel are chosen so the traveller can approve or swap the hotel."""

from langgraph.types import interrupt

from app.agents.hotel import rooms_needed
from app.graph.state import PlanState
from app.models import HotelChoice


def approval_request(state: PlanState) -> dict:
    """What the user sees while the graph is paused (JSON-safe)."""

    def dump(x):
        return x.model_dump(mode="json") if x is not None else None

    return {
        "outbound": dump(state.get("outbound")),
        "inbound": dump(state.get("inbound")),
        "hotel": dump(state.get("hotel")),
        "hotel_options": [h.model_dump(mode="json") for h in state.get("hotel_options", [])],
        "weather": [w.model_dump(mode="json") for w in state.get("weather", [])],
    }


def apply_decision(state: PlanState, decision: dict) -> dict:
    """decision: {"approve": true} or {"hotel": "<name from hotel_options>"}."""
    name = decision.get("hotel")
    if not name:
        return {"history": ["You approved the flights and hotel"]}
    current = state.get("hotel")
    option = next((h for h in state.get("hotel_options", []) if h.name == name), None)
    if option is None or current is None:
        return {"warnings": [f"Approval: '{name}' is not one of the offered hotels; kept the agent's choice"]}
    rooms = rooms_needed(state["request"].travellers)
    choice = HotelChoice(
        hotel=option,
        nights=current.nights,
        rooms=rooms,
        total_inr=option.price_per_night_inr * current.nights * rooms,
    )
    # The user chose this hotel: the critic must not swap it out to save money.
    return {
        "hotel": choice,
        "cost_cut": ["hotel"],
        "locked": ["hotel"],
        "history": [f"You chose {option.name}"],
    }


def approval_node(state: PlanState) -> dict:
    if not state.get("interactive"):
        return {}
    decision = interrupt(approval_request(state))
    return apply_decision(state, decision or {})

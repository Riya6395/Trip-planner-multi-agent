"""Human-in-the-loop: pause after flights and hotel are chosen so the traveller can approve or change them."""

from langgraph.types import interrupt

from app.agents.hotel import rooms_needed
from app.graph.state import PlanState
from app.models import FlightOption, HotelChoice

LEGS = ("outbound", "inbound")


def flight_key(f: FlightOption) -> str:
    """Identifies one offered flight: the same flight number can fly at different times."""
    return f"{f.flight_no}@{f.depart.isoformat()}"


def approval_request(state: PlanState) -> dict:
    """What the user sees while the graph is paused (JSON-safe)."""

    def dump(x):
        return x.model_dump(mode="json") if x is not None else None

    return {
        "outbound": dump(state.get("outbound")),
        "inbound": dump(state.get("inbound")),
        "outbound_options": [f.model_dump(mode="json") for f in state.get("outbound_options", [])],
        "inbound_options": [f.model_dump(mode="json") for f in state.get("inbound_options", [])],
        "hotel": dump(state.get("hotel")),
        "hotel_options": [h.model_dump(mode="json") for h in state.get("hotel_options", [])],
        "weather": [w.model_dump(mode="json") for w in state.get("weather", [])],
    }


def _choose_hotel(state: PlanState, name: str) -> dict:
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
    return {"hotel": choice, "locked": ["hotel"], "history": [f"You chose {option.name}"]}


def _choose_flight(state: PlanState, leg: str, key: str) -> dict:
    option = next((f for f in state.get(f"{leg}_options", []) if flight_key(f) == key), None)
    if option is None:
        return {
            "warnings": [
                f"Approval: that {leg} flight is not one of the offered ones; kept the agent's choice"
            ]
        }
    return {
        leg: option,
        "locked": ["flight"],
        "history": [f"You chose {option.airline} {option.flight_no} ({leg})"],
    }


def apply_decision(state: PlanState, decision: dict) -> dict:
    """decision: {"approve": true}, or any of {"hotel": name, "outbound": key, "inbound": key}."""
    changes = []
    if decision.get("hotel"):
        changes.append(_choose_hotel(state, decision["hotel"]))
    changes += [_choose_flight(state, leg, decision[leg]) for leg in LEGS if decision.get(leg)]
    if not changes:
        return {"history": ["You approved the flights and hotel"]}
    out: dict = {"warnings": [], "history": [], "locked": []}
    for c in changes:
        for k, v in c.items():
            out[k] = out[k] + v if k in ("warnings", "history", "locked") else v
    # What the user chose is theirs: the critic must not swap it out to save money.
    out["locked"] = list(dict.fromkeys(out["locked"]))
    out["cost_cut"] = out["locked"]
    return {k: v for k, v in out.items() if v != []}


def approval_node(state: PlanState) -> dict:
    if not state.get("interactive"):
        return {}
    decision = interrupt(approval_request(state))
    return apply_decision(state, decision or {})

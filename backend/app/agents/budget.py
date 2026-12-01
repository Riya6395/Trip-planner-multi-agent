"""Budget agent: adds up every cost and says whether the plan fits the budget."""

from langgraph.runtime import Runtime

from app.graph.state import Deps, PlanState
from app.models import BudgetSummary

ADVICE = {
    "flights_inr": "flights are the biggest cost; try other dates or a flight with a stop",
    "hotel_inr": "the hotel is the biggest cost; pick a cheaper hotel",
    "activities_inr": "paid activities are the biggest cost; swap some for free ones",
    "food_inr": "food is the biggest cost; shorten the trip or budget more per day",
}


def summarise(
    budget_inr: int, flights_inr: int, hotel_inr: int, activities_inr: int, food_inr: int
) -> BudgetSummary:
    parts = {
        "flights_inr": flights_inr,
        "hotel_inr": hotel_inr,
        "activities_inr": activities_inr,
        "food_inr": food_inr,
    }
    total = sum(parts.values())
    remaining = budget_inr - total
    suggestion = None
    if remaining < 0:
        suggestion = f"Over budget by ₹{-remaining:,}: {ADVICE[max(parts, key=parts.get)]}."
    return BudgetSummary(
        budget_inr=budget_inr,
        **parts,
        total_inr=total,
        remaining_inr=remaining,
        within_budget=remaining >= 0,
        suggestion=suggestion,
    )


async def budget_agent(state: PlanState, runtime: Runtime[Deps]) -> dict:
    r = state["request"]
    flights = [f for f in (state.get("outbound"), state.get("inbound")) if f]
    hotel = state.get("hotel")
    days = state.get("days", [])
    n_days = (r.end_date - r.start_date).days + 1
    summary = summarise(
        budget_inr=r.budget_inr,
        flights_inr=sum(f.price_inr for f in flights) * r.travellers,
        hotel_inr=hotel.total_inr if hotel else 0,
        activities_inr=sum(d.cost_inr for d in days),
        food_inr=state["city"].food_per_day_inr * n_days * r.travellers,
    )
    warnings = []
    if len(flights) < 2:
        warnings.append("Budget agent: total excludes missing flights")
    if hotel is None and n_days > 1:
        warnings.append("Budget agent: total excludes the hotel (none chosen)")
    if not summary.within_budget:
        warnings.append(f"Budget agent: {summary.suggestion}")
    return {"budget": summary, "warnings": warnings}

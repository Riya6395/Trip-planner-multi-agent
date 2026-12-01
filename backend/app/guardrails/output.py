"""Output guardrails: last check on a finished plan before the user sees it."""

from app.models import TripPlan

TOOL_SOURCES = ("mock:", "real:", "user:")  # user: things the traveller added themselves


def check_plan(plan: TripPlan) -> list[str]:
    """Problems that must never reach the user unflagged. Each is turned into a plan warning."""
    problems = []
    items = [(a.name, a.source) for d in plan.days for a in d.activities]
    items += [(f.flight_no, f.source) for f in (plan.outbound, plan.inbound) if f]
    if plan.hotel:
        items.append((plan.hotel.hotel.name, plan.hotel.hotel.source))
    problems += [
        f"Guardrail: '{name}' did not come from a travel tool"
        for name, src in items
        if not src.startswith(TOOL_SOURCES)
    ]
    b = plan.budget
    if b:
        parts = b.flights_inr + b.hotel_inr + b.activities_inr + b.food_inr
        if parts != b.total_inr:
            problems.append(f"Guardrail: budget parts add up to ₹{parts:,}, not the stated ₹{b.total_inr:,}")
        if not b.within_budget and plan.review and plan.review.passed:
            problems.append("Guardrail: plan is over budget but was marked as passed")
    return problems


def guard(plan: TripPlan) -> TripPlan:
    problems = check_plan(plan)
    return plan.model_copy(update={"warnings": [*plan.warnings, *problems]}) if problems else plan

"""LLM-as-judge: scores plan quality on things rules cannot check."""

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from app.models import TripPlan


class JudgeScore(BaseModel):
    interest_fit: int = Field(ge=1, le=5, description="How well activities match the traveller's interests")
    pacing: int = Field(ge=1, le=5, description="Realistic amount per day, sensible grouping by area")
    overall: int = Field(ge=1, le=5, description="Would a real traveller be happy with this plan?")
    reason: str = Field(description="One sentence explaining the overall score")


SYSTEM = """You are a strict travel-plan reviewer. Score each criterion from 1 (bad) to 5 (excellent).
Judge only what is in the plan. Be critical: 5 means nothing to improve."""


def describe(plan: TripPlan) -> str:
    r = plan.request
    lines = [
        (
            f"Trip: {r.destination}, {r.start_date} to {r.end_date}, {r.travellers} traveller(s), "
            f"budget ₹{r.budget_inr:,}, interests: {', '.join(r.interests) or 'none'}"
        ),
    ]
    if plan.hotel:
        lines.append(f"Hotel: {plan.hotel.hotel.name} in {plan.hotel.hotel.area}")
    for d in plan.days:
        acts = ", ".join(
            f"{a.name} ({a.area}, {a.category}, {'outdoor' if a.outdoor else 'indoor'})" for a in d.activities
        )
        lines.append(f"{d.date} ({d.weather}): {acts or 'nothing planned'}")
    if plan.budget:
        lines.append(
            f"Total cost ₹{plan.budget.total_inr:,} ({'within' if plan.budget.within_budget else 'over'} budget)"
        )
    return "\n".join(lines)


async def judge_plan(plan: TripPlan, llm: BaseChatModel) -> JudgeScore | None:
    """None when the judge model fails; a failed judge must not fail the eval run."""
    try:
        return await llm.with_structured_output(JudgeScore, method="json_schema").ainvoke(
            [("system", SYSTEM), ("human", describe(plan))]
        )
    except Exception:  # noqa: BLE001
        return None

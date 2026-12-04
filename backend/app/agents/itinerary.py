"""Itinerary agent: the LLM arranges real places into days; code checks every name against tool results."""

from datetime import date, timedelta

from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from app.graph.state import Deps, PlanState
from app.models import DayPlan, DayWeather, Place, PlaceSearch
from app.tools.client import ToolCallError

MAX_PER_DAY = 4
FALLBACK_PER_DAY = 3


class DraftDay(BaseModel):
    places: list[str] = Field(description="Exact place names from the list, in visiting order")
    note: str = Field("", description="One short sentence about the day")


class ItineraryDraft(BaseModel):
    days: list[DraftDay]


SYSTEM = """You plan day-by-day travel itineraries.
Rules:
- Return exactly {n} days, in order.
- Use ONLY place names from the list, copied exactly. Never invent places.
- 2 or 3 places per day; never repeat a place.
- Keep each day in one or two nearby areas.
- On rainy days choose indoor places.
- Prefer places marked [match]: they fit the traveller's interests."""


def build_prompt(
    days: list[date],
    weather: dict[date, str],
    places: list[Place],
    interests: list[str],
    feedback: list[str] = (),
    max_spend_inr: int | None = None,
) -> str:
    day_lines = [
        f"Day {i + 1}: {d.isoformat()}, {weather.get(d, 'unknown weather')}" for i, d in enumerate(days)
    ]
    place_lines = [
        f"- {p.name} | {p.area} | {p.category} | {'outdoor' if p.outdoor else 'indoor'} | ₹{p.cost_inr}"
        + (" | [match]" if p.matches_interests else "")
        for p in places
    ]
    lines = [
        f"Interests: {', '.join(interests) or 'none given'}",
        "",
        "Days:",
        *day_lines,
        "",
        "Places:",
        *place_lines,
    ]
    if feedback or max_spend_inr is not None:
        lines += [
            "",
            "A reviewer rejected your last plan. Fix these problems:",
            *[f"- {f}" for f in feedback],
        ]
        if max_spend_inr is not None:
            lines.append(
                f"- Keep the total ticket cost (₹ per person × travellers) under ₹{max_spend_inr:,}."
            )
    return "\n".join(lines)


def ground(
    draft: ItineraryDraft, days: list[date], weather: dict[date, str], places: list[Place], travellers: int
) -> tuple[list[DayPlan], list[str]]:
    """Turn the model's draft into DayPlans using only real places. Returns plans and warnings."""
    by_name = {p.name.lower(): p for p in places}
    per_day = per_day_limit(len(places), len(days), MAX_PER_DAY)
    used: set[str] = set()
    plans, warnings = [], []
    for i, day in enumerate(days):
        draft_day = draft.days[i] if i < len(draft.days) else None  # match by position; ignore model's dates
        picks: list[Place] = []
        for name in draft_day.places if draft_day else []:
            # small models often copy the whole list row ("Baga Beach | Calangute | ..."): keep the name part
            p = by_name.get(name.split("|")[0].strip().lower())
            if p is None:
                warnings.append(f"Itinerary agent: dropped '{name}' (not in place search results)")
            elif p.name not in used and len(picks) < per_day:
                picks.append(p)
                used.add(p.name)
        if not picks:
            picks = _fallback_day(places, used, weather.get(day) == "rain", per_day)
            used.update(p.name for p in picks)
            warnings.append(f"Itinerary agent: day {i + 1} filled by rules (model gave no usable places)")
        note = draft_day.note if draft_day else ""
        plans.append(_day_plan(day, weather, picks, travellers, note))
    return plans, warnings


def trim_to_budget(
    plans: list[DayPlan], places: list[Place], cap_inr: int, travellers: int
) -> tuple[list[DayPlan], list[str]]:
    """Swap the priciest paid activity for an unused free one (or drop it) until the total fits the cap."""
    days = [list(d.activities) for d in plans]
    used = {a.name for d in days for a in d}
    free = [p for p in places if p.cost_inr == 0 and p.name not in used]
    warnings = []
    while sum(a.cost_inr for d in days for a in d) * travellers > cap_inr:
        paid = [(a.cost_inr, i, j) for i, d in enumerate(days) for j, a in enumerate(d) if a.cost_inr > 0]
        if not paid:
            break
        _, i, j = max(paid)
        old = days[i][j]
        swap = next((p for p in free if not (plans[i].weather == "rain" and p.outdoor)), None)
        if swap:
            free.remove(swap)
            days[i][j] = swap
            warnings.append(f"Itinerary agent: swapped '{old.name}' for free '{swap.name}' to fit the budget")
        else:
            del days[i][j]
            warnings.append(f"Itinerary agent: dropped '{old.name}' to fit the budget")
    trimmed = [
        p.model_copy(update={"activities": d, "cost_inr": sum(a.cost_inr for a in d) * travellers})
        for p, d in zip(plans, days, strict=True)
    ]
    return trimmed, warnings


def per_day_limit(n_places: int, n_days: int, most: int) -> int:
    """Spread places so every day gets some: 12 places over 5 days → at most 2 a day."""
    return max(1, min(most, n_places // max(n_days, 1)))


def fix_rain(plans: list[DayPlan], places: list[Place], travellers: int) -> tuple[list[DayPlan], list[str]]:
    """Swap outdoor places on rainy days for unused indoor ones; drop them if the day keeps something else."""
    days = [list(d.activities) for d in plans]
    used = {a.name for d in days for a in d}
    indoor = [p for p in places if not p.outdoor and p.name not in used]
    warnings = []
    for plan, acts in zip(plans, days, strict=True):
        if plan.weather != "rain":
            continue
        for a in [a for a in acts if a.outdoor]:
            if indoor:
                swap = indoor.pop(0)
                acts[acts.index(a)] = swap
                warnings.append(
                    f"Itinerary agent: moved {plan.date} from outdoor '{a.name}' to indoor '{swap.name}'"
                )
            elif len(acts) > 1:
                acts.remove(a)
                warnings.append(f"Itinerary agent: dropped outdoor '{a.name}' on rainy {plan.date}")
    fixed = [
        p.model_copy(update={"activities": d, "cost_inr": sum(a.cost_inr for a in d) * travellers})
        for p, d in zip(plans, days, strict=True)
    ]
    return fixed, warnings


def _fallback_day(places: list[Place], used: set[str], rainy: bool, n: int = FALLBACK_PER_DAY) -> list[Place]:
    # Interest matches first; indoor first on rainy days; then stay in the first pick's area.
    pool = [p for p in places if p.name not in used]
    pool.sort(key=lambda p: (not p.matches_interests, rainy and p.outdoor))
    if not pool:
        return []
    first = pool[0]
    rest = sorted(
        pool[1:], key=lambda p: (p.area != first.area, not p.matches_interests, rainy and p.outdoor)
    )
    return [first, *rest[: n - 1]]


def rule_based_plan(
    days: list[date], weather: dict[date, str], places: list[Place], travellers: int
) -> list[DayPlan]:
    per_day = per_day_limit(len(places), len(days), FALLBACK_PER_DAY)
    used: set[str] = set()
    plans = []
    for day in days:
        picks = _fallback_day(places, used, weather.get(day) == "rain", per_day)
        used.update(p.name for p in picks)
        plans.append(_day_plan(day, weather, picks, travellers, ""))
    return plans


def _day_plan(day: date, weather: dict[date, str], picks: list[Place], travellers: int, note: str) -> DayPlan:
    return DayPlan(
        date=day,
        weather=weather.get(day, "unknown"),
        activities=picks,
        cost_inr=sum(p.cost_inr for p in picks) * travellers,
        note=note,
    )


async def itinerary_agent(state: PlanState, runtime: Runtime[Deps]) -> dict:
    r = state["request"]
    days = [r.start_date + timedelta(days=i) for i in range((r.end_date - r.start_date).days + 1)]
    weather = {w.date: w.condition for w in state.get("weather", []) if isinstance(w, DayWeather)}
    try:
        raw = await runtime.context.tools.call(
            "search_places", city=state["city"].city, interests=r.interests
        )
    except ToolCallError as e:
        return {"days": [], "warnings": [f"Itinerary agent: {e}"]}
    places = PlaceSearch.model_validate(raw).places

    feedback = state.get("feedback", {}).get("itinerary", [])
    cap = state["allocation"].get("activities")  # set only when the critic asked to cut activity cost
    prompt = build_prompt(days, weather, places, r.interests, feedback, cap)
    try:
        draft = await runtime.context.llm.with_structured_output(
            ItineraryDraft, method="json_schema"
        ).ainvoke([("system", SYSTEM.format(n=len(days))), ("human", prompt)])
        plan, warnings = ground(draft, days, weather, places, r.travellers)
    except Exception as e:  # noqa: BLE001 - any model failure (down, bad output) falls back to rules
        plan = rule_based_plan(days, weather, places, r.travellers)
        warnings = [f"Itinerary agent: model failed ({type(e).__name__}), used rules"]
    # Evals showed the model often keeps outdoor places on rainy days, and budget fixes can use up
    # every critic round first, so code always enforces this instead of waiting for a revision.
    plan, rain_warnings = fix_rain(plan, places, r.travellers)
    warnings += rain_warnings
    if cap is not None:
        plan, trim_warnings = trim_to_budget(plan, places, cap, r.travellers)
        warnings += trim_warnings
    return {"days": plan, "warnings": warnings}

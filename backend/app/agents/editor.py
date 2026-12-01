"""Plan editor: the traveller changes a finished plan, by chat ("add Baga Beach on day 2") or by buttons.

The LLM only turns a chat message into edit operations; applying them is plain code, so the budget
always adds up. Places the user names that the tools know are used as-is; anything else is kept as the
user's own item (source "user:"), never as something the system claims exists.
"""

import re
from typing import Literal

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from app.agents.budget import summarise
from app.models import Place, TripPlan

AMOUNT = re.compile(r"(?:₹|rs\.?|inr|for)\s*(\d[\d,]*)\s*(k)?\b", re.IGNORECASE)
HELP = 'I can add or remove things, e.g. "add Baga Beach on day 2" or "remove the museum from day 1".'


class EditOp(BaseModel):
    op: Literal["add", "remove"]
    day: int = Field(ge=1, description="Day number in the plan, starting at 1")
    name: str = Field(min_length=1, max_length=120, description="Place or activity name")
    cost_inr: int | None = Field(None, ge=0, description="Per person, only if the traveller says it")


class EditRequest(BaseModel):
    ops: list[EditOp] = Field(default_factory=list, description="Empty if the message asks for no change")


SYSTEM = """You turn a traveller's message into edits of their trip plan.
- "add X on day N" → add. "remove/drop/skip X" → remove (use the day it is on in the plan).
- Use place names exactly as listed when the traveller means one of them; otherwise use their words.
- If the message is not asking to change the plan, return no ops."""


def describe(plan: TripPlan, places: list[Place]) -> str:
    lines = [
        f"Day {i + 1} ({d.date}, {d.weather}): " + (", ".join(a.name for a in d.activities) or "nothing")
        for i, d in enumerate(plan.days)
    ]
    return "\n".join(["Plan:", *lines, "", "Places available:", ", ".join(p.name for p in places)])


async def interpret(message: str, plan: TripPlan, places: list[Place], llm: BaseChatModel) -> list[EditOp]:
    req = await llm.with_structured_output(EditRequest, method="json_schema").ainvoke(
        [("system", SYSTEM), ("human", f"{describe(plan, places)}\n\nTraveller: {message}")]
    )
    adds = [op for op in req.ops if op.op == "add"]
    if len(adds) == 1 and adds[0].cost_inr is None and (m := AMOUNT.search(message)):
        # Code fallback: a small model often misses "for 2000" / "₹2k" on a single added item.
        amount = int(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
        adds[0].cost_inr = amount
    return req.ops


def apply_ops(plan: TripPlan, ops: list[EditOp], places: list[Place]) -> tuple[TripPlan, list[str]]:
    """Apply edits in code and re-total the budget. Returns the new plan and one line per edit."""
    known = {p.name.lower(): p for p in places}
    days = [list(d.activities) for d in plan.days]
    done = []
    for op in ops:
        if op.day > len(days):
            done.append(f"There is no day {op.day} (the trip has {len(days)} days).")
            continue
        acts = days[op.day - 1]
        if op.op == "add":
            place = known.get(op.name.strip().lower()) or Place(
                name=op.name.strip(),
                area="",
                category="your own",
                tags=[],
                cost_inr=op.cost_inr or 0,
                hours=0,
                outdoor=False,
                source="user:added",
            )
            if any(a.name.lower() == place.name.lower() for a in acts):
                done.append(f"{place.name} is already on day {op.day}.")
                continue
            acts.append(place)
            done.append(f"Added {place.name} to day {op.day}.")
        else:
            match = next(
                (a for a in acts if op.name.lower() in a.name.lower() or a.name.lower() in op.name.lower()),
                None,
            )
            if match is None:
                done.append(f"Couldn't find {op.name} on day {op.day}.")
                continue
            acts.remove(match)
            done.append(f"Removed {match.name} from day {op.day}.")
    new_days = [
        d.model_copy(
            update={"activities": a, "cost_inr": sum(p.cost_inr for p in a) * plan.request.travellers}
        )
        for d, a in zip(plan.days, days, strict=True)
    ]
    update: dict = {"days": new_days}
    if plan.budget:
        b = plan.budget
        update["budget"] = summarise(
            b.budget_inr, b.flights_inr, b.hotel_inr, sum(d.cost_inr for d in new_days), b.food_inr
        )
    if plan.review and done:
        update["review"] = plan.review.model_copy(update={"history": [*plan.review.history, *done]})
    return plan.model_copy(update=update), done

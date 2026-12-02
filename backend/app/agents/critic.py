"""Critic: reviews the finished plan and sends it back to the one agent that can fix the top problem."""

from typing import NamedTuple

from langgraph.graph import END

from app.graph.state import PlanState
from app.models import BudgetSummary, CriticReview

MAX_ROUNDS = 2
FIXERS = ["flight", "hotel", "itinerary"]

# Parts of the plan that revisions change; snapshotted so a worse revision can be undone.
PLAN_KEYS = ("outbound", "inbound", "hotel", "days", "budget")

# Which agent owns each cost, and which allocation key caps it.
COST_OWNER = {"flights_inr": "flight", "hotel_inr": "hotel", "activities_inr": "itinerary"}
ALLOCATION_KEY = {"flight": "flights", "hotel": "hotel", "itinerary": "activities"}


class Issue(NamedTuple):
    agent: str | None  # who can fix it; None = nobody (reported only)
    message: str
    over_budget_by: int = 0


def cost_owner(budget: BudgetSummary, already_cut: list[str]) -> str | None:
    """Biggest cost whose agent has not been asked to cut yet (food has no agent to fix it)."""
    costs = {agent: getattr(budget, field) for field, agent in COST_OWNER.items() if agent not in already_cut}
    costs = {a: c for a, c in costs.items() if c > 0}
    return max(costs, key=costs.get) if costs else None


def find_issues(state: PlanState) -> list[Issue]:
    """Problems in priority order: missing parts, then budget, then day-level problems."""
    r = state["request"]
    issues = []
    if not state.get("outbound") or not state.get("inbound"):
        issues.append(Issue("flight", "no flight was chosen for one or both legs"))
    if (r.end_date - r.start_date).days > 0 and not state.get("hotel"):
        issues.append(Issue("hotel", "no hotel was chosen"))
    budget = state.get("budget")
    if budget and not budget.within_budget:
        over = -budget.remaining_inr
        issues.append(Issue(cost_owner(budget, state.get("cost_cut", [])), f"over budget by ₹{over:,}", over))
    for day in state.get("days", []):
        if not day.activities:
            issues.append(Issue("itinerary", f"{day.date}: no activities planned"))
        if day.weather == "rain":
            issues += [
                Issue("itinerary", f"{day.date}: '{a.name}' is outdoor but rain is expected")
                for a in day.activities
                if a.outdoor
            ]
    return issues


def critic_agent(state: PlanState) -> dict:
    issues = find_issues(state)
    rounds = state.get("revision", 0)
    best = state.get("best")
    if best is None or len(issues) < len(best["issues"]):
        best = {"round": rounds, "issues": issues, "plan": {k: state.get(k) for k in PLAN_KEYS}}

    fixable = [i for i in issues if i.agent]
    if not fixable or rounds >= MAX_ROUNDS:
        history = list(state.get("history", []))
        restore = {}
        if len(best["issues"]) < len(issues):  # a revision made things worse: keep the better version
            restore, issues = best["plan"], best["issues"]
            history.append(f"Kept the round {best['round']} version: later revisions had more problems")
        review = CriticReview(
            passed=not issues,
            rounds=rounds,
            issues=[i.message for i in issues],
            history=history,
            reason=explain(issues, state, rounds),
        )
        return {**restore, "review": review, "next": END}

    target = fixable[0].agent
    mine = [i for i in fixable if i.agent == target]
    update = {
        "best": best,
        "next": f"revise_{target}",
        "revision": rounds + 1,
        "feedback": {target: [i.message for i in mine]},
        "history": [f"Round {rounds + 1}: sent {target} agent back: {'; '.join(i.message for i in mine)}"],
    }
    over = sum(i.over_budget_by for i in mine)
    if over:
        # Tighten that agent's budget by exactly the overspend, so the fix is measurable.
        key = ALLOCATION_KEY[target]
        cost_field = next(f for f, agent in COST_OWNER.items() if agent == target)
        spent = getattr(state["budget"], cost_field)
        update["allocation"] = {**state["allocation"], key: max(0, spent - over)}
        update["cost_cut"] = [target]
    return update


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _budget_blockers(state: PlanState) -> str:
    b, cut, locked = state["budget"], state.get("cost_cut", []), state.get("locked", [])
    parts = []
    if "flight" in locked:
        parts.append("you chose the flights")
    elif "flight" in cut:
        parts.append("flights were already cut to the cheapest")
    if "hotel" in locked:
        parts.append("you chose the hotel")
    elif "hotel" in cut:
        parts.append("the hotel was already cut")
    if b.activities_inr == 0:
        parts.append("activities are free")
    elif "itinerary" in cut:
        parts.append("paid activities were already swapped out")
    parts.append(f"food (₹{b.food_inr:,}) can't be cut")
    return _and(parts)


def explain(issues: list[Issue], state: PlanState, rounds: int) -> str | None:
    """One line for the user: the main problem left and why the critic could not fix it."""
    if not issues:
        return None
    top = issues[0]
    if rounds >= MAX_ROUNDS and any(i.agent for i in issues):
        why = f"the critic used all {MAX_ROUNDS} revision rounds"
    elif top.over_budget_by:
        why = _budget_blockers(state)
    elif "rain is expected" in top.message:
        why = "there aren't enough indoor places for every rainy day"
    elif "no activities" in top.message:
        why = "there aren't enough places to fill every day"
    elif "no flight" in top.message:
        why = "no flight was available"
    elif "no hotel" in top.message:
        why = "no hotel was available"
    else:
        why = None
    more = f" (+{len(issues) - 1} more)" if len(issues) > 1 else ""
    text = top.message[0].upper() + top.message[1:] + more
    return f"{text}: {why}." if why else f"{text}."


def route_after_critic(state: PlanState) -> str:
    return state["next"]

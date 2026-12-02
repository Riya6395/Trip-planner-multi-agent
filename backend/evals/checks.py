"""Rule checks for one eval result. Each check returns (passed, detail) or None when it does not apply."""

from datetime import date, timedelta

from app.models import TripPlan, TripRequest
from app.tools import travel

Check = tuple[bool, str] | None
PARSE_FIELDS = ("origin", "destination", "start_date", "end_date", "travellers", "budget_inr")


def outcome_of(complete: bool, plan: TripPlan | None) -> str:
    if not complete:
        return "follow_up"
    if plan is None or (plan.budget is None and any(w.startswith("Supervisor:") for w in plan.warnings)):
        return "rejected"
    return "plan"


def check_outcome(expect: dict, outcome: str) -> Check:
    return outcome == expect["outcome"], f"expected {expect['outcome']}, got {outcome}"


def check_parse(expect: dict, request: TripRequest, missing: list[str]) -> Check:
    """Did the parser extract every field the scenario states (and ask for the right missing ones)?"""
    wrong = []
    for f in PARSE_FIELDS:
        if f not in expect:
            continue
        got = getattr(request, f)
        want = date.fromisoformat(expect[f]) if f.endswith("_date") else expect[f]
        if isinstance(want, str) and isinstance(got, str):
            ok = got.split(",")[0].strip().lower() == want.lower()
        else:
            ok = got == want
        if not ok:
            wrong.append(f"{f}: expected {want}, got {got}")
    if "missing" in expect and sorted(missing) != sorted(expect["missing"]):
        wrong.append(f"missing: expected {expect['missing']}, got {missing}")
    return not wrong, "; ".join(wrong) or "all fields right"


def check_budget(expect: dict, plan: TripPlan) -> Check:
    if "within_budget" not in expect or plan.budget is None:
        return None
    got = plan.budget.within_budget
    detail = f"total ₹{plan.budget.total_inr:,} of ₹{plan.budget.budget_inr:,}"
    if not got and plan.review and plan.review.passed:
        return False, detail + " but the critic passed it"  # over budget must never be reported as fine
    return got == expect["within_budget"], detail


def check_complete(plan: TripPlan) -> Check:
    """Both flights, and a hotel for any overnight trip."""
    missing = [
        name
        for name, part in (("outbound flight", plan.outbound), ("return flight", plan.inbound))
        if not part
    ]
    if plan.request.end_date > plan.request.start_date and not plan.hotel:
        missing.append("hotel")
    return not missing, f"missing: {', '.join(missing)}" if missing else "flights and hotel chosen"


def check_dates(plan: TripPlan) -> Check:
    r = plan.request
    want = [r.start_date + timedelta(days=i) for i in range((r.end_date - r.start_date).days + 1)]
    problems = []
    if [d.date for d in plan.days] != want:
        problems.append("days do not cover the trip dates exactly")
    if plan.outbound and plan.outbound.depart.date() != r.start_date:
        problems.append("outbound flight not on start date")
    if plan.inbound and plan.inbound.depart.date() != r.end_date:
        problems.append("return flight not on end date")
    if plan.hotel and plan.hotel.nights != (r.end_date - r.start_date).days:
        problems.append("hotel nights do not match trip")
    return not problems, "; ".join(problems) or "dates line up"


def check_grounded(plan: TripPlan) -> Check:
    """Every place and hotel in the plan exists in the tool data (nothing invented reached the user)."""
    city = plan.request.destination
    places = {p.name for p in travel.search_places(city).places}
    hotels = {
        h.name for h in travel.search_hotels(city, plan.request.start_date, plan.request.end_date).hotels
    }
    unknown = [a.name for d in plan.days for a in d.activities if a.name not in places]
    if plan.hotel and plan.hotel.hotel.name not in hotels:
        unknown.append(plan.hotel.hotel.name)
    return not unknown, f"unknown: {unknown}" if unknown else "all items come from tools"


def check_rain(plan: TripPlan) -> Check:
    bad = [f"{d.date} {a.name}" for d in plan.days if d.weather == "rain" for a in d.activities if a.outdoor]
    return not bad, f"outdoor on rainy days: {bad}" if bad else "ok"


def check_full_days(plan: TripPlan) -> Check:
    empty = [str(d.date) for d in plan.days if not d.activities]
    return not empty, f"empty days: {empty}" if empty else "ok"


def check_no_repeats(plan: TripPlan) -> Check:
    names = [a.name for d in plan.days for a in d.activities]
    repeats = sorted({n for n in names if names.count(n) > 1})
    return not repeats, f"repeated: {repeats}" if repeats else "ok"


PLAN_CHECKS = {
    "complete": check_complete,
    "dates": check_dates,
    "grounded": check_grounded,
    "no_rain_outdoor": check_rain,
    "no_empty_days": check_full_days,
    "no_repeats": check_no_repeats,
}


def interest_match_rate(plan: TripPlan) -> float | None:
    acts = [a for d in plan.days for a in d.activities]
    if not acts or not plan.request.interests:
        return None
    return sum(a.matches_interests for a in acts) / len(acts)


def invented_places(plan: TripPlan) -> int:
    """Places the model made up that grounding removed before the user saw them."""
    return sum("not in place search results" in w for w in plan.warnings)


def check_edit(expect: dict, before: TripPlan, after: TripPlan, ops: list) -> Check:
    """Chat edit: did the model's ops make exactly the asked change?

    expect: {"add": [day, name]} | {"remove": [day, name]} | {"no_change": true}
    """

    def names(plan: TripPlan, day: int) -> list[str]:
        return [a.name.lower() for a in plan.days[day - 1].activities]

    if expect.get("no_change"):
        return not ops, "no edit made" if not ops else f"made unwanted edits: {ops}"
    op, (day, name) = ("add", expect["add"]) if "add" in expect else ("remove", expect["remove"])
    want = name.lower()
    on_day = [n for n in names(after, day) if want in n or n in want]
    if op == "add" and not on_day:
        return False, f"'{name}' not on day {day}: {names(after, day)}"
    if op == "remove" and on_day:
        return False, f"'{name}' still on day {day}"
    others = [
        i + 1 for i in range(len(after.days)) if i + 1 != day and names(after, i + 1) != names(before, i + 1)
    ]
    if others:
        return False, f"also changed day(s) {others}"
    return True, f"{op} {name} on day {day}"

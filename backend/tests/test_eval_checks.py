from datetime import date, datetime

from app.agents.editor import EditOp
from app.models import (
    BudgetSummary,
    CriticReview,
    DayPlan,
    FlightOption,
    HotelChoice,
    TripPlan,
)
from app.tools import travel
from evals import checks
from tests.conftest import GOA

PLACES = {p.name: p for p in travel.search_places("Goa", ["beaches"]).places}
HOTEL = travel.search_hotels("Goa", GOA.start_date, GOA.end_date).hotels[2]


def day(d, weather, *names):
    acts = [PLACES[n] for n in names]
    return DayPlan(date=date(2027, 1, d), weather=weather, activities=acts, cost_inr=0)


def plan(**overrides):
    def flight(d):
        t = datetime(2027, 1, d, 6)
        return FlightOption(
            airline="X",
            flight_no="X1",
            origin="A",
            destination="B",
            depart=t,
            arrive=t,
            stops=0,
            price_inr=1,
            source="m",
        )

    base = {
        "request": GOA,
        "outbound": flight(10),
        "inbound": flight(13),
        "hotel": HotelChoice(hotel=HOTEL, nights=3, rooms=1, total_inr=1),
        "days": [
            day(10, "sunny", "Baga Beach"),
            day(11, "sunny", "Fort Aguada"),
            day(12, "rain", "Se Cathedral"),
            day(13, "sunny", "Palolem Beach"),
        ],
        "budget": BudgetSummary(
            budget_inr=100,
            flights_inr=0,
            hotel_inr=0,
            activities_inr=0,
            food_inr=0,
            total_inr=50,
            remaining_inr=50,
            within_budget=True,
        ),
        "review": CriticReview(passed=True, rounds=0),
    }
    return TripPlan(**(base | overrides))


def test_outcome_of_each_path():
    assert checks.outcome_of(False, None) == "follow_up"
    assert checks.outcome_of(True, plan()) == "plan"
    rejected = TripPlan(request=GOA, warnings=["Supervisor: cannot plan this trip. No data"])
    assert checks.outcome_of(True, rejected) == "rejected"


def test_parse_check_compares_only_stated_fields():
    expect = {"destination": "Goa", "start_date": "2027-01-10", "travellers": 2}
    assert checks.check_parse(expect, GOA, [])[0]
    ok, detail = checks.check_parse({"budget_inr": 1}, GOA, [])
    assert not ok and "budget_inr: expected 1, got 100000" in detail


def test_parse_check_compares_missing_fields_in_any_order():
    assert checks.check_parse({"missing": ["end_date", "start_date"]}, GOA, ["start_date", "end_date"])[0]
    assert not checks.check_parse({"missing": ["budget_inr"]}, GOA, [])[0]


def test_destination_match_ignores_case_and_country():
    assert checks.check_parse(
        {"destination": "goa"}, GOA.model_copy(update={"destination": "Goa, India"}), []
    )[0]


def test_budget_check():
    assert checks.check_budget({}, plan()) is None  # no expectation → not applicable
    assert checks.check_budget({"within_budget": True}, plan())[0]
    over = plan().budget.model_copy(update={"within_budget": False})
    assert checks.check_budget(
        {"within_budget": False}, plan(budget=over, review=CriticReview(passed=False, rounds=2))
    )[0]


def test_over_budget_plan_passed_by_critic_is_a_failure():
    over = plan().budget.model_copy(update={"within_budget": False})
    ok, detail = checks.check_budget({"within_budget": False}, plan(budget=over))
    assert not ok and "critic passed it" in detail


def test_good_plan_passes_every_plan_check():
    assert all(check(plan())[0] for check in checks.PLAN_CHECKS.values())


def test_dates_check_catches_wrong_flight_and_missing_day():
    p = plan(days=plan().days[:3], inbound=plan().outbound)
    ok, detail = checks.check_dates(p)
    assert not ok and "do not cover" in detail and "return flight" in detail


def test_grounded_check_catches_invented_place_and_hotel():
    fake = PLACES["Baga Beach"].model_copy(update={"name": "Secret Lagoon"})
    fake_hotel = HOTEL.model_copy(update={"name": "Ghost Inn"})
    p = plan(
        days=[DayPlan(date=date(2027, 1, 10), weather="sunny", activities=[fake], cost_inr=0)],
        hotel=HotelChoice(hotel=fake_hotel, nights=3, rooms=1, total_inr=1),
    )
    ok, detail = checks.check_grounded(p)
    assert not ok and "Secret Lagoon" in detail and "Ghost Inn" in detail


def test_rain_empty_and_repeat_checks():
    p = plan(
        days=[
            day(10, "rain", "Baga Beach"),
            day(11, "sunny"),
            day(12, "sunny", "Fort Aguada"),
            day(13, "sunny", "Fort Aguada"),
        ]
    )
    assert not checks.check_rain(p)[0]
    assert not checks.check_full_days(p)[0]
    assert checks.check_no_repeats(p) == (False, "repeated: ['Fort Aguada']")


def test_interest_rate_and_invented_count():
    assert checks.interest_match_rate(plan()) == 0.5  # 2 beaches of 4 places
    assert checks.interest_match_rate(plan(days=[])) is None
    p = plan(warnings=["Itinerary agent: dropped 'X' (not in place search results)", "other"])
    assert checks.invented_places(p) == 1


def test_complete_check_needs_both_flights_and_a_hotel():
    assert checks.check_complete(plan())[0]
    ok, detail = checks.check_complete(plan(inbound=None, hotel=None))
    assert not ok and detail == "missing: return flight, hotel"
    day_trip = GOA.model_copy(update={"end_date": GOA.start_date})
    assert checks.check_complete(plan(request=day_trip, hotel=None))[0]


# --- edit evals and origin (eval v2) ---


def _days(*names):
    p = plan()
    return p.model_copy(
        update={
            "days": [
                d.model_copy(update={"activities": [PLACES[n] for n in ns]})
                for d, ns in zip(p.days, names, strict=False)
            ]
        }
    )


BEFORE = _days(["Baga Beach"], ["Fort Aguada"], ["Se Cathedral"], ["Palolem Beach"])


def test_edit_add_passes_when_place_lands_on_the_day():
    after = _days(["Baga Beach"], ["Fort Aguada", "Se Cathedral"], ["Se Cathedral"], ["Palolem Beach"])
    assert checks.check_edit(
        {"add": [2, "se cathedral"]}, BEFORE, after, [EditOp(op="add", day=2, name="x")]
    )[0]


def test_edit_add_fails_on_wrong_day():
    after = _days(["Baga Beach", "Se Cathedral"], ["Fort Aguada"], ["Se Cathedral"], ["Palolem Beach"])
    ok, detail = checks.check_edit({"add": [2, "Se Cathedral"]}, BEFORE, after, [])
    assert not ok and "not on day 2" in detail


def test_edit_remove_and_unwanted_side_changes():
    after = _days([], ["Fort Aguada"], ["Se Cathedral"], ["Palolem Beach"])
    assert checks.check_edit({"remove": [1, "Baga Beach"]}, BEFORE, after, [])[0]
    still = checks.check_edit({"remove": [1, "Baga Beach"]}, BEFORE, BEFORE, [])
    assert still == (False, "'Baga Beach' still on day 1")
    side = _days([], [], ["Se Cathedral"], ["Palolem Beach"])
    assert checks.check_edit({"remove": [1, "Baga Beach"]}, BEFORE, side, []) == (
        False,
        "also changed day(s) [2]",
    )


def test_edit_no_change_expected():
    assert checks.check_edit({"no_change": True}, BEFORE, BEFORE, [])[0]
    ok, detail = checks.check_edit({"no_change": True}, BEFORE, BEFORE, [EditOp(op="add", day=1, name="x")])
    assert not ok and detail.startswith("made unwanted edits")


def test_parse_check_includes_origin():
    assert checks.check_parse({"origin": "Delhi"}, GOA.model_copy(update={"origin": "Delhi"}), [])[0]
    ok, detail = checks.check_parse({"origin": "Delhi"}, GOA, [])
    assert not ok and "origin: expected Delhi, got Hyderabad" in detail

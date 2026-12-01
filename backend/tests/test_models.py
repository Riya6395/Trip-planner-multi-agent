from datetime import date, datetime

import pytest
from pydantic import ValidationError

from app.models import REQUIRED, DayPlan, FlightOption, ParseResult, Place, TripPlan, TripRequest


def test_defaults_for_a_new_request():
    r = TripRequest()
    assert r.origin == "Hyderabad" and r.travellers == 1
    assert r.destination is None and r.budget_inr is None
    assert r.interests == [] and r.diet is None


def test_parses_dates_from_iso_strings():
    r = TripRequest(start_date="2027-01-10", end_date="2027-01-14")
    assert r.start_date == date(2027, 1, 10) and r.end_date == date(2027, 1, 14)


@pytest.mark.parametrize(
    "bad", [{"travellers": 0}, {"travellers": 21}, {"budget_inr": 0}, {"budget_inr": -5}]
)
def test_rejects_out_of_range_values(bad):
    with pytest.raises(ValidationError):
        TripRequest(**bad)


def test_interests_lists_are_not_shared_between_requests():
    a, b = TripRequest(), TripRequest()
    a.interests.append("food")
    assert b.interests == []


def test_parse_result_complete_only_when_nothing_missing():
    assert ParseResult(request=TripRequest(), missing=[]).complete
    assert not ParseResult(request=TripRequest(), missing=["budget_inr"], question="?").complete
    assert REQUIRED == ("destination", "start_date", "end_date", "budget_inr")


# --- plan models (phase 3) ---


def test_empty_trip_plan_has_safe_defaults():
    p = TripPlan(request=TripRequest(destination="Goa"))
    assert p.outbound is None and p.hotel is None and p.budget is None
    assert p.days == [] and p.weather == [] and p.warnings == []


def test_flight_times_parse_from_json_strings():
    f = FlightOption.model_validate(
        {
            "airline": "X",
            "flight_no": "X1",
            "origin": "A",
            "destination": "B",
            "depart": "2027-01-10T06:10:00",
            "arrive": "2027-01-10T07:25:00",
            "stops": 0,
            "price_inr": 4200,
            "source": "mock:flights",
        }
    )
    assert f.depart == datetime(2027, 1, 10, 6, 10) and f.arrive > f.depart


def test_place_requires_source_and_defaults_to_no_match():
    with pytest.raises(ValidationError):
        Place(name="X", area="A", category="c", tags=[], cost_inr=0, hours=1, outdoor=True)
    p = Place(name="X", area="A", category="c", tags=[], cost_inr=0, hours=1, outdoor=True, source="mock")
    assert p.matches_interests is False


def test_trip_plan_round_trips_through_json():
    day = DayPlan(date=date(2027, 1, 10), weather="sunny", activities=[], cost_inr=0)
    p = TripPlan(request=TripRequest(destination="Goa"), days=[day], warnings=["w"])
    assert TripPlan.model_validate_json(p.model_dump_json()) == p

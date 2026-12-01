from datetime import date

import pytest
from pydantic import ValidationError

from app.models import REQUIRED, ParseResult, TripRequest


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

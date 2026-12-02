from datetime import date

import pytest

from app.tools import travel
from evals.checks import PARSE_FIELDS
from evals.run import load_scenarios

SCENARIOS = load_scenarios()
TRIPS = [s for s in SCENARIOS if "edit" not in s]
EDITS = [s for s in SCENARIOS if "edit" in s]


def test_unique_ids_and_counts():
    assert len(SCENARIOS) == 45 and len({s["id"] for s in SCENARIOS}) == 45
    assert len(EDITS) == 6


def test_covers_every_kind_of_request():
    cats = {s["category"] for s in SCENARIOS}
    assert {
        "easy",
        "tight_budget",
        "impossible_budget",
        "rain",
        "missing_info",
        "unsupported",
        "off_topic",
        "origin",
        "conversation",
        "edit",
    } <= cats
    assert {s["expect"]["outcome"] for s in TRIPS} == {"plan", "follow_up", "rejected"}


@pytest.mark.parametrize("s", TRIPS, ids=lambda s: s["id"])
def test_trip_expectations_are_well_formed(s):
    assert set(s["expect"]) <= {*PARSE_FIELDS, "outcome", "missing", "within_budget"}
    assert ("message" in s) != ("messages" in s)  # one message or a conversation
    for f in ("start_date", "end_date"):
        if f in s["expect"]:
            assert date.fromisoformat(s["expect"][f]) > date(2026, 12, 1)


@pytest.mark.parametrize("s", EDITS, ids=lambda s: s["id"])
def test_edit_scenarios_use_real_mock_places(s):
    known = {p.name for p in travel.search_places(s["edit"]["destination"]).places}
    assert all(name in known for day in s["edit"]["days"] for name in day)
    (kind,) = s["expect"]
    assert kind in {"add", "remove", "no_change"}
    if kind != "no_change":
        day, _ = s["expect"][kind]
        assert 1 <= day <= len(s["edit"]["days"])


def test_only_filter():
    assert [s["id"] for s in load_scenarios(["off-topic", "easy-goa"])] == ["easy-goa", "off-topic"]

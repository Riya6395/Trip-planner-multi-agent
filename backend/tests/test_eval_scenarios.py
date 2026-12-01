from datetime import date

import pytest

from evals.checks import PARSE_FIELDS
from evals.run import load_scenarios

SCENARIOS = load_scenarios()


def test_thirty_unique_scenarios():
    assert len(SCENARIOS) == 30
    assert len({s["id"] for s in SCENARIOS}) == 30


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
    } <= cats
    assert {s["expect"]["outcome"] for s in SCENARIOS} == {"plan", "follow_up", "rejected"}


@pytest.mark.parametrize("s", SCENARIOS, ids=lambda s: s["id"])
def test_expectations_are_well_formed(s):
    known = {*PARSE_FIELDS, "outcome", "missing", "within_budget"}
    assert set(s["expect"]) <= known
    for f in ("start_date", "end_date"):
        if f in s["expect"]:
            assert date.fromisoformat(s["expect"][f]) > date(2026, 12, 1)


def test_only_filter():
    assert [s["id"] for s in load_scenarios(["off-topic", "easy-goa"])] == ["easy-goa", "off-topic"]

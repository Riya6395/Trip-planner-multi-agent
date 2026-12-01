from datetime import date

import pytest

from app.agents.budget import summarise
from app.agents.editor import EditOp, EditRequest, apply_ops, describe, interpret
from app.models import CriticReview, DayPlan, TripPlan
from app.tools import travel
from tests.conftest import GOA
from tests.fakes import FakeLLM

pytestmark = pytest.mark.anyio

PLACES = travel.search_places("Goa").places
P = {p.name: p for p in PLACES}


def plan():
    days = [
        DayPlan(date=date(2027, 1, 10), weather="sunny", activities=[P["Baga Beach"]], cost_inr=0),
        DayPlan(date=date(2027, 1, 11), weather="rain", activities=[P["Goan Cooking Class"]], cost_inr=5000),
    ]
    budget = summarise(100000, flights_inr=16000, hotel_inr=13800, activities_inr=5000, food_inr=6000)
    return TripPlan(request=GOA, days=days, budget=budget, review=CriticReview(passed=True, rounds=0))


def test_add_known_place_uses_tool_data_and_retotals_budget():
    new, done = apply_ops(plan(), [EditOp(op="add", day=1, name="fort aguada")], PLACES)
    added = new.days[0].activities[-1]
    assert added.name == "Fort Aguada" and added.source == "mock:places"
    assert new.days[0].cost_inr == 50 * 2 and new.budget.activities_inr == 5100
    assert new.budget.total_inr == 16000 + 13800 + 5100 + 6000
    assert done == ["Added Fort Aguada to day 1."] and new.review.history == done


def test_add_own_item_is_marked_as_the_users():
    new, _ = apply_ops(plan(), [EditOp(op="add", day=2, name="Dinner at Thalassa", cost_inr=2000)], PLACES)
    item = new.days[1].activities[-1]
    assert item.source == "user:added" and item.category == "your own"
    assert new.days[1].cost_inr == (2500 + 2000) * 2


def test_remove_matches_partial_names():
    new, done = apply_ops(plan(), [EditOp(op="remove", day=2, name="cooking class")], PLACES)
    assert new.days[1].activities == [] and new.budget.activities_inr == 0
    assert done == ["Removed Goan Cooking Class from day 2."]


def test_impossible_edits_are_explained_not_applied():
    ops = [
        EditOp(op="add", day=9, name="Baga Beach"),
        EditOp(op="add", day=1, name="Baga Beach"),
        EditOp(op="remove", day=1, name="Louvre"),
    ]
    new, done = apply_ops(plan(), ops, PLACES)
    assert new.days == plan().days
    assert done == [
        "There is no day 9 (the trip has 2 days).",
        "Baga Beach is already on day 1.",
        "Couldn't find Louvre on day 1.",
    ]


def test_describe_lists_days_and_available_places():
    text = describe(plan(), PLACES[:2])
    assert "Day 1 (2027-01-10, sunny): Baga Beach" in text and "Places available:" in text


async def test_interpret_returns_model_ops_with_context():
    llm = FakeLLM(EditRequest(ops=[EditOp(op="add", day=1, name="Fort Aguada")]))
    ops = await interpret("add fort aguada on day 1", plan(), PLACES, llm)
    assert ops[0].name == "Fort Aguada"
    assert "Traveller: add fort aguada on day 1" in llm.messages[1][1]


@pytest.mark.parametrize(
    ("message", "cost"),
    [
        ("add dinner on day 2 for 2000", 2000),
        ("add spa ₹1,500", 1500),
        ("add show rs 3k", 3000),
        ("add a walk on day 1", None),
    ],
)
async def test_interpret_reads_price_from_message_when_model_misses_it(message, cost):
    llm = FakeLLM(EditRequest(ops=[EditOp(op="add", day=1, name="x")]))
    assert (await interpret(message, plan(), PLACES, llm))[0].cost_inr == cost


async def test_interpret_keeps_model_price():
    llm = FakeLLM(EditRequest(ops=[EditOp(op="add", day=1, name="x", cost_inr=700)]))
    assert (await interpret("add x for 2000", plan(), PLACES, llm))[0].cost_inr == 700

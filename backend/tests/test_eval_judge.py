import pytest

from evals.judge import JudgeScore, describe, judge_plan
from tests.fakes import FakeLLM
from tests.test_eval_checks import plan

pytestmark = pytest.mark.anyio


def test_description_has_trip_hotel_days_and_budget():
    text = describe(plan())
    assert text.startswith("Trip: Goa, 2027-01-10 to 2027-01-13, 2 traveller(s), budget ₹100,000")
    assert "Hotel: Panjim Inn Heritage in Panaji" in text
    assert "2027-01-12 (rain): Se Cathedral (Old Goa, church, indoor)" in text
    assert text.endswith("Total cost ₹50 (within budget)")


def test_description_marks_empty_days():
    p = plan()
    p.days[0].activities.clear()
    assert "2027-01-10 (sunny): nothing planned" in describe(p)


async def test_returns_model_score():
    score = JudgeScore(interest_fit=4, pacing=3, overall=4, reason="ok")
    llm = FakeLLM(score)
    assert await judge_plan(plan(), llm) == score
    assert "strict travel-plan reviewer" in llm.messages[0][1]


async def test_judge_failure_returns_none():
    assert await judge_plan(plan(), FakeLLM(error=TimeoutError())) is None


def test_scores_must_be_1_to_5():
    with pytest.raises(ValueError):
        JudgeScore(interest_fit=6, pacing=3, overall=3, reason="x")

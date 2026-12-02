import pytest

from app.agents.editor import EditOp, EditRequest
from app.agents.itinerary import DraftDay, ItineraryDraft
from app.models import TripRequest
from evals import run
from evals.judge import JudgeScore
from tests.fakes import FakeLLM

pytestmark = pytest.mark.anyio

GOA_PARSED = TripRequest(
    destination="Goa", start_date="2027-01-10", end_date="2027-01-14", budget_inr=60000, interests=["beaches"]
)
DRAFT = ItineraryDraft(
    days=[
        DraftDay(places=[n])
        for n in ["Baga Beach", "Fort Aguada", "Se Cathedral", "Palolem Beach", "Goa State Museum"]
    ]
)


class ScriptedLLM(FakeLLM):
    """Parser gets a TripRequest, itinerary gets a draft, judge gets a score."""

    def __init__(self, request, draft=DRAFT, score=None):
        super().__init__()
        self.answers = {TripRequest: request, ItineraryDraft: draft, JudgeScore: score}

    def with_structured_output(self, schema, **kwargs):
        self.result = self.answers[schema]
        return self


SCENARIO = {
    "id": "easy-goa",
    "category": "easy",
    "message": "Goa",
    "expect": {"outcome": "plan", "destination": "Goa", "budget_inr": 60000, "within_budget": True},
}


async def test_full_plan_scenario_runs_all_checks(mcp_tools):
    r = await run.run_scenario(SCENARIO, ScriptedLLM(GOA_PARSED), mcp_tools)
    assert r["outcome"] == "plan" and r["error"] is None
    assert set(r["checks"]) == {
        "complete",
        "outcome",
        "parse",
        "budget",
        "dates",
        "grounded",
        "no_rain_outdoor",
        "no_empty_days",
        "no_repeats",
    }
    assert all(c["passed"] for c in r["checks"].values())
    assert r["critic_rounds"] == 0 and r["invented_places"] == 0 and "judge" not in r


async def test_follow_up_scenario_skips_plan_checks(mcp_tools):
    s = {
        "id": "m",
        "category": "missing_info",
        "message": "Tokyo",
        "expect": {"outcome": "follow_up", "missing": ["start_date", "end_date", "budget_inr"]},
    }
    r = await run.run_scenario(s, ScriptedLLM(TripRequest(destination="Tokyo")), mcp_tools)
    assert r["outcome"] == "follow_up" and set(r["checks"]) == {"outcome", "parse"}
    assert all(c["passed"] for c in r["checks"].values())


async def test_crash_is_reported_not_raised(mcp_tools):
    r = await run.run_scenario(SCENARIO, FakeLLM(error=RuntimeError("model gone")), mcp_tools)
    assert r["error"] == "RuntimeError: model gone"
    assert r["checks"]["outcome"]["passed"] is False


async def test_judge_score_is_recorded(mcp_tools):
    score = JudgeScore(interest_fit=4, pacing=4, overall=5, reason="good")
    llm = ScriptedLLM(GOA_PARSED, score=score)
    r = await run.run_scenario(SCENARIO, llm, mcp_tools, judge_llm=llm)
    assert r["judge"]["overall"] == 5


def test_summary_and_markdown():
    rows = [
        {
            "id": "a",
            "category": "easy",
            "outcome": "plan",
            "latency_s": 2,
            "tokens": 100,
            "error": None,
            "checks": {"outcome": {"passed": True, "detail": ""}, "dates": {"passed": True, "detail": ""}},
            "critic_rounds": 1,
            "critic_passed": True,
            "invented_places": 2,
            "interest_match": 0.5,
            "judge": {"overall": 4, "interest_fit": 4, "pacing": 3},
        },
        {
            "id": "b",
            "category": "rain",
            "outcome": "plan",
            "latency_s": 4,
            "tokens": 300,
            "error": None,
            "checks": {
                "outcome": {"passed": True, "detail": ""},
                "dates": {"passed": False, "detail": "bad"},
            },
            "critic_rounds": 0,
            "invented_places": 0,
            "interest_match": 1.0,
        },
    ]
    s = run.summarise(rows)
    assert s["fully_passed"] == 1 and s["checks"]["dates"] == (1, 2)
    assert s["revised_by_critic"] == 1 and s["fixed_by_critic"] == 1 and s["invented_places_caught"] == 2
    assert s["avg_latency_s"] == 3 and s["avg_tokens"] == 200 and s["judge_overall"] == 4
    md = run.to_markdown(s, rows, {"label": "t", "model": "m", "when": "now"})
    assert "| **Scenarios fully passed** | **1/2 (50%)** |" in md
    assert "- `b` **dates**: bad" in md


async def test_main_writes_json_and_markdown(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "get_llm", lambda: ScriptedLLM(GOA_PARSED))
    summary = await run.main(["--only", "easy-goa", "--label", "t", "--out", str(tmp_path)])
    assert summary["scenarios"] == 1
    assert (tmp_path / "t.json").exists() and (tmp_path / "t.md").read_text().startswith("# Eval results — t")


# --- conversations and edits (eval v2) ---


class SequenceLLM(ScriptedLLM):
    """Parser gets one TripRequest per message, in order."""

    def __init__(self, requests):
        super().__init__(requests[0])
        self.requests = list(requests)

    def with_structured_output(self, schema, **kwargs):
        super().with_structured_output(schema)
        if schema is TripRequest:
            self.result = self.requests.pop(0) if len(self.requests) > 1 else self.requests[0]
        return self


async def test_conversation_scenario_builds_on_each_reply(mcp_tools):
    s = {
        "id": "c",
        "category": "conversation",
        "messages": ["goa 30k", "10 jan 2027", "5 days"],
        "expect": {
            "outcome": "plan",
            "destination": "Goa",
            "start_date": "2027-01-10",
            "end_date": "2027-01-14",
        },
    }
    llm = SequenceLLM(
        [
            TripRequest(destination="Goa", budget_inr=30000),
            TripRequest(start_date="2027-01-10"),
            TripRequest(),
        ]
    )  # "5 days" is filled by the parser's code fallback
    r = await run.run_scenario(s, llm, mcp_tools)
    assert r["outcome"] == "plan" and r["checks"]["parse"]["passed"], r["checks"]["parse"]


async def test_conversation_that_stays_incomplete_is_a_follow_up(mcp_tools):
    s = {
        "id": "c",
        "category": "conversation",
        "messages": ["goa 30k", "10 jan 2027"],
        "expect": {"outcome": "follow_up", "missing": ["end_date"]},
    }
    llm = SequenceLLM(
        [TripRequest(destination="Goa", budget_inr=30000), TripRequest(start_date="2027-01-10")]
    )
    r = await run.run_scenario(s, llm, mcp_tools)
    assert r["outcome"] == "follow_up" and all(c["passed"] for c in r["checks"].values())


EDIT = {
    "id": "e",
    "category": "edit",
    "edit": {
        "destination": "Goa",
        "days": [["Baga Beach"], ["Se Cathedral"]],
        "message": "add Fort Aguada on day 2",
    },
    "expect": {"add": [2, "Fort Aguada"]},
}


async def test_edit_scenario_passes_when_model_ops_are_right():
    llm = FakeLLM(EditRequest(ops=[EditOp(op="add", day=2, name="Fort Aguada")]))
    r = await run.run_scenario(EDIT, llm, tools=None)
    assert r["outcome"] == "edit" and r["checks"]["edit"] == {
        "passed": True,
        "detail": "add Fort Aguada on day 2",
    }
    assert "Traveller: add Fort Aguada on day 2" in llm.messages[1][1]


async def test_edit_scenario_fails_on_wrong_day_and_reports_crashes():
    wrong = await run.run_scenario(
        EDIT, FakeLLM(EditRequest(ops=[EditOp(op="add", day=1, name="Fort Aguada")])), None
    )
    assert not wrong["checks"]["edit"]["passed"]
    crash = await run.run_scenario(EDIT, FakeLLM(error=TimeoutError("slow")), None)
    assert crash["error"] == "TimeoutError: slow" and not crash["checks"]["edit"]["passed"]


def test_edit_base_plan_is_built_from_mock_places():
    plan = run.edit_base_plan(EDIT["edit"])
    assert [[a.name for a in d.activities] for d in plan.days] == [["Baga Beach"], ["Se Cathedral"]]
    assert plan.request.end_date.isoformat() == "2027-01-11" and plan.budget.total_inr == 0

import logging
from datetime import date

import pytest
from langgraph.errors import GraphInterrupt

from app.graph.tracking import status_of, tracked
from app.models import CriticReview
from tests.conftest import GOA

pytestmark = pytest.mark.anyio
STATE = {"request": GOA}


@pytest.mark.parametrize(
    ("agent", "update", "status"),
    [
        ("supervisor", {"city": object(), "allocation": {}}, "ok"),
        ("supervisor", {"warnings": ["Supervisor: cannot plan"]}, "failed"),
        ("flight", {"outbound": object(), "inbound": None}, "failed"),
        (
            "revise_flight",
            {"outbound": object(), "inbound": object(), "warnings": ["over budget"]},
            "warning",
        ),
        ("hotel", {"hotel": None, "warnings": ["down"]}, "failed"),
        ("weather", {"weather": [], "warnings": ["down"]}, "failed"),
        ("itinerary", {"days": [object()]}, "ok"),
        ("budget", {"warnings": []}, "failed"),
        ("critic", {"next": "revise_hotel", "history": ["Round 1"]}, "warning"),
        ("critic", {"review": CriticReview(passed=True, rounds=0), "next": "__end__"}, "ok"),
        ("critic", {"review": CriticReview(passed=False, rounds=2), "next": "__end__"}, "warning"),
        ("approval", {}, "ok"),
    ],
)
def test_status_rules(agent, update, status):
    assert status_of(agent, update, STATE) == status


def test_day_trip_without_hotel_is_not_a_failure():
    day_trip = {"request": GOA.model_copy(update={"end_date": date(2027, 1, 10)})}
    assert status_of("hotel", {"hotel": None}, day_trip) == "ok"


async def test_failed_async_agent_logs_error_with_reason(caplog):
    async def hotel_agent(state, runtime):
        return {"hotel": None, "warnings": ["Hotel agent: search_hotels: tool server unreachable"]}

    with caplog.at_level(logging.INFO, logger="trip.agents"):
        out = await tracked("hotel", hotel_agent)(STATE, runtime=None)
    assert out["hotel"] is None  # the update passes through unchanged
    [rec] = caplog.records
    assert rec.levelno == logging.ERROR
    assert "✗ hotel" in rec.getMessage() and "FAILED" in rec.getMessage()
    assert "Goa 2027-01-10 · Hotel agent: search_hotels: tool server unreachable" in rec.getMessage()


def test_ok_sync_agent_logs_info_without_detail(caplog):
    def critic(state):
        return {"review": CriticReview(passed=True, rounds=0), "next": "__end__"}

    with caplog.at_level(logging.INFO, logger="trip.agents"):
        tracked("critic", critic)(STATE)
    [rec] = caplog.records
    assert (
        rec.levelno == logging.INFO
        and rec.getMessage().startswith("✓ critic")
        and "·" not in rec.getMessage()
    )


async def test_crash_is_logged_with_agent_name_and_reraised(caplog):
    async def weather(state, runtime):
        raise ValueError("bad data")

    with caplog.at_level(logging.INFO, logger="trip.agents"), pytest.raises(ValueError):
        await tracked("weather", weather)(STATE, runtime=None)
    assert "✗ weather" in caplog.records[0].getMessage() and "CRASHED" in caplog.records[0].getMessage()
    assert "ValueError: bad data" in caplog.records[0].getMessage()


def test_approval_pause_is_not_a_crash(caplog):
    def approval(state):
        raise GraphInterrupt(())

    with caplog.at_level(logging.INFO, logger="trip.agents"), pytest.raises(GraphInterrupt):
        tracked("approval", approval)(STATE)
    assert (
        caplog.records[0].levelno == logging.INFO
        and "waiting for the traveller" in caplog.records[0].getMessage()
    )


def test_wrapper_keeps_the_signature_langgraph_reads():
    import inspect

    async def agent(state, runtime):
        return {}

    assert list(inspect.signature(tracked("x", agent)).parameters) == ["state", "runtime"]
    assert inspect.iscoroutinefunction(tracked("x", agent))


async def test_every_graph_agent_is_logged(mcp_tools, caplog):
    from app.graph.build import run_plan
    from tests.fakes import FakeLLM
    from tests.test_graph import DRAFT

    with caplog.at_level(logging.INFO, logger="trip.agents"):
        await run_plan(GOA, mcp_tools, FakeLLM(DRAFT))
    agents = {r.getMessage().split()[1] for r in caplog.records}
    assert {"supervisor", "flight", "hotel", "weather", "approval", "itinerary", "budget", "critic"} <= agents

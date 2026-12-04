import json

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from app.api import trips
from app.graph.build import SERDE, build_graph
from app.llm import get_llm
from app.main import app
from app.tools.client import open_tools
from app.tools.mcp_server import server
from tests.fakes import FakeLLM
from tests.test_graph import DRAFT

BODY = {
    "destination": "Goa",
    "start_date": "2027-01-10",
    "end_date": "2027-01-13",
    "travellers": 2,
    "budget_inr": 100000,
    "interests": ["beaches"],
}


@pytest.fixture
def client(monkeypatch):
    app.state.trip_graph = build_graph(checkpointer=InMemorySaver(serde=SERDE))
    app.dependency_overrides[get_llm] = lambda: FakeLLM(DRAFT)
    monkeypatch.setattr(trips, "open_tools", lambda: open_tools(server))  # in-process MCP
    yield TestClient(app)
    app.dependency_overrides.clear()


def events(res) -> list[dict]:
    assert res.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]


def test_start_streams_agent_steps_then_asks_for_approval(client):
    ev = events(client.post("/api/trips", json=BODY))
    assert ev[0]["type"] == "started" and ev[-1]["type"] == "approval"
    steps = [e["node"] for e in ev if e["type"] == "step"]
    assert steps[0] == "supervisor" and set(steps[1:]) == {"flight", "hotel", "weather"}
    assert len(ev[-1]["hotel_options"]) == 5


def test_resume_finishes_the_plan(client):
    tid = events(client.post("/api/trips", json=BODY))[0]["thread_id"]
    assert client.get(f"/api/trips/{tid}").json()["status"] == "waiting_approval"
    ev = events(client.post(f"/api/trips/{tid}/resume", json={"hotel": "Colva Beach Retreat"}))
    assert [e["node"] for e in ev if e["type"] == "step"][:2] == ["approval", "itinerary"]
    assert ev[-1]["type"] == "plan" and ev[-1]["plan"]["hotel"]["hotel"]["name"] == "Colva Beach Retreat"
    assert client.get(f"/api/trips/{tid}").json()["status"] == "done"


def test_bad_requests(client):
    assert client.post("/api/trips", json={"destination": "Goa"}).status_code == 422
    assert client.post("/api/trips", json={**BODY, "end_date": "2027-01-01"}).status_code == 422
    assert client.get("/api/trips/nope").status_code == 404
    assert client.post("/api/trips/nope/resume", json={}).status_code == 404


def test_resume_twice_is_rejected(client):
    tid = events(client.post("/api/trips", json=BODY))[0]["thread_id"]
    events(client.post(f"/api/trips/{tid}/resume", json={}))
    assert client.post(f"/api/trips/{tid}/resume", json={}).status_code == 409


def test_unsupported_city_ends_without_approval(client):
    ev = events(client.post("/api/trips", json={**BODY, "destination": "Atlantis"}))
    assert next(e for e in ev if e["type"] == "step")["message"] == "Supervisor: cannot plan this trip"
    assert ev[-1]["type"] == "plan" and ev[-1]["plan"]["days"] == []


def test_failure_ends_stream_with_error_event(client, monkeypatch):
    def broken():
        raise OSError("cannot spawn")

    monkeypatch.setattr(trips, "open_tools", broken)
    ev = events(client.post("/api/trips", json=BODY))
    assert ev[-1] == {"type": "error", "message": "Planning failed. Try again."}


@pytest.mark.parametrize(
    ("node", "update", "text"),
    [
        ("weather", {"weather": []}, "Weather agent: dry all trip"),
        ("approval", {}, "Approval: not needed"),
        (
            "critic",
            {"history": ["Round 1: sent hotel agent back: x"]},
            "Critic: Round 1: sent hotel agent back: x",
        ),
        ("revise_itinerary", {"days": []}, "(revision) Itinerary agent: 0 days, 0 activities"),
        ("supervisor", {"warnings": ["x"]}, "Supervisor: cannot plan this trip"),
    ],
)
def test_step_descriptions(node, update, text):
    assert trips.describe_step(node, update) == text


def test_resume_with_chosen_flight(client):
    ev = events(client.post("/api/trips", json=BODY))
    tid, approval = ev[0]["thread_id"], ev[-1]
    assert len(approval["outbound_options"]) == 4 and len(approval["inbound_options"]) == 4
    pick = next(f for f in approval["outbound_options"] if f["flight_no"] == "6E 6411")
    done = events(
        client.post(f"/api/trips/{tid}/resume", json={"outbound": f"{pick['flight_no']}@{pick['depart']}"})
    )
    plan = done[-1]["plan"]
    assert plan["outbound"]["flight_no"] == "6E 6411"
    assert "You chose IndiGo 6E 6411 (outbound)" in plan["review"]["history"]


def test_stream_carries_the_behind_the_scenes_trace(client):
    ev = events(client.post("/api/trips", json=BODY))
    assert ev[0]["phase"] == "until approval"
    graph = next(e for e in ev if e["type"] == "graph")
    assert {"supervisor", "flight", "critic"} <= set(graph["nodes"])
    assert {"from": "itinerary", "to": "budget", "conditional": False} in graph["edges"]
    started = [e["node"] for e in ev if e["type"] == "node_start"]
    traces = {e["node"]: e for e in ev if e["type"] == "trace"}
    assert started[0] == "supervisor" and {"flight", "hotel", "weather"} <= set(traces)
    assert "request" in traces["supervisor"]["reads"] and "city" in traces["supervisor"]["writes"]
    assert any(c["kind"] == "mcp" for c in traces["flight"]["calls"])
    assert traces["approval"]["status"] == "waiting"

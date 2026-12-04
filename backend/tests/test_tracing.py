"""Behind-the-scenes trace: recorder, read tracking, tool and LLM call recording."""

import uuid

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from app.graph import tracing
from app.models import HotelOption

pytestmark = pytest.mark.anyio


@pytest.fixture
def rec():
    r = tracing.Recorder()
    token = tracing.recorder.set(r)
    node = tracing.current_node.set("flight")
    yield r
    tracing.current_node.reset(node)
    tracing.recorder.reset(token)


class Tools:
    async def call(self, name, **args):
        if name == "broken":
            raise TimeoutError("tool server down")
        return {"flights": [1, 2, 3]}

    async def specs(self):
        return [{"name": "search_flights"}]


def test_read_tracker_records_each_key_once_in_order():
    state = tracing.ReadTracker({"request": 1, "city": 2, "hotel": None})
    assert state["city"] == 2 and state.get("request") == 1 and state["city"] == 2
    assert state.get("missing", "x") == "x"
    assert state.read == ["city", "request", "missing"]
    assert dict(state) == {"request": 1, "city": 2, "hotel": None}  # still a normal dict for the agent


def test_short_and_clip_summaries():
    hotel = HotelOption(name="Sea View", area="Baga", rating=4.2, price_per_night_inr=3000, source="mock")
    assert tracing.short(hotel) == "HotelOption (Sea View)"
    assert tracing.short([hotel, hotel]) == "list of 2 HotelOption"
    assert tracing.short([]) == "list of 0"
    assert tracing.short({"a": 1}) == "{a: 1}"
    assert tracing.clip("abc", 5) == "abc"
    assert tracing.clip("abcdefgh", 3) == "abc… (+5 chars)"


async def test_recording_tools_logs_ok_and_failed_calls_under_the_current_agent(rec):
    tools = tracing.RecordingTools(Tools())
    assert await tools.call("search_flights", city="Goa") == {"flights": [1, 2, 3]}
    with pytest.raises(TimeoutError):
        await tools.call("broken")
    assert await tools.specs() == [{"name": "search_flights"}]
    ok, failed = rec.calls["flight"]
    assert (
        ok["kind"] == "mcp"
        and ok["args"] == {"city": "Goa"}
        and ok["ok"]
        and ok["result"] == "{flights: list of 3 int}"
    )
    assert not failed["ok"] and failed["result"] == "TimeoutError: tool server down"


async def test_traced_without_a_recorder_just_runs_the_call():
    async def call():
        return 42

    assert tracing.recorder.get() is None
    assert await tracing.traced("a2a", "weather-agent", {}, call()) == 42


def test_step_record_collects_the_agent_calls_and_skips_warnings_in_writes(rec):
    rec.add_call("flight", {"kind": "mcp", "name": "search_flights"})
    rec.add_call(None, {"kind": "llm"})  # a call outside any agent goes under "?"
    step = tracing.step_record(
        "revise_flight", "warning", 0, rec, ["request"], {"outbound": "6E 1", "warnings": ["w"]}
    )
    assert step["agent"] == "flight" and step["status"] == "warning" and step["calls"] == []
    assert step["writes"] == {"outbound": "6E 1"} and step["warnings"] == ["w"]
    step = tracing.step_record("flight", "ok", 0, rec, [], None)
    assert step["calls"] == [{"kind": "mcp", "name": "search_flights"}] and step["writes"] == {}
    assert "flight" not in rec.calls and rec.calls["?"] == [{"kind": "llm"}]
    rec.steps.append(step)
    assert rec.drain() == [step] and rec.drain() == []


async def test_llm_trace_records_prompt_output_tokens_and_errors(rec):
    trace = tracing.LLMTrace(rec)
    meta = {"langgraph_node": "itinerary", "ls_model_name": "qwen3.5:4b"}
    run = uuid.uuid4()
    await trace.on_chat_model_start(
        {}, [[SystemMessage("plan"), HumanMessage("Goa")]], run_id=run, metadata=meta
    )
    msg = AIMessage("day 1", usage_metadata={"input_tokens": 5, "output_tokens": 3, "total_tokens": 8})
    await trace.on_llm_end(LLMResult(generations=[[ChatGeneration(message=msg)]]), run_id=run)
    (call,) = rec.calls["itinerary"]
    assert call["name"] == "qwen3.5:4b" and call["prompt"] == "[system] plan\n\n[human] Goa"
    assert call["output"] == "day 1" and call["tokens"] == 8 and call["ok"]

    bad = uuid.uuid4()
    await trace.on_chat_model_start({}, [[HumanMessage("x")]], run_id=bad, metadata={})
    await trace.on_llm_error(ValueError("bad json"), run_id=bad)
    assert rec.calls["?"][0]["ok"] is False and rec.calls["?"][0]["output"] == "ValueError: bad json"
    await trace.on_llm_end(
        LLMResult(generations=[[ChatGeneration(message=msg)]]), run_id=uuid.uuid4()
    )  # unknown run: ignored
    assert trace.pending == {}

"""Interactive planning API: stream each agent's progress (SSE), pause for approval, resume.

POST /api/trips                    start planning, stream events until approval or done
POST /api/trips/{thread_id}/resume send the approval decision, stream until done
GET  /api/trips/{thread_id}        current status + plan (state is saved in Postgres)
"""

import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.language_models import BaseChatModel
from langgraph.types import Command
from pydantic import BaseModel

from app.graph import tracing
from app.graph.build import plan_from_state
from app.graph.state import Deps
from app.llm import get_llm
from app.memory import preferences_from
from app.models import REQUIRED, TripRequest
from app.observability import tracing_callbacks, track_usage
from app.tools.client import open_tools

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/trips")


class Decision(BaseModel):
    approve: bool = True
    hotel: str | None = None  # name of another offered hotel
    outbound: str | None = None  # key of another offered flight: "<flight_no>@<depart ISO time>"
    inbound: str | None = None


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


def describe_step(node: str, update: dict | None) -> str:
    """One human-readable line per agent step, for the live timeline."""
    u = update or {}
    agent = node.removeprefix("revise_")
    prefix = "(revision) " if node.startswith("revise_") else ""
    if agent == "supervisor":
        if "city" not in u:
            return "Supervisor: cannot plan this trip"
        a = u["allocation"]
        return (
            f"Supervisor: planning {u['city'].city}; budget split flights ₹{a['flights']:,}, "
            f"hotel ₹{a['hotel']:,}, daily ₹{a['daily']:,}"
        )
    if agent == "flight":
        legs = [f for f in (u.get("outbound"), u.get("inbound")) if f]
        return f"{prefix}Flight agent: " + (
            ", ".join(f"{f.flight_no} ₹{f.price_inr:,}" for f in legs) or "no flights"
        )
    if agent == "hotel":
        h = u.get("hotel")
        return f"{prefix}Hotel agent: " + (
            f"{h.hotel.name}, {h.nights} nights, ₹{h.total_inr:,}" if h else "no hotel"
        )
    if agent == "weather":
        rainy = sum(d.condition == "rain" for d in u.get("weather", []))
        return f"Weather agent: {rainy} rainy day(s)" if rainy else "Weather agent: dry all trip"
    if agent == "approval":
        return "Approval: " + ("; ".join(u.get("history", [])) or "not needed")
    if agent == "itinerary":
        days = u.get("days", [])
        return f"{prefix}Itinerary agent: {len(days)} days, {sum(len(d.activities) for d in days)} activities"
    if agent == "budget":
        b = u.get("budget")
        return (
            f"Budget agent: ₹{b.total_inr:,} of ₹{b.budget_inr:,} ({'within' if b.within_budget else 'over'})"
        )
    if agent == "critic":
        if "review" in u:
            return (
                "Critic: plan passed"
                if u["review"].passed
                else f"Critic: done, {len(u['review'].issues)} issue(s) left"
            )
        return f"Critic: {u['history'][0]}"
    return node


def graph_shape(graph) -> dict:
    """Nodes and edges of the agent graph, for drawing it in the UI."""
    g = graph.get_graph()
    nodes = [n for n in g.nodes if not n.startswith("__")]
    edges = [
        {"from": e.source, "to": e.target, "conditional": e.conditional}
        for e in g.edges
        if not e.source.startswith("__") and not e.target.startswith("__")
    ]
    return {"nodes": nodes, "edges": edges}


async def _stream(
    request: Request, graph_input: Any, thread_id: str, llm: BaseChatModel, user_id: str | None = None
) -> AsyncIterator[str]:
    graph = request.app.state.trip_graph
    config = {"configurable": {"thread_id": thread_id}}
    rec = tracing.Recorder()  # behind-the-scenes trace for the UI
    run_config = {
        **config,
        "callbacks": [*tracing_callbacks(), tracing.LLMTrace(rec)],
        "run_name": "plan_trip",
    }
    phase = "after approval" if isinstance(graph_input, Command) else "until approval"
    yield _sse({"type": "started", "thread_id": thread_id, "phase": phase})
    yield _sse({"type": "graph", **graph_shape(graph)})
    token = tracing.recorder.set(rec)  # graph tasks copy this context, so every agent records into rec
    try:
        with track_usage() as usage:
            async with open_tools() as tools:
                deps = Deps(tools=tracing.RecordingTools(tools), llm=llm)
                async for mode, data in graph.astream(
                    graph_input, run_config, context=deps, stream_mode=["updates", "tasks"]
                ):
                    if mode == "tasks":
                        if "input" in data:  # a task starting (finishing tasks come through "updates")
                            yield _sse({"type": "node_start", "node": data["name"], "t_ms": rec.ms()})
                        continue
                    for node, update in data.items():
                        if node == "__interrupt__":
                            continue
                        message = describe_step(node, update)
                        warnings = (update or {}).get("warnings", [])
                        yield _sse({"type": "step", "node": node, "message": message, "warnings": warnings})
                    for step in rec.drain():
                        yield _sse({"type": "trace", **step})
        for step in rec.drain():
            yield _sse({"type": "trace", **step})
        snapshot = await graph.aget_state(config)
        if snapshot.interrupts:
            yield _sse({"type": "approval", "thread_id": thread_id, **snapshot.interrupts[0].value})
        else:
            plan = plan_from_state(snapshot.values).model_copy(update={"usage": usage})
            if user_id and plan.days:
                await request.app.state.memory.remember(user_id, preferences_from(plan.request))
            yield _sse({"type": "plan", "plan": plan.model_dump(mode="json")})
    except Exception:  # the stream must end with an event the UI understands
        log.exception("planning stream failed")
        yield _sse({"type": "error", "message": "Planning failed. Try again."})
    finally:
        tracing.recorder.reset(token)


def _streaming(gen: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(gen, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("")
async def start_trip(
    trip: TripRequest,
    request: Request,
    llm: Annotated[BaseChatModel, Depends(get_llm)],
    user_id: Annotated[str | None, Header(alias="X-User-Id", max_length=64)] = None,
) -> StreamingResponse:
    missing = [f for f in REQUIRED if getattr(trip, f) is None]
    if missing:
        raise HTTPException(422, f"Missing: {', '.join(missing)}. Use /api/parse to fill them in first.")
    if trip.end_date < trip.start_date:
        raise HTTPException(422, "end_date is before start_date")
    thread_id = str(uuid.uuid4())
    graph_input = {"request": trip, "warnings": [], "interactive": True}
    return _streaming(_stream(request, graph_input, thread_id, llm, user_id))


async def _waiting(request: Request, thread_id: str):
    snapshot = await request.app.state.trip_graph.aget_state({"configurable": {"thread_id": thread_id}})
    if not snapshot.values:
        raise HTTPException(404, "No trip with that id")
    return snapshot


@router.post("/{thread_id}/resume")
async def resume_trip(
    thread_id: str,
    decision: Decision,
    request: Request,
    llm: Annotated[BaseChatModel, Depends(get_llm)],
    user_id: Annotated[str | None, Header(alias="X-User-Id", max_length=64)] = None,
) -> StreamingResponse:
    snapshot = await _waiting(request, thread_id)
    if not snapshot.interrupts:
        raise HTTPException(409, "This trip is not waiting for approval")
    choice = decision.model_dump(include={"hotel", "outbound", "inbound"}, exclude_none=True)
    resume = choice or {"approve": True}
    return _streaming(_stream(request, Command(resume=resume), thread_id, llm, user_id))


@router.get("/{thread_id}")
async def get_trip(thread_id: str, request: Request) -> dict:
    snapshot = await _waiting(request, thread_id)
    if snapshot.interrupts:
        return {"status": "waiting_approval", "approval": snapshot.interrupts[0].value}
    status = "done" if not snapshot.next else "running"
    return {"status": status, "plan": plan_from_state(snapshot.values).model_dump(mode="json")}

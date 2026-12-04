"""Agent tracking: one terminal line per agent step, so a failing agent is visible at a glance.

✓ flight     ok       0.41s  Goa 2027-01-10
✗ hotel      FAILED   0.02s  Goa 2027-01-10 · Hotel agent: search_hotels: tool server unreachable
"""

import functools
import inspect
import logging
import time

from langgraph.errors import GraphInterrupt

from app.graph import tracing

log = logging.getLogger("trip.agents")
ICONS = {"ok": "✓", "warning": "⚠", "failed": "✗"}


def status_of(agent: str, update: dict | None, state: dict) -> str:
    """failed = the agent could not produce what it exists for; warning = it did, with problems."""
    u = update or {}
    agent = agent.removeprefix("revise_")
    r = state.get("request")
    overnight = bool(r and r.start_date and r.end_date and r.end_date > r.start_date)
    failed = {
        "supervisor": "city" not in u,
        "flight": not u.get("outbound") or not u.get("inbound"),
        "hotel": overnight and u.get("hotel") is None,
        "weather": not u.get("weather"),
        "itinerary": not u.get("days"),
        "budget": "budget" not in u,
    }.get(agent, False)
    if failed:
        return "failed"
    review = u.get("review")
    sent_back = agent == "critic" and u.get("next", "").startswith("revise_")
    if u.get("warnings") or sent_back or (review is not None and not review.passed):
        return "warning"
    return "ok"


def _line(agent: str, status: str, seconds: float, state: dict, update: dict | None) -> None:
    r = state.get("request")
    trip = f"{r.destination} {r.start_date}" if r else "?"
    u = update or {}
    reasons = list(u.get("warnings", []))
    if agent == "critic":
        reasons += u.get("history", [])  # "Round 1: sent hotel agent back: ..."
    if u.get("review") is not None and not u["review"].passed and u["review"].reason:
        reasons.append(u["review"].reason)
    detail = f" · {'; '.join(reasons)}" if reasons and status != "ok" else ""
    level = {"ok": logging.INFO, "warning": logging.WARNING, "failed": logging.ERROR}[status]
    log.log(
        level,
        "%s %-16s %-7s %5.2fs  %s%s",
        ICONS[status],
        agent,
        status.upper() if status == "failed" else status,
        seconds,
        trip,
        detail,
    )


def _trace_begin(agent: str, state):
    """When the UI trace is on: remember what the agent reads, and tag its calls with its name."""
    rec = tracing.recorder.get()
    if rec is None:
        return state, None
    tracing.current_node.set(agent)  # each graph task has its own context, so parallel agents don't mix
    return tracing.ReadTracker(state), (rec, rec.ms())


def _trace_end(trace, agent: str, state, update, error: BaseException | None = None) -> None:
    if trace is None:
        return
    rec, start = trace
    reads = list(state.read)  # before the status check below reads anything itself
    if isinstance(error, GraphInterrupt):
        status = "waiting"
    elif error is not None:
        status, update = "failed", {"warnings": [f"crashed: {type(error).__name__}: {error}"]}
    else:
        status = status_of(agent, update, state)
    rec.steps.append(tracing.step_record(agent, status, start, rec, reads, update))


def tracked(agent: str, fn):
    """Wrap a graph node so every run of it is logged with its status. The node itself is unchanged."""

    def finish(state, started, update):
        _line(agent, status_of(agent, update, state), time.perf_counter() - started, state, update)
        return update

    def crashed(state, started, e):
        if isinstance(e, GraphInterrupt):  # the approval pause, not a failure
            log.info("⏸ %-16s waiting for the traveller's approval", agent)
        else:
            log.exception(
                "✗ %-16s CRASHED %5.2fs  %s: %s", agent, time.perf_counter() - started, type(e).__name__, e
            )

    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)  # keeps fn's signature, so LangGraph still passes runtime the same way
        async def node(state, *args, **kwargs):
            started = time.perf_counter()
            state, trace = _trace_begin(agent, state)
            try:
                update = await fn(state, *args, **kwargs)
            except BaseException as e:
                crashed(state, started, e)
                _trace_end(trace, agent, state, None, e)
                raise
            _trace_end(trace, agent, state, update)
            return finish(state, started, update)

    else:

        @functools.wraps(fn)
        def node(state, *args, **kwargs):
            started = time.perf_counter()
            state, trace = _trace_begin(agent, state)
            try:
                update = fn(state, *args, **kwargs)
            except BaseException as e:
                crashed(state, started, e)
                _trace_end(trace, agent, state, None, e)
                raise
            _trace_end(trace, agent, state, update)
            return finish(state, started, update)

    return node

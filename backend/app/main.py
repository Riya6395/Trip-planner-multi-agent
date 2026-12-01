import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from pydantic import BaseModel, Field

from app.agents.parser import parse_request
from app.api import trips
from app.config import settings
from app.graph.build import SERDE, build_graph, run_plan
from app.guardrails.input import OFF_TOPIC_REPLY, check_message, off_topic
from app.llm import get_fast_llm, get_llm
from app.memory import (
    InMemoryPreferenceStore,
    PostgresPreferenceStore,
    PreferenceStore,
    preferences_from,
    starting_draft,
)
from app.models import REQUIRED, ParseResult, TripPlan, TripRequest
from app.tools.client import MCPTools, open_tools

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Paused trips are saved in Postgres so approval can come minutes later, from any request.
    try:
        async with AsyncPostgresSaver.from_conn_string(settings.database_url, serde=SERDE) as saver:
            await saver.setup()
            memory = PostgresPreferenceStore(settings.database_url)
            await memory.setup()
            app.state.trip_graph, app.state.memory = build_graph(checkpointer=saver), memory
            yield
    except psycopg.OperationalError:
        log.warning(
            "Postgres unavailable: paused trips and preferences are kept in memory and lost on restart"
        )
        app.state.trip_graph = build_graph(checkpointer=InMemorySaver(serde=SERDE))
        app.state.memory = InMemoryPreferenceStore()
        yield


app = FastAPI(title="Trip Planner Multi-Agent", lifespan=lifespan)
app.include_router(trips.router)
app.state.memory = InMemoryPreferenceStore()  # replaced at startup; lets tests run without the lifespan


def get_memory(request: Request) -> PreferenceStore:
    return request.app.state.memory


UserId = Annotated[str | None, Header(alias="X-User-Id", max_length=64)]


@app.get("/api/health")
async def health() -> dict:
    try:
        async with await psycopg.AsyncConnection.connect(settings.database_url, connect_timeout=2) as conn:
            await conn.execute("SELECT 1")
        db = "ok"
    except psycopg.Error:
        db = "down"
    return {"status": "ok", "db": db}


class ParseIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    draft: TripRequest | None = None  # what we already know from earlier messages


@app.post("/api/parse")
async def parse(
    body: ParseIn,
    llm: Annotated[BaseChatModel, Depends(get_fast_llm)],
    memory: Annotated[PreferenceStore, Depends(get_memory)],
    user_id: UserId = None,
) -> ParseResult:
    guard = check_message(body.message)
    if not guard.allowed:
        raise HTTPException(400, guard.reason)
    draft = body.draft
    if draft is None and user_id and (prefs := await memory.recall(user_id)):
        draft = starting_draft(prefs)  # a returning traveller: start from what we remember
    try:
        result = await asyncio.to_thread(parse_request, body.message, llm, draft)
    except Exception as e:  # model down, or output that fails validation
        log.exception("parser failed")
        raise HTTPException(502, "The language model could not read that request. Try again.") from e
    if off_topic(result, had_draft=body.draft is not None):
        return result.model_copy(update={"question": OFF_TOPIC_REPLY})
    return result


async def get_tools() -> AsyncIterator[MCPTools]:
    async with AsyncExitStack() as stack:
        try:
            tools = await stack.enter_async_context(open_tools())
        except Exception as e:  # only startup failures; errors during planning are handled below
            log.exception("tool server failed to start")
            raise HTTPException(503, "Travel tools are unavailable right now. Try again shortly.") from e
        yield tools


@app.post("/api/plan")
async def plan(
    request: TripRequest,
    llm: Annotated[BaseChatModel, Depends(get_llm)],
    tools: Annotated[MCPTools, Depends(get_tools)],
    memory: Annotated[PreferenceStore, Depends(get_memory)],
    user_id: UserId = None,
) -> TripPlan:
    missing = [f for f in REQUIRED if getattr(request, f) is None]
    if missing:
        raise HTTPException(422, f"Missing: {', '.join(missing)}. Use /api/parse to fill them in first.")
    if request.end_date < request.start_date:
        raise HTTPException(422, "end_date is before start_date")
    try:
        result = await run_plan(request, tools, llm)
    except Exception as e:  # agents handle tool/model failures; this is for bugs we did not expect
        log.exception("planning failed")
        raise HTTPException(500, "Planning failed. Try again.") from e
    if user_id and result.days:
        await memory.remember(user_id, preferences_from(request))
    return result

import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from pydantic import BaseModel, Field

from app.agents.chat import chat_turn
from app.agents.editor import HELP, EditOp, apply_ops, interpret
from app.api import trips
from app.config import settings
from app.graph.build import SERDE, build_graph, run_plan
from app.guardrails.input import check_message
from app.guardrails.output import guard as guard_plan
from app.llm import get_fast_llm, get_llm
from app.memory import (
    InMemoryPreferenceStore,
    PostgresPreferenceStore,
    PreferenceStore,
    preferences_from,
    starting_draft,
)
from app.models import REQUIRED, ParseResult, PlaceSearch, TripPlan, TripRequest
from app.pdf import plan_pdf
from app.tools.client import MCPTools, ToolCallError, open_tools

log = logging.getLogger(__name__)
# Our loggers (e.g. "trip.agents": one line per agent step) print next to uvicorn's in the terminal.
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s  %(message)s", datefmt="%H:%M:%S"
)
logging.getLogger("httpx").setLevel(logging.WARNING)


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
    awaiting_confirm: bool = False  # we just asked "Shall I plan this for you?"
    last_topic: str | None = Field(None, max_length=20)  # e.g. "weather": "and on 12 June?" follows on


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
        return await chat_turn(
            body.message, draft, llm, open_tools, body.awaiting_confirm, last_topic=body.last_topic
        )
    except Exception as e:  # model down, or output that fails validation
        log.exception("chat failed")
        raise HTTPException(502, "The language model could not read that request. Try again.") from e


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


class EditIn(BaseModel):
    plan: TripPlan
    message: str | None = Field(None, min_length=1, max_length=500)  # chat: "add Baga Beach on day 2"
    ops: list[EditOp] | None = None  # buttons: exact edits, no model needed


class EditOut(BaseModel):
    plan: TripPlan
    reply: str


@app.post("/api/plan/edit")
async def edit_plan(
    body: EditIn,
    llm: Annotated[BaseChatModel, Depends(get_fast_llm)],
    tools: Annotated[MCPTools, Depends(get_tools)],
) -> EditOut:
    if body.message:
        guard = check_message(body.message)
        if not guard.allowed:
            raise HTTPException(400, guard.reason)
    try:
        raw = await tools.call(
            "search_places", city=body.plan.request.destination, interests=body.plan.request.interests
        )
        places = PlaceSearch.model_validate(raw).places
    except ToolCallError:
        places = []  # still editable; new items are kept as the traveller's own
    ops = body.ops
    if ops is None:
        if not body.message:
            raise HTTPException(422, "Send a message or ops")
        try:
            ops = await interpret(body.message, body.plan, places, llm)
        except Exception as e:
            log.exception("editor failed")
            raise HTTPException(502, "The language model could not read that change. Try again.") from e
    if not ops:
        return EditOut(plan=body.plan, reply=HELP)
    plan, done = apply_ops(body.plan, ops, places)
    return EditOut(plan=guard_plan(plan), reply=" ".join(done))


@app.post("/api/plan/pdf")
def plan_as_pdf(plan: TripPlan) -> Response:
    if not plan.days:
        raise HTTPException(422, "There is no itinerary to download")
    name = "".join(
        c for c in f"trip-{plan.request.destination}-{plan.request.start_date}" if c.isalnum() or c in "-_"
    )
    return Response(
        plan_pdf(plan),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name.lower()}.pdf"'},
    )

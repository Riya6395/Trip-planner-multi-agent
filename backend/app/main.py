import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from app.agents.parser import parse_request
from app.config import settings
from app.graph.build import run_plan
from app.llm import get_llm
from app.models import REQUIRED, ParseResult, TripPlan, TripRequest
from app.tools.client import MCPTools, open_tools

log = logging.getLogger(__name__)
app = FastAPI(title="Trip Planner Multi-Agent")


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
def parse(body: ParseIn, llm: Annotated[BaseChatModel, Depends(get_llm)]) -> ParseResult:
    try:
        return parse_request(body.message, llm, body.draft)
    except Exception as e:  # model down, or output that fails validation
        log.exception("parser failed")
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
) -> TripPlan:
    missing = [f for f in REQUIRED if getattr(request, f) is None]
    if missing:
        raise HTTPException(422, f"Missing: {', '.join(missing)}. Use /api/parse to fill them in first.")
    if request.end_date < request.start_date:
        raise HTTPException(422, "end_date is before start_date")
    try:
        return await run_plan(request, tools, llm)
    except Exception as e:  # agents handle tool/model failures; this is for bugs we did not expect
        log.exception("planning failed")
        raise HTTPException(500, "Planning failed. Try again.") from e

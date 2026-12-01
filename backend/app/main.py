import logging
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from app.agents.parser import parse_request
from app.config import settings
from app.llm import get_llm
from app.models import ParseResult, TripRequest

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

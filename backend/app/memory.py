"""Long-term memory: a traveller's stable preferences, remembered across trips."""

import json
from typing import Protocol

import psycopg
from pydantic import BaseModel

from app.models import TripRequest


class Preferences(BaseModel):
    origin: str | None = None
    diet: str | None = None
    interests: list[str] = []
    travellers: int | None = None


class PreferenceStore(Protocol):
    async def recall(self, user_id: str) -> Preferences | None: ...
    async def remember(self, user_id: str, prefs: Preferences) -> None: ...


def preferences_from(request: TripRequest) -> Preferences:
    return Preferences(
        origin=request.origin, diet=request.diet, interests=request.interests, travellers=request.travellers
    )


def starting_draft(prefs: Preferences) -> TripRequest:
    """A first draft for a returning user: their usual origin, diet, interests and group size."""
    return TripRequest(**{k: v for k, v in prefs.model_dump().items() if v not in (None, [])})


class InMemoryPreferenceStore:
    def __init__(self):
        self.data: dict[str, Preferences] = {}

    async def recall(self, user_id: str) -> Preferences | None:
        return self.data.get(user_id)

    async def remember(self, user_id: str, prefs: Preferences) -> None:
        self.data[user_id] = prefs


class PostgresPreferenceStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    async def setup(self) -> None:
        async with await psycopg.AsyncConnection.connect(self.dsn, autocommit=True) as conn:
            await conn.execute(
                "CREATE TABLE IF NOT EXISTS user_preferences ("
                " user_id text PRIMARY KEY, prefs jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())"
            )

    async def recall(self, user_id: str) -> Preferences | None:
        async with await psycopg.AsyncConnection.connect(self.dsn) as conn:
            cur = await conn.execute("SELECT prefs FROM user_preferences WHERE user_id = %s", (user_id,))
            row = await cur.fetchone()
        return Preferences.model_validate(row[0]) if row else None

    async def remember(self, user_id: str, prefs: Preferences) -> None:
        async with await psycopg.AsyncConnection.connect(self.dsn, autocommit=True) as conn:
            await conn.execute(
                "INSERT INTO user_preferences (user_id, prefs) VALUES (%s, %s)"
                " ON CONFLICT (user_id) DO UPDATE SET prefs = EXCLUDED.prefs, updated_at = now()",
                (user_id, json.dumps(prefs.model_dump())),
            )

import os

import psycopg
import pytest

from app.config import settings
from app.memory import (
    InMemoryPreferenceStore,
    PostgresPreferenceStore,
    Preferences,
    preferences_from,
    starting_draft,
)
from tests.conftest import GOA

pytestmark = pytest.mark.anyio


def test_preferences_keep_only_stable_traits():
    prefs = preferences_from(GOA.model_copy(update={"diet": "vegan"}))
    assert prefs == Preferences(
        origin="Hyderabad", diet="vegan", interests=["beaches", "history"], travellers=2
    )


def test_starting_draft_has_preferences_but_no_trip_specifics():
    draft = starting_draft(Preferences(origin="Pune", diet="vegan", interests=["food"], travellers=2))
    assert (draft.origin, draft.diet, draft.interests, draft.travellers) == ("Pune", "vegan", ["food"], 2)
    assert draft.destination is None and draft.budget_inr is None


def test_starting_draft_keeps_defaults_for_unknown_fields():
    draft = starting_draft(Preferences())
    assert draft.origin == "Hyderabad" and draft.travellers == 1


async def test_in_memory_store_round_trip():
    store = InMemoryPreferenceStore()
    assert await store.recall("u1") is None
    await store.remember("u1", Preferences(diet="vegan"))
    await store.remember("u1", Preferences(diet="halal"))  # latest wins
    assert (await store.recall("u1")).diet == "halal"
    assert await store.recall("u2") is None


def _postgres_up() -> bool:
    try:
        psycopg.connect(settings.database_url, connect_timeout=1).close()
        return True
    except psycopg.Error:
        return False


@pytest.mark.skipif(not _postgres_up() or os.getenv("CI_NO_DB"), reason="needs the docker-compose Postgres")
async def test_postgres_store_round_trip():
    store = PostgresPreferenceStore(settings.database_url)
    await store.setup()
    await store.setup()  # idempotent
    await store.remember("test-user", Preferences(origin="Pune", interests=["food"]))
    await store.remember("test-user", Preferences(origin="Delhi"))
    assert await store.recall("test-user") == Preferences(origin="Delhi")
    assert await store.recall("nobody") is None

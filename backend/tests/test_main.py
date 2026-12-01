import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.llm import get_llm
from app.main import app
from app.models import TripRequest
from tests.fakes import FakeLLM

client = TestClient(app)


class FakeConn:
    def __init__(self, error=None):
        self.error, self.queries = error, []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, query):
        if self.error:
            raise self.error
        self.queries.append(query)


def fake_connect(monkeypatch, conn=None, error=None):
    calls = []

    async def connect(url, **kwargs):
        calls.append((url, kwargs))
        if error:
            raise error
        return conn

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
    return calls


@pytest.fixture
def llm():
    fake = FakeLLM(TripRequest(destination="Dubai"))
    app.dependency_overrides[get_llm] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


# --- /api/health ---


def test_health_ok_when_db_answers(monkeypatch):
    conn = FakeConn()
    calls = fake_connect(monkeypatch, conn=conn)
    assert client.get("/api/health").json() == {"status": "ok", "db": "ok"}
    assert conn.queries == ["SELECT 1"]
    assert calls[0] == (settings.database_url, {"connect_timeout": 2})  # never hangs on a dead DB


def test_health_db_down_when_unreachable(monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://x:x@127.0.0.1:1/x")
    res = client.get("/api/health")
    assert res.status_code == 200 and res.json() == {"status": "ok", "db": "down"}


def test_health_db_down_when_connect_fails(monkeypatch):
    fake_connect(monkeypatch, error=psycopg.OperationalError("refused"))
    assert client.get("/api/health").json()["db"] == "down"


def test_health_db_down_when_query_fails(monkeypatch):
    fake_connect(monkeypatch, conn=FakeConn(error=psycopg.OperationalError("db shutting down")))
    assert client.get("/api/health").json()["db"] == "down"


# --- /api/parse ---


def test_parse_returns_result_with_question(llm):
    res = client.post("/api/parse", json={"message": "Dubai trip"})
    assert res.status_code == 200
    assert res.json()["request"]["destination"] == "Dubai"
    assert res.json()["missing"] == ["start_date", "end_date", "budget_inr"]
    assert res.json()["question"].startswith("Could you tell me")


def test_parse_merges_draft_from_body(llm):
    llm.result = TripRequest(budget_inr=80000)
    draft = {"destination": "Dubai", "start_date": "2099-02-20", "end_date": "2099-02-26"}
    res = client.post("/api/parse", json={"message": "80k", "draft": draft})
    assert res.json()["missing"] == [] and res.json()["request"]["destination"] == "Dubai"


@pytest.mark.parametrize(
    "body",
    [{"message": ""}, {"message": "x" * 2001}, {}, {"message": "hi", "draft": {"travellers": 0}}],
)
def test_parse_rejects_invalid_input(llm, body):
    assert client.post("/api/parse", json=body).status_code == 422


def test_parse_returns_502_when_model_fails(llm):
    llm.error = ConnectionError("ollama down")
    res = client.post("/api/parse", json={"message": "Dubai trip"})
    assert res.status_code == 502
    assert "ollama" not in res.text  # internal error details are not leaked to the user

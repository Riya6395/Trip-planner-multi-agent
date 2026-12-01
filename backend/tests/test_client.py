from types import SimpleNamespace

import pytest

from app.tools.client import MCPTools, ToolCallError

pytestmark = pytest.mark.anyio


async def test_call_returns_dict(mcp_tools):
    out = await mcp_tools.call("search_hotels", city="Dubai", check_in="2027-02-01", check_out="2027-02-03")
    assert len(out["hotels"]) == 5 and out["hotels"][0]["source"] == "mock:hotels"


async def test_tool_error_becomes_tool_call_error_with_clean_message(mcp_tools):
    with pytest.raises(ToolCallError) as e:
        await mcp_tools.call("get_city_info", city="Atlantis")
    assert str(e.value).startswith("get_city_info: No data for 'Atlantis'")
    assert "Error executing tool" not in str(e.value)


async def test_bad_arguments_raise_tool_call_error(mcp_tools):
    with pytest.raises(ToolCallError, match="search_flights"):
        await mcp_tools.call("search_flights", origin="Hyderabad")  # missing destination and date


async def test_transport_failure_becomes_tool_call_error():
    class DeadClient:
        async def call_tool(self, *a, **k):
            raise TimeoutError

    with pytest.raises(ToolCallError, match="unreachable \\(TimeoutError\\)"):
        await MCPTools(DeadClient()).call("get_weather", city="Goa")


async def test_passes_timeout_to_client():
    seen = {}

    class Recorder:
        async def call_tool(self, name, args, read_timeout_seconds=None):
            seen.update(name=name, args=args, timeout=read_timeout_seconds)
            return SimpleNamespace(is_error=False, structured_content={"ok": True}, content=[])

    assert await MCPTools(Recorder(), timeout_s=5).call("x", a=1) == {"ok": True}
    assert seen == {"name": "x", "args": {"a": 1}, "timeout": 5}


# --- retries (phase 4) ---


class Flaky:
    """Fails with a transport error `failures` times, then succeeds."""

    def __init__(self, failures, result=None):
        self.failures, self.attempts = failures, 0
        self.result = result or SimpleNamespace(is_error=False, structured_content={"ok": True}, content=[])

    async def call_tool(self, *a, **k):
        self.attempts += 1
        if self.attempts <= self.failures:
            raise ConnectionError
        return self.result


async def test_retries_once_after_a_transport_glitch():
    client = Flaky(failures=1)
    assert await MCPTools(client, retries=1, backoff_s=0).call("x") == {"ok": True}
    assert client.attempts == 2


async def test_gives_up_after_all_retries():
    client = Flaky(failures=5)
    with pytest.raises(ToolCallError, match="unreachable \\(ConnectionError\\)"):
        await MCPTools(client, retries=2, backoff_s=0).call("x")
    assert client.attempts == 3


async def test_tool_errors_are_never_retried():
    error = SimpleNamespace(
        is_error=True, content=[SimpleNamespace(text="No data for 'X'")], structured_content=None
    )
    client = Flaky(failures=0, result=error)
    with pytest.raises(ToolCallError, match="No data"):
        await MCPTools(client, retries=3, backoff_s=0).call("x")
    assert client.attempts == 1


async def test_defaults_come_from_settings(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "tool_retries", 4)
    monkeypatch.setattr(settings, "tool_timeout_s", 3)
    tools = MCPTools(Flaky(0))
    assert (tools.retries, tools.timeout_s) == (4, 3)


async def test_specs_are_function_calling_definitions(mcp_tools):
    specs = await mcp_tools.specs()
    flights = next(s for s in specs if s["function"]["name"] == "search_flights")
    assert flights["type"] == "function"
    assert "not airport codes" in flights["function"]["description"]
    assert set(flights["function"]["parameters"]["required"]) == {"origin", "destination", "date"}

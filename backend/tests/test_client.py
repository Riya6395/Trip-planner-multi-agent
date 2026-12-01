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

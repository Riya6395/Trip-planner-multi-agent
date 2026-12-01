"""How agents call tools: always through an MCP client, so mock and real tools look the same."""

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

BACKEND_DIR = Path(__file__).resolve().parents[2]


class ToolCallError(Exception):
    """A tool call failed. The message says why and is safe to put in plan warnings."""


class MCPTools:
    def __init__(self, client: Client, timeout_s: float = 20):
        self.client, self.timeout_s = client, timeout_s

    async def call(self, name: str, **args: Any) -> dict:
        try:
            result = await self.client.call_tool(name, args, read_timeout_seconds=self.timeout_s)
        except Exception as e:  # transport failure or timeout
            raise ToolCallError(f"{name}: tool server unreachable ({type(e).__name__})") from e
        if result.is_error:
            text = result.content[0].text if result.content else "unknown error"
            raise ToolCallError(f"{name}: {text.removeprefix(f'Error executing tool {name}: ')}")
        return result.structured_content or {}


@asynccontextmanager
async def open_tools(server: Any = None) -> AsyncIterator[MCPTools]:
    """Connect to the travel MCP server. Default: start it as a subprocess over stdio.

    Pass an MCPServer instance to connect in-process (used by tests).
    """
    # shortcut: one subprocess per plan (~1s startup). Upgrade to a long-running HTTP MCP service
    # in docker-compose when we add real APIs (phase 9); Client accepts a URL for that.
    server = server or StdioServerParameters(
        command=sys.executable, args=["-m", "app.tools.mcp_server"], cwd=str(BACKEND_DIR)
    )
    async with Client(server) as client:
        yield MCPTools(client)

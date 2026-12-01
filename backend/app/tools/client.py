"""How agents call tools: always through an MCP client, so mock and real tools look the same."""

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

from app.config import settings

log = logging.getLogger(__name__)
BACKEND_DIR = Path(__file__).resolve().parents[2]


class ToolCallError(Exception):
    """A tool call failed. The message says why and is safe to put in plan warnings."""


class MCPTools:
    def __init__(
        self,
        client: Client,
        timeout_s: float | None = None,
        retries: int | None = None,
        backoff_s: float = 0.5,
    ):
        self.client = client
        self.timeout_s = settings.tool_timeout_s if timeout_s is None else timeout_s
        self.retries = settings.tool_retries if retries is None else retries
        self.backoff_s = backoff_s

    async def call(self, name: str, **args: Any) -> dict:
        for attempt in range(self.retries + 1):
            try:
                result = await self.client.call_tool(name, args, read_timeout_seconds=self.timeout_s)
                break
            except Exception as e:  # transport failure or timeout: worth retrying
                if attempt == self.retries:
                    raise ToolCallError(f"{name}: tool server unreachable ({type(e).__name__})") from e
                log.warning("tool %s failed (%s), retrying", name, type(e).__name__)
                await asyncio.sleep(self.backoff_s * (attempt + 1))
        # A tool error (bad city, bad dates) is an answer, not a glitch: never retried.
        if result.is_error:
            text = result.content[0].text if result.content else "unknown error"
            raise ToolCallError(f"{name}: {text.removeprefix(f'Error executing tool {name}: ')}")
        return result.structured_content or {}

    async def specs(self) -> list[dict]:
        """Tool definitions in the function-calling format chat models expect, straight from the MCP server."""
        tools = (await self.client.list_tools()).tools
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.input_schema,
                },
            }
            for t in tools
        ]


@asynccontextmanager
async def open_tools(server: Any = None) -> AsyncIterator[MCPTools]:
    """Connect to the travel MCP server. Default: start it as a subprocess over stdio.

    Pass an MCPServer instance to connect in-process (used by tests).
    """
    # shortcut: one subprocess per plan (~1s startup). Upgrade to a long-running HTTP MCP service
    # in docker-compose when we add real APIs (phase 9); Client accepts a URL for that.
    # env: the SDK passes only a minimal environment to the subprocess by default, which would drop
    # DATA_SOURCE and API keys set on the container.
    server = server or StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.tools.mcp_server"],
        cwd=str(BACKEND_DIR),
        env=dict(os.environ),
    )
    async with Client(server) as client:
        yield MCPTools(client)

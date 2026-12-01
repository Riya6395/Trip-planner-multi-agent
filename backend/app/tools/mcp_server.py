"""MCP server exposing the travel tools. Run standalone: `uv run python -m app.tools.mcp_server`."""

from functools import wraps

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.tools import travel

server = MCPServer("travel-tools")

TOOLS = [
    travel.get_city_info,
    travel.search_flights,
    travel.search_hotels,
    travel.get_weather,
    travel.search_places,
]


def _expose(fn):
    @wraps(fn)
    def tool(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except travel.ToolInputError as e:
            raise ToolError(str(e)) from e  # MCP sends this message to the agent; other errors stay hidden

    return tool


for fn in TOOLS:
    server.tool()(_expose(fn))

if __name__ == "__main__":
    server.run("stdio")

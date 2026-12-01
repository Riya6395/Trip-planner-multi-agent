"""MCP server exposing the travel tools. Run standalone: `uv run python -m app.tools.mcp_server`."""

from functools import wraps

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.config import settings
from app.tools import real, travel

server = MCPServer("travel-tools")

TOOLS = [
    travel.get_city_info,
    travel.search_flights,
    travel.search_hotels,
    travel.get_weather,
    travel.search_places,
]


# DATA_SOURCE=real swaps these tools for live data; the rest (flights, hotels, city info) stay mock.
REAL = {"get_weather": real.get_weather, "search_places": real.search_places}


def implementation(name: str):
    mock = next(f for f in TOOLS if f.__name__ == name)
    return REAL.get(name, mock) if settings.data_source == "real" else mock


def _expose(fn):
    @wraps(fn)  # agents see the mock function's signature and description whatever the source
    def tool(*args, **kwargs):
        try:
            return implementation(fn.__name__)(
                *args, **kwargs
            )  # chosen per call, so a setting change applies
        except travel.ToolInputError as e:
            raise ToolError(str(e)) from e  # MCP sends this message to the agent; other errors stay hidden

    return tool


for fn in TOOLS:
    server.tool()(_expose(fn))

if __name__ == "__main__":
    server.run("stdio")

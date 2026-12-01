"""The Weather agent as its own A2A service (Agent-to-Agent protocol).

Run: `uv run uvicorn app.a2a_services.weather:app --port 9001`
Card: GET /.well-known/agent-card.json · Call: JSON-RPC `SendMessage` with a data part
{"city": "Goa", "start": "2027-01-10", "end": "2027-01-13"} → data reply {"days": [...]} or {"error": "..."}.
"""

from datetime import date

from a2a.helpers.proto_helpers import get_data_parts, new_data_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import add_a2a_routes_to_fastapi, create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from a2a.utils.constants import PROTOCOL_VERSION_CURRENT, TransportProtocol
from fastapi import FastAPI

from app.config import settings
from app.tools.mcp_server import implementation


class WeatherExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        data = (get_data_parts(context.message.parts) if context.message else []) or [{}]
        args = data[0]
        try:  # data parts arrive as JSON, so dates are strings here
            start, end = date.fromisoformat(args["start"]), date.fromisoformat(args["end"])
            report = implementation("get_weather")(city=args["city"], start=start, end=end)
            reply = report.model_dump(mode="json")
        except KeyError as e:
            reply = {"error": f"missing field {e}"}
        except (ValueError, TypeError) as e:  # bad dates, unknown city (ToolInputError is a ValueError)
            reply = {"error": str(e)}
        await event_queue.enqueue_event(new_data_message(reply, context_id=context.context_id))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("weather lookups are instant; nothing to cancel")


def agent_card(url: str) -> AgentCard:
    return AgentCard(
        name="Weather agent",
        description="Daily weather (sunny, cloudy or rain) for a city and date range.",
        version="1.0.0",
        supported_interfaces=[
            AgentInterface(
                protocol_binding=TransportProtocol.JSONRPC, url=url, protocol_version=PROTOCOL_VERSION_CURRENT
            )
        ],
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["application/json"],
        default_output_modes=["application/json"],
        skills=[
            AgentSkill(
                id="daily_weather",
                name="Daily weather",
                description="Input {city, start, end} (YYYY-MM-DD). Output {days: [{date, condition, temp_c, rain_chance}]}",
                tags=["weather", "travel"],
            )
        ],
    )


def create_app(public_url: str) -> FastAPI:
    card = agent_card(public_url)
    handler = DefaultRequestHandler(
        agent_executor=WeatherExecutor(), task_store=InMemoryTaskStore(), agent_card=card
    )
    app = FastAPI(title="Weather agent (A2A)")
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(card),
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/"),
    )
    return app


app = create_app(settings.weather_agent_public_url)

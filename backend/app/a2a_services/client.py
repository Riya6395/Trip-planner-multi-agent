"""Calling the remote Weather agent over A2A."""

import uuid

import httpx
from a2a.client import AgentCardResolutionError, ClientConfig, create_client
from a2a.helpers.proto_helpers import get_data_parts, new_data_part
from a2a.types import Message, Role, SendMessageRequest
from a2a.utils.errors import A2AError as SDKError


class A2AError(Exception):
    pass


async def ask_weather_agent(
    url: str, city: str, start: str, end: str, http: httpx.AsyncClient | None = None
) -> dict:
    """Send {city, start, end} to the Weather agent and return its data reply ({"days": [...]})."""
    http = http or httpx.AsyncClient(timeout=20)
    try:
        client = await create_client(url, client_config=ClientConfig(streaming=False, httpx_client=http))
        message = Message(
            role=Role.ROLE_USER,
            message_id=str(uuid.uuid4()),
            parts=[new_data_part({"city": city, "start": start, "end": end})],
        )
        async for response in client.send_message(SendMessageRequest(message=message)):
            if response.HasField("message"):
                [data] = get_data_parts(response.message.parts) or [{}]
                if "error" in data:
                    raise A2AError(data["error"])
                return data
    except (httpx.HTTPError, OSError, AgentCardResolutionError) as e:  # can't reach it or read its card
        raise A2AError(f"weather agent unreachable ({type(e).__name__})") from e
    except SDKError as e:  # protocol-level error returned by the agent
        raise A2AError(f"weather agent failed ({type(e).__name__})") from e
    raise A2AError("weather agent sent no reply")

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    database_url: str = "postgresql://trip:trip@localhost:5432/trip"
    data_source: Literal["mock", "real"] = "mock"  # real: live weather + places (flights/hotels stay mock)
    # Live forecast for trips starting within its 5-day window (DATA_SOURCE=real); Open-Meteo covers the rest.
    openweather_api_key: str | None = None
    # Set to call the Weather agent as a separate A2A service instead of the local MCP tool.
    weather_agent_url: str | None = None
    weather_agent_public_url: str = "http://localhost:9001"  # what the A2A service puts in its agent card
    # Which model family the agents use. "fast" is for cheap steps (parsing), "smart" for planning and judging.
    llm_provider: Literal["ollama", "anthropic"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:4b"  # smart
    ollama_fast_model: str | None = None  # None: use ollama_model for both
    anthropic_api_key: str | None = None
    anthropic_smart_model: str = "claude-sonnet-5-5"
    anthropic_fast_model: str = "claude-haiku-5-5"
    llm_timeout_s: float = 90  # a stuck model call fails instead of hanging the request
    tool_timeout_s: float = 20
    tool_retries: int = 1  # extra attempts when the tool server is unreachable or times out
    # USD per million tokens, per model: {"model": [input, output]}. Unlisted models cost 0 (e.g. local Ollama).
    llm_prices: dict[str, tuple[float, float]] = {
        "claude-sonnet-5-5": (2.0, 10.0),
        "claude-haiku-5-5": (0.10, 0.50),
    }
    # Langfuse tracing is on only when both keys are set (LANGFUSE_HOST picks cloud or self-hosted).
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None


settings = Settings()

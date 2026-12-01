"""One place that decides which model each step uses (model routing)."""

from functools import cache
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama

from app.config import settings

Role = Literal["fast", "smart"]


@cache
def model_for(role: Role) -> BaseChatModel:
    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY")
        from langchain_anthropic import ChatAnthropic  # only imported when Claude is configured

        # No temperature: current Claude models reject sampling parameters.
        # Callers use with_structured_output(method="json_schema"): these models reject forced tool calls.
        return ChatAnthropic(
            model=settings.anthropic_fast_model if role == "fast" else settings.anthropic_smart_model,
            anthropic_api_key=settings.anthropic_api_key,
            max_tokens=16000,
            default_request_timeout=settings.llm_timeout_s,
        )
    name = settings.ollama_model if role == "smart" else (settings.ollama_fast_model or settings.ollama_model)
    # reasoning=False turns off qwen's "thinking" text, which is slow and breaks JSON output.
    return ChatOllama(
        model=name,
        base_url=settings.ollama_base_url,
        temperature=0,
        reasoning=False,
        client_kwargs={"timeout": settings.llm_timeout_s},
    )


def get_llm() -> BaseChatModel:
    """Smart model: itinerary planning, single-agent baseline, judge."""
    return model_for("smart")


def get_fast_llm() -> BaseChatModel:
    """Fast, cheap model: parsing the user's message."""
    return model_for("fast")

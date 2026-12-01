"""Token/cost/latency tracking for every plan, and optional Langfuse tracing."""

import time
from collections.abc import Iterator
from contextlib import contextmanager

from langchain_core.callbacks import get_usage_metadata_callback

from app.config import settings
from app.models import Usage


def cost_usd(usage_by_model: dict[str, dict]) -> float:
    total = 0.0
    for model, u in usage_by_model.items():
        price_in, price_out = settings.llm_prices.get(model, (0.0, 0.0))
        total += (u.get("input_tokens", 0) * price_in + u.get("output_tokens", 0) * price_out) / 1_000_000
    return round(total, 6)


@contextmanager
def track_usage() -> Iterator[Usage]:
    """Collects tokens and cost of every LLM call made inside the block (including inside the graph)."""
    usage = Usage()
    started = time.perf_counter()
    with get_usage_metadata_callback() as cb:
        try:
            yield usage
        finally:
            by_model = cb.usage_metadata
            usage.input_tokens = sum(u.get("input_tokens", 0) for u in by_model.values())
            usage.output_tokens = sum(u.get("output_tokens", 0) for u in by_model.values())
            usage.cost_usd = cost_usd(by_model)
            usage.latency_s = round(time.perf_counter() - started, 2)


def tracing_callbacks() -> list:
    """Langfuse handler when configured, else nothing (tracing is optional, never required to run)."""
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return []
    from langfuse.langchain import CallbackHandler  # imported lazily: only needed when tracing is on

    return [CallbackHandler(public_key=settings.langfuse_public_key)]

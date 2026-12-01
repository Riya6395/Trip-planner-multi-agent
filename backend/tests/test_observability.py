import pytest
from langchain_core.callbacks import get_usage_metadata_callback  # noqa: F401  (same mechanism as track_usage)
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app import observability
from app.config import settings


def fake_model(tokens_in=100, tokens_out=20, model="m1"):
    msg = AIMessage(
        "ok",
        usage_metadata={
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
        },
        response_metadata={"model_name": model},
    )
    return GenericFakeChatModel(messages=iter([msg, msg]))


def test_counts_tokens_of_calls_inside_the_block():
    with observability.track_usage() as usage:
        model = fake_model()
        model.invoke("hi")
        model.invoke("again")
    assert (usage.input_tokens, usage.output_tokens) == (200, 40)
    assert usage.latency_s >= 0


def test_local_models_cost_nothing(monkeypatch):
    monkeypatch.setattr(settings, "llm_prices", {})
    assert observability.cost_usd({"qwen3.5:4b": {"input_tokens": 10**6, "output_tokens": 10**6}}) == 0.0


def test_cost_uses_configured_price_per_million_tokens(monkeypatch):
    monkeypatch.setattr(settings, "llm_prices", {"m1": (2.0, 10.0)})
    usage = {"m1": {"input_tokens": 500_000, "output_tokens": 100_000}, "other": {"input_tokens": 10**6}}
    assert observability.cost_usd(usage) == pytest.approx(1.0 + 1.0)


def test_tracing_is_off_without_keys(monkeypatch):
    monkeypatch.setattr(settings, "langfuse_public_key", None)
    monkeypatch.setattr(settings, "langfuse_secret_key", None)
    assert observability.tracing_callbacks() == []


def test_tracing_returns_langfuse_handler_with_keys(monkeypatch):
    from langfuse.langchain import CallbackHandler

    monkeypatch.setattr(settings, "langfuse_public_key", "pk-test")
    monkeypatch.setattr(settings, "langfuse_secret_key", "sk-test")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    monkeypatch.setenv("LANGFUSE_TRACING_ENABLED", "false")  # never send anything from tests
    [handler] = observability.tracing_callbacks()
    assert isinstance(handler, CallbackHandler)

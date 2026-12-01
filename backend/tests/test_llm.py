import pytest
from langchain_anthropic import ChatAnthropic
from langchain_ollama import ChatOllama

from app import llm as llm_module
from app.config import settings


@pytest.fixture(autouse=True)
def fresh_cache():
    llm_module.model_for.cache_clear()
    yield
    llm_module.model_for.cache_clear()


def test_ollama_by_default_with_one_model_for_both_roles(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "ollama_fast_model", None)
    smart, fast = llm_module.get_llm(), llm_module.get_fast_llm()
    assert isinstance(smart, ChatOllama) and smart.model == fast.model == settings.ollama_model
    assert smart.base_url == settings.ollama_base_url


def test_ollama_settings_are_deterministic_with_timeout(monkeypatch):
    monkeypatch.setattr(settings, "llm_timeout_s", 12)
    model = llm_module.get_llm()
    assert model.temperature == 0
    assert model.reasoning is False  # thinking text breaks structured JSON output
    assert model.client_kwargs == {"timeout": 12}


def test_separate_fast_ollama_model(monkeypatch):
    monkeypatch.setattr(settings, "ollama_fast_model", "qwen3.5:0.8b")
    assert llm_module.get_fast_llm().model == "qwen3.5:0.8b"
    assert llm_module.get_llm().model == settings.ollama_model


def test_same_instance_is_reused():
    assert llm_module.get_llm() is llm_module.get_llm()


def test_anthropic_routes_haiku_for_fast_and_sonnet_for_smart(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    smart, fast = llm_module.get_llm(), llm_module.get_fast_llm()
    assert isinstance(smart, ChatAnthropic)
    assert smart.model == "claude-sonnet-5-5" and fast.model == "claude-haiku-5-5"
    assert smart.temperature is None  # current Claude models reject sampling parameters
    assert smart.default_request_timeout == settings.llm_timeout_s


def test_anthropic_without_key_fails_clearly(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", None)
    with pytest.raises(RuntimeError, match="needs ANTHROPIC_API_KEY"):
        llm_module.get_llm()


def test_claude_prices_are_configured_for_cost_tracking():
    assert settings.llm_prices["claude-sonnet-5-5"] == (2.0, 10.0)
    assert settings.llm_prices["claude-haiku-5-5"] == (0.10, 0.50)

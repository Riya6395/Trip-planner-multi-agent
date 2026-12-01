import pytest
from langchain_ollama import ChatOllama

from app import llm as llm_module
from app.config import settings


@pytest.fixture(autouse=True)
def fresh_cache():
    llm_module.get_llm.cache_clear()
    yield
    llm_module.get_llm.cache_clear()


def test_returns_ollama_model_from_settings():
    model = llm_module.get_llm()
    assert isinstance(model, ChatOllama)
    assert model.model == settings.ollama_model
    assert model.base_url == settings.ollama_base_url


def test_is_deterministic_and_thinking_disabled():
    model = llm_module.get_llm()
    assert model.temperature == 0
    assert model.reasoning is False  # thinking text breaks structured JSON output


def test_same_instance_is_reused():
    assert llm_module.get_llm() is llm_module.get_llm()


def test_picks_up_changed_settings_after_cache_clear(monkeypatch):
    monkeypatch.setattr(settings, "ollama_model", "other-model")
    assert llm_module.get_llm().model == "other-model"


def test_has_request_timeout(monkeypatch):
    monkeypatch.setattr(settings, "llm_timeout_s", 12)
    assert llm_module.get_llm().client_kwargs == {"timeout": 12}

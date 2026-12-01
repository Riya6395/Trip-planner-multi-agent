import pytest
from pydantic import ValidationError

from app.config import Settings


def test_defaults_without_env_file():
    s = Settings(_env_file=None)
    assert s.data_source == "mock"
    assert s.ollama_model == "qwen3.5:4b"
    assert s.database_url.startswith("postgresql://")


def test_environment_variables_override_defaults(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2")
    monkeypatch.setenv("DATA_SOURCE", "real")
    s = Settings(_env_file=None)
    assert s.ollama_model == "llama3.2" and s.data_source == "real"


def test_unknown_env_keys_are_ignored(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("SOME_OTHER_TOOL_KEY=x\nOLLAMA_MODEL=qwen-test\n")
    s = Settings(_env_file=env)
    assert s.ollama_model == "qwen-test"
    assert not hasattr(s, "some_other_tool_key")


def test_invalid_data_source_is_rejected(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "live")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_failure_handling_defaults():
    s = Settings(_env_file=None)
    assert (s.llm_timeout_s, s.tool_timeout_s, s.tool_retries) == (90, 20, 1)


def test_provider_must_be_known(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    database_url: str = "postgresql://trip:trip@localhost:5432/trip"
    data_source: Literal["mock", "real"] = "mock"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:4b"


settings = Settings()

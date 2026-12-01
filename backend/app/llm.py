from functools import cache

from langchain_ollama import ChatOllama

from app.config import settings


@cache
def get_llm() -> ChatOllama:
    # shortcut: Ollama only; add Claude/OpenAI here (picked by a setting) when we have a key.
    # reasoning=False turns off qwen's "thinking" text, which is slow and breaks JSON output.
    return ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=0,
        reasoning=False,
        client_kwargs={"timeout": settings.llm_timeout_s},
    )

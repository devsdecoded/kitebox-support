"""Settings for the Kitebox assistant, read from environment variables.

Everything runs on a local Ollama server by default. Because the client speaks
the OpenAI-compatible API, pointing OPENAI_BASE_URL at another provider and
changing the model names is the only change needed to run on a hosted model.
"""

from __future__ import annotations

import os

from pydantic import BaseModel


class Settings(BaseModel):
    # 127.0.0.1, not "localhost": on Windows a new connection to localhost first tries IPv6 and waits about 2 s before falling
    # back (measured 2.2 s against 0.14 s per request, 2026-11-18); Ollama listens on 127.0.0.1.
    ollama_url: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:11434/v1")
    api_key: str = os.getenv("OPENAI_API_KEY", "ollama")  # Ollama ignores the key
    chat_model: str = os.getenv("KITEBOX_CHAT_MODEL", "qwen3.5:4b")
    embed_model: str = os.getenv("KITEBOX_EMBED_MODEL", "qwen3-embedding:0.6b")
    temperature: float = 0.0
    seed: int = 42


settings = Settings()

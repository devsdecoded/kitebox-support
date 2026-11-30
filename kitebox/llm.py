"""Talk to the chat model.

Two ways in:
- `chat()` uses the OpenAI-compatible API, which is what the app uses, so the
  same code runs against Ollama or a hosted provider.
- `chat_native()` uses Ollama's own /api/chat, which is the only way to set the
  context window (num_ctx) per request. The OpenAI API has no such field.
"""

from __future__ import annotations

import logging
import time

import httpx
from openai import OpenAI
from pydantic import BaseModel

from kitebox.config import settings

_client = OpenAI(base_url=settings.openai_base_url, api_key=settings.api_key, max_retries=4)
log = logging.getLogger(__name__)
RETRY_WAITS = (10, 20, 40, 80)  # seconds; a local server can restart its runner after a GPU memory error


def post_with_retry(url: str, body: dict, timeout: float = 900) -> dict:
    """POST to Ollama, retrying server errors and dropped connections; client errors are raised at once."""
    for attempt, wait in enumerate((*RETRY_WAITS, None), 1):
        try:
            response = httpx.post(url, json=body, timeout=timeout)
            if response.status_code < 500:
                response.raise_for_status()
                return response.json()
            error: Exception = httpx.HTTPStatusError(f"{response.status_code}", request=response.request, response=response)
        except httpx.TransportError as exc:
            error = exc
        if wait is None:
            raise error
        log.warning("ollama call failed (%s), retry %d in %ss", error, attempt, wait)
        time.sleep(wait)
    raise RuntimeError("unreachable")


class ChatResult(BaseModel):
    text: str
    prompt_tokens: int  # tokens the model actually read
    output_tokens: int
    finish_reason: str  # "stop", or "length" when the output was cut off
    seconds: float


def chat(
    messages: list[dict],
    max_tokens: int = 400,
    model: str | None = None,
    reasoning_effort: str | None = "none",
) -> ChatResult:
    """One chat completion. Sampling is set explicitly, never left to the model's shipped defaults.

    reasoning_effort "none" turns thinking off (Ollama maps it to think=false);
    None sends nothing, which leaves the model's default (thinking ON for qwen3.5).
    """
    started = time.perf_counter()
    extra = {} if reasoning_effort is None else {"reasoning_effort": reasoning_effort}
    response = _client.chat.completions.create(
        model=model or settings.chat_model,
        messages=messages,
        temperature=settings.temperature,
        presence_penalty=0.0,
        seed=settings.seed,
        max_tokens=max_tokens,
        **extra,
    )
    choice = response.choices[0]
    return ChatResult(
        text=choice.message.content or "",
        prompt_tokens=response.usage.prompt_tokens,
        output_tokens=response.usage.completion_tokens,
        finish_reason=choice.finish_reason,
        seconds=time.perf_counter() - started,
    )


def count_prompt_tokens(messages: list[dict], num_ctx: int = 65536) -> int:
    """Tokens a prompt really has: send it once with a window big enough to hold it all.

    Only valid while the prompt is smaller than `num_ctx`: a longer one is trimmed to about half the window and
    the count comes back too small. For a prompt of unknown size count with the local tokenizer instead
    (lessons/l01_paste_everything/check_fits.py).
    """
    return chat_native(messages, num_ctx=num_ctx, max_tokens=1).prompt_tokens


def chat_native(
    messages: list[dict], num_ctx: int, max_tokens: int = 400, think: bool = False, timeout: float = 900
) -> ChatResult:
    started = time.perf_counter()
    body = {
        "model": settings.chat_model,
        "messages": messages,
        "stream": False,
        "think": think,
        "options": {
            "num_ctx": num_ctx,
            "num_predict": max_tokens,
            "temperature": settings.temperature,
            "presence_penalty": 0.0,
            "seed": settings.seed,
        },
    }
    data = post_with_retry(f"{settings.ollama_url}/api/chat", body, timeout=timeout)
    return ChatResult(
        text=data["message"]["content"],
        prompt_tokens=data.get("prompt_eval_count", 0),
        output_tokens=data.get("eval_count", 0),
        finish_reason=data.get("done_reason", ""),
        seconds=time.perf_counter() - started,
    )


def chat_with_tools(messages: list[dict], tools: list[dict], temperature: float, seed: int,
                    max_tokens: int = 1200, model: str | None = None):
    """One tool-calling completion, returned raw because the agent loop needs the tool calls and usage.

    No tool_choice is sent: Ollama ignores it, so the loop must not depend on it.
    """
    return _client.chat.completions.create(
        model=model or settings.chat_model,
        messages=messages,
        tools=tools,
        temperature=temperature,
        presence_penalty=0.0,
        seed=seed,
        max_tokens=max_tokens,
        reasoning_effort="none",
    )

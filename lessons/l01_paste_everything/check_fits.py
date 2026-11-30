"""Lesson 1, part 3: make the silent cut impossible to miss.

Count the prompt's tokens BEFORE sending (with the model's own tokenizer, on your machine, for free),
then compare with the tokens the model says it read. Fewer read than sent = the prompt was cut.
Ollama adds a few tokens of chat template around the messages, so "read" is normally a little MORE
than our count; it is only ever much less when something was dropped.
"""

from __future__ import annotations

import os

from tokenizers import Tokenizer

os.environ.setdefault("HF_HOME", os.path.expanduser("~/kitebox-models/hf"))
_tokenizer = Tokenizer.from_pretrained("Qwen/Qwen3.5-4B")  # the tokenizer qwen3.5:4b was trained with


class ContextOverflow(Exception):
    """The model read fewer tokens than we sent: its answer is built on a cut prompt."""


def count_tokens(messages: list[dict]) -> int:
    return sum(len(_tokenizer.encode(m["content"]).ids) for m in messages)


def check_before_send(prompt_tokens: int, max_tokens: int, num_ctx: int) -> None:
    """Refuse to send a prompt that, with its answer budget, cannot fit the window (no wasted call)."""
    if prompt_tokens + max_tokens > num_ctx:
        raise ContextOverflow(f"{prompt_tokens:,} prompt + {max_tokens:,} answer tokens > window of {num_ctx:,}")


def assert_fits(sent_tokens: int, read_tokens: int) -> None:
    """After the reply: raise when the model read fewer tokens than the prompt has."""
    if read_tokens < sent_tokens:
        raise ContextOverflow(f"the model read {read_tokens:,} of {sent_tokens:,} tokens: the prompt was cut")

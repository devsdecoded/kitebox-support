"""Lesson 1, part 3: the same earbuds question, with a window big enough for the whole help center.

Count the prompt first, size the window to hold prompt + answer, send it through Ollama's own API (the only one with a
per-request window), then check the model really read every token.

Run: python -m lessons.l01_paste_everything.bigger_window
Saves results/l01/bigger-window.json (the reply, the tokens counted and read, the seconds).
"""

from __future__ import annotations

import json

from kitebox.corpus import load_corpus
from kitebox.llm import chat_native
from lessons.l01_paste_everything.check_fits import assert_fits, check_before_send
from lessons.l01_paste_everything.experiment import CHAT_TEMPLATE_TOKENS, RESULTS, SYSTEM, render_help_center, tokens_in

QUESTION = "I opened my Kite Buds 2 and I don't like them. Can I return them? I'm in the US."
MAX_TOKENS = 400
MARGIN = 256  # spare tokens on top of prompt + answer cap


def window_for_prompt(counted: int) -> int:
    """The smallest multiple of 1024 that holds the prompt, the chat template, the answer cap and a margin."""
    return -(-(counted + CHAT_TEMPLATE_TOKENS + MAX_TOKENS + MARGIN) // 1024) * 1024


def main() -> None:
    system = SYSTEM.format(help_center=render_help_center(load_corpus(include_archived=False)))
    counted = tokens_in(system, QUESTION)  # the model's own tokenizer, on this machine, for free
    num_ctx = window_for_prompt(counted)
    check_before_send(counted + CHAT_TEMPLATE_TOKENS, MAX_TOKENS, num_ctx)  # refuse a prompt that cannot fit
    print(f"counted {counted:,} tokens -> window {num_ctx:,}", flush=True)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": QUESTION}]
    result = chat_native(messages, num_ctx=num_ctx, max_tokens=MAX_TOKENS, timeout=3600)
    assert_fits(counted, result.prompt_tokens)  # fewer read than counted = the prompt was cut
    print(result.text)
    print(f"finish reason: {result.finish_reason} | tokens read: {result.prompt_tokens:,} | seconds: {result.seconds:.0f}")
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "bigger-window.json").write_text(
        json.dumps({"question": QUESTION, "counted": counted, "num_ctx": num_ctx, **result.model_dump()}, indent=1, ensure_ascii=False),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

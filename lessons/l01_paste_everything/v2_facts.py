"""Lesson 1 version 2: three small measurements for the segments on counting, chat history and tool descriptions.

1. Tokens for the same question in several languages (this model's tokenizer).
2. Chat history: the same short chat, turn after turn; tokens read per turn and the running total (live calls, thinking off).
3. Tokens of the eleven tool descriptions an agent sends before any question (tokenizer only).
Saved to results/l01-final/v2-facts.json. Run:  python -m lessons.l01_paste_everything.v2_facts
"""

from __future__ import annotations

import json
from pathlib import Path

from tokenizers import Tokenizer

from kitebox.agent.tools import tool_schemas
from kitebox.llm import chat
from lessons.l01_paste_everything.check_fits import _tokenizer

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l01-final"
SYSTEM = "You are the customer support assistant for Kitebox, an online electronics store. Answer briefly."
SENTENCES = {
    "English": "Can I return opened earbuds in the United States?",
    "Spanish": "¿Puedo devolver unos auriculares abiertos en Estados Unidos?",
    "German": "Kann ich geöffnete Ohrhörer in den Vereinigten Staaten zurückgeben?",
    "Hindi": "क्या मैं खोले हुए ईयरबड्स अमेरिका में वापस कर सकता हूँ?",
    "Urdu": "کیا میں امریکہ میں کھولے ہوئے ایئربڈز واپس کر سکتا ہوں؟",
}
TURNS = [
    "Can I return opened earbuds? I'm in the US.",
    "And what if they are defective?",
    "How long do I have to send them back?",
    "Does the return cost me anything?",
    "Can I get a replacement instead of a refund?",
    "Does the same apply to a charger?",
    "Is the return label prepaid?",
    "Thanks. Is there anything else I should know?",
]


def count(tokenizer: Tokenizer, text: str) -> int:
    return len(tokenizer.encode(text).ids)


def languages() -> dict:
    return {name: {"text": text, "characters": len(text), "tokens": count(_tokenizer, text)} for name, text in SENTENCES.items()}


def history() -> dict:
    messages = [{"role": "system", "content": SYSTEM}]
    rows, running = [], 0
    for turn in TURNS:
        messages.append({"role": "user", "content": turn})
        result = chat(messages, max_tokens=300)
        messages.append({"role": "assistant", "content": result.text})
        running += result.prompt_tokens
        rows.append({"question": turn, "tokens_read": result.prompt_tokens, "tokens_written": result.output_tokens,
                     "finish": result.finish_reason, "tokens_read_so_far": running})
    own = sum(row["tokens_written"] for row in rows) + count(_tokenizer, " ".join(TURNS))
    return {"turns": rows, "total_tokens_read": running, "tokens_in_the_chat_itself_roughly": own}


def tools() -> dict:
    schemas = tool_schemas()
    text = json.dumps(schemas, ensure_ascii=False)
    return {"tools": len(schemas), "tokens_of_json": count(_tokenizer, text), "characters": len(text)}


if __name__ == "__main__":
    report = {"languages": languages(), "tools": tools(), "history": history()}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "v2-facts.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=1, ensure_ascii=False))

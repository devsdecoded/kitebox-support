"""Lesson 1, part 1: your first call to a model running on your own laptop.

Run: python -m lessons.l01_paste_everything.first_call
"""

from openai import OpenAI

# The OpenAI library, pointed at Ollama on this laptop. A hosted model later = change these two lines.
client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")  # Ollama ignores the key

reply = client.chat.completions.create(
    model="qwen3.5:4b",
    messages=[
        {"role": "system", "content": "You are the customer support assistant for Kitebox, an online electronics store."},
        {"role": "user", "content": "Can I return opened earbuds? I'm in the US."},
    ],
    temperature=0,  # same question, same answer: you need that to test
    seed=42,
    max_tokens=400,
    reasoning_effort="none",  # qwen3.5 thinks by default; left on, 10 of our 10 replies came back empty
)

print(reply.choices[0].message.content)
print("finish reason:", reply.choices[0].finish_reason)  # "length" means the answer was cut off
print("tokens read:", reply.usage.prompt_tokens, "| tokens written:", reply.usage.completion_tokens)

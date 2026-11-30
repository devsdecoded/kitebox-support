"""Lesson 1, part 2: the simplest support bot: paste the whole help center into the prompt.

This file is the single source of the prompt used by every lesson-1 measurement (experiment.py imports it),
so the numbers in the video come from exactly this code.

Run: python -m lessons.l01_paste_everything.paste_help_center
"""

from openai import OpenAI

from kitebox.corpus import Document, load_corpus

SYSTEM = (
    "You are the customer support assistant for Kitebox, an online electronics store. "
    "Answer the customer's question using only the help center below. "
    "If the help center does not contain the answer, say you don't know and offer to connect them with a person. "
    "Keep answers short.\n\n# KITEBOX HELP CENTER\n\n{help_center}"
)


def render_help_center(pages: list[Document]) -> str:
    """All pages joined into one long text, each under its title."""
    return "\n\n".join(f"=== {p.title} ===\n{p.text.strip()}" for p in pages)


def main() -> None:
    client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
    help_center = render_help_center(load_corpus(include_archived=False))
    reply = client.chat.completions.create(
        model="qwen3.5:4b",
        messages=[{"role": "system", "content": SYSTEM.format(help_center=help_center)},
                  {"role": "user", "content": "I opened my Kite Buds 2 and I don't like them. Can I return them? I'm in the US."}],
        temperature=0, seed=42, max_tokens=400, reasoning_effort="none",
    )
    print(reply.choices[0].message.content)
    print("the model read", reply.usage.prompt_tokens, "tokens")  # compare with what you sent


if __name__ == "__main__":
    main()

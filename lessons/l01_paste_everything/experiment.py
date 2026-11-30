"""Lesson 1 experiment: paste the whole help center into the prompt.

Three measurements:
  A. The OpenAI-compatible API with Ollama's default context window.
     How many prompt tokens does the model actually read? Which answers survive?
  B. Ollama's native API with a context window big enough for everything.
     Does it answer correctly now, and what does a 25k-token prompt cost in time?
  C. Lost in the middle: the same questions with the answer's article moved to the
     start, middle or end of the pasted help center.
  D. Thinking left at its default (on for qwen3.5): what a beginner gets with no
     reasoning setting, versus thinking off, with the same short answer budget.
     D0 is part 1's bot (instructions only), D the same test with the whole help center pasted.

Run:  python -m lessons.l01_paste_everything.experiment [A|B|C|D|D0|all]
Results are written to results/l01/*.json; nothing is graded here (see grade.py).
"""

from __future__ import annotations

import os
import json
import sys
from functools import lru_cache
from pathlib import Path

from evals.dataset import Question, load_golden
from kitebox.corpus import Document, load_corpus
from kitebox.llm import ChatResult, chat, chat_native

# KITEBOX_RESULTS_DIR lets the same experiment write the pilot and the final-corpus runs side by side.
RESULTS = Path(os.getenv("KITEBOX_RESULTS_DIR", Path(__file__).resolve().parents[2] / "results" / "l01"))
from lessons.l01_paste_everything.paste_help_center import SYSTEM, render_help_center  # the code shown on screen


def single_doc_questions(questions: list[Question]) -> list[Question]:
    """Answerable questions whose evidence sits in exactly one document, plus unanswerable ones."""
    picked = [q for q in questions if q.answerable and len({e.doc for e in q.ev}) == 1]
    return picked + [q for q in questions if not q.answerable]


def messages_for(system: str, question: Question) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": question.q}]


CHAT_TEMPLATE_TOKENS = 17  # tokens Ollama's chat template adds around the messages (measured, see l01-script)


@lru_cache(maxsize=8)
def tokens_in(system: str, question_text: str) -> int:
    """The prompt's token count from the model's own tokenizer, on the CPU: it cannot be silently cut."""
    from lessons.l01_paste_everything.check_fits import count_tokens  # loads the tokenizer on first use

    return count_tokens([{"content": system}, {"content": question_text}])


def ask(system: str, question: Question, num_ctx: int | None) -> ChatResult:
    if num_ctx is None:
        return chat(messages_for(system, question))
    result = chat_native(messages_for(system, question), num_ctx=num_ctx)
    from lessons.l01_paste_everything.check_fits import assert_fits

    assert_fits(tokens_in(system, question.q), result.prompt_tokens)  # a "full window" run must never be cut
    return result


def window_for(system: str, questions: list[Question], max_tokens: int = 400) -> int:
    """Smallest multiple of 1024 that holds the longest prompt plus the answer budget.

    The prompt is counted with the local tokenizer. Asking Ollama to count it would cut it: its count is
    taken inside a window, and a help center bigger than that window is silently trimmed to about half.
    """
    longest = max(questions, key=lambda q: len(q.q))
    prompt = tokens_in(system, longest.q) + CHAT_TEMPLATE_TOKENS
    needed = prompt + max_tokens + 256
    window = -(-needed // 1024) * 1024
    print(f"full prompt = {prompt} tokens -> num_ctx {window}", flush=True)
    return window


SHORT_SYSTEM = "You are the customer support assistant for Kitebox, an online electronics store."  # as in first_call.py


def run_thinking(docs: list[Document], questions: list[Question], short: bool = False) -> None:
    """Default thinking vs thinking off, same question, same 400-token budget, default context.

    short=True is part 1's bot (the instructions only, saved as D0); otherwise the whole help center is pasted (D).
    """
    name = "D0" if short else "D"
    system = SHORT_SYSTEM if short else SYSTEM.format(help_center=render_help_center(docs))
    rows = []
    for question in questions:
        for label, effort in (("default", None), ("off", "none")):
            result = chat(messages_for(system, question), reasoning_effort=effort)
            rows.append({"id": question.id, "thinking": label, **result.model_dump()})
            print(f"[{name}] {question.id} {label:7} out={result.output_tokens} {result.finish_reason} "
                  f"t={result.seconds:.1f}s {result.text[:50]!r}", flush=True)
    save(name, rows)


def load_partial(name: str) -> list[dict]:
    """Rows already saved by an earlier, interrupted run of this condition."""
    path = RESULTS / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def run_condition(name: str, docs: list[Document], questions: list[Question], num_ctx: int | None) -> None:
    system = SYSTEM.format(help_center=render_help_center(docs))
    rows = load_partial(name)
    done = {row["id"] for row in rows}
    for i, question in enumerate(questions, 1):
        if question.id in done:
            continue
        result = ask(system, question, num_ctx)
        rows.append({"id": question.id, "cat": question.cat, **result.model_dump()})
        save(name, rows)  # after every answer, so a crash loses at most one
        print(f"[{name}] {i}/{len(questions)} {question.id} read={result.prompt_tokens} "
              f"t={result.seconds:.1f}s {result.text[:70]!r}", flush=True)


def run_position(docs: list[Document], questions: list[Question], num_ctx: int) -> None:
    """Move the evidence document to the start, middle or end of the help center."""
    rows = load_partial("C")
    done = {(row["id"], row["position"]) for row in rows}
    for question in questions:
        target = question.ev[0].doc
        others = [d for d in docs if d.id != target]
        doc = next(d for d in docs if d.id == target)
        for label, index in (("start", 0), ("middle", len(others) // 2), ("end", len(others))):
            if (question.id, label) in done:
                continue
            order = others[:index] + [doc] + others[index:]
            result = ask(SYSTEM.format(help_center=render_help_center(order)), question, num_ctx)
            rows.append({"id": question.id, "position": label, **result.model_dump()})
            save("C", rows)
            print(f"[C] {question.id} {label:6} t={result.seconds:.1f}s {result.text[:60]!r}", flush=True)


def save(name: str, rows: list[dict]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


def main(which: str) -> None:
    docs = load_corpus(include_archived=False)
    questions = single_doc_questions(load_golden())
    if which in ("A", "all"):
        run_condition("A", docs, questions, num_ctx=None)
    if which in ("B", "C", "all"):
        num_ctx = window_for(SYSTEM.format(help_center=render_help_center(docs)), questions)
    if which in ("B", "all"):
        # A full window is ~15x slower to answer on a 6 GB GPU, so B runs on every third question
        # (all categories kept); A is compared with B on exactly the same subset.
        run_condition("B", docs, questions[::3], num_ctx=num_ctx)
    if which in ("C", "all"):
        sample = [q for q in questions if q.answerable][::12][:12]
        run_position(docs, sample, num_ctx=num_ctx)
    if which in ("D", "all"):
        run_thinking(docs, [q for q in questions if q.answerable][:10])
    if which in ("D0", "all"):
        run_thinking(docs, [q for q in questions if q.answerable][:10], short=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")

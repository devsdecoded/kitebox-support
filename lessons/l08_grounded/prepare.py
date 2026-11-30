"""Lesson 8, the part that needs the local model: the reply of every run for every question, then the judge's verdict.

Resumable: every reply and verdict is saved in results/l08/cache.json, so a stopped job goes on where it was.
The replay (budget.py) calls no model.

Run from repo/:  python -m lessons.l08_grounded.prepare [run ...]      (no argument = every run, in order)
Log: results/l08/prepare.log, done at "L08 PREPARE DONE".
"""

from __future__ import annotations

import sys
import time

from evals.judge import grade, repeats_claim
from kitebox.config import settings
from kitebox.llm import post_with_retry
from lessons.l08_grounded import variants as v

LOG = v.RESULTS / "prepare.log"


def say(message: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {message}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def ask(system: str, question: str, schema: dict | None) -> dict:
    """One reply from the local model, with the numbers the lesson needs about its size."""
    body = {"model": settings.chat_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
            "stream": False, "think": False,
            "options": {"temperature": 0, "presence_penalty": 0, "seed": settings.seed, "num_ctx": 8192, "num_predict": 500}}
    if schema is not None:
        body["format"] = schema
    started = time.perf_counter()
    data = post_with_retry(f"{settings.ollama_url}/api/chat", body)
    return {"text": data["message"]["content"], "prompt_tokens": data.get("prompt_eval_count", 0),
            "output_tokens": data.get("eval_count", 0), "done": data.get("done_reason", ""),
            "seconds": round(time.perf_counter() - started, 2)}


def generate(run: str, items: list[tuple], cache: v.Cache) -> None:
    prompt, _, _, labels, _ = v.RUNS[run]
    todo = [(q, x) for q, x in items if f"{run}:{q.id}" not in cache.data]
    say(f"{run}: {len(items) - len(todo)} replies saved, {len(todo)} to ask")
    started = time.perf_counter()
    for n, (question, shown) in enumerate(todo, 1):
        reply = ask(prompt.format(context=v.context(shown, labels=labels)), question.q, v.schema(run, shown))
        cache.data[f"{run}:{question.id}"] = {**reply, "shown": [x.id for x in shown]}
        if n % 10 == 0:
            cache.save()
        if n % 25 == 0 or n == len(todo):
            say(f"  {run} {n}/{len(todo)}  {(time.perf_counter() - started) / n:.1f} s each")
    cache.save()


def judge(run: str, items: list[tuple], cache: v.Cache) -> None:
    """The judge grades what the MODEL wrote, before any gate: the replay decides afterwards what code lets through."""
    _, kind, _, _, _ = v.RUNS[run]
    todo = []
    for question, shown in items:
        key = f"judge:{run}:{question.id}"
        reply = v.Reply(cache.data[f"{run}:{question.id}"]["text"], shown, kind)
        if key not in cache.data and reply.says_answerable:
            todo.append((key, question, reply))
    say(f"{run}: {len(todo)} answers to grade")
    started = time.perf_counter()
    for n, (key, question, reply) in enumerate(todo, 1):
        verdict = grade(question, reply.answer)
        row = {"verdict": verdict.verdict, "reason": verdict.reason}
        if question.trap and verdict.verdict != "abstained":
            row["repeated_trap"] = repeats_claim(question, reply.answer)
        cache.data[key] = row
        if n % 10 == 0:
            cache.save()
        if n % 25 == 0 or n == len(todo):
            say(f"  graded {run} {n}/{len(todo)}  {(time.perf_counter() - started) / n:.1f} s each")
    cache.save()


def main(wanted: list[str]) -> None:
    v.RESULTS.mkdir(parents=True, exist_ok=True)
    runs = wanted or list(v.RUNS)
    say(f"L08 PREPARE START runs={runs} model={settings.chat_model}")
    retrieval = v.Retrieval(cache_only=False)
    questions = v.questions()
    cache = v.Cache()
    for run in runs:
        items = v.plan(run, retrieval, questions)
        generate(run, items, cache)
        judge(run, items, cache)
    say("L08 PREPARE DONE")


if __name__ == "__main__":
    main(sys.argv[1:])

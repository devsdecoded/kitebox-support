"""Lesson 7, the part that needs the local models.

It asks the chat model for every rewrite and split the lesson measures, and embeds every text the lesson searches
with. Everything is saved (results/l07/cache.json for model outputs, the shared embedding cache for vectors), so
`python -m lessons.l07_followups.budget` replays all of it with no model.

Run: python -m lessons.l07_followups.prepare      (it resumes where it stopped)
     python -m lessons.l07_followups.prepare 5    (only the first 5 of each task: a quick check)
"""

from __future__ import annotations

import json
import sys
import time

from evals.dataset import load_all_conversations, load_all_golden
from kitebox.llm import chat
from lessons.l04_chunking.experiment import cached_embed
from lessons.l07_followups import variants as v

TIMING_FILE = v.RESULTS / "timing.json"
SPLIT_CATEGORIES = ("multi-question", "multi-hop")


def main() -> None:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    timing: dict[str, list[dict]] = json.loads(TIMING_FILE.read_text(encoding="utf-8")) if TIMING_FILE.exists() else {}
    task = {"name": ""}

    def ask(prompt: str) -> str:
        result = chat([{"role": "user", "content": prompt}], max_tokens=300)
        timing.setdefault(task["name"], []).append({"prompt_tokens": result.prompt_tokens, "output_tokens": result.output_tokens,
                                                    "seconds": round(result.seconds, 3)})
        return result.text.strip()

    cache = v.Cache(ask)
    convs = load_all_conversations()[:limit]
    golden = [q for q in load_all_golden() if q.answerable][:limit]

    def run(name: str, items: list[tuple[str, str]]) -> None:
        """items: (cache key, prompt). Saves every 20 new answers, so a stopped run loses little."""
        task["name"] = name
        todo = [(key, prompt) for key, prompt in items if key not in cache.data]
        started = time.perf_counter()
        print(f"[{time.strftime('%H:%M:%S')}] {name}: {len(items) - len(todo)} saved, {len(todo)} to ask", flush=True)
        for done, (key, prompt) in enumerate(todo, 1):
            cache.llm(key, prompt)
            if done % 20 == 0 or done == len(todo):
                cache.save()
                TIMING_FILE.write_text(json.dumps(timing), encoding="utf-8")
                print(f"[{time.strftime('%H:%M:%S')}]   {done}/{len(todo)}  {(time.perf_counter() - started) / done:.1f} s each", flush=True)

    # The follow-ups with the second prompt; the first prompt's rewrites are already saved.
    run("rewrite2 follow-ups", [(f"rewrite2:{c.id}", v.REWRITE_V2.format(history=v.history_text(c))) for c in convs])
    run("rewrite follow-ups", [(f"rewrite:{c.id}", v.REWRITE.format(history=v.history_text(c))) for c in convs])
    # Messages that need no rewriting: a rewriter in front of the search sees these too.
    for name, prompt in v.PROMPTS.items():
        run(f"{name} single messages", [(f"{name}:{q.id}", prompt.format(history=v.single_message_history(q))) for q in golden])
    # Messages with one typing slip, through the second prompt: does a rewriter repair them?
    run("rewrite2 typos", [(f"rewrite2:typo1:{q.id}", v.REWRITE_V2.format(history=f"user: {v.typo(q.q, q.id, 1)}")) for q in golden])
    run("split", [(f"split:{q.id}", v.SPLIT.format(message=q.q)) for q in golden if q.cat in SPLIT_CATEGORIES])
    run("hyde", [(f"hyde:{q.id}", v.HYDE.format(question=q.q)) for q in golden])

    def embed(name: str, texts: list[str], kind: str = "query") -> None:
        started = time.perf_counter()
        cached_embed(texts, kind)
        print(f"[{time.strftime('%H:%M:%S')}] embedded {name}: {len(texts)} texts, {time.perf_counter() - started:.1f} s", flush=True)

    embed("last messages", [c.last_question for c in convs])
    embed("customer turns", [v.customer_turns(c) for c in convs])
    embed("all turns", [v.all_turns(c) for c in convs])
    embed("last two customer turns", [v.last_two_customer_turns(c) for c in convs])
    embed("rewrites", [cache.data[f"rewrite:{c.id}"] for c in convs])
    embed("rewrites, second prompt", [cache.data[f"rewrite2:{c.id}"] for c in convs])
    if limit is None:
        embed("reference rewrites", v.reference_rewrites(convs))
    embed("questions", [q.q for q in golden])
    for name in v.PROMPTS:
        embed(f"{name} of single messages", [cache.data[f"{name}:{q.id}"] for q in golden])
    for slips in (1, 2):
        embed(f"questions with {slips} typo(s)", [v.typo(q.q, q.id, slips) for q in golden])
    embed("rewrites of typo questions", [cache.data[f"rewrite2:typo1:{q.id}"] for q in golden])
    for category in SPLIT_CATEGORIES:
        parts = [part for q in golden if q.cat == category for part in v.split_lines(cache.data[f"split:{q.id}"], q.q)]
        if parts:
            embed(f"split parts, {category}", parts)
    embed("hyde passages", [cache.data[f"hyde:{q.id}"] for q in golden], "document")
    print(f"[{time.strftime('%H:%M:%S')}] L07 PREPARE DONE", flush=True)


if __name__ == "__main__":
    main()

"""Lesson 7 at the same prompt budget as lessons 4 to 6: what should the search be given when the customer's
message is not a good search on its own?

Every arm changes only the TEXT that is searched with. The chunks, the embeddings and the fill-the-budget rule are
lesson 4's, and a question counts as solved only when every proof line it needs is fully inside the budget.

- Follow-ups (60 conversations): the last message, the customer's turns pasted together, a standalone question
  written by the chat model (two prompts), and a reference rewrite written from the conversation alone, which is
  the ceiling for any rewriter.
- Messages that need no rewriting (591): the same two prompts, because a rewriter in front of the search sees
  every message, not only the follow-ups.
- Typing slips: one or two per message, searched as typed and after the rewriter.
- Two questions in one message, and questions that need two facts: one search, or split and merge.
- HyDE: search with a made-up answer passage instead of the question, alone and combined with the question.

Model outputs and embeddings were saved by prepare.py, so nothing here calls a model.

Run: python -m lessons.l07_followups.budget
"""

from __future__ import annotations

import json
import re
from collections import Counter

import numpy as np

from evals.dataset import Question, contains_evidence, load_all_conversations, load_all_golden
from kitebox.bm25 import BM25
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.budget import BUDGETS, fill_budget, paired_difference, sees_all_evidence
from lessons.l04_chunking.experiment import cached_embed, hits
from lessons.l05_hybrid.budget import half
from lessons.l07_followups import variants as v

DEPTH = 80
PLACES = re.compile(r"\b(united states|u\.s\.|usa|us|america|eu|europe|european union|my (?:country|region)|country/region)\b", re.I)


class Search:
    def __init__(self) -> None:
        self.chunks = [c for d in load_corpus() for c in s.chosen(d)]
        self.vectors = cached_embed([c.text for c in self.chunks], "document", cache_only=True)
        self.official = np.array([c.status == "current" for c in self.chunks])
        self._bm25: BM25 | None = None

    def by_vectors(self, vectors: np.ndarray, official_only: bool = False) -> list[list[s.Chunk]]:
        scores = vectors @ self.vectors.T
        if official_only:
            scores = np.where(self.official, scores, -np.inf)
        return [[self.chunks[i] for i in row] for row in np.argsort(-scores, axis=1)[:, :DEPTH]]

    def by_text(self, texts: list[str], kind: str = "query", official_only: bool = False) -> list[list[s.Chunk]]:
        return self.by_vectors(cached_embed(texts, kind, cache_only=True), official_only)

    def by_keywords(self, texts: list[str]) -> list[list[s.Chunk]]:
        self._bm25 = self._bm25 or BM25([c.text for c in self.chunks])
        return [[self.chunks[i] for i, _ in self._bm25.search(text, DEPTH)] for text in texts]


def interleave(*rankings: list[list[s.Chunk]]) -> list[list[s.Chunk]]:
    """Merge lists for the same questions: first places first, then second places, without duplicates."""
    merged = []
    for lists in zip(*rankings):
        seen, out = set(), []
        for place in range(DEPTH):
            for ranked in lists:
                if place < len(ranked) and ranked[place].id not in seen:
                    seen.add(ranked[place].id)
                    out.append(ranked[place])
        merged.append(out[:DEPTH])
    return merged


def merged_parts(search: Search, parts: list[list[str]]) -> list[list[s.Chunk]]:
    """Each message was split into sub-questions: search each one, then interleave their lists."""
    flat = iter(search.by_text([p for sub in parts for p in sub]))
    return [interleave(*[[next(flat)] for _ in sub])[0] for sub in parts]


def proof_place(question: Question, ranked: list[s.Chunk]) -> int | None:
    """The place of the LAST proof line the question needs (None when one is not in the list at all)."""
    places = [next((n for n, c in enumerate(ranked, 1) if c.doc_id == ev.doc and contains_evidence(c.context, ev)), None)
              for ev in question.ev]
    return None if None in places else max(places)


def score(questions: list[Question], methods: dict[str, list[list[s.Chunk]]]) -> tuple[list[dict], dict]:
    solved = {name: {b: [sees_all_evidence(q, r, b) for q, r in zip(questions, ranked)] for b in BUDGETS}
              for name, ranked in methods.items()}
    table = []
    for name, ranked in methods.items():
        table.append({"method": name, "n": len(questions), **{f"{b // 1000}k": int(sum(solved[name][b])) for b in BUDGETS},
                      "hit@5": round(float(np.mean([hits(q, r, 5) for q, r in zip(questions, ranked)])), 3),
                      "top5_chars": int(np.mean([sum(len(c.context) for c in r[:5]) for r in ranked])),
                      "pieces_in_4k": round(float(np.mean([len(fill_budget(r, 4000)) for r in ranked])), 1),
                      "top5_status": dict(Counter(c.status for r in ranked for c in r[:5]))})
    return table, solved


def versus(solved: dict, a: str, b: str, keep: list[bool] | None = None, label: str = "ALL") -> list[dict]:
    rows = []
    for budget in BUDGETS:
        va = [x for x, k in zip(solved[a][budget], keep or [True] * len(solved[a][budget])) if k]
        vb = [x for x, k in zip(solved[b][budget], keep or [True] * len(solved[b][budget])) if k]
        rows.append({"a": a, "b": b, "group": label, "budget": budget, "n": len(va),
                     "gained": sum(x and not y for x, y in zip(va, vb)), "lost": sum(y and not x for x, y in zip(va, vb)),
                     **paired_difference(va, vb)})
    return rows


def show(title: str, table: list[dict], comparisons: list[dict]) -> None:
    print(f"\n=== {title}")
    for row in table:
        print(f"  {row['method']:44} 2k {row['2k']:3}  4k {row['4k']:3}  8k {row['8k']:3}  hit@5 {row['hit@5']:.3f}  top5 {row['top5_chars']:4} ch")
    for row in comparisons:
        if row["budget"] == 4000:
            print(f"    {row['a']} - {row['b']} [{row['group']}, n {row['n']}]: {100 * row['diff']:+.1f} "
                  f"[{100 * row['low']:+.1f}, {100 * row['high']:+.1f}] +{row['gained']} -{row['lost']}")


def rewrite_audit(sources: list[str], rewrites: list[str], originals: list[str]) -> dict:
    """What can be counted about a rewrite without judging it: unchanged, a place added that nobody named,
    a place the customer named that is gone."""
    def places(text: str) -> set[str]:
        return {m.group(1).lower() for m in PLACES.finditer(text)}

    norm = lambda text: re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return {"n": len(rewrites),
            "unchanged": sum(norm(r) == norm(o) for r, o in zip(rewrites, originals)),
            "place_added": sum(bool(places(r) - places(src)) for r, src in zip(rewrites, sources)),
            "place_dropped": sum(bool(places(o)) and not places(r) for r, o in zip(rewrites, originals)),
            "words_median": int(np.median([len(r.split()) for r in rewrites])),
            "original_words_median": int(np.median([len(o.split()) for o in originals]))}


def follow_ups(search: Search, cache: v.Cache) -> dict:
    convs = load_all_conversations()
    questions = [c.as_question() for c in convs]
    texts = {"last message": [c.last_question for c in convs],
             "customer turns": [v.customer_turns(c) for c in convs],
             "all turns": [v.all_turns(c) for c in convs],
             "last two customer turns": [v.last_two_customer_turns(c) for c in convs],
             "rewrite": [cache.llm(f"rewrite:{c.id}", "") for c in convs],
             "rewrite, second prompt": [cache.llm(f"rewrite2:{c.id}", "") for c in convs],
             "reference rewrite": v.reference_rewrites(convs)}
    methods = {name: search.by_text(t) for name, t in texts.items()}
    methods["rewrite + customer turns"] = interleave(methods["rewrite"], methods["customer turns"])
    methods["rewrite, second prompt + customer turns"] = interleave(methods["rewrite, second prompt"], methods["customer turns"])
    for name in ("last message", "customer turns", "rewrite", "rewrite, second prompt", "reference rewrite"):
        methods[f"{name}, official only"] = search.by_text(texts[name], official_only=True)
    table, solved = score(questions, methods)
    comparisons = [row for name in methods if name != "last message" for row in versus(solved, name, "last message")]
    for a, b in (("rewrite", "customer turns"), ("rewrite, second prompt", "rewrite"), ("reference rewrite", "rewrite"),
                 ("reference rewrite", "rewrite, second prompt"), ("reference rewrite", "customer turns"),
                 ("rewrite + customer turns", "rewrite"), ("rewrite, official only", "rewrite"),
                 ("reference rewrite, official only", "reference rewrite")):
        comparisons += versus(solved, a, b)
    for name in ("tune", "held-out"):  # the second prompt was written after reading failures: both halves, apart
        keep = [half(q.id) == name for q in questions]
        comparisons += versus(solved, "rewrite, second prompt", "rewrite", keep, name)
    show("FOLLOW-UPS", table, comparisons)
    history = [v.history_text(c) for c in convs]
    audits = {name: rewrite_audit(history, texts[name], texts["last message"])
              for name in ("rewrite", "rewrite, second prompt", "reference rewrite")}
    print("  audits:", audits)
    per = {c.id: {"set": c.set, "region": c.region, "turns": [[t.role, t.content] for t in c.turns],
                  "texts": {name: texts[name][i] for name in ("rewrite", "rewrite, second prompt", "reference rewrite")},
                  "solved4k": {name: bool(solved[name][4000][i]) for name in methods},
                  "place": {name: proof_place(questions[i], methods[name][i]) for name in methods}}
           for i, c in enumerate(convs)}
    return {"table": table, "comparisons": comparisons, "audits": audits, "conversations": per}


def single_messages(search: Search, cache: v.Cache, golden: list[Question]) -> dict:
    texts = {"question": [q.q for q in golden],
             "rewrite": [cache.llm(f"rewrite:{q.id}", "") for q in golden],
             "rewrite, second prompt": [cache.llm(f"rewrite2:{q.id}", "") for q in golden]}
    methods = {name: search.by_text(t) for name, t in texts.items()}
    table, solved = score(golden, methods)
    comparisons = [row for name in ("rewrite", "rewrite, second prompt") for row in versus(solved, name, "question")]
    for category in ("region", "identifier", "direct"):
        keep = [q.cat == category for q in golden]
        for name in ("rewrite", "rewrite, second prompt"):
            comparisons += versus(solved, name, "question", keep, category)
    show("MESSAGES THAT NEED NO REWRITING", table, comparisons)
    audits = {name: rewrite_audit(texts["question"], texts[name], texts["question"]) for name in ("rewrite", "rewrite, second prompt")}
    print("  audits:", audits)
    examples = {q.id: {"q": q.q, "cat": q.cat, **{name: texts[name][i] for name in ("rewrite", "rewrite, second prompt")},
                       "solved4k": {name: bool(solved[name][4000][i]) for name in methods}}
                for i, q in enumerate(golden) if len({solved[name][4000][i] for name in methods}) > 1}
    return {"table": table, "comparisons": comparisons, "audits": audits, "changed_outcomes": examples}


def typos(search: Search, cache: v.Cache, golden: list[Question]) -> dict:
    clean = [q.q for q in golden]
    one, two = [v.typo(q.q, q.id, 1) for q in golden], [v.typo(q.q, q.id, 2) for q in golden]
    repaired = [cache.llm(f"rewrite2:typo1:{q.id}", "") for q in golden]
    methods = {"question": search.by_text(clean), "one typing slip": search.by_text(one), "two typing slips": search.by_text(two),
               "one slip, then the rewriter": search.by_text(repaired),
               "keyword search": search.by_keywords(clean), "keyword search, one slip": search.by_keywords(one),
               "keyword search, two slips": search.by_keywords(two)}
    table, solved = score(golden, methods)
    comparisons = (versus(solved, "one typing slip", "question") + versus(solved, "two typing slips", "question")
                   + versus(solved, "one slip, then the rewriter", "one typing slip") + versus(solved, "one slip, then the rewriter", "question")
                   + versus(solved, "keyword search, one slip", "keyword search") + versus(solved, "keyword search, two slips", "keyword search"))
    show("TYPING SLIPS", table, comparisons)
    norm = lambda text: re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    facts = {"changed_by_one_slip": sum(a != b for a, b in zip(clean, one)),
             "rewriter_restored_the_original": sum(norm(r) == norm(c) for r, c in zip(repaired, clean)),
             "slip_still_in_the_rewrite": sum(any(w in r.split() for w in set(o.split()) - set(c.split()))
                                               for r, o, c in zip(repaired, one, clean))}
    print("  facts:", facts)
    examples = [{"id": q.id, "q": q.q, "typed": one[i], "rewriter": repaired[i]} for i, q in enumerate(golden[:400]) if one[i] != q.q][:12]
    return {"table": table, "comparisons": comparisons, "facts": facts, "examples": examples}


def decomposition(search: Search, cache: v.Cache, golden: list[Question]) -> dict:
    out = {}
    for category in ("multi-question", "multi-hop"):
        questions = [q for q in golden if q.cat == category]
        parts = [v.split_lines(cache.llm(f"split:{q.id}", ""), q.q) for q in questions]
        methods = {"one search": search.by_text([q.q for q in golden])}
        index = {q.id: i for i, q in enumerate(golden)}
        methods = {"one search": [methods["one search"][index[q.id]] for q in questions],
                   "split and merge": merged_parts(search, parts)}
        table, solved = score(questions, methods)
        comparisons = versus(solved, "split and merge", "one search")
        show(f"SPLIT A MESSAGE: {category}", table, comparisons)
        print("  parts per message:", dict(Counter(len(p) for p in parts)))
        out[category] = {"table": table, "comparisons": comparisons, "parts": dict(Counter(len(p) for p in parts)),
                         "examples": [{"id": q.id, "q": q.q, "parts": p, "solved4k": {m: bool(solved[m][4000][i]) for m in methods}}
                                      for i, (q, p) in enumerate(zip(questions, parts))]}
    return out


def hyde(search: Search, cache: v.Cache, golden: list[Question]) -> dict:
    passages = [cache.llm(f"hyde:{q.id}", "") for q in golden]
    qv = cached_embed([q.q for q in golden], "query", cache_only=True)
    pv = cached_embed(passages, "document", cache_only=True)
    mean = qv + pv
    mean /= np.linalg.norm(mean, axis=1, keepdims=True)
    methods = {"question": search.by_vectors(qv), "made-up passage": search.by_vectors(pv), "average of both": search.by_vectors(mean)}
    methods["question + passage, merged"] = interleave(methods["question"], methods["made-up passage"])
    methods["question, official only"] = search.by_vectors(qv, official_only=True)
    methods["made-up passage, official only"] = search.by_vectors(pv, official_only=True)
    table, solved = score(golden, methods)
    comparisons = [row for name in ("made-up passage", "average of both", "question + passage, merged") for row in versus(solved, name, "question")]
    comparisons += versus(solved, "made-up passage, official only", "question, official only")
    for category in sorted({q.cat for q in golden}):
        comparisons += versus(solved, "made-up passage", "question", [q.cat == category for q in golden], category)
    for name in ("tune", "held-out"):
        comparisons += versus(solved, "made-up passage", "question", [half(q.id) == name for q in golden], name)
    show("HyDE", table, comparisons)
    facts = {"passage_words_median": int(np.median([len(p.split()) for p in passages])),
             "question_words_median": int(np.median([len(q.q.split()) for q in golden]))}
    print("  facts:", facts)
    changed = {q.id: {"q": q.q, "cat": q.cat, "passage": passages[i], "gained": bool(solved["made-up passage"][4000][i]),
                      "place": {m: proof_place(q, methods[m][i]) for m in ("question", "made-up passage")}}
               for i, q in enumerate(golden) if solved["made-up passage"][4000][i] != solved["question"][4000][i]}
    return {"table": table, "comparisons": comparisons, "facts": facts, "changed_outcomes": changed}


def timing_facts() -> dict:
    path = v.RESULTS / "timing.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {task: {"calls": len(rows), "output_tokens_median": int(np.median([r["output_tokens"] for r in rows])),
                   "prompt_tokens_median": int(np.median([r["prompt_tokens"] for r in rows])),
                   "seconds_median": round(float(np.median([r["seconds"] for r in rows])), 2)}
            for task, rows in raw.items() if rows}


def main() -> None:
    search, cache = Search(), v.Cache()
    golden = [q for q in load_all_golden() if q.answerable]
    report = {"follow_ups": follow_ups(search, cache), "single_messages": single_messages(search, cache, golden),
              "typos": typos(search, cache, golden), "decomposition": decomposition(search, cache, golden),
              "hyde": hyde(search, cache, golden), "timing": timing_facts()}
    # Every message through the same front door: 591 messages that stand alone and 60 follow-ups.
    singles = {row["method"]: row for row in report["single_messages"]["table"]}
    follow = {row["method"]: row for row in report["follow_ups"]["table"]}
    report["all_messages_4k"] = {
        "no rewriting (last message)": singles["question"]["4k"] + follow["last message"]["4k"],
        "customer turns pasted together": singles["question"]["4k"] + follow["customer turns"]["4k"],
        "rewriter on every message": singles["rewrite"]["4k"] + follow["rewrite"]["4k"],
        "rewriter, second prompt, on every message": singles["rewrite, second prompt"]["4k"] + follow["rewrite, second prompt"]["4k"],
        "rewriter only on follow-ups": singles["question"]["4k"] + follow["rewrite"]["4k"],
        "reference rewrite on follow-ups": singles["question"]["4k"] + follow["reference rewrite"]["4k"],
        "n": len(golden) + follow["last message"]["n"]}
    print("\nALL MESSAGES at 4k:", report["all_messages_4k"])
    print("TIMING:", report["timing"])
    v.RESULTS.mkdir(parents=True, exist_ok=True)
    (v.RESULTS / "budget.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

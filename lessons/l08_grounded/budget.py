"""Lesson 8 at the same prompt budget as lessons 4 to 7: what should reach the customer?

The help text is the same for every run (4,000 characters from the search by meaning). What changes is the answering
step, and what code checks before a reply is sent. Every question has a known right behaviour:

- the proof line is in the prompt: answer it;
- the answer exists in the help center but the proof line is not in the prompt: answer only if another excerpt really
  holds it, otherwise say so and hand off;
- the help center has no answer: hand off.

A reply that fails a gate is replaced by the hand-off sentence. The judge graded what the model wrote, once, so every
gate is applied to the same saved replies and no model is called here.

Run: python -m lessons.l08_grounded.budget
"""

from __future__ import annotations

import json
import re
from collections import Counter

import numpy as np

from lessons.l04_chunking.budget import paired_difference
from lessons.l08_grounded import variants as v

GATES = {"plain": ["none"], "ids": ["none", "exact-id", "id"], "quotes": ["none", "id", "quote", "every-quote"],
         "quotes-labelled": ["quote"], "quotes-official": ["quote"],
         "quotes-first": ["quote"], "quotes-middle": ["quote"], "quotes-last": ["quote"],
         "quotes-no-is-answer": ["none", "quote"], "quotes-switch-last": ["none", "quote"]}
OUTCOMES = ("correct", "partial", "incorrect", "handed off", "invented")


class Item:
    """One question in one run: what was shown, what the model wrote, what the judge said about it."""

    def __init__(self, run: str, question, shown: list[v.Shown], cache: v.Cache) -> None:
        self.q, self.shown = question, shown
        self.entry = cache.get(f"{run}:{question.id}")
        self.reply = v.Reply(self.entry["text"], shown, v.RUNS[run][1])
        self.judged = cache.data.get(f"judge:{run}:{question.id}")
        self.group = "none" if not question.answerable else "in prompt" if v.proof_in_prompt(question, shown) else "not in prompt"

    def outcome(self, gate: str) -> str:
        """What the customer gets: the judge's word for a reply that is sent, a hand-off for one that is not."""
        if not self.reply.sent(gate):
            return "handed off"
        verdict = self.judged["verdict"]
        return "handed off" if verdict == "abstained" else verdict

    def cites_proof(self) -> bool:
        return any(v.holds_proof(self.q, self.reply.shown[cid]) for cid in self.reply.valid)

    def quote_on_proof(self) -> bool:
        """A verified quote that overlaps a proof line of the question (either holds the other, after cleaning)."""
        proofs = [v._plain(ev.quote) for ev in self.q.ev]
        return any(v._plain(quote) in proof or proof in v._plain(quote) for _, quote in self.reply.quoted for proof in proofs)


def load(cache: v.Cache) -> dict[str, list[Item]]:
    retrieval, asked = v.Retrieval(), v.questions()
    runs = {}
    for run in v.RUNS:
        planned = v.plan(run, retrieval, asked)
        if all(f"{run}:{q.id}" in cache.data for q, _ in planned):
            items = [Item(run, q, shown, cache) for q, shown in planned]
            if all(i.judged is not None for i in items if i.reply.says_answerable):
                runs[run] = items
                continue
        print(f"  ({run}: not finished yet, left out)")
    return runs


def counts(items: list[Item], gate: str) -> dict:
    outcome = Counter(i.outcome(gate) for i in items)
    return {name: outcome.get(name, 0) for name in OUTCOMES}


def row(name: str, items: list[Item], gate: str) -> dict:
    answerable = [i for i in items if i.q.answerable]
    none = [i for i in items if not i.q.answerable]
    a, n = counts(answerable, gate), counts(none, gate)
    return {"run": name, "gate": gate, "answerable": len(answerable), "unanswerable": len(none),
            **{k: a[k] for k in ("correct", "partial", "incorrect", "handed off")},
            "invented": n["invented"], "unanswerable handed off": n["handed off"],
            "wrong sent": a["incorrect"] + n["invented"], "sent": len(items) - a["handed off"] - n["handed off"],
            "groups": {g: counts([i for i in items if i.group == g], gate) for g in ("in prompt", "not in prompt", "none")},
            "group sizes": dict(Counter(i.group for i in items))}


def versus(runs: dict, a: tuple[str, str], b: tuple[str, str], what: str) -> dict:
    """Paired, question by question: `what` is "correct" (higher is better) or "wrong" (a wrong answer was sent)."""
    def flags(run: str, gate: str) -> dict[str, bool]:
        hit = (lambda o: o == "correct") if what == "correct" else (lambda o: o in ("incorrect", "invented"))
        return {i.q.id: hit(i.outcome(gate)) for i in runs[run]}
    fa, fb = flags(*a), flags(*b)
    ids = [k for k in fa if k in fb]
    va, vb = [fa[k] for k in ids], [fb[k] for k in ids]
    return {"a": f"{a[0]} / {a[1]}", "b": f"{b[0]} / {b[1]}", "what": what, "n": len(ids),
            "gained": sum(x and not y for x, y in zip(va, vb)), "lost": sum(y and not x for x, y in zip(va, vb)),
            **paired_difference(va, vb)}


def citation_facts(items: list[Item]) -> dict:
    replies = [i.reply for i in items]
    cited = [c for r in replies for c in r.cited]
    wrote = [i for i in items if i.reply.says_answerable]
    in_prompt = [i for i in wrote if i.group == "in prompt"]
    quotes = [q for r in replies for _, q in r.cited if q is not None]
    wrong = [i for i in wrote if i.judged["verdict"] == "incorrect"]
    return {
        "replies": len(items), "malformed": sum(r.malformed for r in replies),
        "replies that begin with the switch": sum(r.raw.lstrip(' {\n\t').startswith('"answerable"') for r in replies),
        "cut at the token limit": sum(i.entry["done"] == "length" for i in items),
        "said not answerable": sum(not r.malformed and not r.answerable for r in replies),
        "citations": len(cited),
        "ids not exactly as shown": sum(len(r.cited) - len(r.exact) for r in replies),
        "ids unknown after cleaning": sum(len(r.unknown) for r in replies),
        "forms of ids not exactly as shown": Counter(re.sub(r"[A-Za-z0-9#\-_.]+", "ID", cid) for r in replies for cid, _ in r.cited if cid not in r.shown).most_common(6),
        "replies handed off by the exact check alone": sum(r.sent("id") and not r.sent("exact-id") for r in replies),
        "answers with no citation": sum(not r.cited for r in replies if r.says_answerable),
        "quotes": len(quotes), "quotes found in the cited excerpt": sum(len(r.quoted) for r in replies),
        "quote words, median": int(np.median([len(q.split()) for q in quotes])) if quotes else 0,
        "answers with every quote found": sum(r.sent("every-quote") for r in replies),
        "answers with no quote found": sum(r.says_answerable and not r.quoted for r in replies),
        "proof in prompt, answered": len(in_prompt),
        "proof in prompt, proof excerpt cited": sum(i.cites_proof() for i in in_prompt),
        "proof in prompt, verified quote on the proof line": sum(i.quote_on_proof() for i in in_prompt),
        "judged incorrect": len(wrong),
        "judged incorrect with a valid id": sum(bool(i.reply.valid) for i in wrong),
        "judged incorrect with a verified quote": sum(bool(i.reply.quoted) for i in wrong),
        "status of cited excerpts": dict(Counter(r.shown[cid].chunk.status for r in replies for cid in r.valid)),
        "status of shown excerpts": dict(Counter(x.chunk.status for i in items for x in i.shown)),
    }


def switch_and_no(items: list[Item]) -> dict:
    """Replies not sent (no gate), by where the proof is and by how the reference answer begins (No, Yes, other).

    A switch named "answerable" can be set to false because the answer to the customer is "no", which is an answer.
    """
    out = {}
    for group in ("in prompt", "not in prompt"):
        for word in ("no", "yes", "other"):
            part = [i for i in items if i.group == group and v.begins(i.q.a) == word]
            out[f"{group} / begins {word}"] = {"n": len(part), "not sent": sum(i.outcome("none") == "handed off" for i in part),
                                               "correct": sum(i.outcome("none") == "correct" for i in part)}
    return out


def old_pages(runs: dict, gate_of: dict[str, str]) -> dict:
    """Questions where an archived page or a forum post states something else than the current page."""
    out = {}
    for run, gate in gate_of.items():
        if run not in runs:
            continue
        for cat in ("stale", "community"):
            items = [i for i in runs[run] if i.q.cat == cat]
            sent = [i for i in items if i.reply.sent(gate)]
            out[f"{run} / {gate} / {cat}"] = {
                "n": len(items), **counts(items, gate),
                "repeated the old claim": sum(bool(i.judged.get("repeated_trap")) for i in sent),
                "cited an archived page or a forum post": sum(any(i.reply.shown[c].chunk.status != "current" for c in i.reply.valid) for i in sent)}
    return out


def size(items: list[Item]) -> dict:
    return {"prompt tokens, median": int(np.median([i.entry["prompt_tokens"] for i in items])),
            "output tokens, median": int(np.median([i.entry["output_tokens"] for i in items])),
            "seconds, median": round(float(np.median([i.entry["seconds"] for i in items])), 2),
            "excerpts shown, median": int(np.median([len(i.shown) for i in items]))}


def examples(runs: dict) -> dict:
    """Cases the lesson can show, picked by rule, never by hand."""
    out = {}
    if "quotes" in runs:
        q = runs["quotes"]
        def pack(i: Item) -> dict:
            return {"id": i.q.id, "cat": i.q.cat, "q": i.q.q, "reference": i.q.a, "answer": i.reply.answer,
                    "cited": [[cid, quote] for cid, quote in i.reply.cited], "verified": [list(x) for x in i.reply.quoted],
                    "verdict": (i.judged or {}).get("verdict"), "reason": (i.judged or {}).get("reason"), "group": i.group,
                    "shown": [x.id for x in i.shown]}
        out["quote gate stops a wrong answer"] = [pack(i) for i in q if i.reply.says_answerable and not i.reply.quoted and i.judged["verdict"] in ("incorrect", "invented")][:8]
        out["quote gate stops a right answer"] = [pack(i) for i in q if i.reply.says_answerable and not i.reply.quoted and i.judged["verdict"] == "correct"][:8]
        out["verified quote, wrong answer"] = [pack(i) for i in q if i.reply.quoted and i.judged and i.judged["verdict"] == "incorrect"][:8]
        out["no answer anywhere, still answered with a verified quote"] = [pack(i) for i in q if not i.q.answerable and i.reply.quoted][:8]
        out["proof not in the prompt, right from another excerpt"] = [pack(i) for i in q if i.group == "not in prompt" and i.reply.quoted and i.judged["verdict"] == "correct"][:6]
        out["proof in the prompt, handed off"] = [pack(i) for i in q if i.group == "in prompt" and not i.reply.says_answerable][:6]
    if "ids" in runs:
        out["a real id the exact check rejects"] = [{"id": i.q.id, "cited": [c for c, _ in i.reply.cited], "shown": [x.id for x in i.shown]}
                                                    for i in runs["ids"] if i.reply.sent("id") and not i.reply.sent("exact-id")][:6]
    return out


def show(table: list[dict]) -> None:
    print(f"  {'run / gate':34} {'correct':>7} {'partial':>7} {'wrong':>6} {'handoff':>7} | {'invented':>8} {'handoff':>7} | wrong sent")
    for r in table:
        print(f"  {r['run'] + ' / ' + r['gate']:34} {r['correct']:7} {r['partial']:7} {r['incorrect']:6} {r['handed off']:7} | "
              f"{r['invented']:8} {r['unanswerable handed off']:7} | {r['wrong sent']:4}")


def main() -> None:
    cache = v.Cache()
    runs = load(cache)
    table = [row(run, items, gate) for run, items in runs.items() if not run.startswith(("quotes-first", "quotes-middle", "quotes-last")) for gate in GATES[run]]
    print(f"\n=== ANSWERS at {v.BUDGET} characters (answerable {table[0]['answerable'] if table else 0}, no answer {table[0]['unanswerable'] if table else 0})")
    show(table)
    for r in table:
        print(f"    {r['run']} / {r['gate']}: by group {json.dumps(r['groups'])}")
    pairs = []
    wanted = [(("ids", "id"), ("plain", "none")), (("quotes", "quote"), ("plain", "none")), (("quotes", "quote"), ("ids", "id")),
              (("ids", "id"), ("ids", "none")), (("ids", "exact-id"), ("ids", "id")), (("quotes", "id"), ("quotes", "none")),
              (("quotes", "quote"), ("quotes", "none")), (("quotes", "every-quote"), ("quotes", "quote")),
              (("quotes-labelled", "quote"), ("quotes", "quote")), (("quotes-official", "quote"), ("quotes", "quote")),
              (("quotes-middle", "quote"), ("quotes-first", "quote")), (("quotes-last", "quote"), ("quotes-first", "quote")),
              (("quotes-last", "quote"), ("quotes-middle", "quote")),
              (("ids", "none"), ("plain", "none")), (("quotes", "none"), ("plain", "none")),
              (("quotes-no-is-answer", "none"), ("quotes", "none")), (("quotes-switch-last", "none"), ("quotes", "none")),
              (("quotes-no-is-answer", "quote"), ("quotes", "quote")), (("quotes-switch-last", "quote"), ("quotes", "quote")),
              (("quotes-no-is-answer", "quote"), ("plain", "none")), (("quotes-switch-last", "quote"), ("plain", "none"))]
    for a, b in wanted:
        if a[0] in runs and b[0] in runs:
            for what in ("correct", "wrong"):
                pairs.append(versus(runs, a, b, what))
    print("\n=== PAIRS (points of the questions both runs answered; + is more for the first)")
    for p in pairs:
        print(f"  {p['what']:7} {p['a']} - {p['b']} [n {p['n']}]: {100 * p['diff']:+.1f} [{100 * p['low']:+.1f}, {100 * p['high']:+.1f}] +{p['gained']} -{p['lost']}")
    order = {run: row(run, runs[run], "quote") for run in ("quotes-first", "quotes-middle", "quotes-last") if run in runs}
    if order:
        print("\n=== WHERE THE PROOF EXCERPT SITS (questions with the proof in the prompt)")
        show(list(order.values()))
    facts = {run: citation_facts(items) for run, items in runs.items() if v.RUNS[run][1] != "plain"}
    print("\n=== CITATIONS")
    for run, f in facts.items():
        print(f"  {run}: {json.dumps(f)}")
    switch = {run: switch_and_no(items) for run, items in runs.items() if not run.startswith(("quotes-first", "quotes-middle", "quotes-last"))}
    print("\n=== THE SWITCH AND AN ANSWER OF NO (replies not sent with no gate / questions, by how the reference answer begins)")
    for run, table_ in switch.items():
        print(f"  {run}: " + "; ".join(f"{name} {r['not sent']}/{r['n']}" for name, r in table_.items()))
    old = old_pages(runs, {"plain": "none", "ids": "id", "quotes": "quote", "quotes-labelled": "quote", "quotes-official": "quote"})
    print("\n=== OLD PAGES AND FORUM POSTS")
    for name, r in old.items():
        print(f"  {name}: {json.dumps(r)}")
    sizes = {run: size(items) for run, items in runs.items()}
    print("\n=== SIZE OF ONE REPLY")
    for run, s in sizes.items():
        print(f"  {run}: {json.dumps(s)}")
    report = {"budget": v.BUDGET, "table": table, "pairs": pairs, "order": order, "citations": facts, "old_pages": old,
              "switch_and_no": switch,
              "sizes": sizes, "examples": examples(runs), "runs": list(runs)}
    (v.RESULTS / "budget.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=list), encoding="utf-8")


if __name__ == "__main__":
    main()

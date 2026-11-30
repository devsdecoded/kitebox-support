"""Paired fixed, batched, and observation-dependent retrieval on frozen Kitebox questions."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean
from time import perf_counter
from typing import Annotated

import httpx
import numpy as np
from pydantic import BaseModel, Field, ValidationError

from evals.dataset import CUSTOMER_PATH, Question, contains_evidence, load_golden
from kitebox.agent.help_center import HelpCenterIndex
from kitebox.bm25 import BM25, reciprocal_rank_fusion
from kitebox.config import settings
from kitebox.corpus import load_corpus
from kitebox.embeddings import format_inputs
from kitebox.grounded import PROMPT, ModelAnswer, check, schema
from kitebox.store.models import Region
from lessons.l04_chunking.experiment import cached_embed, hits
from lessons.l04_chunking.strategies import Chunk, chosen
from lessons.l11_agent_loop.loop import SearchLimits, run_search_loop

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "l11"
BASE_URL = "http://127.0.0.1:11434"
CHAT_MODEL = "kitebox-qwen3.5-4b-16k:latest"
CHAT_DIGEST = "9bbe8af8de8bc5401883d7b6806a0e60a54c0eec5c83eef2df21746c7d6860b1"
EMBED_DIGEST = "ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d"
RUNTIME_VERSION = "0.40.18"
METHODS = ("fixed", "batch", "adaptive")
CATEGORIES = ("single", "compound", "unanswerable")
LIMITS = SearchLimits(model_rounds=2, dispatches=3, seconds=60)
TOP_K = 5


class QueryPlan(BaseModel):
    queries: list[Annotated[str, Field(min_length=1, max_length=250)]] = Field(max_length=2)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def model_metadata(client: httpx.Client) -> dict:
    version = client.get("/api/version").raise_for_status().json()["version"]
    tags = client.get("/api/tags").raise_for_status().json()["models"]
    models = {tag["name"]: tag["digest"] for tag in tags}
    expected = {CHAT_MODEL: CHAT_DIGEST, settings.embed_model: EMBED_DIGEST}
    if version != RUNTIME_VERSION or any(models.get(name) != value for name, value in expected.items()):
        raise ValueError("The live runtime or model digest differs from the benchmark manifest.")
    return {"runtime": version, "models": expected, "context_tokens": 16384}


def region_of(question: Question) -> str:
    return question.region or "us"


def group(question: Question) -> str:
    if not question.answerable:
        return "unanswerable"
    return "compound" if question.cat in {"multi-hop", "multi-question"} else "single"


def select_panel(index: HybridIndex, per_group: int) -> list[Question]:
    eligible = defaultdict(list)
    for q in load_golden(CUSTOMER_PATH, set_name="customer"):
        if q.cat == "ambiguous" or q.region not in {None, "us", "eu"}:
            continue
        if q.answerable:
            texts = index.allowed_chunks(region_of(q))
            if not q.ev or not hits(q, texts, len(texts)):
                continue
        eligible[group(q)].append(q)
    random_source = random.Random(20261130)
    chosen_cases = [random_source.sample(eligible[category], per_group) for category in CATEGORIES]
    return [q for triple in zip(*chosen_cases, strict=True) for q in triple]


class HybridIndex:
    def __init__(self, client: httpx.Client):
        self.client = client
        self.documents = load_corpus()
        self.chunks = [chunk for doc in self.documents for chunk in chosen(doc)]
        texts = [chunk.text for chunk in self.chunks]
        self.keyword = BM25(texts)
        self.vectors = cached_embed(texts, "document", cache_only=True)
        current_help = {doc.id for doc in self.documents if doc.status == "current" and doc.source == "help_center"}
        self.allowed = {
            region.value: [i for i, chunk in enumerate(self.chunks)
                           if chunk.doc_id in current_help and chunk.region in {"all", region.value}]
            for region in Region
        }
        self.by_id = {chunk.id: chunk for chunk in self.chunks}
        self.dense_reference = HelpCenterIndex(self.documents, embedder=self.reference_embed)

    def reference_embed(self, texts: list[str], kind: str) -> np.ndarray:
        if kind == "document":
            return cached_embed(texts, "document", cache_only=True)
        return self.query_vector(texts[0], 15)[None, :]

    def allowed_chunks(self, region: str) -> list[Chunk]:
        return [self.chunks[i] for i in self.allowed[region]]

    def query_vector(self, query: str, remaining: float) -> np.ndarray:
        result = self.client.post(
            "/api/embed", json={
                "model": settings.embed_model,
                "input": format_inputs([query], settings.embed_model, "query"),
                "truncate": False, "keep_alive": "10m",
            }, timeout=remaining,
        ).raise_for_status().json()
        vector = np.array(result["embeddings"][0], dtype=np.float32)
        return vector / np.linalg.norm(vector)

    def search(self, query: str, region: str, remaining: float) -> list[tuple[str, str]]:
        scope = self.allowed[region]
        scores = self.vectors @ self.query_vector(query, remaining)
        semantic = sorted(scope, key=lambda i: -scores[i])[:50]
        lexical = sorted(scope, key=lambda i: -self.keyword.score(query, i))[:50]
        ranked = reciprocal_rank_fusion([semantic, lexical])[:TOP_K]
        return [(self.chunks[i].id, self.chunks[i].context) for i in ranked]


class LocalModel:
    def __init__(self, client: httpx.Client, seed: int):
        self.client = client
        self.seed = seed
        self.calls = []

    def ask(self, stage: str, purpose: str, question: str, output_schema: dict, timeout: float, tokens: int):
        started = perf_counter()
        body = {
            "model": CHAT_MODEL,
            "messages": [{"role": "system", "content": purpose}, {"role": "user", "content": question}],
            "stream": False, "think": False, "format": output_schema, "keep_alive": "10m",
            "options": {"num_ctx": 16384, "num_predict": tokens, "seed": self.seed,
                        "temperature": 0.6, "presence_penalty": 0},
        }
        result = self.client.post("/api/chat", json=body, timeout=timeout).raise_for_status().json()
        trace = {
            "stage": stage, "seconds": perf_counter() - started,
            "prompt_tokens": result.get("prompt_eval_count", 0), "output_tokens": result.get("eval_count", 0),
            "stop": result.get("done_reason"), "text": result["message"]["content"],
        }
        self.calls.append(trace)
        return trace["text"]

    def plan(self, question: str, evidence: dict[str, str], capacity: int, timeout: float) -> list[str]:
        stage = "next_search" if evidence else "batch_plan"
        instructions = (
            "Plan internal help-center searches for Kitebox, a fictional store. Return a JSON object with "
            "a queries array. Search runs once already on the user's question. Include only distinct, "
            "targeted terms for evidence the original search might miss. Do not answer the customer. "
            "If the excerpts already answer all parts or no targeted search is useful, return an empty list."
        )
        if evidence:
            shown = "\n\n".join(evidence.values())
            message = f"Question: {question}\n\nExcerpts already found:\n{shown}"
            capacity = min(capacity, 1)
        else:
            message = question
        instructions += f" Return at most {capacity} queries."
        raw = self.ask(stage, instructions, message, QueryPlan.model_json_schema(), timeout, 150)
        try:
            return QueryPlan.model_validate_json(raw).queries[:capacity]
        except ValidationError:
            return []

    def answer(self, question: str, evidence: dict[str, str]) -> dict | None:
        if not evidence:
            return None
        excerpts = "\n\n".join(f"[{identifier}]\n{text}" for identifier, text in evidence.items())
        raw = self.ask("answer", PROMPT.format(context=excerpts), question, schema(list(evidence)), 60, 420)
        try:
            return check(ModelAnswer.model_validate_json(raw), evidence).model_dump()
        except ValidationError:
            return None


def read_only_reference(index: HybridIndex, question: Question) -> dict:
    passages = index.dense_reference.search(question.q, Region(region_of(question)), TOP_K)
    covered = [
        ev for ev in question.ev
        if any(hit.id.rsplit("#", 1)[0] == ev.doc and contains_evidence(hit.text, ev) for hit in passages)
    ]
    return {"id": question.id, "one_query_evidence_complete": bool(question.ev) and len(covered) == len(question.ev),
            "chunks": [p.id for p in passages]}


def run_trial(index: HybridIndex, question: Question, method: str, trial: int) -> dict:
    model = LocalModel(index.client, settings.seed + trial)
    started = perf_counter()
    drafted = model.plan(question.q, {}, LIMITS.dispatches - 1, LIMITS.seconds) if method == "batch" else []

    def select(query: str, evidence: dict[str, str], capacity: int, remaining: float) -> list[str]:
        if method == "adaptive":
            return model.plan(query, evidence, capacity, remaining)
        return drafted

    elapsed = perf_counter() - started
    limits = SearchLimits(
        model_rounds=LIMITS.model_rounds if method == "adaptive" else int(method == "batch"),
        dispatches=LIMITS.dispatches,
        seconds=max(LIMITS.seconds - elapsed, 0),
    )
    search = run_search_loop(
        question.q, select, lambda query, remaining: index.search(query, region_of(question), remaining), limits
    )
    answer = model.answer(question.q, search.evidence)
    covered = {cid for cid in search.evidence if any(
        index.by_id[cid].doc_id == ev.doc and contains_evidence(index.by_id[cid].context, ev)
        for ev in question.ev
    )}
    full = bool(question.ev) and hits(question, [index.by_id[cid] for cid in search.evidence], len(search.evidence))
    cited = set(answer["citations"]) if answer else set()
    full_in_citations = bool(question.ev) and hits(
        question, [index.by_id[cid] for cid in sorted(cited)], len(cited)
    )
    return {
        "method": method, "id": question.id, "trial": trial, "seed": model.seed, "group": group(question),
        "region": region_of(question), "question": question.q, "queries": search.queries,
        "chunks": list(search.evidence), "matching_chunks": sorted(covered), "evidence_complete": full,
        "cited_chunks_cover_gold": full_in_citations, "answer": answer,
        "scope_outcome": full_in_citations if question.answerable else bool(answer and answer["abstained"]),
        "seconds": perf_counter() - started, "stop": search.stop, "calls": model.calls,
    }


def summarize(rows: list[dict], expected_n: int, trials: int) -> dict:
    result = {}
    for method in METHODS:
        records = [row for row in rows if row["method"] == method]
        groups = {"all": records, **{category: [r for r in records if r["group"] == category]
                                      for category in CATEGORIES}}
        result[method] = {}
        for name, subset in groups.items():
            if not subset:
                continue
            by_id = defaultdict(list)
            for record in subset:
                by_id[record["id"]].append(record["scope_outcome"])
            result[method][name] = {
                "rows": len(subset),
                "complete_evidence": sum(r["evidence_complete"] for r in subset),
                "cited_chunks_cover_gold": sum(r["cited_chunks_cover_gold"] for r in subset),
                "scoped_successes": sum(r["scope_outcome"] for r in subset),
                "abstentions": sum(r["answer"] is not None and r["answer"]["abstained"] for r in subset),
                "mean_searches": mean(len(r["queries"]) for r in subset),
                "mean_model_calls": mean(len(r["calls"]) for r in subset),
                "mean_seconds": mean(r["seconds"] for r in subset),
                "mean_prompt_tokens": mean(sum(c["prompt_tokens"] for c in r["calls"]) for r in subset),
                "tasks_with_all_trials_passed": sum(len(v) == trials and all(v) for v in by_id.values()),
                "tasks_with_all_trials_recorded": sum(len(v) == trials for v in by_id.values()),
            }
    expected = expected_n * trials * len(METHODS)
    return {"complete": len(rows) == expected, "expected_rows": expected, "recorded_rows": len(rows),
            "arms": result}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-group", type=int, default=4)
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--output", type=Path, default=RESULTS / "benchmark")
    args = parser.parse_args()
    if args.trials < 1 or args.per_group < 1:
        parser.error("--trials and --per-group must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=BASE_URL, timeout=15, trust_env=False) as client:
        runtime = model_metadata(client)
        index = HybridIndex(client)
        panel = select_panel(index, args.per_group)
        manifest = {
            **runtime, "limits": LIMITS.__dict__, "top_k_per_search": TOP_K,
            "questions": [q.model_dump() for q in panel], "trials": args.trials,
            "corpus_digest": digest(json.dumps([d.model_dump() for d in index.documents]).encode()),
            "code_digest": digest(Path(__file__).read_bytes() + Path(__file__).with_name("loop.py").read_bytes()),
        }
        meta_path = args.output / "manifest.json"
        if meta_path.exists() and json.loads(meta_path.read_text(encoding="utf-8")) != manifest:
            raise ValueError("Output directory belongs to a different benchmark manifest.")
        meta_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        reference_path = args.output / "dense_reference.json"
        if not reference_path.exists():
            reference = [read_only_reference(index, q) for q in panel]
            reference_path.write_text(json.dumps(reference, indent=2) + "\n", encoding="utf-8")
        print(f"Panel: {[q.id for q in panel]}", flush=True)
        path = args.output / "trials.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
        done = {(r["method"], r["id"], r["trial"]) for r in rows}
        for trial in range(args.trials):
            for case_index, question in enumerate(panel):
                offset = (trial + case_index) % len(METHODS)
                for method in METHODS[offset:] + METHODS[:offset]:
                    if (method, question.id, trial) in done:
                        continue
                    record = run_trial(index, question, method, trial)
                    with path.open("a", encoding="utf-8") as file:
                        file.write(json.dumps(record) + "\n")
                    rows.append(record)
                    print(f"{trial} {method:8} {question.id:8} {record['group']:12} "
                          f"queries={len(record['queries'])} evidence={record['evidence_complete']} "
                          f"outcome={record['scope_outcome']} {record['seconds']:.1f}s", flush=True)
                    summary = summarize(rows, len(panel), args.trials)
                    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("L11 BENCHMARK DONE", flush=True)


if __name__ == "__main__":
    main()


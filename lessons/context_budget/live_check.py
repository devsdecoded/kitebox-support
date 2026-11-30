"""Narrow local-model check of the ready ordinary request projections."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import mean
from time import perf_counter

import httpx

from lessons.context_budget.fixtures import panel, read_doc
from lessons.context_budget.replay import Case, replay
from lessons.context_budget.run import report

MODEL = "kitebox-qwen3.5-4b-16k:latest"
DIGEST = "9bbe8af8de8bc5401883d7b6806a0e60a54c0eec5c83eef2df21746c7d6860b1"
VERSION = "0.40.18"
OPTIONS = {
    "return-window": ("When the carrier marks the order delivered", ("When the customer pays",
                      "When the customer opens a return", "Unknown")),
    "battery-warranty": ("Below 70 percent during the warranty period", (
        "At or below 70 percent at any time", "Any capacity loss", "Unknown",
    )),
    "flash-sale": ("The offer is excluded from price adjustment", (
        "The offer qualifies if it is the first price adjustment", "Only Plus can use this offer", "Unknown",
    )),
}
STRATEGIES = ("full", "compact", "pinned")
RUNTIME = {"num_ctx": 16384, "seed": 42, "temperature": 0, "num_predict": 225, "presence_penalty": 0}
SYSTEM = """Answer one factual question about the fictional Kitebox store. Use only the supplied scoped case
fields and policy evidence. The option text is given in the question. Return the chosen option verbatim and
the reference ID for the exact policy excerpt that supports it. If the input isn't sufficient, use Unknown."""
OUT = Path(__file__).resolve().parents[2] / "results" / "context-budget" / "live-check.json"


def options_for(case_id: str, offset: int) -> tuple[str, list[str]]:
    expected, distractors = OPTIONS[case_id]
    choices = [expected, *distractors]
    return expected, choices[offset:] + choices[:offset]


def prepare_input(case: Case, strategy: str, position: int) -> tuple[dict, str, list[str], str]:
    record = replay(case, strategy)
    expected, choices = options_for(case.id, position + 1)
    payload = json.dumps(record["messages"], ensure_ascii=False, separators=(",", ":"))
    content = f"Context records:\n{payload}\n\nQuestion: {case.question}\nOptions: {json.dumps(choices)}"
    return record, expected, choices, content


def check_one(client: httpx.Client, case: Case, strategy: str, position: int, timeout: float) -> dict:
    record, expected, choices, content = prepare_input(case, strategy, position)
    schema = {"type": "object", "properties": {
        "answer": {"type": "string", "enum": choices}, "evidence_ref": {"type": "string"},
    }, "required": ["answer", "evidence_ref"], "additionalProperties": False}
    started = perf_counter()
    response = client.post("/api/chat", json={
        "model": MODEL,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        "format": schema, "stream": False, "keep_alive": "20s", "think": False, "options": RUNTIME,
    }, timeout=timeout).raise_for_status().json()
    answer = response["message"]["content"]
    try:
        parsed = json.loads(answer)
    except (TypeError, ValueError):
        parsed = {}
    return {
        "case": case.id, "strategy": strategy, "ready_fixture": record["ready"], "expected": expected,
        "expected_evidence_ref": case.evidence_ref, "chosen": parsed.get("answer"),
        "chosen_evidence_ref": parsed.get("evidence_ref"), "answer_match": parsed.get("answer") == expected,
        "reference_match": parsed.get("evidence_ref") == case.evidence_ref,
        "prompt_tokens": response.get("prompt_eval_count"), "output_tokens": response.get("eval_count"),
        "finish": response.get("done_reason"), "wall_seconds": round(perf_counter() - started, 3),
        "replay_envelope_utf8_bytes": record["bytes"],
        "live_user_content_utf8_bytes": len(content.encode("utf-8")),
        "content": answer, "choice_order": choices,
    }


def anchor_flash_quote(case: Case) -> Case:
    order, policy, followup = case.blocks
    evidence, = policy.evidence
    text = read_doc("price-adjustment-and-match").text
    start = text.index("Price adjustments are not available for:")
    end = text.index(evidence.quote) + len(evidence.quote)
    anchored = replace(evidence, quote=text[start:end])
    return replace(case, blocks=(order, replace(policy, evidence=(anchored,)), followup))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anchor-flash", action="store_true")
    anchor = parser.parse_args().anchor_flash
    output = OUT.with_name("live-check-anchored.json") if anchor else OUT
    scope = ("Single matched Flash Deal case with governing sentence restored. No stress inference." if anchor
             else "Three ordinary-shaped synthetic cases, one zero-temperature call each. No stress inference.")
    expected_rows = len(STRATEGIES) if anchor else len(OPTIONS) * len(STRATEGIES)
    deadline = perf_counter() + 105
    rows = []
    source_sha = report()["source_sha256"]
    with httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False, timeout=6) as client:
        version = client.get("/api/version").raise_for_status().json()["version"]
        models = client.get("/api/tags").raise_for_status().json()["models"]
        digests = {m["name"]: m["digest"] for m in models}
        if version != VERSION or digests.get(MODEL) != DIGEST:
            raise ValueError("Ollama runtime or model digest changed. Keep results tied to the original manifest.")

        def save() -> None:
            summary = {}
            for strategy in STRATEGIES:
                group = [r for r in rows if r["strategy"] == strategy]
                summary[strategy] = {
                    "recorded": len(group), "factual_matches": sum(r["answer_match"] for r in group),
                    "reference_matches": sum(r["reference_match"] for r in group),
                    "mean_reported_prompt_tokens": round(mean(r["prompt_tokens"] for r in group), 2) if group else None,
                }
            output.write_text(json.dumps({
                "runtime_version": version, "model": MODEL, "model_digest": DIGEST,
                "options": RUNTIME, "source_sha256": source_sha,
                "representation": "Serialized projection embedded as data in a common two-message request.",
                "scope": scope,
                "complete": len(rows) == expected_rows, "summary": summary, "rows": rows,
            }, indent=2) + "\n", encoding="utf-8")

        selected = [case for case in panel() if case.id in OPTIONS]
        for position, case in enumerate(selected):
            if anchor:
                if case.id != "flash-sale":
                    continue
                case = anchor_flash_quote(case)
            for strategy in STRATEGIES[position:] + STRATEGIES[:position]:
                remaining = deadline - perf_counter()
                if remaining <= 0:
                    raise TimeoutError("Bounded local probe ended before all calls ran.")
                row = check_one(client, case, strategy, position, min(remaining, 25))
                rows.append(row)
                save()
                print(f"{case.id} {strategy} answer={row['answer_match']} ref={row['reference_match']} "
                      f"tokens={row['prompt_tokens']} {row['wall_seconds']:.2f}s", flush=True)


if __name__ == "__main__":
    main()

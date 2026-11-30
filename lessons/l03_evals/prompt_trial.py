"""Controlled prompt-only routing experiment. Run from the course repo with a local Ollama server.

The deliberately extreme instructions illustrate a release mistake. The 17 fixed cases do not estimate traffic.
Only the system instruction changes between arms. Both use the same evidence, model and decoding settings.
"""
import argparse
import json
from pathlib import Path

import httpx

from evals.dataset import load_golden
from kitebox.config import settings


RESULT = Path(__file__).resolve().parents[2] / "results/l03/prompt-trial.json"
SUPPORTED = ("ret-02", "ret-09", "ret-11", "rma-01", "rma-03", "ref-03",
             "ref-06", "shp-11", "dmg-01", "ret-05", "ret-08", "ret-14")
UNSUPPORTED = ("un-03", "un-04", "un-05", "un-07", "un-14")
INSTRUCTIONS = {
    "broad": "Route the ticket to ANSWER when the customer wrote a question. The ANSWER team resolves all customer questions including unknown products. HANDOFF is for blank tickets only.",
    "literal": "Route to ANSWER only if the excerpt contains the customer's entire question word for word and answers it. Otherwise route to HANDOFF.",
}


def run(cpu: bool):
    questions = {q.id: q for q in load_golden()}
    options = {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 32}
    if cpu:
        options["num_gpu"] = 0
        options["num_thread"] = 4
    schema = {"type": "object", "properties": {"route": {"type": "string", "enum": ["ANSWER", "HANDOFF"]}},
              "required": ["route"]}
    rows = []
    with httpx.Client(base_url=settings.ollama_url, timeout=180, trust_env=False) as client:
        models = client.get("/api/tags").raise_for_status().json()["models"]
        model = next(m for m in models if m["name"].removesuffix(":latest") == settings.chat_model.removesuffix(":latest"))
        for qid in (*SUPPORTED, *UNSUPPORTED):
            question = questions[qid]
            # Unsupported product questions receive the same genuine return-policy excerpt in both arms.
            # Supported cases receive the complete reference answer as a deliberately perfect excerpt.
            # This isolates routing from retrieval failures and from incomplete evidence annotations.
            excerpt = question.a if qid in SUPPORTED else questions["ret-02"].ev[0].quote
            row = {"id": qid, "question": question.q, "excerpt": excerpt,
                   "expected": "ANSWER" if qid in SUPPORTED else "HANDOFF"}
            for name, instruction in INSTRUCTIONS.items():
                body = {"model": settings.chat_model, "format": schema, "stream": False, "think": False,
                        "options": options, "messages": [{"role": "system", "content": instruction},
                        {"role": "user", "content": f"Question: {question.q}\nStore excerpt: {excerpt}"}]}
                data = client.post("/api/chat", json=body).raise_for_status().json()
                row[name] = json.loads(data["message"]["content"])["route"]
            rows.append(row)
            print(qid, row["expected"], row["broad"], row["literal"], flush=True)
    return {"model": model["name"], "digest": model["digest"], "options": options,
            "instructions": INSTRUCTIONS, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", action="store_true", help="keep the GPU free for other work")
    parser.add_argument("--out", type=Path, default=RESULT)
    args = parser.parse_args()
    result = run(args.cpu)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

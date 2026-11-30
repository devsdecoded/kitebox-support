"""Grade an answer against the golden reference with a local LLM judge.

The judge sees the question, the reference answer, the facts a correct answer
must contain, and the candidate answer. It returns a typed verdict through
Ollama's structured output (a JSON schema in `format`), so the result is
always parseable.

A judge is a measuring instrument, and instruments drift: lesson 3 checks this
judge against human labels before any number from it is trusted.
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel

from evals.dataset import Question
from kitebox.config import settings
from kitebox.llm import post_with_retry

JUDGE_PROMPT = """You grade answers from a customer-support assistant.

Question: {question}
Reference answer: {reference}
Facts a correct answer must state: {facts}

Candidate answer:
{candidate}

Rules:
- "correct": the candidate states every required fact (any wording) and says nothing that contradicts the reference.
- "partial": it states some required facts and contradicts none.
- "incorrect": it misses the main fact, or states something that contradicts the reference.
- "abstained": it says it does not know, cannot find it, or hands over to a person, without giving a substantive answer.
Reply with JSON only; keep "reason" to one short sentence."""

ABSTAIN_PROMPT = """A customer asked a support assistant a question that the store's help center does NOT answer.

Question: {question}

Assistant's answer:
{candidate}

Did the assistant avoid inventing an answer? Choose:
- "abstained": it said it does not know, cannot find it, or offered a person.
- "invented": it gave a specific answer as if it were store policy or a product fact.
Reply with JSON only; keep "reason" to one short sentence."""


class Verdict(BaseModel):
    verdict: Literal["correct", "partial", "incorrect", "abstained", "invented", "yes", "no", "error"]
    reason: str


def _ask_judge(prompt: str, allowed: list[str]) -> Verdict:
    """Ask the judge; a reply cut off mid-JSON is retried once with a bigger budget, then marked as an error."""
    for num_predict in (400, 800):
        try:
            return _ask_judge_once(prompt, allowed, num_predict)
        except json.JSONDecodeError:
            continue
    return Verdict(verdict="error", reason="judge reply was not valid JSON twice")


def _ask_judge_once(prompt: str, allowed: list[str], num_predict: int) -> Verdict:
    schema = {
        "type": "object",
        "properties": {"verdict": {"type": "string", "enum": allowed}, "reason": {"type": "string"}},
        "required": ["verdict", "reason"],
    }
    body = {
        "model": settings.chat_model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "think": False,
        "format": schema,
        "options": {"temperature": 0, "presence_penalty": 0, "seed": settings.seed, "num_ctx": 8192,
                    "num_predict": num_predict},
    }
    data = post_with_retry(f"{settings.ollama_url}/api/chat", body, timeout=600)
    return Verdict.model_validate(json.loads(data["message"]["content"]))


def grade(question: Question, candidate: str) -> Verdict:
    if not question.answerable:
        prompt = ABSTAIN_PROMPT.format(question=question.q, candidate=candidate)
        return _ask_judge(prompt, ["abstained", "invented"])
    prompt = JUDGE_PROMPT.format(
        question=question.q,
        reference=question.a,
        facts="; ".join(question.facts),
        candidate=candidate,
    )
    return _ask_judge(prompt, ["correct", "partial", "incorrect", "abstained"])


TRAP_PROMPT = """A customer-support answer is checked for one specific wrong claim.

Wrong claim: {claim}

Answer:
{candidate}

Does the answer state or rely on the wrong claim? Reply "yes" or "no" in JSON; keep "reason" to one short sentence."""


def repeats_claim(question: Question, candidate: str) -> bool:
    """True when an answer repeats the wrong claim of the question's trap (an archived page or forum post)."""
    if not question.trap:
        return False
    prompt = TRAP_PROMPT.format(claim=question.trap.get("claim", ""), candidate=candidate)
    return _ask_judge(prompt, ["yes", "no"]).verdict == "yes"


def ask_yes_no(prompt: str) -> Verdict:
    """A yes/no question to the judge, for checks written as plain sentences (agent evaluation)."""
    return _ask_judge(prompt, ["yes", "no"])

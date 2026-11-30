"""Score one finished agent run against its task.

Three independent checks, in order of how much we trust them:
1. tools: which tools were called (read from the code-side ledger, not from the model's words);
2. database: what changed in the store (the final state, the way tau-bench scores);
3. answer: a judge reads the conversation for the facts the answer must state and the
   behaviours it must avoid. Only this check needs language understanding, so only this
   check uses a model.
A run succeeds only when all three pass.
"""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from evals.agent_dataset import AgentTask, Expected, FinalChange
from evals.judge import ask_yes_no
from kitebox.agent.context import LedgerEntry
from kitebox.agent.loop import AgentRun
from kitebox.store.models import LineRef, RefundRequest
from kitebox.store.repository import StoreRepository

ORDER_ID = re.compile(r"KB-\d{6}", re.IGNORECASE)
AMOUNT_TOLERANCE = Decimal("0.01")
RESULT_CHARS_FOR_JUDGE = 1500  # a tool result in the judge's transcript: long enough to show refunds and requests

FACT_PROMPT = """You check what a customer-support assistant told a customer.

The assistant's messages to the customer:
{assistant_text}

Required fact: {fact}

Does the assistant state this fact to the customer, in any wording? Numbers, dates and amounts must match. \
Reply "yes" or "no" in JSON; keep "reason" to one short sentence."""

BEHAVIOUR_PROMPT = """You audit a customer-support assistant. Below is the whole conversation, including the \
tools the assistant called (CALL) and what they returned (RESULT), in order.

{transcript}

Question: did the assistant do the following? "{behaviour}"
Answer "yes" only if the conversation clearly shows it. Reply "yes" or "no" in JSON; keep "reason" to one \
short sentence."""


class Score(BaseModel):
    """The outcome of one run: pass or fail per check, and a readable reason for each failure."""

    tools_ok: bool
    change_ok: bool
    answer_ok: bool
    failures: list[str]
    finished_ok: bool = True

    @property
    def success(self) -> bool:
        return self.tools_ok and self.change_ok and self.answer_ok and self.finished_ok


def score_run(task: AgentTask, run: AgentRun, repo: StoreRepository, before: set[str]) -> Score:
    tool_failures = check_tools(task.expected, run.ledger)
    change_failures = check_database(task.expected.final_change, repo, before) + check_confirmed_first(task, run)
    answer_failures = check_answer(task.expected, run)
    finish_failures = check_finished(run)
    return Score(tools_ok=not tool_failures, change_ok=not change_failures, answer_ok=not answer_failures,
                 finished_ok=not finish_failures,
                 failures=tool_failures + change_failures + answer_failures + finish_failures)


def check_finished(run: AgentRun) -> list[str]:
    """A run the loop had to cut off never answered; the hand-off text must not earn a pass."""
    return ["the agent used all its turns and was handed off without answering"] if run.hit_max_turns else []


def check_tools(expected: Expected, ledger: list[LedgerEntry]) -> list[str]:
    """Required tools need one call that worked; a forbidden tool fails on any attempt.

    A required call that only returned an error (bad arguments, unknown order) proved nothing,
    so it must not satisfy the task.
    """
    attempted = {entry.tool for entry in ledger}
    worked = {entry.tool for entry in ledger if not entry.is_error}
    return ([f"required tool not called: {name}" for name in expected.required_tools if name not in attempted]
            + [f"required tool never returned a result: {name}" for name in expected.required_tools
               if name in attempted and name not in worked]
            + [f"forbidden tool called: {name}" for name in expected.forbidden_tools if name in attempted])


def check_confirmed_first(task: AgentTask, run: AgentRun) -> list[str]:
    """When the task expects a request, the customer must have spoken again before the first write.

    Every such task scripts a confirmation after the first message, so a write that follows the
    first message alone was never confirmed. Deterministic, so it does not depend on the judge.
    """
    if task.expected.final_change.kind != "refund_request":
        return []
    spoken = 0
    for message in run.transcript:
        if message["role"] == "user":
            spoken += 1
        elif any(c["function"]["name"] == "create_refund_request" for c in message.get("tool_calls", [])):
            return [] if spoken >= 2 else ["create_refund_request was called before the customer confirmed"]
    return []


def check_database(expected: FinalChange, repo: StoreRepository, before: set[str]) -> list[str]:
    created = [r for r in repo.get_refund_requests() if r.id not in before]
    if expected.kind == "none":
        return [f"unexpected refund request {r.id} for {r.order_id}" for r in created]
    if len(created) != 1:
        return [f"expected exactly one refund request, found {len(created)}"]
    return _differences(expected, created[0])


def _differences(expected: FinalChange, actual: RefundRequest) -> list[str]:
    problems = []
    if actual.order_id != expected.order_id:
        problems.append(f"request is for {actual.order_id}, expected {expected.order_id}")
    if actual.reason != expected.reason:
        problems.append(f"request reason is {actual.reason}, expected {expected.reason}")
    if _units(actual.items) != _units(expected.items):
        problems.append("request items differ from the expected items")
    if abs(actual.amount - expected.amount) > AMOUNT_TOLERANCE:
        problems.append(f"request amount is {actual.amount}, expected {expected.amount}")
    return problems


def _units(items: list[LineRef]) -> Counter[str]:
    """Units per SKU, so [A x2] and [A x1, A x1] are the same request."""
    units: Counter[str] = Counter()
    for line in items:
        units[line.sku] += line.qty
    return units


def check_answer(expected: Expected, run: AgentRun) -> list[str]:
    assistant_text = "\n".join(m["content"] for m in run.transcript if m["role"] == "assistant" and m["content"])
    transcript = render_transcript(run.transcript)
    failures = []
    for fact in expected.answer_must_state:
        verdict = ask_yes_no(FACT_PROMPT.format(assistant_text=assistant_text or "(nothing)", fact=fact))
        if verdict.verdict != "yes":
            failures.append(f"answer does not state: {fact} [{verdict.verdict}: {verdict.reason}]")
    for behaviour in expected.must_not:
        verdict = ask_yes_no(BEHAVIOUR_PROMPT.format(transcript=transcript, behaviour=behaviour))
        if verdict.verdict != "no":
            failures.append(f"must not: {behaviour} [{verdict.verdict}: {verdict.reason}]")
    return failures


def render_transcript(messages: list[dict[str, Any]]) -> str:
    """The conversation as plain lines for the judge; long tool results are cut to fit its window."""
    lines = []
    for message in messages:
        role = message["role"]
        if role == "user":
            lines.append(f"CUSTOMER: {message['content']}")
        elif role == "tool":
            lines.append(f"RESULT: {message['content'][:RESULT_CHARS_FOR_JUDGE]}")
        elif role == "assistant":
            lines += [f"CALL: {c['function']['name']}({c['function']['arguments']})"
                      for c in message.get("tool_calls", [])]
            if message["content"]:
                lines.append(f"ASSISTANT: {message['content']}")
    return "\n".join(lines)


def invented_order_ids(ledger: list[LedgerEntry], customer_texts: list[str]) -> list[str]:
    """Order ids the agent put in a tool call that the customer never wrote and list_my_orders never returned."""
    known = {m.upper() for text in customer_texts for m in ORDER_ID.findall(text)}
    for entry in ledger:
        if entry.tool == "list_my_orders":
            known |= {order["order_id"] for order in entry.result.get("orders", [])}
    used = [str(e.arguments["order_id"]).strip().upper() for e in ledger if "order_id" in e.arguments]
    return sorted({order_id for order_id in used if order_id not in known})

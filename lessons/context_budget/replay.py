"""Compare what a bounded request exposes at a fixed support checkpoint."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from typing import Literal

Strategy = Literal["full", "recent", "compact", "blind-summary", "pinned"]
STRATEGIES: tuple[Strategy, ...] = ("full", "recent", "compact", "blind-summary", "pinned")
Fact = tuple[str, str | bool]
SYSTEM = "Answer the current Kitebox support question using scoped facts. Ask if a required fact is unknown."


@dataclass(frozen=True)
class Scope:
    case: str
    actor: str


@dataclass(frozen=True)
class Evidence:
    ref: str
    scope: Scope
    revision: str
    quote: str


@dataclass(frozen=True)
class Block:
    id: str
    summary: str
    detail: str
    facts: tuple[Fact, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    tool: str | None = None
    role: Literal["user", "developer"] = "user"


@dataclass(frozen=True)
class Case:
    id: str
    kind: Literal["ordinary", "stress"]
    question: str
    scope: Scope
    revision: str
    selected_ref: str
    evidence_ref: str
    expected_facts: tuple[Fact, ...]
    blocks: tuple[Block, ...]
    budget: int = 2200


def resolve(store: dict[str, Evidence], ref: str, scope: Scope, revision: str) -> Evidence | None:
    """Use the application's authenticated scope and effective revision for every read."""
    evidence = store.get(ref)
    if evidence is None or evidence.scope != scope or evidence.revision != revision:
        return None
    return evidence


def dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def block_messages(block: Block) -> list[dict]:
    payload = {"summary": block.summary, "detail": block.detail}
    if block.facts:
        payload["facts"] = dict(block.facts)
    if block.evidence:
        payload["evidence"] = [
            {"ref": e.ref, "revision": e.revision, "quote": e.quote}
            for e in block.evidence
        ]
    body = dumps(payload)
    if block.tool is None:
        return [{"role": block.role, "content": body}]
    return [
        {"role": "assistant", "tool_calls": [
            {"id": block.id, "type": "function", "function": {"name": block.tool, "arguments": "{}"}},
        ]},
        {"role": "tool", "tool_call_id": block.id, "content": body},
    ]


def assemble(case: Case, blocks: tuple[Block, ...]) -> list[dict]:
    return [{"role": "system", "content": SYSTEM},
            *[message for block in blocks for message in block_messages(block)],
            {"role": "user", "content": case.question}]


def byte_size(messages: list[dict]) -> int:
    return len(dumps({"messages": messages}).encode("utf-8"))


def recent_fit(case: Case, blocks: tuple[Block, ...]) -> tuple[Block, ...]:
    selected: tuple[Block, ...] = ()
    for block in reversed(blocks):
        proposed = (block, *selected)
        if byte_size(assemble(case, proposed)) > case.budget:
            break
        selected = proposed
    return selected


def compact_blocks(blocks: tuple[Block, ...]) -> tuple[Block, ...]:
    """Keep every normalized fact and the exact leading excerpt, dropping ancillary fields."""
    return tuple(
        replace(block, detail="", evidence=block.evidence[:1]) if block.tool else block
        for block in blocks
    )


def blind_blocks(blocks: tuple[Block, ...]) -> tuple[Block, ...]:
    """A deliberately simple deterministic summarizer with no field semantics."""
    summaries = []
    for block in blocks:
        facts = block.facts[:2]
        evidence = tuple(replace(e, quote=re.split(r"(?<=[A-Za-z][.!?])\s+", e.quote, maxsplit=1)[0]) for e in block.evidence[:1])
        summaries.append(Block(f"summary-{block.id}", block.summary, "", facts, evidence))
    return tuple(summaries)


def pinned_blocks(case: Case, ledger: tuple[Block, ...]) -> tuple[tuple[Block, ...], int]:
    facts = {key: value for block in ledger for key, value in block.facts}
    store = {e.ref: e for block in ledger for e in block.evidence}
    allowed = resolve(store, case.selected_ref, case.scope, case.revision)
    state = Block("working-state", "Application-selected current case fields", "",
                  tuple(sorted(facts.items())), role="developer")
    if allowed is None:
        return (state,), 1
    return (state, Block("scoped-evidence", "Exact excerpt from the effective policy", "",
                         evidence=(allowed,), role="developer")), 1


def replay(case: Case, strategy: Strategy) -> dict:
    # Each fixture block's fact values come from application-known mock tool fields or recorded confirmations.
    # Output-size comparison starts after the common read authorization boundary.
    ledger = tuple(
        replace(block, evidence=tuple(e for e in block.evidence if e.scope == case.scope))
        for block in case.blocks
    )
    fetches = 0
    if strategy == "recent":
        blocks = recent_fit(case, ledger)
    elif strategy == "compact":
        blocks = recent_fit(case, compact_blocks(ledger))
    elif strategy == "blind-summary":
        blocks = recent_fit(case, blind_blocks(ledger))
    elif strategy == "pinned":
        blocks, fetches = pinned_blocks(case, ledger)
    else:
        blocks = ledger

    messages = assemble(case, blocks)
    serialized = byte_size(messages)
    fits = serialized <= case.budget
    source = next((e for block in ledger for e in block.evidence if e.ref == case.evidence_ref), None)

    # Evaluate exactly what was serialized, rather than using the strategy's in-memory facts.
    records = [json.loads(message["content"]) for message in messages[1:-1] if "content" in message]
    observations = [(key, value) for record in records for key, value in record.get("facts", {}).items()]
    visible_facts = dict(observations)
    evidence = [e for record in records for e in record.get("evidence", [])]
    exact = [e["ref"] for e in evidence if source is not None and e["quote"] == source.quote
             and e["ref"] == source.ref and e["revision"] == case.revision]
    missing = [key for key, value in case.expected_facts if visible_facts.get(key) != value]
    latest = dict(case.expected_facts)
    stale_facts = sum(key in latest and value != latest[key] for key, value in observations)
    stale_evidence = [e["ref"] for e in evidence if e["revision"] != case.revision]
    requests = [call["id"] for m in messages for call in m.get("tool_calls", [])]
    results = [m["tool_call_id"] for m in messages if m["role"] == "tool"]
    orphan_calls = len(set(requests).symmetric_difference(results))
    return {
        "case": case.id, "kind": case.kind, "strategy": strategy,
        "bytes": serialized, "budget": case.budget, "fits": fits,
        "ready": fits and not missing and bool(exact) and orphan_calls == 0,
        "visible_facts": visible_facts, "missing_facts": missing,
        "visible_evidence": exact, "stale_fact_count": stale_facts, "stale_evidence": stale_evidence,
        "orphan_calls": orphan_calls, "evidence_fetches": fetches,
        "included_blocks": [block.id for block in blocks], "messages": messages,
    }

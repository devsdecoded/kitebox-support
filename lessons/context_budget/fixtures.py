"""Synthetic support conversations and exact excerpts from the Kitebox course fixtures."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from kitebox.corpus import Document, load_document
from lessons.context_budget.replay import Block, Case, Evidence, Fact, Scope

HELP = Path(__file__).resolve().parents[2] / "data" / "help_center"


def read_doc(name: str) -> Document:
    return load_document(HELP / f"{name}.md", "help_center")


def excerpt(doc: Document, needle: str) -> str:
    matches = [line.strip() for line in doc.text.splitlines() if needle in line]
    if len(matches) != 1:
        raise ValueError(f"{doc.id}: expected one matching excerpt for {needle!r}")
    return matches[0]


def base_case(case_id: str, question: str, doc_name: str, needle: str, facts: tuple[Fact, ...]) -> Case:
    scope = Scope(case_id, f"fixture-owner-{case_id}")
    document = read_doc(doc_name)
    evidence = Evidence(f"{doc_name}:{document.updated}", scope, document.updated, excerpt(document, needle))
    blocks = (
        Block("order", "Scoped order record",
              "The record includes placement, fulfillment status, line labels and account timezone.",
              facts, tool="read_case"),
        Block("policy", document.title,
              "The full result includes page sections and provenance metadata for this fictional support article.",
              evidence=(evidence,), tool="search_help_center"),
        Block("follow-up", "Customer follow-up", "Thanks. That is the item I meant. Can you explain the next step?"),
    )
    return Case(case_id, "ordinary", question, scope, document.updated, evidence.ref, evidence.ref, facts, blocks)


def ancillary_blocks() -> tuple[Block, ...]:
    names = (
        "start-a-return", "delivery-problems", "warranty-kite", "returns-us",
        "price-adjustment-and-match", "holiday-returns-2026",
    )
    blocks = []
    for number, name in enumerate(names):
        doc = read_doc(name)
        detail = doc.text[:430]
        blocks.append(Block(f"extra-search-{number}", f"Adjacent result · {doc.title}", detail,
                            tool="search_help_center"))
    return tuple(blocks)


def tablet_overflow() -> Case:
    base = base_case(
        "tablet-correction-overflow", "What is the store deadline for the tablet we have been discussing?",
        "returns-us", "Opened laptops and tablets can be returned",
        (("sku", "KT11"), ("delivered", "2026-11-09"), ("opened", True)),
    )
    order, policy, follow_up = base.blocks
    initial = replace(order, facts=(*base.expected_facts[:-1], ("opened", False)))
    correction = Block("correction", "Customer correction",
                       "I checked the box again. It was opened after all.", (("opened", True),))
    return replace(base, kind="stress", blocks=(initial, policy, *ancillary_blocks(), correction, follow_up))


def holiday_overflow() -> Case:
    base = base_case(
        "holiday-version-overflow", "What is the latest day to send back the speaker?",
        "holiday-returns-2026", "If your normal return window ends later",
        (("sku", "SPEAKER-MAX"), ("delivered", "2026-12-12"), ("plus", True)),
    )
    archived = read_doc("holiday-returns-2025")
    old = Evidence(f"{archived.id}:{archived.updated}", base.scope, archived.updated,
                   excerpt(archived, "If your normal return window ends later"))
    order, policy, follow_up = base.blocks
    nested_search = replace(policy, evidence=(old, *policy.evidence))
    return replace(base, kind="stress", blocks=(order, nested_search, *ancillary_blocks(), follow_up))


def panel() -> tuple[Case, ...]:
    return (
        base_case("return-window", "When does the normal return clock start?", "returns-us",
                  "The window starts on the day", (("sku", "KB-CABLE"), ("delivered", "2026-11-09"))),
        base_case("battery-warranty", "What should I check before making a battery claim?", "warranty-kite",
                  "a battery is covered if its capacity drops below",
                  (("sku", "KITE-SPEAKER"), ("fault", "battery"))),
        base_case("delivery-wait", "How long should I wait before contacting support?", "delivery-problems",
                  "Wait **48 hours**", (("arrival", "delivered scan"), ("present", False))),
        base_case("flash-sale", "Does the price-adjustment policy include the deal we discussed?",
                  "price-adjustment-and-match", "which are limited-time prices shown with a countdown",
                  (("sku", "KITE-SPEAKER"), ("offer", "flash deal"))),
        tablet_overflow(),
        holiday_overflow(),
    )

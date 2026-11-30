"""What a tool call is allowed to see, and the record of what the tools proved.

The context is the agent's "session": who is signed in, which database it may read, what
day it is, and a ledger. The ledger is written by code, not by the model, so after a run
we can say exactly which facts the tools returned and which writes were attempted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from kitebox.clock import COURSE_NOW, COURSE_TODAY
from kitebox.store.repository import StoreRepository


class LedgerEntry(BaseModel):
    """One tool call: what the model asked for and what the code answered."""

    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any]

    @property
    def is_error(self) -> bool:
        return "error" in self.result


@dataclass
class ToolContext:
    """Everything a tool needs, passed in explicitly instead of read from globals.

    ``enforce_ownership`` is the lesson-12 switch. Off, a tool answers for any order id it is
    given, which is the leak the lesson demonstrates. On, an order of another customer is
    reported exactly like an order that does not exist.

    ``require_known_order_ids`` is the lesson-10 switch. On, a tool call that names an order the
    customer never wrote and no tool returned is refused before it runs (``customer_texts`` holds
    what the customer wrote; the ledger holds what the tools returned). ``require_known_skus`` does the same
    for a SKU that no ``get_order`` result showed.
    """

    customer_id: str
    repo: StoreRepository
    enforce_ownership: bool = True
    today: date = COURSE_TODAY
    now: datetime = COURSE_NOW
    ledger: list[LedgerEntry] = field(default_factory=list)
    customer_texts: list[str] = field(default_factory=list)
    shown_texts: list[str] = field(default_factory=list)   # what the code itself put in front of the model
    require_known_order_ids: bool = False
    require_known_skus: bool = False

    def record(self, tool: str, arguments: dict[str, Any], result: dict[str, Any]) -> None:
        self.ledger.append(LedgerEntry(tool=tool, arguments=arguments, result=result))

    def calls_to(self, tool: str) -> list[LedgerEntry]:
        return [entry for entry in self.ledger if entry.tool == tool]

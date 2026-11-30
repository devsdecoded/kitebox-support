"""Demo 2: LangGraph interrupt() re-runs the node from its first line when the run resumes.

One graph, one node that files a refund request and asks a person to approve. Variants differ only in
where the side effect (file_refund_request) sits:
  naive          side effect BEFORE interrupt(), fresh key per execution      -> 2 rows after resume
  after          side effect AFTER interrupt()                                -> 1 row
  own_node       side effect in its own node, before the approval node        -> 1 row
  idempotent     side effect BEFORE interrupt(), key derived from thread_id   -> 1 row
Plus two checkpointer cases: none at all, and InMemorySaver across a restart.

Each variant runs as two Python processes ("run" then "resume") sharing a SqliteSaver file and thread_id.
Run: python -m lessons.l13_human_approval.d2_langgraph_interrupt
"""

from __future__ import annotations

import sqlite3
import sys
import uuid
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from lessons.l13_human_approval.common import SCRATCH, file_refund_request, fresh_store, open_store, run_phase, show_rows

MODULE = "lessons.l13_human_approval.d2_langgraph_interrupt"
VARIANTS = ("naive", "after", "own_node", "idempotent")


class State(TypedDict, total=False):
    thread: str
    approved: bool
    request_id: str


def build(variant: str, db) -> StateGraph:
    repo = open_store(db)

    def file_it(state: State, key: str | None = None) -> str:
        print(f"      >> side effect: file_refund_request (node body running)", flush=True)
        return file_refund_request(repo, key or f"req-{uuid.uuid4()}").id

    def naive(state: State) -> State:
        request_id = file_it(state)                       # runs again on every resume
        return {"request_id": request_id, "approved": interrupt({"approve": request_id})}

    def after(state: State) -> State:
        approved = interrupt({"approve": "refund 149.00"})
        return {"approved": approved, "request_id": file_it(state) if approved else ""}

    def file_node(state: State) -> State:
        return {"request_id": file_it(state, f"refund:{state['thread']}")}

    def approval_node(state: State) -> State:
        return {"approved": interrupt({"approve": state["request_id"]})}

    def idempotent(state: State) -> State:
        request_id = file_it(state, f"refund:{state['thread']}")  # same key every time it re-runs
        return {"request_id": request_id, "approved": interrupt({"approve": request_id})}

    graph = StateGraph(State)
    if variant == "own_node":
        graph.add_node("file", file_node)
        graph.add_node("approve", approval_node)
        graph.add_edge(START, "file")
        graph.add_edge("file", "approve")
        graph.add_edge("approve", END)
    else:
        graph.add_node("work", {"naive": naive, "after": after, "idempotent": idempotent}[variant])
        graph.add_edge(START, "work")
        graph.add_edge("work", END)
    return graph


def run(variant: str) -> None:
    db = SCRATCH / f"d2_{variant}.db"
    saver = SqliteSaver(sqlite3.connect(SCRATCH / f"d2_{variant}_ckpt.db", check_same_thread=False))
    graph = build(variant, db).compile(checkpointer=saver)
    out = graph.invoke({"thread": "thread-7"}, {"configurable": {"thread_id": "thread-7"}})
    print(f"  run: paused. __interrupt__ = {out.get('__interrupt__')}")
    show_rows(f"{variant}/after run", db)


def resume(variant: str) -> None:
    db = SCRATCH / f"d2_{variant}.db"
    saver = SqliteSaver(sqlite3.connect(SCRATCH / f"d2_{variant}_ckpt.db", check_same_thread=False))
    graph = build(variant, db).compile(checkpointer=saver)
    out = graph.invoke(Command(resume=True), {"configurable": {"thread_id": "thread-7"}})
    print(f"  resume: final state = {out}")
    show_rows(f"{variant}/after resume", db)


def no_checkpointer() -> None:
    db = fresh_store("d2_nockpt")
    graph = build("after", db).compile()
    try:
        out = graph.invoke({"thread": "t"}, {"configurable": {"thread_id": "t"}})
        print(f"  compile() with no checkpointer, invoke returned: {out}")
        out = graph.invoke(Command(resume=True), {"configurable": {"thread_id": "t"}})
        print(f"  then invoke(Command(resume=True)) returned: {out}")
    except Exception as err:  # noqa: BLE001 - we want to print whatever the library raises
        print(f"  compile() with no checkpointer, invoke -> {type(err).__name__}: {err}")


def memory_saver(phase: str) -> None:
    """InMemorySaver is a checkpointer, but it lives in the process: after a restart the thread is gone."""
    db = SCRATCH / "d2_memsaver.db"
    saver = InMemorySaver()
    graph = build("after", db).compile(checkpointer=saver)
    config = {"configurable": {"thread_id": "thread-7"}}
    if phase == "run":
        out = graph.invoke({"thread": "thread-7"}, config)
        print(f"  run: paused. __interrupt__ = {out.get('__interrupt__')}")
    else:
        out = graph.invoke(Command(resume=True), config)
        print(f"  resume in a new process: result = {out}")
    show_rows(f"memsaver/{phase}", db)


def main() -> None:
    for variant in VARIANTS:
        print(f"=== variant: {variant}")
        fresh_store(f"d2_{variant}")
        for leftover in SCRATCH.glob(f"d2_{variant}_ckpt.db*"):
            leftover.unlink()
        run_phase(MODULE, "run", variant)
        run_phase(MODULE, "resume", variant)
    print("=== no checkpointer")
    no_checkpointer()
    print("=== InMemorySaver, then a restart")
    fresh_store("d2_memsaver")
    run_phase(MODULE, "mem", "run")
    run_phase(MODULE, "mem", "resume")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "mem":
        memory_saver(sys.argv[2])
    elif len(sys.argv) == 3:
        {"run": run, "resume": resume}[sys.argv[1]](sys.argv[2])
    else:
        main()

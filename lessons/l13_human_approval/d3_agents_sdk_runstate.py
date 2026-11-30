"""Demo 3: OpenAI Agents SDK - needs_approval pauses the run, RunState is saved to disk, a new process resumes it.

The "model" is a scripted Model subclass: with no tool result in its input it asks for the refund tool, once
the tool result is there it answers with fixed text. No network, no model.

Phases (each a separate Python process):
  pause    run until the tool needs approval; write RunState to disk
  approve  new process: load RunState, approve, resume -> the tool runs once
  reject   new process: load RunState, reject with a message, resume -> the tool never runs
  replay   a third process loads the OLD approved snapshot and resumes it again (the docs' warning)

Run: python -m lessons.l13_human_approval.d3_agents_sdk_runstate
"""

from __future__ import annotations

import asyncio
import json
import sys

from agents import Agent, ModelSettings, RunState, Runner, set_tracing_disabled
from agents.items import ModelResponse
from agents.models.interface import Model
from agents.tool_context import ToolContext
from agents.usage import Usage
from agents import function_tool
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

from lessons.l13_human_approval.common import (AMOUNT, ORDER_ID, SCRATCH, SKU, file_refund_request, fresh_store,
                                               open_store, run_phase, show_rows)

MODULE = "lessons.l13_human_approval.d3_agents_sdk_runstate"
CALL_ID = "call_refund_1"
STATE_FILE = SCRATCH / "d3_state_pending.json"
APPROVED_FILE = SCRATCH / "d3_state_approved.json"
DB = SCRATCH / "d3.db"
EXEC_LOG = SCRATCH / "d3_tool_executions.log"
set_tracing_disabled(True)


class ScriptedRefundModel(Model):
    """Asks for file_refund once; after any tool output is in the input, replies with fixed text."""

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, handoffs,
                           tracing, *, previous_response_id, conversation_id, prompt) -> ModelResponse:
        items = input if isinstance(input, list) else []
        outputs = [i for i in items if isinstance(i, dict) and i.get("type") == "function_call_output"]
        if outputs:
            text = f"scripted reply after tool output: {str(outputs[-1].get('output'))[:80]}"
            item = ResponseOutputMessage(id="msg_1", role="assistant", status="completed", type="message",
                                         content=[ResponseOutputText(type="output_text", text=text, annotations=[])])
        else:
            item = ResponseFunctionToolCall(
                id="fc_1", call_id=CALL_ID, type="function_call", name="file_refund",
                arguments=json.dumps({"order_id": ORDER_ID, "sku": SKU, "amount": AMOUNT}))
        return ModelResponse(output=[item], usage=Usage(), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError("demo uses Runner.run, not streaming")


@function_tool(needs_approval=True)
def file_refund(ctx: ToolContext, order_id: str, sku: str, amount: str) -> str:
    """File a refund request for a person to approve."""
    with EXEC_LOG.open("a") as log:  # independent proof of how many times the body ran
        log.write(f"executed call_id={ctx.tool_call_id}\n")
    request = file_refund_request(open_store(DB), f"refund:{ctx.tool_call_id}")
    return f"filed {request.id}"


def make_agent() -> Agent:
    """A brand-new Agent object each process: nothing but the RunState file carries over."""
    return Agent(name="refund-agent", instructions="File refunds.", model=ScriptedRefundModel(),
                 model_settings=ModelSettings(), tools=[file_refund])


def executions() -> int:
    return len(EXEC_LOG.read_text().splitlines()) if EXEC_LOG.exists() else 0


def report(label: str, result) -> None:
    print(f"  [{label}] interruptions={[(i.name, i.raw_item.call_id) for i in result.interruptions]} "
          f"final_output={result.final_output!r}")
    print(f"  [{label}] tool body executions (log file): {executions()}")
    show_rows(label, DB)


async def pause() -> None:
    result = await Runner.run(make_agent(), "Customer wants a refund on KB-300101")
    state = result.to_state()
    STATE_FILE.write_text(state.to_string())
    print(f"  saved RunState ({STATE_FILE.stat().st_size} bytes) to {STATE_FILE.name}")
    report("paused", result)


async def decide(approve: bool) -> None:
    agent = make_agent()
    state = await RunState.from_string(agent, STATE_FILE.read_text())
    pending = state.get_interruptions()
    print(f"  loaded RunState in a new process; pending approvals: {[(p.name, p.raw_item.call_id) for p in pending]}")
    for item in pending:
        if approve:
            state.approve(item)
        else:
            state.reject(item, rejection_message="A person rejected this refund.")
    if approve:
        APPROVED_FILE.write_text(state.to_string())  # snapshot WITH the approval, for the replay phase
    result = await Runner.run(agent, state)
    report("approved" if approve else "rejected", result)


async def replay() -> None:
    agent = make_agent()
    state = await RunState.from_string(agent, APPROVED_FILE.read_text())
    result = await Runner.run(agent, state)
    report("replayed-approved-snapshot", result)


def main() -> None:
    for scenario in ("approve", "reject"):
        print(f"=== scenario: {scenario}")
        fresh_store("d3")
        for stale in (EXEC_LOG, STATE_FILE, APPROVED_FILE):
            stale.unlink(missing_ok=True)
        run_phase(MODULE, "pause")
        run_phase(MODULE, scenario)
        if scenario == "approve":
            run_phase(MODULE, "replay")


if __name__ == "__main__":
    phases = {"pause": pause, "approve": lambda: decide(True), "reject": lambda: decide(False), "replay": replay}
    if len(sys.argv) == 2:
        asyncio.run(phases[sys.argv[1]]())
    else:
        main()

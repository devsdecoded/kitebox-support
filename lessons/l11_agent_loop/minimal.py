"""The smallest agent loop, as the lesson first shows it. ``agent.py`` adds the guards."""

import json

from lessons.l11_agent_loop.agent import HAND_OFF, assistant_message


def run_agent(messages, model, run_tool):
    for turn in range(8):
        reply = model(messages)
        messages.append(assistant_message(reply))
        if not reply.tool_calls:
            return reply.content
        for call in reply.tool_calls:
            result = run_tool(call.function.name, call.function.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
    return HAND_OFF

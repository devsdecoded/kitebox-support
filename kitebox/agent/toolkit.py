"""A toolkit is what the loop needs from the tools: the schemas the model sees and the way a call is run.

The loop depends on this small interface, not on the tool registry, so a lesson can run the same loop
with a different set of schemas or a different way of answering a bad call.
"""

from __future__ import annotations

from typing import Any, Protocol

from kitebox.agent.context import ToolContext
from kitebox.agent.tools import execute_tool, tool_schemas


class ToolKit(Protocol):
    def schemas(self) -> list[dict[str, Any]]: ...

    def execute(self, ctx: ToolContext, name: str, raw_arguments: str | dict[str, Any]) -> dict[str, Any]: ...


class AppToolKit:
    """The app's own eleven tools, exactly as ``kitebox.agent.tools`` defines them."""

    def schemas(self) -> list[dict[str, Any]]:
        return tool_schemas()

    def execute(self, ctx: ToolContext, name: str, raw_arguments: str | dict[str, Any]) -> dict[str, Any]:
        return execute_tool(ctx, name, raw_arguments)

"""Turn a Pydantic arguments model into the function schema the chat API expects.

Pydantic writes nested models and enums as ``$defs`` plus ``$ref`` pointers. Local model
servers do not all follow references, so the schema is flattened: every ``$ref`` is replaced
by the definition it points to, which is what the model needs to read anyway.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


def function_schema(name: str, description: str, args_model: type[BaseModel]) -> dict[str, Any]:
    schema = args_model.model_json_schema()
    definitions = schema.pop("$defs", {})
    parameters = _strip_titles(_inline(schema, definitions))
    parameters.pop("description", None)
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


def _inline(node: Any, definitions: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            target = definitions[node["$ref"].rsplit("/", 1)[-1]]
            return _inline({**target, **{k: v for k, v in node.items() if k != "$ref"}}, definitions)
        return {key: _inline(value, definitions) for key, value in node.items()}
    if isinstance(node, list):
        return [_inline(item, definitions) for item in node]
    return node


def _strip_titles(node: Any) -> Any:
    """Titles repeat the field names and only cost tokens."""
    if isinstance(node, dict):
        return {k: _strip_titles(v) for k, v in node.items() if not (k == "title" and isinstance(v, str))}
    if isinstance(node, list):
        return [_strip_titles(item) for item in node]
    return node

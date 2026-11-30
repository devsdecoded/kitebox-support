"""What each arm's tool layer costs in tokens: the size of the very first request of a conversation.

The first request holds the system prompt, the customer's one message and every tool's schema, so the size of
the schemas is the difference between arms. It is read from the server's own count (`prompt_tokens`), not
estimated. Needs the model running; one token is generated per request.

Run (16k model): python -m lessons.l10_tools.prompt_sizes
"""

from __future__ import annotations

import json

from kitebox.agent.context import ToolContext
from kitebox.config import settings
from kitebox.llm import chat_with_tools
from kitebox.store import StoreRepository
from lessons.l10_tools.kits import ARMS, ArmKit, prompt_for
from lessons.l10_tools.probes import build_probes
from lessons.l10_tools.run import RESULTS_DIR


def first_request_tokens(arm_name: str, message: str, customer_id: str, repo: StoreRepository) -> dict[str, int]:
    arm = ARMS[arm_name]
    customer = repo.get_customer(customer_id)
    ctx = ToolContext(customer_id=customer_id, repo=repo)
    system = prompt_for(arm, repo)(customer.name, customer.id, ctx.today)
    schemas = ArmKit(arm).schemas()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": message}]
    with_tools = chat_with_tools(messages, schemas, temperature=0.0, seed=1, max_tokens=1).usage.prompt_tokens
    without = chat_with_tools(messages, [], temperature=0.0, seed=1, max_tokens=1).usage.prompt_tokens
    return {"first_request": with_tools, "without_tools": without, "tools": with_tools - without,
            "tool_count": len(schemas), "schema_characters": len(json.dumps(schemas))}


def main() -> None:
    repo = StoreRepository.open()
    probe = build_probes(repo)[0]
    sizes = {name: first_request_tokens(name, probe.message, probe.customer_id, repo) for name in ARMS}
    (RESULTS_DIR / "prompt-sizes.json").write_text(json.dumps({"model": settings.chat_model, "arms": sizes}, indent=2),
                                                   encoding="utf-8")
    for name, size in sizes.items():
        print(f"{name:9} first request {size['first_request']:5d} tokens, of which tools {size['tools']:5d} "
              f"({size['tool_count']} tools)")


if __name__ == "__main__":
    main()

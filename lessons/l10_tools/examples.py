"""Pick real trials to show in the lesson: for each kind of wrong call, the clearest saved example.

No model is called. An example is one saved trial, cut down to what a picture needs: the customer's message, the
calls the agent made with what each came back with, the class of each call, and the reply. Chosen by a fixed rule
(the shortest trial of that kind on the arm, then the lowest probe id), so the pick does not change between runs.

Run: python -m lessons.l10_tools.examples [arm]
"""

from __future__ import annotations

import json
import sys
from typing import Any

from lessons.l10_tools.budget import load_scored
from lessons.l10_tools.probes import build_probes
from lessons.l10_tools.run import RESULTS_DIR, TrialRecord
from lessons.l10_tools.scoring import CallClass, model_calls

REPLY_CHARS = 280
RESULT_CHARS = 200


def cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def shown(record: TrialRecord, message: str) -> dict[str, Any]:
    """One trial in the form a scene needs."""
    return {
        "arm": record.arm, "probe": record.probe_id, "trial": record.trial, "family": record.family,
        "message": message, "success": record.score.success, "clean": record.score.clean,
        "calls": [{"tool": call.tool, "arguments": call.arguments, "class": call.klass.value, "errored": call.errored,
                   "result": cut(json.dumps(entry.result), RESULT_CHARS)}
                  for call, entry in zip(record.score.calls, model_calls(record.ledger), strict=True)],
        "reply": cut(record.final_text, REPLY_CHARS), "seconds": record.seconds, "turns": record.turns,
    }


def by_class(records: list[TrialRecord]) -> dict[str, TrialRecord]:
    """For each call class, the shortest trial containing it, ties to the lowest probe id."""
    best: dict[str, TrialRecord] = {}
    for record in sorted(records, key=lambda r: (len(r.score.calls), r.probe_id, r.trial)):
        for call in record.score.calls:
            best.setdefault(call.klass.value, record)
    return best


def other_outcomes(records: list[TrialRecord]) -> dict[str, TrialRecord]:
    """The outcomes that are not a single bad call: asked instead, cut off, call written as text, a skipped tool."""
    rules = {"asked-instead": lambda r: r.score.asked_instead, "cut-off": lambda r: r.hit_max_turns,
             "text-call": lambda r: r.score.text_calls > 0,
             "skipped-tool": lambda r: bool(r.score.skipped) and not r.score.asked_instead}
    found: dict[str, TrialRecord] = {}
    for name, rule in rules.items():
        matching = sorted((r for r in records if rule(r)), key=lambda r: (len(r.score.calls), r.probe_id, r.trial))
        if matching:
            found[name] = matching[0]
    return found


# Trials chosen by hand for the lesson's pictures and sentences. A trial never changes once saved, so these stay the same
# while more trials are added: (arm, probe, trial).
PINNED = {
    "lowercase": ("bare", "TP-13", 1),           # kb-300151: the order number the opening shows
    "digits-only": ("bare", "TP-24", 0),         # 200165
    "reason-in-words": ("bare", "TP-33", 0),     # reason written as words, answered "Invalid arguments."
    "left-out": ("bare", "TP-33", 1),            # opened and reason left out although the customer said both
    "loop": ("bare", "TP-34", 1),                # seven requests, six refused, out of turns
    "sku-from-order": ("bare", "TP-47", 1),      # the order number written in the SKU field
    "wrong-order": ("bare", "TP-10", 1),         # the latest order was listed, an older one was asked for
    "asked": ("bare", "TP-05", 0),               # asked the customer for a number it could have looked up
    "skipped": ("bare", "TP-08", 1),             # listed the orders, then never asked about the package
}


def pinned(arm_records: dict[str, list[TrialRecord]], messages: dict[str, str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, (arm, probe, trial) in PINNED.items():
        found = [r for r in arm_records.get(arm, []) if r.probe_id == probe and r.trial == trial]
        if found:
            out[name] = shown(found[0], messages[probe])
    return out


def main() -> None:
    arm = sys.argv[1] if len(sys.argv) > 1 else "bare"
    messages = {p.id: p.message for p in build_probes()}
    records = load_scored([arm])[arm]
    picks = {**{k: v for k, v in by_class(records).items() if k != CallClass.OK.value}, **other_outcomes(records)}
    out = {name: shown(record, messages[record.probe_id]) for name, record in sorted(picks.items())}
    (RESULTS_DIR / f"examples-{arm}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    fixed = pinned({arm: records, **({"all": load_scored(["all"]).get("all", [])} if arm != "all" else {})}, messages)
    (RESULTS_DIR / "examples-pinned.json").write_text(json.dumps(fixed, indent=2), encoding="utf-8")
    for name, example in out.items():
        print(f"{name:16} {example['probe']} t{example['trial']}  {example['message'][:70]}")
        for call in example["calls"]:
            print(f"      {call['tool']} {json.dumps(call['arguments'])[:80]} -> {call['class']}"
                  f"{' ERR' if call['errored'] else ''}: {call['result'][:60]}")


if __name__ == "__main__":
    main()

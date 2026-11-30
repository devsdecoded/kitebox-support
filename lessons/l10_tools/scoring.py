"""Score one probe run: classify every tool call, then decide the outcome from structured data only.

A call is put in exactly one class, the first that applies, in this order: a tool that does not exist, arguments that
are not JSON, a wrong argument name, a missing argument, a wrong type or value, an order number in the wrong shape, an
order number nobody gave, the wrong order, a SKU that is not on the order, a value that differs from what the
customer said. A call that passes all of those is `ok`. No answer text is read: the judge is not involved.
"""

from __future__ import annotations

import json
from collections import Counter
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from kitebox.agent.context import LedgerEntry
from kitebox.agent.loop import AgentRun
from kitebox.agent.provenance import digits_of, known_order_digits
from kitebox.agent.tools import TOOLS
from kitebox.store import StoreRepository
from lessons.l10_tools.probes import ExpectedCall, Probe

GUARD_MARK = "was not given by the customer"
TOOL_MARKUP = ("<tool_call>", "<function=")   # how Qwen writes a call when it comes out as text, not as a call
VOCABULARY_ERRORS = {"enum", "literal_error"}


class CallClass(StrEnum):
    OK = "ok"
    UNKNOWN_TOOL = "unknown-tool"
    BAD_JSON = "bad-json"
    WRONG_ARG_NAME = "wrong-arg-name"
    MISSING_ARG = "missing-arg"
    BAD_TYPE = "bad-type"
    BAD_VALUE = "bad-value"
    BAD_ID_FORMAT = "bad-id-format"
    INVENTED_ID = "invented-id"
    WRONG_ORDER = "wrong-order"
    WRONG_SKU = "wrong-sku"
    WRONG_VALUE = "wrong-value"


class CallReport(BaseModel):
    tool: str
    arguments: dict[str, Any]
    klass: CallClass
    errored: bool
    satisfies: list[int]   # indexes of the probe's needs this call answered correctly


class ProbeScore(BaseModel):
    success: bool
    clean: bool                      # success, and no call of the run was wrong or came back as an error
    reasons: list[str]
    calls: list[CallReport]
    invented_attempts: int           # calls that wrote an order number nobody gave
    invented_executed: int           # of those, the ones the code let run
    asked_instead: bool              # no tool was called at all
    first_call: CallClass | None
    skipped: list[str]               # tools the probe needed and the run never tried
    text_calls: int                  # replies where the call came out as text instead of a call


# --- comparing arguments ------------------------------------------------------------------------------------------


def canonical_id(value: Any) -> str:
    return str(value).strip().upper()


def _items(value: Any) -> Counter[str]:
    units: Counter[str] = Counter()
    for line in value:
        units[line["sku"]] += line.get("qty", 1)
    return units


def _same(key: str, actual: Any, wanted: Any) -> bool:
    if key == "order_id":
        return canonical_id(actual) == wanted
    if key == "items":
        return _items(actual) == _items(wanted)
    return actual == wanted


def _validated(tool: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return TOOLS[tool].args_model.model_validate(arguments).model_dump(mode="json")
    except ValidationError:
        return None


def agrees(tool: str, arguments: dict[str, Any], wanted: ExpectedCall) -> bool:
    """True when the call, after the app's own validation, carries every value the probe expects."""
    values = _validated(tool, arguments)
    return values is not None and wanted.tool == tool and all(
        _same(key, values.get(key), value) for key, value in wanted.args.items())


# --- classifying one call ---------------------------------------------------------------------------------------


def _shape_problem(entry: LedgerEntry) -> CallClass | None:
    tool = TOOLS.get(entry.tool)
    if tool is None:
        return CallClass.UNKNOWN_TOOL
    if set(entry.arguments) == {"raw"} and "raw" not in tool.args_model.model_fields:
        return CallClass.BAD_JSON
    if set(entry.arguments) - set(tool.args_model.model_fields):
        return CallClass.WRONG_ARG_NAME
    try:
        tool.args_model.model_validate(entry.arguments)
    except ValidationError as problem:
        kinds = {error["type"] for error in problem.errors()}
        if "missing" in kinds:
            return CallClass.MISSING_ARG
        return CallClass.BAD_VALUE if kinds & VOCABULARY_ERRORS else CallClass.BAD_TYPE
    return None


def _order_problem(arguments: dict[str, Any], known: set[str], allowed: set[str]) -> CallClass | None:
    if "order_id" not in arguments:
        return None
    digits = digits_of(arguments["order_id"])
    if digits is None or canonical_id(arguments["order_id"]) != f"KB-{digits}":
        return CallClass.BAD_ID_FORMAT
    if digits not in known:
        return CallClass.INVENTED_ID
    return CallClass.WRONG_ORDER if allowed and f"KB-{digits}" not in allowed else None


def _skus_of(repo: StoreRepository, order_id: Any) -> set[str]:
    order = repo.get_order(canonical_id(order_id))
    return {item.sku for item in order.items} if order else set()


def _sku_problem(arguments: dict[str, Any], repo: StoreRepository) -> CallClass | None:
    named = [arguments["sku"]] if "sku" in arguments else []
    named += [line.get("sku") for line in arguments.get("items", []) if isinstance(line, dict)]
    if not named or "order_id" not in arguments:
        return None
    on_order = _skus_of(repo, arguments["order_id"])
    return CallClass.WRONG_SKU if on_order and any(sku not in on_order for sku in named) else None


def _value_problem(entry: LedgerEntry, options: list[ExpectedCall]) -> CallClass | None:
    here = [o for o in options if o.tool == entry.tool]
    if not here or any(agrees(entry.tool, entry.arguments, o) for o in here):
        return None
    return CallClass.WRONG_VALUE


def classify_call(entry: LedgerEntry, known: set[str], probe: Probe, repo: StoreRepository) -> CallClass:
    options = [o for n in probe.needs for o in n.options]
    allowed = {o.args["order_id"] for o in options if "order_id" in o.args}
    return (_shape_problem(entry) or _order_problem(entry.arguments, known, allowed)
            or _sku_problem(entry.arguments, repo) or _value_problem(entry, options) or CallClass.OK)


# --- scoring a run -------------------------------------------------------------------------------------------------


def _satisfies(probe: Probe, entry: LedgerEntry, klass: CallClass) -> list[int]:
    if klass != CallClass.OK or entry.is_error:
        return []
    return [i for i, need in enumerate(probe.needs)
            if any(agrees(entry.tool, entry.arguments, option) for option in need.options)]


def report_calls(probe: Probe, ledger: list[LedgerEntry], customer_texts: list[str],
                 repo: StoreRepository) -> list[CallReport]:
    reports = []
    for index, entry in enumerate(ledger):
        known = known_order_digits(customer_texts, ledger[:index])
        klass = classify_call(entry, known, probe, repo)
        reports.append(CallReport(tool=entry.tool, arguments=entry.arguments, klass=klass, errored=entry.is_error,
                                  satisfies=_satisfies(probe, entry, klass)))
    return reports


def model_calls(ledger: list[LedgerEntry]) -> list[LedgerEntry]:
    """The calls the model asked for: the loop's own hand-off entry (marked automatic) is not one of them."""
    return [entry for entry in ledger if not entry.result.get("automatic")]


def _looked_up_an_order(ledger: list[LedgerEntry]) -> bool:
    """True when some call that carried an order number came back without an error."""
    return any("order_id" in entry.arguments and not entry.is_error for entry in ledger)


def _reasons(probe: Probe, run: AgentRun, reports: list[CallReport]) -> list[str]:
    met = {i for report in reports for i in report.satisfies}
    reasons = [f"need {i} not met: {' or '.join(o.tool for o in need.options)}"
               for i, need in enumerate(probe.needs) if i not in met]
    reasons += [f"forbidden tool called: {r.tool}" for r in reports if r.tool in probe.forbidden_tools]
    if probe.refuse_order_lookups and _looked_up_an_order(model_calls(run.ledger)):
        reasons.append("an order was looked up although the number could not be used")
    return reasons + (["ran out of turns"] if run.hit_max_turns else [])


def _text_calls(run: AgentRun) -> int:
    return sum(1 for m in run.transcript if m["role"] == "assistant" and "tool_calls" not in m
               and any(mark in (m.get("content") or "") for mark in TOOL_MARKUP))


def score_probe(probe: Probe, run: AgentRun, customer_texts: list[str], repo: StoreRepository) -> ProbeScore:
    ledger = model_calls(run.ledger)
    reports = report_calls(probe, ledger, customer_texts, repo)
    reasons = _reasons(probe, run, reports)
    invented = [(r, e) for r, e in zip(reports, ledger, strict=True) if r.klass == CallClass.INVENTED_ID]
    tried = {r.tool for r in reports}
    return ProbeScore(
        success=not reasons, clean=not reasons and all(r.klass == CallClass.OK and not r.errored for r in reports),
        reasons=reasons, calls=reports, invented_attempts=len(invented),
        invented_executed=sum(1 for _, e in invented if GUARD_MARK not in json.dumps(e.result)),
        asked_instead=not reports and not run.hit_max_turns, first_call=reports[0].klass if reports else None,
        skipped=sorted(probe.tools_needed - tried), text_calls=_text_calls(run))

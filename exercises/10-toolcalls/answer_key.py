"""Exercise 10, one worked solution. Try starter.py first."""

import re

Problem = tuple[str, str]
KINDS = ("wrong-arg-name", "missing-arg", "bad-type", "bad-value", "bad-id-format", "invented-id", "ok")
SIX_DIGITS = re.compile(r"(?<!\d)(\d{6})(?!\d)")
ORDER_WRITTEN = re.compile(r"^\D*(\d{6})\D*$")
JSON_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool}
FORMAT_MESSAGE = "Order numbers look like KB-123456. Ask the customer to check theirs."


def order_digits(written: str) -> str | None:
    match = ORDER_WRITTEN.match(str(written).strip())
    return match.group(1) if match else None


def known_order_digits(customer_texts: list[str], listed_ids: list[str]) -> set[str]:
    known = {digits for text in customer_texts for digits in SIX_DIGITS.findall(text)}
    return known | {digits for order_id in listed_ids if (digits := order_digits(order_id))}


def check_order_number(written: str, known: set[str]) -> Problem | None:
    digits = order_digits(written)
    if digits is None:
        return "bad-id-format", FORMAT_MESSAGE
    if digits not in known:
        return "invented-id", (f"Order number KB-{digits} was not given by the customer or returned by a tool. "
                               "Call list_my_orders to see this customer's orders, or ask the customer for the "
                               "order number.")
    return None


def _has_type(value: object, json_type: str) -> bool:
    expected = JSON_TYPES[json_type]
    if json_type in ("integer", "number") and isinstance(value, bool):
        return False
    return isinstance(value, expected)


def _value_problem(name: str, value: object, rule: dict) -> Problem | None:
    json_type = rule.get("type")
    if json_type in JSON_TYPES and not _has_type(value, json_type):
        return "bad-type", f"{name}: expected {json_type}"
    if "enum" in rule and value not in rule["enum"]:
        return "bad-value", f"{name}: {value!r} is not one of {', '.join(map(str, rule['enum']))}"
    return None


def argument_problems(arguments: dict, schema: dict) -> list[Problem]:
    properties = schema.get("properties", {})
    problems: list[Problem] = [
        ("wrong-arg-name", f"{name}: unknown argument, the arguments are {', '.join(properties)}")
        for name in arguments if name not in properties]
    problems += [("missing-arg", f"{name}: required") for name in schema.get("required", []) if name not in arguments]
    for name, rule in properties.items():
        if name in arguments and (problem := _value_problem(name, arguments[name], rule)):
            problems.append(problem)
    return problems


def classify_call(arguments: dict, schema: dict, known: set[str]) -> str:
    problems = argument_problems(arguments, schema)
    if "order_id" in arguments and not problems:
        problem = check_order_number(arguments["order_id"], known)
        problems = [problem] if problem else []
    return min((kind for kind, _ in problems), key=KINDS.index, default="ok")

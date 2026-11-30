"""Exercise 10 starter: check a tool call before the tool runs.

A model does not run a tool. It writes a request, a tool name and some arguments, and your code decides what to do with
it. Models get requests wrong in a few ways, and each way can be told from the others by looking at the request alone:
an argument with the wrong name, a missing one, one of the wrong type or outside the allowed values, an order number in
the wrong shape, and an order number nobody ever gave. No model and no database are needed here: a request is a plain
dict, a tool's schema is the dict the model sees, and what the customer wrote and what earlier tools returned are lists.

The schema has the shape the chat API sends to the model:
    {"properties": {"order_id": {"type": "string"}, "reason": {"type": "string", "enum": ["defective", "wrong_item"]},
                    "qty": {"type": "integer"}, "opened": {"type": "boolean"}},
     "required": ["order_id", "reason"]}
"""

Problem = tuple[str, str]   # (kind, message the model can act on)
KINDS = ("wrong-arg-name", "missing-arg", "bad-type", "bad-value", "bad-id-format", "invented-id", "ok")


def order_digits(written: str) -> str | None:
    """The six digits of an order number as a person or a model might write it, or None when it is not one.

    "KB-300113", "kb300113", "#KB-300113", "KB 300113" and "300113" all give "300113". Five digits, seven digits, a
    letter among the digits (KB-30O113) and no digits at all give None, because a number that is not six digits long
    cannot be repaired by guessing which digit is missing.
    """
    raise NotImplementedError("your code here")


def known_order_digits(customer_texts: list[str], listed_ids: list[str]) -> set[str]:
    """The order numbers an agent may use: the six-digit numbers the customer wrote in their messages, plus the digits
    of the order ids a list_my_orders call returned ("KB-300102" gives "300102").

    A run of seven digits is not a six-digit number that happens to be inside it: "3001134" gives nothing.
    """
    raise NotImplementedError("your code here")


def check_order_number(written: str, known: set[str]) -> Problem | None:
    """None when the order number in a call can be used, else the problem.

    ("bad-id-format", "Order numbers look like KB-123456. Ask the customer to check theirs.") when it is not an order
    number at all (see `order_digits`).
    ("invented-id", "Order number KB-300199 was not given by the customer or returned by a tool. Call list_my_orders to
    see this customer's orders, or ask the customer for the order number.") when it is well formed but not in `known`.
    """
    raise NotImplementedError("your code here")


def argument_problems(arguments: dict, schema: dict) -> list[Problem]:
    """Every problem with the arguments of one call, in this order: unknown names, then missing required arguments,
    then for each property in schema order the wrong type or the value outside the allowed list.

    wrong-arg-name  "id: unknown argument, the arguments are order_id, reason, qty, opened"
    missing-arg     "reason: required"
    bad-type        "qty: expected integer"       (a bool is not an integer in a schema, although it is in Python)
    bad-value       "reason: 'broken' is not one of defective, wrong_item"
    A property whose type is one of string, integer, number or boolean is checked; a missing optional one is fine.
    """
    raise NotImplementedError("your code here")


def classify_call(arguments: dict, schema: dict, known: set[str]) -> str:
    """The one class of a call, the first that applies: wrong-arg-name, missing-arg, bad-type, bad-value, then, if the
    call has an `order_id`, bad-id-format or invented-id, else "ok". A call with several problems gets the class of the
    earliest kind in that order, whatever order the problems were found in.
    """
    raise NotImplementedError("your code here")

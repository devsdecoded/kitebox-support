"""Exercise 01 starter: fill in both functions."""


class ContextOverflow(Exception):
    """The prompt does not fit, or the model read fewer tokens than we sent."""


def check_before_send(prompt_tokens: int, max_tokens: int, num_ctx: int) -> None:
    """Raise ContextOverflow when the prompt plus the answer budget is bigger than the window."""
    raise NotImplementedError("your code here")


def assert_fits(sent_tokens: int, read_tokens: int) -> None:
    """Raise ContextOverflow when read_tokens is smaller than sent_tokens."""
    raise NotImplementedError("your code here")

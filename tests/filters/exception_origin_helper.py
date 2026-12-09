"""A module that raises, so tests can log an exception from another file."""


def raise_value_error() -> None:
    raise ValueError("boom")


RAISE_LINE = raise_value_error.__code__.co_firstlineno + 1

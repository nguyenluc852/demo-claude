"""Field validators that keep enum-like values anchored to app.core.constants.

Pydantic's `Literal` needs inline literals, which would duplicate every status
string into the schema layer. Validating membership against the constant tuple
keeps constants.py the single source of truth.
"""

from collections.abc import Sequence
from datetime import datetime


def one_of(value: str, choices: Sequence[str]) -> str:
    """Raise for a value outside `choices`; the message lists what is allowed."""
    if value not in choices:
        raise ValueError(f"must be one of: {', '.join(choices)}")
    return value


def matches_format(value: str, pattern: str) -> bool:
    """True only for the exact zero-padded form, so "8:30" or "2026-1-5" fail.

    A bare strptime accepts single-digit fields; the round trip does not, and the
    zero padding is what lets visit times compare correctly as strings.
    """
    try:
        return datetime.strptime(value, pattern).strftime(pattern) == value
    except ValueError:
        return False

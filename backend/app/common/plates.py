"""Licence plates: one canonical spelling, so the same bike never counts twice."""

import re

from app.core.constants import Limits

_SEPARATORS = re.compile(r"[\s.\-]")
_ALLOWED = re.compile(rf"^[A-Z0-9]{{{Limits.PLATE_MIN},{Limits.PLATE_MAX}}}$")


def normalize_plate(raw: str) -> str:
    """Upper-case and drop spaces, dots and dashes: `29a1 123.45` -> `29A112345`."""
    return _SEPARATORS.sub("", raw).upper()


def is_valid_plate(normalized: str) -> bool:
    return _ALLOWED.match(normalized) is not None

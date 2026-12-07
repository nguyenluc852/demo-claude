"""VND rounding, and the two ways a printed contract writes an amount.

The dong has no minor unit, so every amount the API stores or returns is a whole
number. Rounding once at the point each amount is produced keeps a total equal to
the sum of its rounded lines — rounding only the total would not.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.core.constants import Business
from app.core.messages import MoneyWords

_QUANTUM = Decimal(1).scaleb(-Business.MONEY_ROUNDING)
_GROUP = 1000
_THOUSANDS_SEPARATOR = "."


def to_vnd(amount: float | Decimal) -> float:
    return float(Decimal(str(amount)).quantize(_QUANTUM, rounding=ROUND_HALF_UP))


def group_thousands(amount: float) -> str:
    """`6000000` → `6.000.000`, the way Vietnamese paperwork writes money."""
    return f"{int(to_vnd(amount)):,}".replace(",", _THOUSANDS_SEPARATOR)


def _read_group(group: int, full: bool) -> list[str]:
    """One three-digit group. `full` reads the leading zeros ("không trăm lẻ năm"),
    as every group after the first one must."""
    hundreds, rest = divmod(group, 100)
    tens, units = divmod(rest, 10)
    words: list[str] = []
    if full or hundreds:
        words += [MoneyWords.DIGITS[hundreds], MoneyWords.HUNDRED]
    if tens == 0:
        if units and words:
            words.append(MoneyWords.ZERO_TENS)
    elif tens == 1:
        words.append(MoneyWords.TEN)
    else:
        words += [MoneyWords.DIGITS[tens], MoneyWords.TENS]
    if units == 1 and tens >= 2:
        words.append(MoneyWords.ONE_AFTER_TENS)
    elif units == 5 and tens >= 1:
        words.append(MoneyWords.FIVE_AFTER_TENS)
    elif units:
        words.append(MoneyWords.DIGITS[units])
    return words


def _scale(index: int) -> list[str]:
    cycle = len(MoneyWords.SCALES)
    head = MoneyWords.SCALES[index % cycle]
    return ([head] if head else []) + [MoneyWords.BILLION] * (index // cycle)


def to_words_vi(amount: int) -> str:
    """Read a whole amount aloud: `3500000` → "Ba triệu năm trăm nghìn".

    Capitalised, without a currency word — the caller appends "đồng".
    """
    if amount < 0:
        raise ValueError(amount)
    if amount == 0:
        return MoneyWords.DIGITS[0].capitalize()

    groups: list[int] = []
    while amount:
        amount, group = divmod(amount, _GROUP)
        groups.append(group)

    words: list[str] = []
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if group == 0:
            continue
        words += _read_group(group, full=index < len(groups) - 1)
        words += _scale(index)
    text = " ".join(words)
    return text[0].upper() + text[1:]

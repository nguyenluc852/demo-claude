"""Billing periods are `YYYY-MM` strings — the natural key for a monthly cycle."""

import calendar
from dataclasses import dataclass
from datetime import UTC, date, datetime

from app.core.constants import Business


def format_period(moment: date | datetime) -> str:
    return moment.strftime(Business.PERIOD_FORMAT)


def today_utc() -> date:
    """Today's calendar date in UTC — the day date-only rules compare against."""
    return datetime.now(UTC).date()


def current_period() -> str:
    return format_period(datetime.now())


def parse_period(period: str) -> date:
    return datetime.strptime(period, Business.PERIOD_FORMAT).date()


def shift_period(period: str, months: int) -> str:
    """Move a period by whole months, wrapping the year as needed."""
    anchor = parse_period(period)
    total = anchor.year * Business.MONTHS_IN_YEAR + (anchor.month - 1) + months
    year, month = divmod(total, Business.MONTHS_IN_YEAR)
    return format_period(date(year, month + 1, 1))


def previous_period(period: str) -> str:
    return shift_period(period, -1)


def recent_periods(count: int, end: str | None = None) -> list[str]:
    """The `count` periods ending at `end` (default: this month), oldest first."""
    last = end or current_period()
    return [shift_period(last, offset) for offset in range(-(count - 1), 1)]


@dataclass(frozen=True)
class Proration:
    """The share of a period a final invoice bills: days stayed over days in it."""

    days_stayed: int
    days_in_period: int

    @property
    def ratio(self) -> float:
        return self.days_stayed / self.days_in_period


def proration_for(move_out: date, contract_start: date) -> Proration:
    """Days stayed in the month of `move_out`, the move-out day itself included.

    A contract that also started in that month counts from its start day. A
    move-out before the start is not a stay at all and raises `ValueError`.
    """
    if move_out < contract_start:
        raise ValueError(move_out)
    days_in_period = calendar.monthrange(move_out.year, move_out.month)[1]
    same_month = (contract_start.year, contract_start.month) == (move_out.year, move_out.month)
    first_day = contract_start.day if same_month else 1
    return Proration(days_stayed=move_out.day - first_day + 1, days_in_period=days_in_period)

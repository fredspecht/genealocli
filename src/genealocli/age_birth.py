"""Birth computed from the age of a mention (grammar 0.24, rule 4 quater).

`@jean as Deceased on 31/05/1986 age 60y`: Jean was 60 on 31/05/1986, so he
was born after 31/05/1925 and on or before 31/05/1926. The age is counted in
whole units: its last unit (years, months or days) gives the width of the
interval. The date of the evidence may itself be an interval (`1986`,
`about 1986`): its first day and its last day are used.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Optional

_JD_ORDINAL = 1721425           # julian day number of 31/12/0000 (proleptic gregorian)


def from_jd(jd: int) -> date:
    return date.fromordinal(jd - _JD_ORDINAL)


def minus(d: date, years: int = 0, months: int = 0, days: int = 0) -> date:
    """`d` minus an age: years and months first (the day is kept, or set to
    the last day of a shorter month), then days."""
    total = d.year * 12 + d.month - 1 - (years * 12 + months)
    year, month = divmod(total, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day) - timedelta(days=days)


def birth_interval(jd_min: int, jd_max: int, years: Optional[int], months: Optional[int],
                   days: Optional[int]) -> Optional[tuple]:
    """(first day, last day, short label) of the birth of someone of that age
    at a date between jd_min and jd_max; None when it cannot be computed."""
    y, m, d = years or 0, months or 0, days or 0
    try:
        last = minus(from_jd(jd_max), y, m, d)
        unit = (0, 0, 1) if days is not None else (0, 1, 0) if months is not None else (1, 0, 0)
        first = minus(from_jd(jd_min), y + unit[0], m + unit[1], d + unit[2]) + timedelta(days=1)
    except (ValueError, OverflowError):
        return None
    if first > last:
        first = last
    if days is not None:
        short = f"{last.day:02d}/{last.month:02d}/{last.year:04d}"
    elif months is not None:
        short = f"{last.month:02d}/{last.year:04d}"
    else:
        short = f"{last.year:04d}"
    return first, last, f"vers {short}"


def dmy(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"

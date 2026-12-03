"""Calendar arithmetic: turns a DSL date into stored fields and a Julian day range.

Three calendars are supported (grammar rule 7):
  * gregorian (default) and julian: classic Julian Day Number formulas;
  * republican (French Republican calendar): year I starts on 22 September 1792
    (Gregorian). Twelve months of 30 days, then month 13 for the complementary
    days (5, or 6 in a leap "sextile" year). Leap years: III, VII, XI and XV as
    used historically, then Romme's rule (Gregorian-like) from year XX on.

Range rules for the qualifiers:
  * exact: the interval covered by the precision (day, month or whole year);
  * about: that interval widened by ABOUT_YEARS years on each side;
  * before: no lower bound, upper bound = the day before the interval;
  * after: lower bound = the day after the interval, no upper bound;
  * between A and B: from the start of A to the end of B.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .dsl.syntax import DateSpec, IsoDate

ABOUT_YEARS = 5

CALENDAR_LABELS = {
    "gregorian": "Gregorian",
    "julian": "Julian",
    "republican": "French Republican",
}


class DateError(ValueError):
    """A date whose values are out of range (month 14, 31 April...)."""


@dataclass(frozen=True)
class StoredDate:
    calendar_label: str
    year: int
    month: Optional[int]
    day: Optional[int]
    qualifier: str
    jd_min: Optional[int]
    jd_max: Optional[int]
    original_text: Optional[str]


# ---------------------------------------------------------------------------
# Day numbers
# ---------------------------------------------------------------------------

def _gregorian_leap(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def _julian_leap(y: int) -> bool:
    return y % 4 == 0


def _month_days(y: int, m: int, leap) -> int:
    if m == 2:
        return 29 if leap(y) else 28
    return 30 if m in (4, 6, 9, 11) else 31


def jdn_gregorian(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045


def jdn_julian(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - 32083


REPUBLICAN_EPOCH = jdn_gregorian(1792, 9, 22)   # 1 vendémiaire an I


def _republican_leap(y: int) -> bool:
    if y < 20:
        return y % 4 == 3
    return _gregorian_leap(y)


def _republican_year_start(y: int) -> int:
    if y < 1:
        raise DateError("republican years start at 1 (an I)")
    return REPUBLICAN_EPOCH + sum(366 if _republican_leap(k) else 365 for k in range(1, y))


def jdn_republican(y: int, m: int, d: int) -> int:
    return _republican_year_start(y) + (m - 1) * 30 + (d - 1)


# ---------------------------------------------------------------------------
# Intervals
# ---------------------------------------------------------------------------

def _interval(iso: IsoDate, calendar: str) -> tuple:
    """First and last Julian day covered by a (possibly partial) date."""
    y, m, d = iso.year, iso.month, iso.day
    if calendar == "republican":
        if y < 1:
            raise DateError("republican years start at 1 (an I)")
        last_month = 13
        def days(mm):
            if mm == 13:
                return 6 if _republican_leap(y) else 5
            return 30
        jdn = jdn_republican
    else:
        if y < 1:
            raise DateError("year must be at least 1")
        last_month = 12
        leap = _julian_leap if calendar == "julian" else _gregorian_leap
        def days(mm):
            return _month_days(y, mm, leap)
        jdn = jdn_julian if calendar == "julian" else jdn_gregorian

    if m is not None and not 1 <= m <= last_month:
        hint = " (13 = complementary days)" if calendar == "republican" else ""
        raise DateError(f"month {m} out of range 1-{last_month}{hint}")
    if d is not None and not 1 <= d <= days(m):
        raise DateError(f"day {d} out of range 1-{days(m)} for {y:04d}-{m:02d}")

    if m is None:
        return jdn(y, 1, 1), jdn(y, last_month, days(last_month))
    if d is None:
        return jdn(y, m, 1), jdn(y, m, days(m))
    j = jdn(y, m, d)
    return j, j


def to_stored(spec: DateSpec) -> StoredDate:
    """Validates a parsed date and computes its storage form."""
    calendar = spec.calendar or "gregorian"
    lo, hi = _interval(spec.first, calendar)
    qualifier = spec.qualifier or "exact"
    if qualifier == "about":
        lo -= round(ABOUT_YEARS * 365.25)
        hi += round(ABOUT_YEARS * 365.25)
    elif qualifier == "before":
        lo, hi = None, lo - 1
    elif qualifier == "after":
        lo, hi = hi + 1, None
    elif qualifier == "between":
        lo2, hi2 = _interval(spec.second, calendar)
        if lo2 < lo:
            raise DateError("'between A and B' needs A before B")
        hi = hi2
    return StoredDate(CALENDAR_LABELS[calendar], spec.first.year, spec.first.month,
                      spec.first.day, qualifier, lo, hi, spec.written)


def jdn_to_gregorian(j: int) -> str:
    """ISO text of a Julian day number, in the Gregorian calendar."""
    a = j + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + m // 10
    return f"{year:04d}-{month:02d}-{day:02d}"


def jdn_to_calendar(j: int, calendar: str) -> tuple:
    """(year, month, day) of a Julian day number in the given calendar."""
    if calendar == "republican":
        y = 1
        while _republican_year_start(y + 1) <= j:
            y += 1
        offset = j - _republican_year_start(y)
        return y, offset // 30 + 1, offset % 30 + 1
    if calendar == "julian":
        c = j + 32082
        b = 0
    else:
        a = j + 32044
        b = (4 * a + 3) // 146097
        c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    return (100 * b + d - 4800 + m // 10, m + 3 - 12 * (m // 10),
            e - (153 * m + 2) // 5 + 1)


def _roman(n: int) -> str:
    out = ""
    for value, digits in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
                          (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
                          (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + digits, n - value
    return out


def _dmy(year, month, day, calendar: str) -> str:
    """DD/MM/YYYY, MM/YYYY or YYYY; the republican year is written 'an VIII'."""
    text = f"an {_roman(year)}" if calendar == "republican" else f"{year:04d}"
    if month is not None:
        text = f"{month:02d}/{text}"
        if day is not None:
            text = f"{day:02d}/{text}"
    return text


_QUALIFIERS_FR = {"about": "vers", "before": "avant", "after": "après"}


def format_stored(year, month, day, qualifier, calendar_label, jd_max=None,
                  lang: str = "en") -> str:
    """Readable form of a stored date, day first: '31/05/1986', 'about 1850',
    'between 05/1850 and 08/1850', '11/02/1700 (julian)', '12/01/an II'.
    With lang="fr" (used by `show`): 'vers 1850', 'entre 05/1850 et 08/1850',
    '11/02/1700 (julien)'.

    For 'between', the end date comes from jd_max, given with the same
    precision as the start date."""
    calendar = next((k for k, v in CALENDAR_LABELS.items() if v == calendar_label),
                    "gregorian")
    text = _dmy(year, month, day, calendar)
    if qualifier == "between" and jd_max is not None:
        y2, m2, d2 = jdn_to_calendar(jd_max, calendar)
        end = _dmy(y2, m2 if month is not None else None,
                   d2 if day is not None else None, calendar)
        text = f"entre {text} et {end}" if lang == "fr" else f"between {text} and {end}"
    elif qualifier and qualifier != "exact":
        word = _QUALIFIERS_FR.get(qualifier, qualifier) if lang == "fr" else qualifier
        text = f"{word} {text}"
    if calendar == "julian":
        text += " (julien)" if lang == "fr" else " (julian)"
    return text

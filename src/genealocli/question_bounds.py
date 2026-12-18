"""Questions bounded in time (grammar 0.37, schema 13).

Following the Genealogical Proof Standard, a question asks for one answer:
a person who changed occupation or name has several questions, each bounded
in time (« Profession de Jean Muller en 1785 », « Nom de Jean Muller après
1918 »), with at most one retained conclusion each. The bound is one or two
rows of genealogical_date (`on DATE`, `until DATE`) owned by the question.

The questions of one person and one fact type form a *group*, computed and
never stored; the question without a bound is the principal one (for the
name, the one that labels see P).
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from .dates import format_stored

# Fact types whose answer changes over a life: an evidence dated outside the
# bounds of the person's questions of that type creates its own question,
# bounded to the year of the evidence (rule 5 sexies).
PERIODIC_TYPES = ("Occupation", "Residence")


def _rows(conn: sqlite3.Connection, column: str, ident: str) -> dict:
    return {r[0]: r[1:] for r in conn.execute(
        "SELECT d.bound, d.julian_day_min, d.julian_day_max, d.year, d.month, d.day,"
        " d.qualifier, c.label FROM genealogical_date d JOIN calendar c USING (id_calendar)"
        f" WHERE d.{column} = ?", (ident,))}


def bound_range(conn: sqlite3.Connection, question: str) -> Optional[tuple]:
    """(low, high) julian days of the bound of a question, either end None
    when open (`on after 1918`); None when the question has no bound."""
    rows = _rows(conn, "id_question", question)
    if not rows:
        return None
    start, end = rows.get("start"), rows.get("end")
    low = start[0] if start else None
    high = end[1] if end else start[1]
    return (low, high)


def date_point(conn: sqlite3.Connection, column: str, ident: str) -> Optional[float]:
    """One julian day standing for the date of an evidence or a conclusion:
    the middle of its interval (from its start to its end), else its known
    end; None without a date."""
    rows = _rows(conn, column, ident)
    start, end = rows.get("start"), rows.get("end")
    low = start[0] if start else None
    high = (end or start)[1] if (end or start) else None
    if low is not None and high is not None:
        return (low + high) / 2
    return low if low is not None else high


def contains(rng: tuple, point: float) -> bool:
    low, high = rng
    return (low is None or low <= point) and (high is None or point <= high)


def width(rng: tuple) -> float:
    low, high = rng
    return float("inf") if low is None or high is None else high - low


def _text(row) -> str:
    _, jd_max, year, month, day, qualifier, calendar = row
    return format_stored(year, month, day, qualifier, calendar, jd_max, "fr")


def _exact(row) -> bool:
    return row[5] in (None, "exact")


def bound_text(conn: sqlite3.Connection, question: str) -> Optional[str]:
    """French words of the bound: « en 1785 », « le 12/03/1785 », « vers
    1785 », « après 1918 », « entre 1918 et 1945 », « de 1918 à 1945 »,
    « jusqu'en 1945 »; None without a bound."""
    rows = _rows(conn, "id_question", question)
    start, end = rows.get("start"), rows.get("end")
    if start and end:
        return f"de {_text(start)} à {_text(end)}"
    if start:
        if not _exact(start):
            return _text(start)
        return f"{'le' if start[4] is not None else 'en'} {_text(start)}"
    if end:
        if not _exact(end):
            return f"jusqu'à {_text(end)}"
        return f"{'jusqu' + chr(39) + 'au' if end[4] is not None else 'jusqu' + chr(39) + 'en'} {_text(end)}"
    return None


def bound_sort(conn: sqlite3.Connection, question: str) -> float:
    """Sort key of a question in its group: the principal one (no bound)
    first, then by the start of the bound."""
    rng = bound_range(conn, question)
    if rng is None:
        return float("-inf")
    low, high = rng
    return low if low is not None else (high if high is not None else 0) - 1e9


def person_group(conn: sqlite3.Connection, persons: list, fact: int,
                 except_question: Optional[str] = None) -> list:
    """Codes of the questions of that fact type linked to exactly these
    persons (the group of a new question)."""
    if not persons:
        return []
    marks = ",".join("?" * len(persons))
    return [r[0] for r in conn.execute(
        "SELECT q.code FROM question q WHERE q.id_fact_type = ? AND q.code IS NOT ?"
        f" AND (SELECT COUNT(*) FROM question_person o WHERE o.id_question = q.code) = ?"
        f" AND (SELECT COUNT(*) FROM question_person o WHERE o.id_question = q.code"
        f"      AND o.id_person IN ({marks})) = ?"
        " ORDER BY q.code COLLATE code_order",
        (fact, except_question, len(persons), *persons, len(persons))).fetchall()]


def choose(conn: sqlite3.Connection, candidates: list, point: Optional[float]) -> tuple:
    """Among the questions that could take an evidence (candidates, in order
    of preference), the bounded one whose bound holds the date of the
    evidence (the narrowest), else the first without a bound. Returns
    (question or None, True when no bounded question holds a dated evidence)."""
    bounded = []
    principal = None
    for q in candidates:
        rng = bound_range(conn, q)
        if rng is None:
            principal = principal or q
        elif point is not None and contains(rng, point):
            bounded.append((width(rng), q))
    if bounded:
        return min(bounded)[1], False
    return principal, point is not None

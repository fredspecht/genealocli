"""Research log (grammar 0.31, schema 12): the events of the questions.

What happens to a question, its conclusions and its hypotheses is written
day by day in `research_event` by TEMP triggers, created at each opening (as
those of the journal): a question created, closed, suspended or reopened; a
conclusion created or changed to retained, proposed or rejected; an
hypothesis opened, confirmed, abandoned or reopened. Whatever the statement
that did it (conclude, retain, an automatic conclusion, confirm…), the
event is written. The searches (R) and notes (N) carry their own dates.

`undo` and `redo` replay the journal with the flag `temp.journal_replay` set:
the triggers then write nothing, the event rows themselves being replayed
from the journal.

The dates come from `today()` and `now()`, also SQL functions of the
connection (`gl_today()`, `gl_now()`), so that tests can set the day.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import Optional

# Day used instead of the clock (tests), as an ISO date.
FIXED_DAY: Optional[str] = None


def today() -> str:
    """The current local date, ISO (YYYY-MM-DD)."""
    return FIXED_DAY or date.today().isoformat()


def now() -> str:
    """The current local date and time, ISO, to the second."""
    stamp = datetime.now().isoformat(timespec="seconds")
    return f"{FIXED_DAY}T{stamp[11:]}" if FIXED_DAY else stamp


def _triggers() -> dict:
    guard = "NOT EXISTS (SELECT 1 FROM temp.journal_replay)"
    head = ("INSERT INTO main.research_event (id_question, happened_on, recorded_at, subject,"
            " kind, code, detail) VALUES (")
    stamp = "gl_today(), gl_now()"
    return {
        "question_insert": f"AFTER INSERT ON main.question WHEN {guard}"
                           f" BEGIN {head}NEW.code, {stamp}, 'question', 'created', NULL, NULL); END",
        "question_state": f"AFTER UPDATE OF state ON main.question WHEN {guard}"
                          " AND NEW.state IS NOT OLD.state"
                          f" BEGIN {head}NEW.code, {stamp}, 'question',"
                          " COALESCE(NEW.state, 'reopened'), NULL, NEW.state_reason); END",
        "conclusion_insert": f"AFTER INSERT ON main.conclusion WHEN {guard}"
                             f" BEGIN {head}NEW.id_question, {stamp}, 'conclusion', NEW.status,"
                             " NEW.code, NULL); END",
        "conclusion_status": f"AFTER UPDATE OF status ON main.conclusion WHEN {guard}"
                             " AND NEW.status IS NOT OLD.status"
                             f" BEGIN {head}NEW.id_question, {stamp}, 'conclusion', NEW.status,"
                             " NEW.code, NULL); END",
        "hypothesis_insert": f"AFTER INSERT ON main.hypothesis WHEN {guard}"
                             f" BEGIN {head}NEW.id_question, {stamp}, 'hypothesis', 'open',"
                             " NEW.code, NULL); END",
        "hypothesis_status": f"AFTER UPDATE OF status ON main.hypothesis WHEN {guard}"
                             " AND NEW.status IS NOT OLD.status"
                             f" BEGIN {head}NEW.id_question, {stamp}, 'hypothesis',"
                             " CASE NEW.status WHEN 'open' THEN 'reopened' ELSE NEW.status END,"
                             " NEW.code, NEW.abandon_reason); END",
    }


def install(conn: sqlite3.Connection) -> None:
    """The SQL functions of the dates and the TEMP triggers of the events."""
    conn.create_function("gl_today", 0, today)
    conn.create_function("gl_now", 0, now)
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS journal_replay (x INTEGER)")
    for name, body in _triggers().items():
        conn.execute(f"DROP TRIGGER IF EXISTS temp.research_{name}")
        conn.execute(f"CREATE TEMP TRIGGER research_{name} {body}")

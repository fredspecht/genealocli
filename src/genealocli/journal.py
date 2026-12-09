"""Journal of the changes: `undo` and `redo` (grammar 0.28, schema 10).

Every input of the console that changes the base (a line, a block, a
`.load` file) is one *change set*. While it runs, TEMP triggers write each
row inserted, updated or deleted in `change_log`, with its values before and
after (JSON). `undo` plays the log of the last change set backwards, `redo`
plays the last cancelled one forwards, each in one transaction.

The triggers are TEMP: they are created at each opening from the tables as
they are (PRAGMA table_info) and never stored in the file, so another SQLite
tool sees a plain base. They only write while a change set is open (one row
in the temp table `journal_current`): the reference lists written at the
opening (roles, relations) and the replays themselves are not journaled.

Rows are found again by their rowid, which every replay keeps (a deleted row
comes back with its rowid). As changes are undone strictly in reverse order
and any new change set empties the redo stack, the base is in the same state
at replay time as when the change set was recorded.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterator, Optional

JOURNAL_TABLES = ("change_set", "change_log")


def _data_tables(conn: sqlite3.Connection) -> list:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
        " AND name NOT LIKE 'sqlite_%' ORDER BY name")
        if r[0] not in JOURNAL_TABLES]


def _columns(conn: sqlite3.Connection, table: str) -> list:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _json(prefix: str, columns: list) -> str:
    return "json_object(" + ", ".join(f"'{c}', {prefix}.\"{c}\"" for c in columns) + ")"


def install(conn: sqlite3.Connection) -> None:
    """Creates (again) the temp table of the open change set and the TEMP
    triggers of every data table."""
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS journal_current (id INTEGER)")
    conn.execute("DELETE FROM temp.journal_current")
    for (name,) in conn.execute("SELECT name FROM temp.sqlite_master WHERE type = 'trigger'"
                                " AND name LIKE 'journal_%'").fetchall():
        conn.execute(f"DROP TRIGGER temp.{name}")
    current = "(SELECT id FROM journal_current)"
    for table in _data_tables(conn):
        cols = _columns(conn, table)
        head = (f"INSERT INTO change_log (id_change_set, table_name, operation, row_id,"
                f" old_values, new_values) VALUES ({current}, '{table}', ")
        when = f"WHEN {current} IS NOT NULL"
        conn.execute(f"CREATE TEMP TRIGGER journal_{table}_insert AFTER INSERT ON main.{table} {when}"
                     f" BEGIN {head}'insert', NEW.rowid, NULL, {_json('NEW', cols)}); END")
        conn.execute(f"CREATE TEMP TRIGGER journal_{table}_update AFTER UPDATE ON main.{table} {when}"
                     f" BEGIN {head}'update', NEW.rowid, {_json('OLD', cols)}, {_json('NEW', cols)}); END")
        conn.execute(f"CREATE TEMP TRIGGER journal_{table}_delete AFTER DELETE ON main.{table} {when}"
                     f" BEGIN {head}'delete', OLD.rowid, {_json('OLD', cols)}, NULL); END")


def clear(conn: sqlite3.Connection) -> None:
    """Empties the journal (after a change of schema)."""
    conn.execute("DELETE FROM change_log")
    conn.execute("DELETE FROM change_set")


@contextmanager
def recording(conn: sqlite3.Connection, text: str) -> Iterator["Recorder"]:
    """Records the changes made inside the block as one change set. A set
    that changed nothing (show, list, an error before any write) is dropped;
    a set that changed something empties the redo stack."""
    cur = conn.execute("INSERT INTO change_set (entered_at, input) VALUES (?, ?)",
                       (datetime.now().isoformat(timespec="seconds"), text.rstrip("\n")))
    rec = Recorder(cur.lastrowid)
    conn.execute("INSERT INTO temp.journal_current (id) VALUES (?)", (rec.id,))
    try:
        yield rec
    finally:
        if conn.in_transaction:     # a statement interrupted halfway
            conn.execute("ROLLBACK")
        conn.execute("DELETE FROM temp.journal_current")
        if conn.execute("SELECT 1 FROM change_log WHERE id_change_set = ? LIMIT 1",
                        (rec.id,)).fetchone():
            conn.execute("DELETE FROM change_set WHERE state = 'undone'")
            rec.changed = True
        else:
            conn.execute("DELETE FROM change_set WHERE id_change_set = ?", (rec.id,))


@dataclass
class Recorder:
    id: int
    changed: bool = False


# ---------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------

@dataclass
class Replayed:
    """What `undo` or `redo` did, by code: objects removed, restored
    (created again) and modified."""
    change_set: int
    entered_at: str
    input: str
    removed: list = field(default_factory=list)
    restored: list = field(default_factory=list)
    modified: list = field(default_factory=list)


def _insert(conn, table: str, rowid: int, values: dict) -> None:
    cols = list(values)
    conn.execute(f"INSERT INTO {table} (rowid, {', '.join(chr(34) + c + chr(34) for c in cols)})"
                 f" VALUES (?{', ?' * len(cols)})", [rowid, *values.values()])


def _update(conn, table: str, rowid: int, values: dict) -> None:
    sets = ", ".join(f'"{c}" = ?' for c in values)
    conn.execute(f"UPDATE {table} SET {sets} WHERE rowid = ?", [*values.values(), rowid])


def _apply(conn, row, backwards: bool) -> None:
    table, op, rowid = row["table_name"], row["operation"], row["row_id"]
    old = json.loads(row["old_values"]) if row["old_values"] else None
    new = json.loads(row["new_values"]) if row["new_values"] else None
    if op == "update":
        _update(conn, table, rowid, old if backwards else new)
    elif (op == "insert") == backwards:          # undo an insert, redo a delete
        conn.execute(f"DELETE FROM {table} WHERE rowid = ?", (rowid,))
    else:                                        # undo a delete, redo an insert
        _insert(conn, table, rowid, old if backwards else new)


def _replay(conn: sqlite3.Connection, state: str, backwards: bool) -> Optional[Replayed]:
    order = "DESC" if backwards else "ASC"
    cs = conn.execute(f"SELECT * FROM change_set WHERE state = ?"
                      f" ORDER BY id_change_set {order} LIMIT 1", (state,)).fetchone()
    if cs is None:
        return None
    rows = conn.execute(f"SELECT * FROM change_log WHERE id_change_set = ?"
                        f" ORDER BY id_change_log {order}", (cs["id_change_set"],)).fetchall()
    conn.execute("BEGIN")
    try:
        conn.execute("PRAGMA defer_foreign_keys = ON")
        # the triggers of the research log write nothing while replaying
        conn.execute("CREATE TEMP TABLE IF NOT EXISTS journal_replay (x INTEGER)")
        conn.execute("INSERT INTO temp.journal_replay VALUES (1)")
        for row in rows:
            _apply(conn, row, backwards)
        conn.execute("DELETE FROM temp.journal_replay")
        conn.execute("UPDATE change_set SET state = ? WHERE id_change_set = ?",
                     ("undone" if backwards else "done", cs["id_change_set"]))
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        conn.execute("DELETE FROM temp.journal_replay")
        raise
    done = Replayed(cs["id_change_set"], cs["entered_at"], cs["input"])
    _summarize(done, rows, backwards)
    return done


def undo(conn: sqlite3.Connection) -> Optional[Replayed]:
    """Cancels the last change set still done, or returns None."""
    return _replay(conn, "done", backwards=True)


def redo(conn: sqlite3.Connection) -> Optional[Replayed]:
    """Plays again the first change set cancelled (the last undone), or None."""
    return _replay(conn, "undone", backwards=False)


def _summarize(done: Replayed, rows: list, backwards: bool) -> None:
    """The codes concerned: rows of the coded tables give their code; the
    other rows (identification, participation...) the codes they refer to."""
    from .database import _CODE_COLUMNS, CODED_TABLES, natural_key
    created, deleted, touched = [], [], []
    links = []      # codes referred to by each row of the other tables
    for row in rows:
        if row["table_name"] == "research_event":     # follows its question
            continue
        values = json.loads(row["new_values"] or row["old_values"])
        if row["table_name"] in CODED_TABLES and row["operation"] != "update":
            (created if row["operation"] == "insert" else deleted).append(values["code"])
        elif row["table_name"] in CODED_TABLES:
            touched.append(values["code"])
        else:
            refs = [values[c] for c in _CODE_COLUMNS if values.get(c)]
            if row["operation"] == "update" and row["old_values"]:
                old = json.loads(row["old_values"])
                refs += [old[c] for c in _CODE_COLUMNS if old.get(c)]
            links.append(refs)
    # A row that belongs to an object created or deleted (the participants
    # of a new conclusion) does not modify the other objects it refers to.
    whole = set(created) | set(deleted)
    for refs in links:
        if not whole.intersection(refs):
            touched += refs
    gone = created if backwards else deleted
    back = deleted if backwards else created
    rank = {prefix: i for i, (prefix, _) in enumerate(CODED_TABLES.values())}

    def order(codes):    # sources, citations, mentions, evidences, persons...
        return sorted(set(codes), key=lambda c: (rank.get(c.rstrip("0123456789"), 99), natural_key(c)))
    done.removed = order(gone)
    done.restored = order(back)
    done.modified = order(c for c in touched if c not in set(gone) | set(back))

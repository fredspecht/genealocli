"""Opening the SQLite database and resolving readable codes."""

from __future__ import annotations

import re
import sqlite3
from importlib import resources
from typing import Optional

# Tables that carry a `code`, with the kind name shown to the user and the
# prefix used to generate codes (grammar rule 1).
CODED_TABLES = {
    "source": ("S", "source"),
    "citation": ("C", "citation"),
    "mention": ("M", "mention"),
    "evidence": ("E", "evidence"),
    "person": ("P", "person"),
    "question": ("Q", "question"),
    "conclusion": ("K", "conclusion"),
    "place": ("L", "place"),
}


def schema_sql() -> str:
    return resources.files("genealocli").joinpath("schema.sql").read_text(encoding="utf-8")


def connect(path: str = ":memory:", *, check_same_thread: bool = True) -> sqlite3.Connection:
    """Opens (and creates if needed) a genealogy database.

    The connection is in autocommit mode: the executor opens a short
    transaction for each statement, as the grammar requires. The web console
    shares one connection between its threads (behind a lock), hence
    `check_same_thread`.
    """
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'source'").fetchone()
    if not exists:
        conn.executescript(schema_sql())
        conn.execute("PRAGMA foreign_keys = ON")
    else:
        _upgrade(conn)
    return conn


def _upgrade(conn: sqlite3.Connection) -> None:
    """Brings a base created by an earlier version up to the current schema."""
    columns = [r[1] for r in conn.execute("PRAGMA table_info(fact_type)")]
    if "default_question" not in columns:
        conn.execute("ALTER TABLE fact_type ADD COLUMN default_question INTEGER NOT NULL"
                     " DEFAULT 0 CHECK (default_question IN (0, 1))")
        conn.execute("UPDATE fact_type SET default_question = 1"
                     " WHERE label IN ('Name', 'Birth', 'Death')")
    columns = [r[1] for r in conn.execute("PRAGMA table_info(source)")]
    if "repository" not in columns:
        conn.execute("ALTER TABLE source ADD COLUMN repository TEXT")
    if "origin" in columns:
        # grammar 0.13: origin renamed classification (the CHECK follows)
        conn.execute("ALTER TABLE source RENAME COLUMN origin TO classification")


def resolve(conn: sqlite3.Connection, code: str) -> Optional[tuple]:
    """Returns (table, id) for a code, whatever its table, or None."""
    for table in CODED_TABLES:
        row = conn.execute(f"SELECT id_{table} FROM {table} WHERE code = ?", (code,)).fetchone()
        if row:
            return table, row[0]
    return None


def all_codes(conn: sqlite3.Connection) -> list:
    """All codes in the base, in creation order per table (used for completion)."""
    codes = []
    for table in CODED_TABLES:
        codes += [r[0] for r in conn.execute(f"SELECT code FROM {table} ORDER BY 1")]
    return codes


def next_code(conn: sqlite3.Connection, table: str) -> str:
    """Prefix followed by the next free number, unique in the whole base."""
    prefix = CODED_TABLES[table][0]
    pattern = re.compile(rf"{prefix}(\d+)")
    highest = 0
    for t in CODED_TABLES:
        for (code,) in conn.execute(f"SELECT code FROM {t} WHERE code LIKE ?", (prefix + "%",)):
            m = pattern.fullmatch(code)
            if m:
                highest = max(highest, int(m.group(1)))
    return f"{prefix}{highest + 1}"

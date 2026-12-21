"""Opening the SQLite database and resolving readable codes."""

from __future__ import annotations

import os
import re
import sqlite3
from importlib import resources
from typing import Optional

from . import conclusion_links, journal, relations, relationships, research_log, roles

# Tables that carry a `code`, with the kind name shown to the user and the
# prefix used to generate codes (grammar rule 1).
CODED_TABLES = {
    "repository": ("D", "repository"),
    "source": ("S", "source"),
    "citation": ("C", "citation"),
    "mention": ("M", "mention"),
    "evidence": ("E", "evidence"),
    "person": ("P", "person"),
    "question": ("Q", "question"),
    "conclusion": ("K", "conclusion"),
    "place": ("L", "place"),
    "hypothesis": ("H", "hypothesis"),
    "research": ("R", "search"),
    "research_note": ("N", "note"),
}


SCHEMA_VERSION = 14  # 3: the code is the primary key; 4: roles by fact type;
                     # 5: links between mentions, sex; 6: conclusion.participants_written;
                     # 7: links between persons in the conclusions; 8: age of the mentions;
                     # 9: evidences and conclusions of relationship;
                     # 10: journal of the changes, undo / redo;
                     # 11: research hypotheses;
                     # 12: research log: searches, notes, events, state of
                     # the questions; 13: bound of a question in time;
                     # 14: repositories, one for each source, shared
                     # (PRAGMA user_version)
_UPGRADED = 8        # the version _upgrade reaches; the data migration to 9 follows

# Foreign key columns that hold the code of an object, and its table. Used to
# migrate a version 2 base, where they held integer ids.
_CODE_COLUMNS = {
    "id_repository": "repository",
    "id_source": "source", "id_citation": "citation", "id_mention": "mention",
    "id_evidence": "evidence", "id_person": "person", "id_question": "question",
    "id_conclusion": "conclusion", "id_place": "place", "id_parent_place": "place",
    "id_main_evidence": "evidence", "id_conclusion_from": "conclusion",
    "id_conclusion_to": "conclusion", "id_hypothesis": "hypothesis",
    "id_research": "research",
}

_GENERATED = re.compile(r"([A-Za-z]+)(\d+)")


def natural_key(code: str) -> tuple:
    """Sort key of a code: generated codes by prefix then number (P2 before
    P10, so in creation order), then the codes typed by hand, alphabetically."""
    m = _GENERATED.fullmatch(code)
    return (0, m.group(1), int(m.group(2)), "") if m else (1, "", 0, code)


def _natural_collation(a: str, b: str) -> int:
    ka, kb = natural_key(a), natural_key(b)
    return (ka > kb) - (ka < kb)


def schema_sql() -> str:
    return resources.files("genealocli").joinpath("schema.sql").read_text(encoding="utf-8")


def connect(path: str = ":memory:", *, check_same_thread: bool = True) -> sqlite3.Connection:
    """Opens (and creates if needed) a genealogy database.

    The connection is in autocommit mode: the executor opens a short
    transaction for each statement, as the grammar requires. The web console
    shares one connection between its threads (behind a lock), hence
    `check_same_thread`. `ORDER BY code COLLATE code_order` sorts codes in
    creation order (P2 before P10).
    """
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.create_collation("code_order", _natural_collation)
    conn.execute("PRAGMA foreign_keys = ON")
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'source'").fetchone()
    if not exists:
        conn.executescript(schema_sql())
        conn.execute("PRAGMA foreign_keys = ON")
        version = SCHEMA_VERSION
    else:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        _upgrade(conn, path)
    roles.sync(conn)
    relations.sync(conn)
    if version < 7:
        conclusion_links.backfill(conn)
    if version < 9:
        _migrate_relationships(conn, path)
        roles.sync(conn)          # the retired roles are no longer used
    if version < SCHEMA_VERSION:
        # The journal cannot be replayed on tables of another shape: a new
        # schema starts with an empty journal (the .bak copy stays).
        journal.clear(conn)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    journal.install(conn)
    research_log.install(conn)
    return conn


def _migrate_relationships(conn: sqlite3.Connection, path: str) -> None:
    """Schema 8 -> 9 (relationships.migrate), in one transaction, after a
    copy of the file (base.db.v8.bak)."""
    if conn.execute("SELECT 1 FROM evidence LIMIT 1").fetchone():
        _backup(conn, path, "v8")
    conn.execute("BEGIN")
    try:
        relationships.migrate(conn)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def _upgrade(conn: sqlite3.Connection, path: str) -> None:
    """Brings a base created by an earlier version up to the current schema."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    columns = [r[1] for r in conn.execute("PRAGMA table_info(fact_type)")]
    if "default_question" not in columns:
        conn.execute("ALTER TABLE fact_type ADD COLUMN default_question INTEGER NOT NULL"
                     " DEFAULT 0 CHECK (default_question IN (0, 1))")
        conn.execute("UPDATE fact_type SET default_question = 1"
                     " WHERE label IN ('Name', 'Birth', 'Death')")
    columns = [r[1] for r in conn.execute("PRAGMA table_info(source)")]
    if "origin" in columns:
        # grammar 0.13: origin renamed classification (the CHECK follows)
        conn.execute("ALTER TABLE source RENAME COLUMN origin TO classification")
    if "id_source" in columns:
        _migrate_to_code_keys(conn, path)
    # schema 14, first part: the table, that every new code looks into
    for stmt in _schema_statements():
        if stmt.startswith("CREATE TABLE repository"):
            conn.execute(stmt.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1))
    # schema 4: kinship of the roles, roles allowed by fact type (filled by roles.sync)
    if "kinship" not in [r[1] for r in conn.execute("PRAGMA table_info(role)")]:
        conn.execute("ALTER TABLE role ADD COLUMN kinship TEXT CHECK (kinship IN ('principal',"
                     " 'father', 'mother', 'husband', 'wife', 'husband_father', 'husband_mother',"
                     " 'wife_father', 'wife_mother', 'spouse'))")
    conn.execute("CREATE TABLE IF NOT EXISTS fact_type_role ("
                 " id_fact_type INTEGER NOT NULL REFERENCES fact_type (id_fact_type),"
                 " id_role INTEGER NOT NULL REFERENCES role (id_role),"
                 " PRIMARY KEY (id_fact_type, id_role))")
    # schema 5: links between mentions, sex of the roles and of the mentions
    if "sex" not in [r[1] for r in conn.execute("PRAGMA table_info(role)")]:
        conn.execute("ALTER TABLE role ADD COLUMN sex TEXT CHECK (sex IN ('M', 'F'))")
    if "sex" not in [r[1] for r in conn.execute("PRAGMA table_info(mention)")]:
        conn.execute("ALTER TABLE mention ADD COLUMN sex TEXT CHECK (sex IN ('M', 'F'))")
    for stmt in _schema_statements():
        if (stmt.startswith("CREATE TABLE relation_type") or stmt.startswith("CREATE TABLE mention_relation")
                or "ON mention_relation" in stmt):
            conn.execute(stmt.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1)
                         .replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
    if version < 5:
        _fill_mention_sex(conn)
    # schema 6: were the participants of a conclusion written or taken from its evidence?
    if "participants_written" not in [r[1] for r in conn.execute("PRAGMA table_info(conclusion)")]:
        conn.execute("ALTER TABLE conclusion ADD COLUMN participants_written INTEGER NOT NULL"
                     " DEFAULT 0 CHECK (participants_written IN (0, 1))")
        _fill_participants_written(conn)
    # schema 7: links between persons in the conclusions (filled by
    # conclusion_links.backfill once the reference lists are written)
    if "relations_written" not in [r[1] for r in conn.execute("PRAGMA table_info(conclusion)")]:
        conn.execute("ALTER TABLE conclusion ADD COLUMN relations_written INTEGER NOT NULL"
                     " DEFAULT 0 CHECK (relations_written IN (0, 1))")
    for stmt in _schema_statements():
        if stmt.startswith("CREATE TABLE conclusion_relation") or "ON conclusion_relation" in stmt:
            conn.execute(stmt.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1)
                         .replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
    # schema 9: the link a question of relationship asks for
    if "id_relation_type" not in [r[1] for r in conn.execute("PRAGMA table_info(question)")]:
        conn.execute("ALTER TABLE question ADD COLUMN id_relation_type INTEGER"
                     " REFERENCES relation_type (id_relation_type)")
    # schema 10: journal of the changes (undo / redo)
    for stmt in _schema_statements():
        if stmt.startswith("CREATE TABLE change_") or "ON change_log" in stmt:
            conn.execute(stmt.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1)
                         .replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
    # schema 11: research hypotheses, and the dates they own
    for stmt in _schema_statements():
        if stmt.startswith("CREATE TABLE hypothesis") or "ON hypothesis" in stmt:
            conn.execute(stmt.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1)
                         .replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
    if "id_hypothesis" not in [r[1] for r in conn.execute("PRAGMA table_info(genealogical_date)")]:
        _rebuild_dates(conn)
    # schema 12: research log (searches, notes, events), state of the questions
    _upgrade_research_log(conn)
    # schema 13: a date may bound a question in time
    if "id_question" not in [r[1] for r in conn.execute("PRAGMA table_info(genealogical_date)")]:
        _rebuild_dates(conn)
    # schema 8: age of a mention in an evidence
    for stmt in _schema_statements():
        if stmt.startswith("CREATE TABLE mention_age"):
            conn.execute(stmt.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1))
    # schema 14: the repository of a source, a text until then, is an object
    _upgrade_repositories(conn, path, version)
    if conn.execute("PRAGMA user_version").fetchone()[0] < _UPGRADED:
        conn.execute(f"PRAGMA user_version = {_UPGRADED}")


def repository_key(name: str) -> str:
    """Two names with the same key name the same repository: case and
    spacing do not count."""
    return " ".join(name.split()).casefold()


# The repository given, by the migration to schema 14, to the sources that
# had none: a source must have one.
UNKNOWN_REPOSITORY = "Dépôt à préciser"


def _upgrade_repositories(conn: sqlite3.Connection, path: str, version: int) -> None:
    """Schema 14: one repository for each distinct text of source.repository
    (case and spacing ignored; the first spelling is kept), in the order of
    the sources, which then refer to it; the sources without a text share
    UNKNOWN_REPOSITORY. The table source is rebuilt, since its new column is
    mandatory."""
    columns = {r[1]: r for r in conn.execute("PRAGMA table_info(source)")}
    if "id_repository" in columns and columns["id_repository"][3]:
        return
    text = "repository" if "repository" in columns else "NULL"
    code = "id_repository" if "id_repository" in columns else "NULL"
    sources = conn.execute(f"SELECT code, {text}, {code} FROM source"
                           " ORDER BY code COLLATE code_order").fetchall()
    if sources and version >= 3:        # a version 2 base has just been copied
        _backup(conn, path, f"v{version}")
    (stmt,) = [x for x in _schema_statements() if x.startswith("CREATE TABLE source (")]
    conn.execute("PRAGMA foreign_keys = OFF")     # only possible outside a transaction
    conn.execute("BEGIN")
    try:
        known = {repository_key(name): d for d, name in conn.execute("SELECT code, name FROM repository")}
        found: dict = {}
        for source, name, repository in sources:
            if repository is None:
                name = " ".join((name or "").split()) or UNKNOWN_REPOSITORY
                key = repository_key(name)
                if key not in known:
                    known[key] = next_code(conn, "repository")
                    conn.execute("INSERT INTO repository (code, name) VALUES (?,?)", (known[key], name))
                repository = known[key]
            found[source] = repository
        conn.execute(stmt.replace("CREATE TABLE source (", "CREATE TABLE source_v14 (", 1))
        kept = [c for c in columns if c not in ("repository", "id_repository")]
        rows = conn.execute(f"SELECT rowid, {', '.join(kept)} FROM source ORDER BY rowid").fetchall()
        for row in rows:
            conn.execute(f"INSERT INTO source_v14 (rowid, {', '.join(kept)}, id_repository)"
                         f" VALUES ({', '.join('?' * (len(kept) + 2))})", (*row, found[row["code"]]))
        conn.execute("DROP TABLE source")
        conn.execute("ALTER TABLE source_v14 RENAME TO source")
        problems = conn.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise sqlite3.IntegrityError(f"migration to schema 14: broken foreign keys {problems[:5]}")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _upgrade_research_log(conn: sqlite3.Connection) -> None:
    """Schema 12: the tables of the research log, the state of the
    questions; the `check "…"` of an hypothesis (next_step) becomes a search
    to do, for the hypothesis and its question."""
    qcols = [r[1] for r in conn.execute("PRAGMA table_info(question)")]
    for col, decl in (("state", "TEXT CHECK (state IN ('closed', 'suspended'))"),
                      ("state_reason", "TEXT"), ("state_on", "TEXT")):
        if col not in qcols:
            conn.execute(f"ALTER TABLE question ADD COLUMN {col} {decl}")
    for stmt in _schema_statements():
        if (stmt.startswith("CREATE TABLE research") or stmt.startswith("CREATE TABLE hypothesis_research")
                or " ON research" in stmt):
            conn.execute(stmt.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1)
                         .replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
    if "next_step" not in [r[1] for r in conn.execute("PRAGMA table_info(hypothesis)")]:
        return
    now = research_log.now()
    conn.execute("BEGIN")
    try:
        for hid, qid, text in conn.execute(
                "SELECT code, id_question, next_step FROM hypothesis WHERE next_step IS NOT NULL"
                " AND trim(next_step) <> '' ORDER BY code COLLATE code_order").fetchall():
            rid = next_code(conn, "research")
            conn.execute("INSERT INTO research (code, label, recorded_at) VALUES (?,?,?)",
                         (rid, text, now))
            conn.execute("INSERT INTO research_question VALUES (?,?)", (rid, qid))
            conn.execute("INSERT INTO research_hypothesis VALUES (?,?)", (rid, hid))
        conn.execute("ALTER TABLE hypothesis DROP COLUMN next_step")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def _rebuild_dates(conn: sqlite3.Connection) -> None:
    """Schema 11: a date may belong to an hypothesis; schema 13: to a
    question. The CHECK of the table changes, so the table is rebuilt (no
    other table references it), with its indexes."""
    (stmt,) = [x for x in _schema_statements() if x.startswith("CREATE TABLE genealogical_date")]
    indexes = [x for x in _schema_statements()
               if x.startswith("CREATE INDEX") and re.search(r"\sON genealogical_date\s", x)]
    conn.execute("BEGIN")
    try:
        conn.execute("ALTER TABLE genealogical_date RENAME TO genealogical_date_v10")
        conn.execute(stmt)
        cols = ", ".join(r[1] for r in conn.execute("PRAGMA table_info(genealogical_date_v10)"))
        conn.execute(f"INSERT INTO genealogical_date ({cols}) SELECT {cols} FROM genealogical_date_v10")
        conn.execute("DROP TABLE genealogical_date_v10")
        for index in indexes:
            conn.execute(index.replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def _fill_mention_sex(conn: sqlite3.Connection) -> None:
    """Schema 5: the sex of the existing mentions, from their roles (left
    empty when two roles disagree)."""
    by_mention: dict = {}
    for mention, label in conn.execute(
            "SELECT i.id_mention, r.label FROM involvement i JOIN role r USING (id_role)"):
        sex = roles.ROLE_SEX.get(label) or roles.RETIRED_ROLE_SEX.get(label)
        if sex:
            by_mention.setdefault(mention, set()).add(sex)
    for mention, sexes in by_mention.items():
        if len(sexes) == 1:
            conn.execute("UPDATE mention SET sex = ? WHERE code = ?", (sexes.pop(), mention))


def _backup(conn: sqlite3.Connection, path: str, version: str = "v2") -> Optional[str]:
    """Copies the base next to it before a migration: base.db.v2.bak (then
    .v2-1.bak, ...). Returns the path of the copy, or None for a base in memory."""
    if not path or path == ":memory:" or path.startswith("file:"):
        return None
    target, n = f"{path}.{version}.bak", 0
    while os.path.exists(target):
        n += 1
        target = f"{path}.{version}-{n}.bak"
    copy = sqlite3.connect(target)
    with copy:
        conn.backup(copy)
    copy.close()
    return target


def _schema_statements() -> list:
    """The statements of schema.sql that build tables, indexes and views (no
    PRAGMA, no reference data: a migration copies them from the old base)."""
    text = schema_sql().split("-- Reference data")[0]
    out, current = [], ""
    for line in text.splitlines(keepends=True):
        if not current.strip() and line.lstrip().startswith("--"):
            continue
        current += line
        if sqlite3.complete_statement(current):
            stmt = current.strip()
            if not stmt.upper().startswith("PRAGMA"):
                out.append(stmt)
            current = ""
    return out


def _fill_participants_written(conn: sqlite3.Connection) -> None:
    """Schema 6, for the conclusions made before it: the participants were
    written when one of them is no person of a mention of the main evidence
    (retained identification); otherwise they are taken as taken from it."""
    conn.execute(
        "UPDATE conclusion SET participants_written = 1 WHERE EXISTS ("
        " SELECT 1 FROM participation p WHERE p.id_conclusion = conclusion.code"
        " AND NOT EXISTS (SELECT 1 FROM involvement v JOIN identification i"
        " ON i.id_mention = v.id_mention AND i.status = 'retained'"
        " WHERE v.id_evidence = conclusion.id_main_evidence AND i.id_person = p.id_person))")


def _migrate_to_code_keys(conn: sqlite3.Connection, path: str) -> None:
    """Schema version 2 -> 3: the `code` replaces the integer `id_xxx` as the
    primary key of the coded tables, and every foreign key to them holds the
    code. SQLite cannot change a primary key: all the tables are rebuilt and
    their rows copied, in one transaction, after a copy of the file."""
    _backup(conn, path)
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    conn.execute("PRAGMA foreign_keys = OFF")     # only possible outside a transaction
    conn.execute("BEGIN")
    try:
        for (name,) in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'view'").fetchall():
            conn.execute(f"DROP VIEW {name}")
        for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'"
                                    " AND sql IS NOT NULL").fetchall():
            conn.execute(f"DROP INDEX {name}")
        for t in tables:
            conn.execute(f"ALTER TABLE {t} RENAME TO _v2_{t}")
        for stmt in _schema_statements():
            # the repositories are given at the end, by _upgrade_repositories
            conn.execute(stmt.replace("id_repository TEXT NOT NULL", "id_repository TEXT", 1))
        for t in tables:
            info = conn.execute(f"PRAGMA table_info({t})").fetchall()
            # a column added after version 2 with a default keeps its default
            old_names = {r[1] for r in conn.execute(f"PRAGMA table_info(_v2_{t})")}
            new_cols = [r[1] for r in info
                        if r[1] in old_names or r[1] in _CODE_COLUMNS or r[4] is None]
            if not new_cols:
                continue      # table unknown to the current schema: dropped
            old_cols = {r[1] for r in conn.execute(f"PRAGMA table_info(_v2_{t})")}
            exprs = []
            for col in new_cols:
                ref = _CODE_COLUMNS.get(col)
                if ref and col in old_cols:     # an integer id in version 2, the code now
                    exprs.append(f"(SELECT r.code FROM _v2_{ref} r"
                                 f" WHERE r.id_{ref} = o.{col})")
                elif col in old_cols:
                    exprs.append(f"o.{col}")
                else:
                    exprs.append("NULL")
            conn.execute(f"INSERT INTO {t} ({', '.join(new_cols)})"
                         f" SELECT {', '.join(exprs)} FROM _v2_{t} o ORDER BY o.rowid")
        if "repository" in [r[1] for r in conn.execute("PRAGMA table_info(_v2_source)")]:
            # kept as a text, for _upgrade_repositories
            conn.execute("ALTER TABLE source ADD COLUMN repository TEXT")
            conn.execute("UPDATE source SET repository = (SELECT o.repository FROM _v2_source o"
                         " WHERE o.code = source.code)")
        for t in tables:
            conn.execute(f"DROP TABLE _v2_{t}")
        _fill_participants_written(conn)
        problems = conn.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise sqlite3.IntegrityError(
                f"migration to schema {SCHEMA_VERSION}: broken foreign keys {problems[:5]}")
        conn.execute(f"PRAGMA user_version = {_UPGRADED}")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def resolve(conn: sqlite3.Connection, code: str) -> Optional[tuple]:
    """Returns (table, code) for a code, whatever its table, or None.
    The code is the primary key of its table. The lookup ignores case
    (`c1` finds C1) and returns the code as stored."""
    for table in CODED_TABLES:
        row = conn.execute(f"SELECT code FROM {table} WHERE code = ? COLLATE NOCASE",
                           (code,)).fetchone()
        if row:
            return table, row[0]
    return None


def all_codes(conn: sqlite3.Connection) -> list:
    """All codes in the base, in creation order per table (used for completion)."""
    codes = []
    for table in CODED_TABLES:
        codes += [r[0] for r in conn.execute(
            f"SELECT code FROM {table} ORDER BY code COLLATE code_order")]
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

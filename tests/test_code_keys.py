"""Schema version 3: the code is the primary key of the coded tables, the
foreign keys hold codes, codes sort in creation order, and a version 2 base
is migrated when it is opened."""

import sqlite3
from pathlib import Path

import pytest

from genealocli.database import CODED_TABLES, _CODE_COLUMNS, natural_key
from helpers import connect
from genealocli.executor import Executor

EXAMPLES = Path(__file__).parent.parent / "examples"
SCHEMA_V2 = Path(__file__).parent / "data" / "schema_v2.sql"
REFERENCE_TABLES = {"fact_type", "attribute_type", "calendar", "role", "confidence_level",
                    "fact_type_role"}


def run(ex, text):
    return list(ex.run(text))


def _examples(ex):
    for name in ("a_frederic_specht", "b_third_source", "b_revision"):
        run(ex, (EXAMPLES / f"{name}.gen").read_text(encoding="utf-8"))
    return ex


def _tables(conn):
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        " ORDER BY name")]


def _content(conn, table):
    cur = conn.execute(f"SELECT * FROM {table}")
    cols = [d[0] for d in cur.description]
    return cols, sorted((tuple(r) for r in cur.fetchall()), key=repr)


# ------------------------------------------------------------------ schema

def test_code_is_the_primary_key():
    conn = connect(":memory:")
    for table in CODED_TABLES:
        info = {r[1]: r for r in conn.execute(f"PRAGMA table_info({table})")}
        assert f"id_{table}" not in info
        assert info["code"][5] == 1 and info["code"][2] == "TEXT" and info["code"][3] == 1
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 14


def test_foreign_keys_hold_codes():
    ex = _examples(Executor(connect(":memory:")))
    row = ex.conn.execute("SELECT id_source FROM citation WHERE code = 'C1'").fetchone()
    assert row[0] == "S1"
    assert ex.conn.execute("SELECT id_question, id_main_evidence FROM conclusion"
                           " WHERE code = 'K1'").fetchone()[0].startswith("Q")
    assert ex.conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_unknown_code_in_foreign_key_is_refused():
    conn = connect(":memory:")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO citation (code, id_source) VALUES ('C1', 'S9')")


# ------------------------------------------------------------------ order

def test_natural_key():
    codes = ["P10", "fred", "P2", "P1", "Ab", "P11"]
    assert sorted(codes, key=natural_key) == ["P1", "P2", "P10", "P11", "Ab", "fred"]


def test_lists_sort_p2_before_p10():
    ex = Executor(connect(":memory:"))
    run(ex, "\n".join(f'new source "Source {i}" repo D1' for i in range(1, 12)))
    run(ex, 'zz = new source "Saisie à la main" repo D1')
    (table,) = run(ex, "list sources")
    assert [r[0] for r in table.rows] == [f"S{i}" for i in range(1, 12)] + ["ZZ"]
    from genealocli.database import all_codes
    assert all_codes(ex.conn)[:4] == ["D1", "S1", "S2", "S3"]


# ------------------------------------------------------------------ migration

def _to_v2(v3: sqlite3.Connection, path: Path) -> dict:
    """Writes the content of a version 3 base into a version 2 base, with
    integer ids deliberately unlike the numbers of the codes."""
    ids = {}
    for table in CODED_TABLES:
        codes = [r[0] for r in v3.execute(f"SELECT code FROM {table} ORDER BY rowid")]
        ids[table] = {c: 100 + 7 * i for i, c in enumerate(reversed(codes))}
    raw = sqlite3.connect(path)
    raw.executescript(SCHEMA_V2.read_text(encoding="utf-8"))
    # the fact types and roles of the current version, with their ids
    for table in ("fact_type", "role"):
        cols = [r[1] for r in raw.execute(f"PRAGMA table_info({table})")]
        raw.execute(f"DELETE FROM {table}")
        for row in v3.execute(f"SELECT {', '.join(cols)} FROM {table}"):
            raw.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES "
                        f"({', '.join('?' * len(cols))})", tuple(row))
    raw.commit()
    raw.execute("PRAGMA foreign_keys = OFF")
    for table in _tables(v3):
        if table in REFERENCE_TABLES:
            continue
        for row in v3.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall():
            v2_cols = {r[1] for r in raw.execute(f"PRAGMA table_info({table})")}
            if not v2_cols:
                continue          # table added after version 2
            data = {k: v for k, v in zip(row.keys(), row) if k in v2_cols or k == "code"}
            if table == "source":      # the repository was a text
                data["repository"] = v3.execute("SELECT name FROM repository WHERE code = ?",
                                                (row["id_repository"],)).fetchone()[0]
            if table in CODED_TABLES:
                data[f"id_{table}"] = ids[table][data["code"]]
            for col, ref in _CODE_COLUMNS.items():
                if col in data and data[col] is not None and col != f"id_{table}":
                    data[col] = ids[ref][data[col]]
            raw.execute(f"INSERT INTO {table} ({', '.join(data)})"
                        f" VALUES ({', '.join('?' * len(data))})", tuple(data.values()))
    raw.commit()
    assert raw.execute("PRAGMA foreign_key_check").fetchall() == []
    raw.close()
    return ids


def test_version_2_base_is_migrated(tmp_path):
    v3 = _examples(Executor(connect(":memory:"))).conn
    # a version 2 base has no column for the link of a question of relationship
    v3.execute("UPDATE question SET id_relation_type = NULL")
    # nor any repository but those of its sources, numbered in their order
    v3.execute("PRAGMA foreign_keys = OFF")
    v3.execute("DELETE FROM repository WHERE code = 'D1'")
    for i in (1, 2, 3):
        v3.execute(f"UPDATE repository SET code = 'D{i}' WHERE code = 'D{i + 1}'")
        v3.execute(f"UPDATE source SET id_repository = 'D{i}' WHERE id_repository = 'D{i + 1}'")
    v3.execute("PRAGMA foreign_keys = ON")
    path = tmp_path / "base.db"
    _to_v2(v3, path)

    migrated = connect(str(path))
    assert migrated.execute("PRAGMA user_version").fetchone()[0] == 14
    assert migrated.execute("PRAGMA foreign_key_check").fetchall() == []
    assert _tables(migrated) == _tables(v3)
    for table in _tables(v3):
        # the journal is emptied by a migration; a version 2 base had no events
        if table.startswith("change_") or table == "research_event":
            assert _content(migrated, table)[1] == []
            continue
        assert _content(migrated, table) == _content(v3, table), table
    views = "SELECT name, sql FROM sqlite_master WHERE type IN ('view', 'index') ORDER BY name"
    assert migrated.execute(views).fetchall() == v3.execute(views).fetchall()

    # the old file is kept next to the base, untouched
    backup = tmp_path / "base.db.v2.bak"
    assert backup.exists()
    old = sqlite3.connect(backup)
    assert "id_source" in [r[1] for r in old.execute("PRAGMA table_info(source)")]
    old.close()

    # same answers, and the base keeps working
    ex = Executor(migrated)
    expected = Executor(v3)
    def data(executor, query):
        out = run(executor, query)[0].to_data()
        for q in out.get("questions", []):      # a version 2 base had no research log
            q.pop("journal", None)
        return out
    for query in ("see P1", "see S1", "see C1", "list evidences of P1", "list questions"):
        assert data(ex, query) == data(expected, query), query
    created = run(ex, 'new source "Après migration" repo D1')[0]
    assert created.code == run(expected, 'new source "Après migration" repo D1')[0].code


def test_second_migration_backup_does_not_overwrite(tmp_path):
    v3 = _examples(Executor(connect(":memory:"))).conn
    path = tmp_path / "base.db"
    (tmp_path / "base.db.v2.bak").write_text("older copy")
    _to_v2(v3, path)
    connect(str(path)).close()
    assert (tmp_path / "base.db.v2.bak").read_text() == "older copy"
    assert (tmp_path / "base.db.v2-1.bak").exists()


def test_failed_migration_leaves_base_unchanged(tmp_path, monkeypatch):
    v3 = _examples(Executor(connect(":memory:"))).conn
    path = tmp_path / "base.db"
    _to_v2(v3, path)
    import genealocli.database as db
    original = db._schema_statements
    monkeypatch.setattr(db, "_schema_statements", lambda: original() + ["CREATE TABLE x ("])
    with pytest.raises(sqlite3.Error):
        connect(str(path))
    raw = sqlite3.connect(path)
    assert "id_source" in [r[1] for r in raw.execute("PRAGMA table_info(source)")]
    assert raw.execute("SELECT COUNT(*) FROM source").fetchone()[0] == 3
    raw.close()

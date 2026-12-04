"""Classification of a source: `classification …` or its alias `class …`
(formerly `origin`, renamed in grammar 0.13)."""

import sqlite3

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import Executor
from genealocli.render import plain, render


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    return Executor(connect(":memory:"))


@pytest.mark.parametrize("kw", ["classification", "class", "CLASS"])
def test_parse_classification_and_alias(kw):
    (s,) = parse(f'source "Registre" {kw} derivative').statements
    assert s.classification == "derivative"


def test_classification_only_once():
    with pytest.raises(DslSyntaxError, match="duplicate 'classification'"):
        parse('source "x" classification original class derivative')


def test_former_origin_keyword_points_to_classification():
    with pytest.raises(DslSyntaxError) as exc:
        parse('source "x" origin original')
    assert "'origin' is now 'classification'" in exc.value.message
    assert "'class'" in exc.value.message


def test_classification_is_stored_and_shown(ex):
    run(ex, 'source "Registre paroissial" class original\nsource "Bible"')
    rows = ex.conn.execute("SELECT code, classification FROM source ORDER BY 1").fetchall()
    assert [tuple(r) for r in rows] == [("S1", "original"), ("S2", None)]
    (table,) = run(ex, "list sources")
    assert table.columns[3] == "classification"
    assert table.rows[0][3] == "originale" and table.rows[1][3] is None
    (sheet,) = run(ex, "show S1")
    assert sheet.classification == "original"
    assert "classification originale" in plain(render(sheet))


def test_old_base_column_is_renamed(tmp_path):
    path = tmp_path / "old.db"
    connect(str(path)).close()
    # simulate a base created before the rename (grammar 0.12)
    raw = sqlite3.connect(path)
    raw.execute("ALTER TABLE source RENAME COLUMN classification TO origin")
    raw.execute("INSERT INTO source (code, title, origin) VALUES ('S1', 'Ancienne', 'authored')")
    raw.commit()
    raw.close()
    ex = Executor(connect(str(path)))
    columns = [r[1] for r in ex.conn.execute("PRAGMA table_info(source)")]
    assert "classification" in columns and "origin" not in columns
    run(ex, 'source "Nouvelle" classification derivative')
    rows = ex.conn.execute("SELECT code, classification FROM source ORDER BY 1").fetchall()
    assert [tuple(r) for r in rows] == [("S1", "authored"), ("S2", "derivative")]
    # the CHECK constraint follows the renamed column
    with pytest.raises(sqlite3.IntegrityError):
        ex.conn.execute("INSERT INTO source (code, title, classification) VALUES ('S9', 'x', 'copy')")

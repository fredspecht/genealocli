"""Classification of a source: `classification …` or its alias `classif …`
(replaces `origin` in grammar 0.13, without backward compatibility)."""

import sqlite3

import pytest

from helpers import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import Executor


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    return Executor(connect(":memory:"))


@pytest.mark.parametrize("kw", ["classification", "classif", "CLASSIF"])
def test_parse_classification_and_alias(kw):
    (s,) = parse(f'new source "Registre" repo D1 {kw} derivative').statements
    assert s.classification == "derivative"


def test_classification_only_once():
    with pytest.raises(DslSyntaxError, match="duplicate 'classification'"):
        parse('new source "x" repo D1 classification original classif derivative')


def test_former_origin_keyword_is_a_plain_syntax_error():
    with pytest.raises(DslSyntaxError) as exc:
        parse('new source "x" repo D1 origin original')
    assert exc.value.message == ("unexpected 'origin'; expected a clause: "
                                 "type, classification, reference, repository, url")


def test_classification_is_stored_and_shown(ex):
    run(ex, 'new source "Registre paroissial" repo D1 classif original\nnew source "Bible" repo D1')
    rows = ex.conn.execute("SELECT code, classification FROM source ORDER BY 1").fetchall()
    assert [tuple(r) for r in rows] == [("S1", "original"), ("S2", None)]
    (table,) = run(ex, "list sources")
    assert table.columns[3] == "classification"
    assert table.rows[0][3] == "originale" and table.rows[1][3] is None
    (sheet,) = run(ex, "see S1")
    assert sheet.classification == "original"


def test_old_base_column_is_renamed(tmp_path):
    path = tmp_path / "old.db"
    connect(str(path)).close()
    # simulate a base created before the rename (grammar 0.12)
    raw = sqlite3.connect(path)
    raw.execute("ALTER TABLE source RENAME COLUMN classification TO origin")
    raw.execute("INSERT INTO source (code, title, origin, id_repository) VALUES ('S1', 'Ancienne', 'authored', 'D1')")
    raw.commit()
    raw.close()
    ex = Executor(connect(str(path)))
    columns = [r[1] for r in ex.conn.execute("PRAGMA table_info(source)")]
    assert "classification" in columns and "origin" not in columns
    run(ex, 'new source "Nouvelle" repo D1 classification derivative')
    rows = ex.conn.execute("SELECT code, classification FROM source ORDER BY 1").fetchall()
    assert [tuple(r) for r in rows] == [("S1", "authored"), ("S2", "derivative")]
    # the CHECK constraint follows the renamed column
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        ex.conn.execute("INSERT INTO source (code, title, id_repository, classification)"
                        " VALUES ('S9', 'x', 'D1', 'copy')")


def test_former_class_alias_is_a_plain_syntax_error():
    with pytest.raises(DslSyntaxError) as exc:
        parse('new source "x" repo D1 class original')
    assert exc.value.message == ("unexpected 'class'; expected a clause: "
                                 "type, classification, reference, repository, url")

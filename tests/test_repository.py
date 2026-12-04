"""Repository of a source: `repository "…"` or its alias `repo "…"`."""

import sqlite3

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import Executor
from genealocli.render import plain, render

AD67 = "Archives départementales du Bas-Rhin"


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    return Executor(connect(":memory:"))


@pytest.mark.parametrize("kw", ["repository", "repo", "REPO"])
def test_parse_repository_and_alias(kw):
    (s,) = parse(f'source "Registre" {kw} "{AD67}" reference "3 E 543/2"').statements
    assert s.repository == AD67 and s.reference == "3 E 543/2"


def test_repository_only_once():
    with pytest.raises(DslSyntaxError, match="duplicate"):
        parse('source "x" repository "a" repo "b"')


def test_repository_is_stored_and_shown(ex):
    run(ex, f'source "Registre paroissial" classif original repo "{AD67}"\nsource "Bible"')
    rows = ex.conn.execute("SELECT code, repository FROM source ORDER BY 1").fetchall()
    assert [tuple(r) for r in rows] == [("S1", AD67), ("S2", None)]
    (table,) = run(ex, "list sources")
    assert table.columns[-1] == "dépôt"
    assert table.rows[0][-1] == AD67 and table.rows[1][-1] is None
    (sheet,) = run(ex, "show S1")
    assert sheet.repository == AD67
    assert f"dépôt {AD67}" in plain(render(sheet))


def test_old_base_gets_the_column(tmp_path):
    path = tmp_path / "old.db"
    conn = connect(str(path))
    conn.execute("INSERT INTO source (code, title) VALUES ('S1', 'Ancienne')")
    conn.close()
    # simulate a base created before the column existed
    raw = sqlite3.connect(path)
    raw.execute("ALTER TABLE source DROP COLUMN repository")
    raw.commit()
    raw.close()
    ex = Executor(connect(str(path)))
    run(ex, f'source "Nouvelle" repository "{AD67}"')
    rows = ex.conn.execute("SELECT code, repository FROM source ORDER BY 1").fetchall()
    assert [tuple(r) for r in rows] == [("S1", None), ("S2", AD67)]


def test_repository_is_highlighted_as_keyword():
    from pygments.token import Keyword
    from genealocli.highlight import GenealogyDslLexer
    toks = [(t, v) for t, v in GenealogyDslLexer().get_tokens('source "x" repo "y" repository "z"')]
    assert (Keyword, "repo") in toks and (Keyword, "repository") in toks

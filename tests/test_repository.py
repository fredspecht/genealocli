"""Repositories (grammar 0.38, schema 14): objects of their own (D1…), each
shared by the sources it keeps."""

import sqlite3

import pytest

from genealocli.assist import code_search, complete, find_search, signature
from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import Executor
from genealocli.results import DslError

AD67 = "Archives départementales du Bas-Rhin"
BASE = f"""\
@ad = new repository "{AD67}" address "6 rue Philippe Dollinger" url "https://archives.bas-rhin.fr"
new repo "Mairie de Barr"
new source "Registre d'Ittenheim" repository @ad ref "3 E 215/4"
new source "Registre de Barr" repo D1
new source "Bible" repo D2
"""


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    ex = Executor(connect(":memory:"))
    run(ex, BASE)
    return ex


@pytest.mark.parametrize("kw", ["repository", "repo", "REPO"])
def test_parse(kw):
    d, s = parse(f'@ad = new {kw} "AD67" address "a" url "u"\nnew source "x" {kw} d1').statements
    assert (d.code, d.name, d.address, d.url) == ("@ad", "AD67", "a", "u")
    assert s.repository == "D1"


@pytest.mark.parametrize("text, words", [
    ('new source "x" repository "AD67"', "expected a repository code"),
    ('new source "x"', "a source needs a 'repository'"),
    ('new source "x" ref "y":\n    new citation', "a source needs a 'repository'"),
    ('new source "x" repository D1 repo D2', "duplicate"),
    ('new repository', "a name"),
    ('new repository "x" type "y"', "a clause: address, url"),
])
def test_syntax_errors(text, words):
    with pytest.raises(DslSyntaxError, match=words):
        parse(text)


def test_sources_share_a_repository(ex):
    assert [tuple(r) for r in ex.conn.execute("SELECT code, id_repository FROM source ORDER BY 1")] == [
        ("S1", "D1"), ("S2", "D1"), ("S3", "D2")]
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        ex.conn.execute("INSERT INTO source (code, title) VALUES ('S9', 'x')")
    (t,) = run(ex, "list repositories")
    assert [(r[0], r[1], r[4]) for r in t.rows] == [("D1", AD67, 2), ("D2", "Mairie de Barr", 1)]
    (t,) = run(ex, "list sources")
    assert [r[4] for r in t.rows] == [f"D1 {AD67}", f"D1 {AD67}", "D2 Mairie de Barr"]
    (t,) = run(ex, "list sources of @ad")
    assert t.title == "Sources de D1" and [r[0] for r in t.rows] == ["S1", "S2"]
    (d,) = run(ex, "see d1")
    data = d.to_data()
    assert data["result"] == "repository" and data["address"] == "6 rue Philippe Dollinger"
    assert [(s["code"], s["reference"]) for s in data["sources"]] == [("S1", "3 E 215/4"), ("S2", None)]
    (s,) = run(ex, "see S1")
    assert s.to_data()["repository"] == {"code": "D1", "name": AD67}


@pytest.mark.parametrize("text, words", [
    (f'new repo "archives  DÉPARTEMENTALES du bas-rhin"', "repository D1 already has the name"),
    ('new repo " "', "needs a name"),
    ('new source "x" repo D9', "unknown code D9"),
    ('new source "x" repo S1', "S1 is a source, expected a repository"),
    ('list sources of S1', "expected a repository"),
])
def test_errors(ex, text, words):
    with pytest.raises(DslError, match=words):
        run(ex, text)


def test_undo(ex):
    # one input: the repository and its source go and come back together
    assert ex.conn.execute("SELECT count(*) FROM repository").fetchone()[0] == 2
    (u,) = run(ex, "undo")
    assert u.removed[:2] == ["D1", "D2"]
    assert ex.conn.execute("SELECT count(*) FROM repository").fetchone()[0] == 0
    run(ex, "redo")
    assert ex.conn.execute("SELECT id_repository FROM source WHERE code = 'S1'").fetchone()[0] == "D1"


def test_search_and_completion(ex):
    def texts(res):
        return [i["text"] for i in res["items"]]
    for text in ('new source "x" repo barr', 'new source "x" repo "mairie', "list sources of mairie"):
        assert texts(code_search(text, len(text), ex.conn)) == ["D2"], text
    text = 'new source "x" repo '
    assert texts(complete(text, len(text), ex.conn)) == ["D1", "D2"]
    items = find_search("find bas-rhin", 13, ex.conn)["items"]
    assert [(i["text"], i["group"], i["command"]) for i in items] == [
        ("D1", "Dépôts", "see D1"), ("S1", "Sources", "see S1"), ("S2", "Sources", "see S2")]


def test_completion_before_the_repository_is_written(ex):
    """The missing clause does not stop the completion of the others."""
    text = 'new source "x" '
    texts = [i["text"] for i in complete(text, len(text), ex.conn)["items"]]
    assert {"repository", "type", "url"} <= set(texts) and "S1" not in texts


def test_signature():
    assert signature('new repo "x" ')["topic"] == "repository"
    # a clause of the source on its own line, not another statement
    assert signature('new source "x"\n    repo D1 ')["topic"] == "source"


OLD_TEXTS = [("S1", AD67), ("S2", "Mairie de Barr"), ("S3", "archives départementales  du Bas-Rhin "),
             ("S4", None), ("S5", "  "), ("S10", "Mairie de Barr")]


def _schema_13(path, texts=OLD_TEXTS):
    """A base as version 13 left it: the repository is a text of the source."""
    connect(str(path)).close()
    conn = sqlite3.connect(path, isolation_level=None)      # without the triggers of the journal
    conn.execute("DROP TABLE repository")
    conn.execute("ALTER TABLE source DROP COLUMN id_repository")
    conn.execute("ALTER TABLE source ADD COLUMN repository TEXT")
    for code, text in texts:
        conn.execute("INSERT INTO source (code, title, repository) VALUES (?,?,?)", (code, "x", text))
    conn.execute("PRAGMA user_version = 13")
    conn.close()


def test_schema_13_base_is_upgraded(tmp_path):
    path = tmp_path / "base.db"
    _schema_13(path)
    conn = connect(str(path))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 14
    assert "repository" not in [r[1] for r in conn.execute("PRAGMA table_info(source)")]
    assert [tuple(r) for r in conn.execute("SELECT code, name FROM repository ORDER BY code")] == [
        ("D1", AD67), ("D2", "Mairie de Barr"), ("D3", "Dépôt à préciser")]
    assert {r[0]: r[1] for r in conn.execute("SELECT code, id_repository FROM source")} == {
        "S1": "D1", "S2": "D2", "S3": "D1", "S4": "D3", "S5": "D3", "S10": "D2"}
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM repository WHERE code = 'D1'")
    # the citations still refer to the table rebuilt
    conn.execute("INSERT INTO citation (code, id_source) VALUES ('C1', 'S1')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM source WHERE code = 'S1'")
    ex = Executor(conn)
    run(ex, 'new source "Nouvelle" repo D2')
    run(ex, "undo")
    run(ex, "redo")
    conn.close()
    # the texts are kept in a copy, and a second opening changes nothing
    old = sqlite3.connect(f"{path}.v13.bak")
    assert old.execute("SELECT count(repository) FROM source").fetchone()[0] == 5
    old.close()
    assert connect(str(path)).execute("SELECT count(*) FROM repository").fetchone()[0] == 3
    assert len(list(tmp_path.glob("*.bak"))) == 1


def test_no_copy_without_sources(tmp_path):
    _schema_13(tmp_path / "base.db", [])
    connect(str(tmp_path / "base.db")).close()
    assert list(tmp_path.glob("*.bak")) == []


def test_version_2_base_keeps_its_repositories(tmp_path):
    from pathlib import Path
    path = tmp_path / "base.db"
    raw = sqlite3.connect(path)
    raw.executescript((Path(__file__).parent / "data" / "schema_v2.sql").read_text(encoding="utf-8"))
    for i in (1, 2):
        raw.execute("INSERT INTO source (id_source, code, title, repository) VALUES (?,?,?,?)",
                    (i + 10, f"S{i}", "x", "AD67"))
    raw.commit()
    raw.close()
    conn = connect(str(path))
    assert [tuple(r) for r in conn.execute("SELECT code, id_repository FROM source")] == [
        ("S1", "D1"), ("S2", "D1")]
    assert [r[1] for r in conn.execute("PRAGMA table_info(source)")] == [
        r[1] for r in connect(":memory:").execute("PRAGMA table_info(source)")]

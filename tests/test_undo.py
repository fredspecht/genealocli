"""undo / redo: the journal of the changes (grammar 0.28, schema 10)."""

import sqlite3
from pathlib import Path

import pytest

from genealocli.database import SCHEMA_VERSION
from helpers import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import DslError, Executor
from genealocli.web.server import Console

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"

BLOCK = """\
new source "Registre de Barr" repo D1 type "parish register" classification original:
    new citation locator "f° 3":
        mentions @jean, @pierre
        @jean:
            born on 12/03/1850 at "Barr" primary direct
                @pierre as Father
            named given "Jean", family "Muller" primary direct
"""


def run(ex, text):
    return list(ex.run(text))


def dump(conn):
    """Every row of every data table, with its rowid (the journal apart)."""
    out = {}
    for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'"
                             " AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'change_%'"):
        out[t] = sorted(map(tuple, conn.execute(f"SELECT rowid, * FROM {t}")), key=repr)
    return out


def undo(ex):
    (r,) = ex.run("undo")
    return r


def redo(ex):
    (r,) = ex.run("redo")
    return r


@pytest.fixture
def ex():
    return Executor(connect(":memory:"))


def test_undo_and_redo_parse_alone():
    assert type(parse("undo").statements[0]).__name__ == "Undo"
    assert type(parse("REDO").statements[0]).__name__ == "Redo"
    for text in ("undo\nlist sources", "list sources\nredo", "undo P1", "@x = undo"):
        with pytest.raises(DslSyntaxError):
            parse(text)


def test_a_block_is_undone_at_once_with_what_it_created(ex):
    before = dump(ex.conn)
    run(ex, BLOCK)
    run(ex, "new person from @jean proved")     # default questions, conclusions...
    after = dump(ex.conn)
    r = undo(ex)
    assert r.action == "undo" and r.input == "new person from @jean proved"
    assert r.removed[0] == "P1" and all(c[0] in "PQK" for c in r.removed)
    r = undo(ex)
    assert r.removed[:3] == ["S1", "C1", "M1"]
    assert dump(ex.conn) == before
    assert undo(ex).change_set is None              # nothing left
    redo(ex)
    r = redo(ex)
    assert r.restored[0] == "P1"
    assert dump(ex.conn) == after
    assert redo(ex).change_set is None


def test_queries_are_not_undone(ex):
    run(ex, 'new source "A" repo D1')
    run(ex, 'new source "B" repo D1')
    run(ex, "list sources")
    run(ex, "see S1")
    assert ex.last_change_set is None
    assert undo(ex).removed == ["S2"]
    assert [r[0] for r in ex.conn.execute("SELECT code FROM source")] == ["S1"]


def test_the_part_written_before_an_error_is_undone(ex):
    before = dump(ex.conn)
    with pytest.raises(DslError):
        run(ex, 'new source "A" repo D1\nnew person\nsee Z9')
    assert ex.last_change_set is not None
    r = undo(ex)
    assert r.removed[0] == "S1" and "P1" in r.removed
    assert dump(ex.conn) == before


def test_a_new_input_empties_the_redo_stack_and_codes_are_given_again(ex):
    run(ex, "new person")
    undo(ex)
    (created, *_) = run(ex, "new person")
    assert created.code == "P1"
    assert redo(ex).change_set is None


def test_status_change_and_default_questions_are_undone(ex):
    run(ex, BLOCK)
    run(ex, "new person from @jean proved")
    before = dump(ex.conn)
    run(ex, "set default questions Name")
    run(ex, "@p2 = new person")
    run(ex, "identify @pierre as @p2 proposed possible")
    run(ex, "reject @pierre as @p2")
    r = undo(ex)                                  # reject
    assert r.removed == [] and r.restored == [] and r.modified == ["M2", "P2"]
    for _ in range(3):                            # identify, person, set
        undo(ex)
    assert dump(ex.conn) == before


def test_local_names_of_undone_objects_are_forgotten(ex):
    run(ex, '@a = new source "A" repo D1')
    run(ex, '@b = new source "B" repo D1')
    undo(ex)
    assert ex.names == {"@a": "S1"}


def test_the_journal_survives_a_restart(tmp_path):
    path = str(tmp_path / "base.db")
    run(Executor(connect(path)), BLOCK)
    ex = Executor(connect(path))
    assert undo(ex).removed[0] == "S1"
    assert ex.conn.execute("SELECT count(*) FROM source").fetchone()[0] == 0
    ex = Executor(connect(path))
    assert redo(ex).restored[0] == "S1"


def test_a_new_schema_empties_the_journal(tmp_path):
    path = str(tmp_path / "base.db")
    run(Executor(connect(path)), BLOCK)
    raw = sqlite3.connect(path)
    raw.execute(f"PRAGMA user_version = {SCHEMA_VERSION - 1}")
    raw.commit()
    raw.close()
    ex = Executor(connect(path))
    assert ex.conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert ex.conn.execute("SELECT count(*) FROM change_set").fetchone()[0] == 0
    assert undo(ex).change_set is None
    assert ex.conn.execute("SELECT count(*) FROM source").fetchone()[0] == 1


def test_the_triggers_are_not_stored_in_the_file(tmp_path):
    path = str(tmp_path / "base.db")
    connect(path).close()
    raw = sqlite3.connect(path)
    assert raw.execute("SELECT count(*) FROM sqlite_master WHERE type = 'trigger'").fetchone()[0] == 0
    raw.execute("INSERT INTO place (code, label) VALUES ('L1', 'Barr')")   # another tool
    raw.commit()
    assert raw.execute("SELECT count(*) FROM change_log").fetchone()[0] == 0


def test_every_example_is_undone_and_redone_exactly(ex):
    """Each top-level statement of the examples is one input: undo them all,
    then redo them all, comparing the whole base at every step."""
    snaps = [dump(ex.conn)]
    for f in sorted(EXAMPLES.glob("*.gen")):
        chunks, cur = [], []
        for line in f.read_text(encoding="utf-8").splitlines():
            if line and not line[0].isspace() and cur:
                chunks.append("\n".join(cur))
                cur = []
            if line.strip():
                cur.append(line)
        chunks.append("\n".join(cur))
        for chunk in chunks:
            try:
                run(ex, chunk)
            except DslError:
                pass
            if ex.last_change_set:
                snaps.append(dump(ex.conn))
    assert len(snaps) > 50
    for i in range(len(snaps) - 1, 0, -1):
        undo(ex)
        assert dump(ex.conn) == snaps[i - 1], i
    for i in range(1, len(snaps)):
        redo(ex)
        assert dump(ex.conn) == snaps[i], i


def test_web_console_gives_the_change_set_and_the_coloured_input(tmp_path):
    c = Console(connect(":memory:", check_same_thread=False), ":memory:",
                history_file=tmp_path / "history")
    out = c.run('new source "A" repo D1')
    assert out["change_set"] == 1
    assert "change_set" not in c.run("list sources")
    (r,) = c.run("undo")["results"]
    assert r["result"] == "undone" and r["change_set"] == 1 and r["removed"] == ["S1"]
    assert r["tokens"][0] == ["keyword", "new"]
    assert r["entered_at"].count("/") == 2 and " à " in r["entered_at"]
    assert "change_set" not in c.run("undo")     # nothing to undo

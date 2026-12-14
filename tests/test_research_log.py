"""Research log: searches, notes, state of the questions, events (grammar 0.31)."""

import sqlite3

import pytest

from genealocli import research_log
from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, Log, QuestionState, Search, parse
from genealocli.executor import Executor
from genealocli.queries import person_dossier, question_journal, question_sheet, source_sheet
from genealocli.results import DslError

from test_hypotheses import BASE, run

SOURCES = """\
@sep = new source "Sépultures d'Ittenheim 1796-1811" repo "AD67" ref "3 E 215/5"
@td = new source "Tables décennales" repo "AD67"
@bmb = new source "Registres de Strasbourg" repo "AM Strasbourg"
"""
# S1 Registre (C1, C2), S2 sépultures, S3 tables, S4 Strasbourg; P1 Jean: Q1..Q5


@pytest.fixture(autouse=True)
def day():
    research_log.FIXED_DAY = "2026-12-05"
    yield
    research_log.FIXED_DAY = None


def make():
    ex = Executor(connect(":memory:"))
    run(ex, BASE + SOURCES)
    return ex.conn, ex


def test_parse():
    s = parse('from Q3:\n    new search in S2 locator "1796-1811" for H1\n'
              '    new search in S3 dated 07/12/2026 nothing note "Complet."\n    new note "réflexion"\n'
              '@r = new search in "Courriel" for Q3, Q4 pending\ncomplete search R1 found C1, C2\n'
              'new note for Q3 "x" dated 06/12/2026\nclose question Q2 because "y"\nsuspend question Q3 because "z"')
    a, b, c = s.statements[0].items
    assert a == Search(2, None, "S2", None, ("H1",), "1796-1811")
    assert (b.result, b.dated.day, b.note) == ("nothing", 7, "Complet.")
    assert isinstance(c, Log) and c.question is None and c.text == "réflexion"
    r, f, lg, cl, su = s.statements[1:]
    assert (r.code, r.label, r.for_, r.result) == ("@r", "Courriel", ("Q3", "Q4"), "pending")
    assert (f.target, f.result, f.found) == ("R1", "found", ("C1", "C2"))
    assert lg.question == "Q3" and lg.dated.month == 12
    assert cl == QuestionState(8, "close", "Q2", "y") and su.verb == "suspend"


@pytest.mark.parametrize("text, words", [
    ('new search in S2 for Q3 dated 05/12/2026', "has no date yet"),
    ('new search in S2 for Q3 nothing found', "one result"),
    ('suspend question Q3', "suspend needs a 'because'"),
    ('new note "x"', "a note needs its question"),
    ('new search in for Q3', "a source code or a string"),
])
def test_syntax_errors(text, words):
    with pytest.raises(DslSyntaxError) as exc:
        parse(text)
    assert words in str(exc.value)


def test_search_to_do_then_done():
    conn, ex = make()
    run(ex, 'new hypothesis for Q3 on between 1796 and 1811 because "x"')
    (res,) = run(ex, 'from Q3:\n    new search in S2 locator "1796-1811" for H1')
    assert (res.kind, res.code) == ("search", "R1")
    assert res.inherited.startswith("à faire · S2 Sépultures d'Ittenheim 1796-1811 (1796-1811)")
    assert "pour Q3 Décès de Jean Specht, H1" in res.inherited
    assert tuple(conn.execute("SELECT result, done_on FROM research").fetchone()) == (None, None)
    with pytest.raises(DslError, match="give the result of R1"):
        run(ex, "complete search R1")
    (ch,) = run(ex, 'complete search R1 dated 09/12/2026 nothing note "Aucune sépulture."')
    assert "search R1 is now done: found nothing" in ch.message
    assert tuple(conn.execute("SELECT result, done_on, description FROM research").fetchone()) == \
        ("nothing", "2026-12-09", "Aucune sépulture.")
    with pytest.raises(DslError, match=r"already done \(néant, 09/12/2026\)"):
        run(ex, "complete search R1 found")


def test_search_found_pending_and_checks():
    conn, ex = make()
    (r,) = run(ex, 'new search in S1 for Q3 found C2')
    assert conn.execute("SELECT done_on FROM research").fetchone()[0] == "2026-12-05"   # today
    assert conn.execute("SELECT id_citation FROM research_citation").fetchone()[0] == "C2"
    with pytest.raises(DslError, match="belongs to source S1, not to S2"):
        run(ex, 'new search in S2 for Q3 found C1')
    with pytest.raises(DslError, match="is made for a question"):
        run(ex, 'new search in S2 nothing')
    with pytest.raises(DslError, match="P1 is a person, expected a question or hypothesis"):
        run(ex, 'new search in S2 for P1')
    with pytest.raises(DslError, match="full date"):
        run(ex, 'new search in S2 for Q3 dated 12/2026 nothing')
    run(ex, 'new search in "Courriel aux AD67" for Q3 pending')
    run(ex, 'complete search R2 found')
    assert conn.execute("SELECT result FROM research WHERE code = 'R2'").fetchone()[0] == "found"


def test_log_and_note_code():
    conn, ex = make()
    (n,) = run(ex, 'from Q3:\n    new note "Veuve en 1811 : borne haute." dated 07/12/2026')
    assert (n.kind, n.code) == ("note", "N1") and n.inherited == "note · Q3 Décès de Jean Specht"
    (s,) = run(ex, "show note N1")
    assert s.code == "Q3"


def test_state_of_a_question():
    conn, ex = make()
    st = lambda q: question_journal(conn, q)["state"]   # noqa: E731
    assert st("Q3")["state"] == "open"
    run(ex, 'new conclusion for Q2 retained probable on 1755 supported by @bap')
    assert st("Q2")["label"] == "résolue" and st("Q2")["state"] == "resolved"
    run(ex, 'new search in S3 for Q2')                       # something left to do
    assert st("Q2")["state"] == "open" and st("Q2")["todo"] == 1
    with pytest.raises(DslError, match="no retained conclusion"):
        run(ex, 'close question Q3')
    run(ex, 'close question Q2 because "Baptême explicite."')
    assert st("Q2") == {"state": "closed", "label": "résolue", "reason": "Baptême explicite.",
                        "date": "05/12/2026", "todo": 1, "pending": 0}
    run(ex, 'suspend question Q3 because "Registres non numérisés."')
    assert st("Q3")["label"] == "en sommeil"
    run(ex, 'reopen question Q3')
    assert st("Q3")["state"] == "open"
    with pytest.raises(DslError, match="not closed nor suspended"):
        run(ex, 'reopen question Q3')


def test_events_and_journal_order():
    conn, ex = make()
    research_log.FIXED_DAY = "2026-12-06"
    run(ex, 'from Q3:\n    @k = new conclusion proposed possible on 1799 supported by @res')
    run(ex, 'new hypothesis for Q3 on 1800 because "x"')
    research_log.FIXED_DAY = "2026-12-07"
    run(ex, 'reject conclusion @k')
    run(ex, 'new search in S3 for Q3 dated 06/12/2026 nothing')
    run(ex, 'abandon hypothesis H1 refuted by R1 because "Rien en 1800."')
    run(ex, 'new search in S2 for Q3')
    j = question_journal(conn, "Q3")
    k = ex.names["@k"]
    assert [s["code"] for s in j["todo"]] == ["R2"]
    got = [(e["date"], e["type"], e.get("kind"), e["code"]) for e in j["entries"]]
    assert got == [
        ("07/12/2026", "event", "abandoned", "H1"),
        ("07/12/2026", "event", "rejected", k),
        ("06/12/2026", "search", None, "R1"),
        ("06/12/2026", "event", "open", "H1"),
        ("06/12/2026", "event", "proposed", k),
        ("05/12/2026", "event", "created", None),
    ]
    abandoned = j["entries"][0]
    assert abandoned["detail"] == "Rien en 1800." and abandoned["refuted_by"] == ["R1"]


def test_undo_does_not_write_events():
    conn, ex = make()
    run(ex, 'from Q3:\n    @k = new conclusion proposed possible on 1799 supported by @res')
    count = lambda: conn.execute("SELECT COUNT(*) FROM research_event").fetchone()[0]  # noqa: E731
    before = count()
    run(ex, 'reject conclusion @k')
    assert count() == before + 1
    run(ex, "undo")
    assert count() == before
    assert conn.execute("SELECT status FROM conclusion").fetchone()[0] == "proposed"
    run(ex, "redo")
    assert count() == before + 1


def test_refuted_by_a_negative_search_only():
    conn, ex = make()
    run(ex, 'new hypothesis for Q3 on 1800 because "x"\nnew hypothesis for Q3 on 1801 because "y"\n'
            'new search in S3 for Q3 found\nnew search in S2 for Q3')
    with pytest.raises(DslError, match="« trouvé »: only a search that found nothing"):
        run(ex, 'abandon hypothesis H1 refuted by R1')
    with pytest.raises(DslError, match="« à faire »"):
        run(ex, 'abandon hypothesis H1 refuted by R2')
    run(ex, 'complete search R2 nothing')
    run(ex, 'abandon hypothesis H1 refuted by R2, @res')
    d = person_dossier(conn, "P1", "P1")
    h1 = next(h for q in d.questions for h in q["hypotheses"] if h["code"] == "H1")
    assert [(e["code"], e.get("search", False)) for e in h1["refuted_by"]] == \
        [(conn.execute("SELECT id_evidence FROM hypothesis_evidence").fetchone()[0], False),
         ("R2", True)]
    # the search does not join the flow of show Q
    assert "R2" not in [e["code"] for e in question_sheet(conn, "Q3", "Q3").evidences]


def test_lists_and_show_source():
    conn, ex = make()
    run(ex, 'new search in S4 for Q3\nnew search in S2 for Q3\nnew search in S3 for Q3 dated 07/12/2026 nothing\n'
            'new search in "Mairie" for Q4 pending')
    (t,) = run(ex, "list todo")
    assert [(r[0], r[1], r[2]) for r in t.rows] == [
        ("AD67", "R2", "à faire"), ("AM Strasbourg", "R1", "à faire"),
        ("(sans dépôt)", "R4", "en attente depuis le 05/12/2026")]
    (t,) = run(ex, "list todo of S2")
    assert [r[1] for r in t.rows] == ["R2"]
    (t,) = run(ex, "list searches of P1")
    assert [r[0] for r in t.rows] == ["R1", "R2", "R3", "R4"]     # to do, then newest first
    assert t.rows[2][1:3] == ("07/12/2026", "néant")
    (t,) = run(ex, "list searches of Q4")
    assert [r[0] for r in t.rows] == ["R4"]
    s = source_sheet(conn, "S3", "S3")
    assert [(x["code"], x["result"], x["question_labels"][0]["code"]) for x in s.searches] == \
        [("R3", "nothing", "Q3")]


def test_show_p_journal_and_show_r():
    conn, ex = make()
    run(ex, 'new search in S2 for Q3\nnew note for Q3 "x"')
    q3 = next(q for q in person_dossier(conn, "P1", "P1").questions if q["code"] == "Q3")
    assert [s["code"] for s in q3["journal"]["todo"]] == ["R1"]
    assert [e["type"] for e in q3["journal"]["entries"]] == ["note", "event"]
    (s,) = run(ex, "show search R1")
    assert s.code == "Q3" and s.journal["state"]["todo"] == 1


def test_schema_11_base_is_upgraded(tmp_path):
    """The `check "…"` of an hypothesis becomes a search to do."""
    path = str(tmp_path / "base.db")
    ex = Executor(connect(path))
    run(ex, BASE + 'new hypothesis for Q3 on 1800 because "x"')
    raw = ex.conn
    for table in ("hypothesis_research", "research_citation", "research_hypothesis",
                  "research_question", "research_note", "research_event", "research"):
        raw.execute(f"DROP TABLE {table}")
    raw.execute("ALTER TABLE hypothesis ADD COLUMN next_step TEXT")
    raw.execute("UPDATE hypothesis SET next_step = 'Sépultures 1796-1811'")
    raw.execute("PRAGMA user_version = 11")
    raw.close()
    conn = connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 12
    assert "next_step" not in [r[1] for r in conn.execute("PRAGMA table_info(hypothesis)")]
    assert tuple(conn.execute("SELECT code, label, result FROM research").fetchone()) == \
        ("R1", "Sépultures 1796-1811", None)
    assert tuple(conn.execute("SELECT * FROM research_hypothesis").fetchone()) == ("R1", "H1")
    assert tuple(conn.execute("SELECT * FROM research_question").fetchone()) == ("R1", "Q3")
    assert "state" in [r[1] for r in conn.execute("PRAGMA table_info(question)")]
    run(Executor(conn), 'complete search R1 nothing')

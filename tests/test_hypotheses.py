"""Research hypotheses: answers that no evidence supports (grammar 0.30)."""

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, HypothesisChange, Hypothesize, parse
from genealocli.executor import Executor
from genealocli.queries import person_dossier, question_sheet
from genealocli.results import DslError

BASE = """\
@itt = new place "Ittenheim" type municipality
new source "Registre":
    new citation locator "baptême":
        mentions @jean, @michel
        @jean:
            @bap = baptized on 12/03/1755 at "Ittenheim" primary direct
            named given "Jean", family "Specht" primary direct
        @michel:
            named given "Michel", family "Specht" primary direct
    new citation locator "parrain":
        mentions @jean2
        @jean2:
            @res = lived at "Ittenheim" on 02/03/1796 primary direct
@p = new person from @jean proved
@m = new person from @michel proved
identify mention @jean2 as @p retained probable
"""
# P1 Jean: Q1 Name, Q2 Birth, Q3 Death, Q4 Father, Q5 Mother; P2 Michel: Q6..Q10


def run(ex, text):
    return list(ex.run(text))


def make():
    ex = Executor(connect(":memory:"))
    run(ex, BASE)
    return ex.conn, ex


def test_parse_hypothesize_in_and_out_of_a_block():
    s = parse('from Q3:\n    new hypothesis on between 1796 and 1811 at L1 because "x"\n'
              'new hypothesis for Q4 P2 as Father of P1 because "z"')
    h = s.statements[0].items[0]
    assert isinstance(h, Hypothesize) and h.question is None and h.because == "x"
    assert s.statements[1].question == "Q4" and s.statements[1].relations[0].relation == "Father"


@pytest.mark.parametrize("text, words", [
    ('new hypothesis for Q3 on 1800', "needs a 'because'"),
    ('new hypothesis for Q3 on 1800 supported by E1 because "x"', "has no evidence"),
    ('new hypothesis for Q3 probable because "x"', "no status nor confidence"),
    ('from Q3:\n    new hypothesis retained because "x"', "no status nor confidence"),
    ('confirm hypothesis H1 supported by E1', "status or a confidence"),
    ('confirm hypothesis H1 probable', "confirm needs a 'supported by'"),
    # grammar 0.31: where to look is a search to do, `check` is no keyword
    ('new hypothesis for Q3 on 1800 because "x" check "y"', "unexpected 'check'"),
])
def test_syntax_errors(text, words):
    with pytest.raises(DslSyntaxError) as exc:
        parse(text)
    assert words in str(exc.value)


def test_abandon_and_reopen_parse():
    a, r = parse('abandon hypothesis H2 refuted by E3, E4 because "vivant"\nreopen hypothesis H2').statements
    assert a == HypothesisChange(1, "abandon", "H2", ("E3", "E4"), "vivant")
    assert r == HypothesisChange(2, "reopen", "H2")


def test_hypothesis_is_not_a_conclusion():
    conn, ex = make()
    before = conn.execute("SELECT COUNT(*) FROM conclusion").fetchone()[0]
    (res,) = run(ex, 'from Q3:\n    @h = new hypothesis on between 1796 and 1811 at @itt '
                     'because "Dernier acte en 1796."')
    assert (res.kind, res.code) == ("hypothesis", "H1")
    assert "Q3 Décès de Jean Specht : entre 1796 et 1811, Ittenheim — sans preuve" in res.inherited
    assert conn.execute("SELECT COUNT(*) FROM conclusion").fetchone()[0] == before
    row = conn.execute("SELECT status, justification, id_place FROM hypothesis").fetchone()
    assert tuple(row) == ("open", "Dernier acte en 1796.", "L1")
    # the persons of the question take its principal role
    assert [tuple(r) for r in conn.execute(
        "SELECT hp.id_person, r.label FROM hypothesis_participant hp JOIN role r USING (id_role)")] \
        == [("P1", "Deceased")]
    assert conn.execute("SELECT COUNT(*) FROM genealogical_date WHERE id_hypothesis = 'H1'"
                        ).fetchone()[0] == 1


def test_link_only_on_a_relationship_question():
    conn, ex = make()
    run(ex, 'new hypothesis for Q4 P2 as Father of P1 because "Seul Specht marié."')
    assert conn.execute("SELECT COUNT(*) FROM hypothesis_relation").fetchone()[0] == 1
    with pytest.raises(DslError, match="type Relationship"):
        run(ex, 'new hypothesis for Q3 P2 as Father of P1 because "x"')


def test_confirm_creates_a_conclusion_and_reports_the_gap():
    conn, ex = make()
    run(ex, 'from Q3:\n    new hypothesis on about 1800 at @itt because "x"')
    (k,) = run(ex, 'confirm hypothesis H1 retained probable on 1803 supported by @res')
    assert k.kind == "conclusion"
    assert k.links[0] == "confirme l'hypothèse H1"
    assert "l'hypothèse disait « vers 1800, Ittenheim »" in k.links[1]
    assert tuple(conn.execute("SELECT status, id_conclusion FROM hypothesis").fetchone()) \
        == ("confirmed", k.code)
    assert conn.execute("SELECT id_question, status FROM conclusion WHERE code = ?",
                        (k.code,)).fetchone()[0] == "Q3"
    with pytest.raises(DslError, match="already confirmed"):
        run(ex, 'confirm hypothesis H1 proposed possible supported by @res')
    with pytest.raises(DslError, match="is confirmed"):
        run(ex, 'reopen hypothesis H1')


def test_confirm_is_atomic():
    conn, ex = make()
    run(ex, 'from Q2:\n    new hypothesis on about 03/1755 because "x"\n'
            '    new conclusion retained proved on 11/03/1755 supported by @bap')
    with pytest.raises(DslError, match="already has a retained conclusion"):
        run(ex, 'confirm hypothesis H1 retained proved supported by @bap')
    assert conn.execute("SELECT status FROM hypothesis").fetchone()[0] == "open"


def test_abandon_reopen():
    conn, ex = make()
    run(ex, 'from Q3:\n    new hypothesis on before 1796 because "Absent des actes."')
    (res,) = run(ex, 'abandon hypothesis H1 refuted by @res because "Vivant en 1796."')
    assert "abandoned, refuted by" in res.message
    assert tuple(conn.execute("SELECT status, abandon_reason FROM hypothesis").fetchone()) \
        == ("abandoned", "Vivant en 1796.")
    with pytest.raises(DslError, match="already abandoned"):
        run(ex, 'abandon hypothesis H1')
    with pytest.raises(DslError, match="abandoned; first write: reopen hypothesis H1"):
        run(ex, 'confirm hypothesis H1 proposed possible supported by @res')
    run(ex, 'reopen hypothesis H1')
    assert conn.execute("SELECT status FROM hypothesis").fetchone()[0] == "open"
    assert conn.execute("SELECT COUNT(*) FROM hypothesis_evidence").fetchone()[0] == 0


def test_show_p_and_show_q():
    conn, ex = make()
    run(ex, 'from Q3:\n    new hypothesis on about 1800 because "x"\n'
            '    new hypothesis on before 1796 because "y"\n'
            '    new search in "registres" for H1')
    run(ex, 'abandon hypothesis H2 refuted by @res')
    d = person_dossier(conn, "P1", "P1")
    q3 = next(q for q in d.questions if q["code"] == "Q3")
    assert [(h["code"], h["status"]) for h in q3["hypotheses"]] == [("H1", "open"), ("H2", "abandoned")]
    assert [x["code"] for x in q3["hypotheses"][0]["searches"]] == ["R1"]
    assert q3["hypotheses"][1]["refuted_by"][0]["date"] == "02/03/1796"
    sheet = question_sheet(conn, "Q3", "Q3")
    assert [h["code"] for h in sheet.hypotheses] == ["H1", "H2"]
    # the evidence that refutes an hypothesis joins the flow
    assert [e["code"] for e in sheet.evidences] == [conn.execute(
        "SELECT id_evidence FROM hypothesis_evidence").fetchone()[0]]
    # show H1 is the path of its question
    (s,) = run(ex, "show hypothesis H1")
    assert s.code == "Q3"


def test_hypothesis_brings_its_question_to_the_person():
    conn, ex = make()
    run(ex, 'new question Occupation "Métier de Jean"\n'
            'new hypothesis for Q11 P1 as Holder occupation "tailleur" because "Fils de tailleur."')
    assert "Q11" in [q["code"] for q in person_dossier(conn, "P1", "P1").questions]


def test_not_in_family_nor_timeline():
    conn, ex = make()
    run(ex, 'new hypothesis for Q4 P2 as Father of P1 because "x"\n'
            'from Q3:\n    new hypothesis on 1800 at @itt because "y"')
    d = person_dossier(conn, "P1", "P1")
    assert d.family["parents"] == []
    assert d.family["line"]["death"] is None


def test_list_hypotheses():
    conn, ex = make()
    run(ex, 'from Q3:\n    new hypothesis on before 1796 because "y"\n'
            '    new hypothesis on about 1800 at @itt because "x"\n'
            '    new search in "registres" for H2')
    run(ex, 'abandon hypothesis H1')
    (t,) = run(ex, "list hypotheses of P1")
    assert t.title == "Hypothèses de P1"
    assert [r[0] for r in t.rows] == ["H2", "H1"]          # open first
    assert t.rows[0][3:] == ("vers 1800, Ittenheim", "ouverte", "R1")


def test_undo_hypothesize_and_confirm():
    conn, ex = make()
    run(ex, 'from Q3:\n    new hypothesis on about 1800 because "x"')
    run(ex, 'confirm hypothesis H1 proposed possible on 1803 supported by @res because "r"')
    run(ex, "undo")
    assert conn.execute("SELECT status FROM hypothesis").fetchone()[0] == "open"
    assert conn.execute("SELECT COUNT(*) FROM conclusion WHERE id_question = 'Q3'").fetchone()[0] == 0
    run(ex, "undo")
    assert conn.execute("SELECT COUNT(*) FROM hypothesis").fetchone()[0] == 0


def test_schema_10_base_is_upgraded(tmp_path):
    path = str(tmp_path / "base.db")
    ex = Executor(connect(path))
    run(ex, BASE)
    raw = ex.conn
    raw.execute("DROP TABLE hypothesis_participant")
    raw.execute("DROP TABLE hypothesis_relation")
    raw.execute("DROP TABLE hypothesis_attribute")
    raw.execute("DROP TABLE hypothesis_evidence")
    raw.execute("ALTER TABLE genealogical_date RENAME TO d")
    raw.execute("CREATE TABLE genealogical_date AS SELECT id_date, id_calendar, id_evidence,"
                " id_conclusion, bound, year, month, day, qualifier, julian_day_min,"
                " julian_day_max, original_text FROM d")
    raw.execute("DROP TABLE d")
    raw.execute("DROP TABLE hypothesis")
    raw.execute("PRAGMA user_version = 10")
    dates = raw.execute("SELECT COUNT(*) FROM genealogical_date").fetchone()[0]
    raw.close()
    conn = connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 12
    assert conn.execute("SELECT COUNT(*) FROM genealogical_date").fetchone()[0] == dates
    run(Executor(conn), 'from Q3:\n    new hypothesis on 1800 because "x"')

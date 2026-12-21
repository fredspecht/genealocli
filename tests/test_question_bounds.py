"""Questions bounded in time (grammar 0.37): one retained conclusion per
question; occupations, residences and names that change over a life are
asked on several questions of one type, each bounded by on / until."""

import pytest

from helpers import connect
from genealocli.executor import DslError, Executor
from genealocli.queries import person_dossier, question_sheet

BASE = """\
new source "Registre paroissial" repo D1:
    new citation locator "baptême 1760":
        mentions @jean
        @jean:
            named given "Jean", family "Muller" primary direct
new person from M1 proved
new source "Registre des mariages" repo D1:
    new citation locator "1785":
        mentions @j2
        @j2:
            worked as "cultivateur" on 14/02/1785 primary direct
    new citation locator "1790":
        mentions @j3
        @j3:
            worked as "cultivateur" on 03/06/1790 primary direct
            worked as "journalier" on 03/06/1790 secondary direct
    new citation locator "1802":
        mentions @j4
        @j4:
            worked as "aubergiste" on 20/09/1802 primary direct
            named given "Jean", family "Müller" on 20/09/1802 secondary direct
            worked as "tonnelier" primary direct
"""
# P1: Q1 Name, Q2 Birth, Q3 Death, Q4 Father, Q5 Mother; K1 the name (E1)
# E2 1785, E3 + E4 1790, E5 1802, E6 name 1802, E7 undated occupation


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    ex = Executor(connect(":memory:"))
    run(ex, BASE)
    return ex


def questions(conn):
    return [tuple(r) for r in conn.execute(
        "SELECT q.code, q.label FROM question q ORDER BY q.rowid")]


def of_question(conn, kid):
    return conn.execute("SELECT id_question FROM conclusion WHERE code = ?", (kid,)).fetchone()[0]


def test_parse_bounds(ex):
    (c,) = run(ex, "new question Occupation about P1 on 1750 until 1760")
    assert c.label == "Profession de Jean Muller de 1750 à 1760"
    (c,) = run(ex, "new question Name about P1 on after 1918")
    assert c.label == "Nom de Jean Muller après 1918"
    (c,) = run(ex, 'new question Residence "Où vivait Jean" on about 1800 about P1')
    assert c.label is None
    assert ex.conn.execute("SELECT label FROM question WHERE code = ?", (c.code,)).fetchone()[0] \
        == "Où vivait Jean"
    with pytest.raises(Exception, match="duplicate 'on' clause"):
        run(ex, "new question Name about P1 on 1800 on 1801")


def test_dated_occupation_creates_the_question_of_its_year(ex):
    (c,) = run(ex, "identify M2 as P1 retained probable")
    texts = [x["text"] for x in c.completions]
    assert texts[0] == "question Q6 créée : « Profession de Jean Muller en 1785 », d'après la date de E2"
    assert texts[1].startswith("conclu K2 · Profession de Jean Muller en 1785 d'après E2")
    (c,) = run(ex, "identify M3 as P1 retained probable")
    texts = [x["text"] for x in c.completions]
    # two evidences of 1790: one question, two competing conclusions
    assert texts[0].startswith("question Q7 créée : « Profession de Jean Muller en 1790 »")
    assert [t[:9] for t in texts[1:]] == ["conclu K3", "conclu K4"]
    assert of_question(ex.conn, "K3") == of_question(ex.conn, "K4") == "Q7"


def test_undated_occupation_goes_to_the_principal_question(ex):
    run(ex, "new question Occupation about P1")                      # Q6, principal
    run(ex, "new question Occupation about P1 on 1802")              # Q7
    run(ex, "identify M4 as P1 retained probable")
    assert of_question(ex.conn, "K2") == "Q7"                       # E5 aubergiste 1802
    assert of_question(ex.conn, "K4") == "Q6"                       # E7 undated
    # the name of 1802 goes to the principal Name question
    assert of_question(ex.conn, "K3") == "Q1"


def test_narrowest_bound_wins(ex):
    run(ex, "new question Occupation about P1 on 1780 until 1800")   # Q6
    run(ex, "new question Occupation about P1 on 1790")              # Q7
    run(ex, "identify M2 as P1 retained probable")
    run(ex, "identify M3 as P1 retained probable")
    assert of_question(ex.conn, "K2") == "Q6"
    assert of_question(ex.conn, "K3") == "Q7"


def test_new_bounded_question_takes_automatic_conclusions(ex):
    run(ex, "identify M4 as P1 retained probable")                   # K3: name of 1802 on Q1
    assert of_question(ex.conn, "K3") == "Q1"
    (c,) = run(ex, "new question Name about P1 on after 1800")
    assert c.completions == [{"kind": "ok", "text": "déplacé K3 de Q1 vers Q7, d'après sa date"}]
    assert of_question(ex.conn, "K3") == "Q7"
    assert of_question(ex.conn, "K1") == "Q1"                        # undated: stays
    # a retained conclusion is not automatic: it stays
    run(ex, "retain K3")
    run(ex, "new question Name about P1 on 1802")
    assert of_question(ex.conn, "K3") == "Q7"


def test_one_retained_conclusion_per_question_still(ex):
    run(ex, "identify M3 as P1 retained probable")              # K2, K3 on Q6 (1790)
    run(ex, "retain K2")
    with pytest.raises(DslError, match="already retained"):
        run(ex, "retain K3")


def test_see_p_groups_and_names(ex):
    for m in ("M2", "M3", "M4"):
        run(ex, f"identify {m} as P1 retained probable")
    # Q6 1785, Q7 1790, Q8 1802; K6 the name of 1802 on Q1
    run(ex, "retain K1")
    (c,) = run(ex, "new question Name about P1 on after 1800")        # Q9 takes K6
    assert c.code == "Q9" and of_question(ex.conn, "K6") == "Q9"
    run(ex, "retain K6")
    d = person_dossier(ex.conn, "P1", "P1")
    assert d.name == "Jean Muller"
    assert d.other_names == [{"name": "Jean Müller", "bound": "après 1800", "question": "Q9"}]
    order = [(q["code"], q["bound"]) for q in d.questions]
    assert order[:2] == [("Q1", None), ("Q9", "après 1800")]
    assert order[-3:] == [("Q6", "en 1785"), ("Q7", "en 1790"), ("Q8", "en 1802")]
    sheet = question_sheet(ex.conn, "Q7", "Q7")
    assert sheet.bound == "en 1790"
    assert [(g["code"], g["bound"]) for g in sheet.group] == [("Q6", "en 1785"), ("Q8", "en 1802")]


def test_list_questions_has_a_period_column(ex):
    run(ex, "identify M2 as P1 retained probable")
    (t,) = run(ex, "list questions of P1")
    assert t.columns[2] == "période"
    assert ("Q6", "Profession", "en 1785") in [r[:3] for r in t.rows]

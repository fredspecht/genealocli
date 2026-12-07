"""Age of a mention in an evidence (`@jean as Deceased age 60y`, grammar 0.24, schema 8)."""

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, MentionAge, parse
from genealocli.executor import Executor
from genealocli.fr import age_text
from genealocli.help import help_for
from genealocli.highlight import GenealogyDslLexer
from pygments.token import Number

BASE = """\
source "Registre des décès":
    citation locator "décès Jean":
        mentions @jean, @marie, @paul
        evidence Death primary direct @jean as Deceased on 31/05/1986 at "Barr" age 60y,
            @marie as Spouse age 57y10m5d, @paul as Declarant
        evidence Name primary direct @jean as Holder, given "Jean", family "Muller"
"""
# Codes: S1 C1 M1 (Jean) M2 (Marie) M3 (Paul) E1 (death) E2 (name).


def run(ex, text):
    return list(ex.run(text))


def ages(text):
    return parse("from C1:\n    " + text).statements[0].items[0].ages


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    run(e, BASE)
    return e


# ------------------------------------------------------------------ syntax

def test_age_forms():
    assert ages('evidence Death @jean as Deceased on 31/05/1986 at "Barr" age 60y') == (
        MentionAge("@jean", 60),)
    assert ages("evidence Death @jean as Deceased age 57y10m5d") == (
        MentionAge("@jean", 57, 10, 5),)
    assert ages("evidence Birth @jean as Child age 3d") == (MentionAge("@jean", None, None, 3),)
    assert ages("evidence Death @jean as Deceased age 2Y6M") == (MentionAge("@jean", 2, 6),)
    assert MentionAge("@jean", 57, 10, 5).text == "57y10m5d"


def test_age_goes_with_the_last_mention_clause():
    assert ages("evidence Death @jean as Deceased age 60y, @marie as Spouse age 55y") == (
        MentionAge("@jean", 60), MentionAge("@marie", 55))
    assert ages("evidence Death @jean as Deceased, @marie as Daughter of @jean age 30y") == (
        MentionAge("@marie", 30),)


@pytest.mark.parametrize("text, message", [
    ("evidence Death age 60y @jean as Deceased", "'age' must follow"),
    ("evidence Death @jean as Deceased age 60", "needs a unit: 60y"),
    ("evidence Death @jean as Deceased age", "expected an age"),
    ("evidence Death @jean as Deceased age 10m60y", "needs a unit"),
    ("evidence Death @jean as Deceased age 60y age 61y", "duplicate age for @jean"),
    ("evidence Death @jean as Deceased age \"60 ans\"", "expected an age"),
])
def test_age_errors(text, message):
    with pytest.raises(DslSyntaxError) as e:
        ages(text)
    assert message in e.value.message


def test_age_is_reserved():
    with pytest.raises(DslSyntaxError):
        parse("age = person")


# ------------------------------------------------------------------ storage and display

def test_age_is_stored(ex):
    rows = ex.conn.execute("SELECT id_evidence, id_mention, years, months, days FROM mention_age"
                           " ORDER BY id_mention").fetchall()
    assert [tuple(r) for r in rows] == [("E1", "M1", 60, None, None), ("E1", "M2", 57, 10, 5)]


def test_age_of_a_mention_of_another_citation_is_refused(ex):
    with pytest.raises(Exception) as e:
        run(ex, 'citation of S1 locator "autre":\n    mentions @x\n'
                '    evidence Death @x as Deceased, @jean as Spouse age 3y')
    assert "belongs to citation C1" in str(e.value)


def test_french_text():
    assert age_text(60, None, None) == "60 ans"
    assert age_text(1, None, None) == "1 an"
    assert age_text(57, 10, 5) == "57 ans 10 mois 5 jours"
    assert age_text(None, 3, 1) == "3 mois 1 jour"


def test_show_evidence_and_mention_give_the_age(ex):
    (e,) = run(ex, "show E1")
    assert e.ages == {"M1": "60 ans", "M2": "57 ans 10 mois 5 jours"}
    (m,) = run(ex, "show M1")
    assert [(x["code"], x["age"]) for x in m.evidences] == [("E1", "60 ans"), ("E2", None)]
    (c,) = run(ex, "show C1")
    assert c.evidences[0]["ages"]["M1"] == "60 ans"


def test_upgraded_base_gets_the_table(tmp_path):
    path = str(tmp_path / "old.db")
    conn = connect(path)
    conn.execute("DROP TABLE mention_age")
    conn.execute("PRAGMA user_version = 7")
    conn.close()
    conn = connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 8
    run(Executor(conn), BASE)
    assert conn.execute("SELECT count(*) FROM mention_age").fetchone()[0] == 2


def test_help_and_highlight():
    h = help_for("help evidence").to_data()
    assert any("age 60y" in x for x in h["examples"]) and "[age ÂGE]" in h["syntax"]
    assert help_for("help âge").to_data()["name"] == "evidence"
    tokens = list(GenealogyDslLexer().get_tokens("@jean as Deceased age 57y10m5d"))
    assert (Number, "57y10m5d") in tokens

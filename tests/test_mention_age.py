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
new source "Registre des décès":
    new citation locator "décès Jean":
        mentions @jean, @marie, @paul
        @jean:
            died on 31/05/1986 at "Barr" age 60y primary direct
                @marie as Spouse age 57y10m5d, @paul as Declarant
            named given "Jean", family "Muller" primary direct
"""
# Codes: S1 C1 M1 (Jean) M2 (Marie) M3 (Paul) E1 (death) E2 (spouse, a relationship)
# E3 (name).


def run(ex, text):
    return list(ex.run(text))


def ages(text):
    return parse("from C1:\n    " + text.replace("\n", "\n    ")).statements[0].items[0].items[0].ages


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    run(e, BASE)
    return e


# ------------------------------------------------------------------ syntax

def test_age_forms():
    assert ages('@jean:\n    died on 31/05/1986 at"Barr" age 60y') == (
        MentionAge("@jean", 60),)
    assert ages("@jean:\n    died age 57y10m5d") == (
        MentionAge("@jean", 57, 10, 5),)
    assert ages("@jean:\n    born age 3d") == (MentionAge("@jean", None, None, 3),)
    assert ages("@jean:\n    died age 2Y6M") == (MentionAge("@jean", 2, 6),)
    assert MentionAge("@jean", 57, 10, 5).text == "57y10m5d"


def test_age_goes_with_the_last_mention_clause():
    assert ages("@jean:\n    died age 60y @marie as Spouse age 55y") == (
        MentionAge("@jean", 60), MentionAge("@marie", 55))
    # the object of married, then the subject repeating its role
    assert ages("@jean:\n    married @marie age 21y @jean as Husband age 25y") == (
        MentionAge("@marie", 21), MentionAge("@jean", 25))
    assert ages("@jean:\n    died @marie as Daughter of @jean age 30y") == (
        MentionAge("@marie", 30),)


@pytest.mark.parametrize("text, message", [
    ("@jean:\n    died age 60", "needs a unit: 60y"),
    ("@jean:\n    died age", "expected an age"),
    ("@jean:\n    died age 10m60y", "needs a unit"),
    ("@jean:\n    died age 60y age 61y", "duplicate age for @jean"),
    ("@jean:\n    died age \"60 ans\"", "expected an age"),
])
def test_age_errors(text, message):
    with pytest.raises(DslSyntaxError) as e:
        ages(text)
    assert message in e.value.message


def test_age_is_reserved():
    with pytest.raises(DslSyntaxError):
        parse("age = new person")


# ------------------------------------------------------------------ storage and display

def test_age_is_stored(ex):
    rows = ex.conn.execute("SELECT id_evidence, id_mention, years, months, days FROM mention_age"
                           " ORDER BY id_mention").fetchall()
    assert [tuple(r) for r in rows] == [("E1", "M1", 60, None, None), ("E1", "M2", 57, 10, 5)]


def test_age_of_a_mention_of_another_citation_is_refused(ex):
    with pytest.raises(Exception) as e:
        run(ex, 'new citation of S1 locator "autre":\n    mentions @x\n'
                '    @x:\n        died @jean as Spouse age 3y')
    assert "belongs to citation C1" in str(e.value)


def test_french_text():
    assert age_text(60, None, None) == "60 ans"
    assert age_text(1, None, None) == "1 an"
    assert age_text(57, 10, 5) == "57 ans 10 mois 5 jours"
    assert age_text(None, 3, 1) == "3 mois 1 jour"


def test_show_evidence_and_mention_give_the_age(ex):
    (e,) = run(ex, "show evidence E1")
    assert e.ages == {"M1": "60 ans", "M2": "57 ans 10 mois 5 jours"}
    (m,) = run(ex, "show mention M1")
    assert [(x["code"], x["age"]) for x in m.evidences] == [("E1", "60 ans"), ("E2", None), ("E3", None)]
    (c,) = run(ex, "show citation C1")
    assert c.evidences[0]["ages"]["M1"] == "60 ans"


def test_upgraded_base_gets_the_table(tmp_path):
    path = str(tmp_path / "old.db")
    conn = connect(path)
    conn.execute("DROP TABLE mention_age")
    conn.execute("PRAGMA user_version = 7")
    conn.close()
    conn = connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 12
    run(Executor(conn), BASE)
    assert conn.execute("SELECT count(*) FROM mention_age").fetchone()[0] == 2


def test_help_and_highlight():
    h = help_for("help verbs").to_data()
    assert any("age 60y" in x for x in h["examples"]) and "[age ÂGE]" in h["syntax"]
    assert help_for("help âge").to_data()["name"] == "verbs"
    tokens = list(GenealogyDslLexer().get_tokens("@jean as Deceased age 57y10m5d"))
    assert (Number, "57y10m5d") in tokens


# ------------------------------------------------------------------ birth computed from the age

from datetime import date

from genealocli.age_birth import birth_interval, minus
from genealocli.dates import jdn_gregorian


def jd(y, m, d):
    return jdn_gregorian(y, m, d)


def test_birth_interval():
    assert birth_interval(jd(1986, 5, 31), jd(1986, 5, 31), 60, None, None) == (
        date(1925, 6, 1), date(1926, 5, 31), "vers 1926")
    assert birth_interval(jd(1986, 5, 31), jd(1986, 5, 31), 57, 10, 5) == (
        date(1928, 7, 26), date(1928, 7, 26), "vers 26/07/1928")
    assert birth_interval(jd(1986, 3, 31), jd(1986, 3, 31), None, 1, None) == (
        date(1986, 2, 1), date(1986, 2, 28), "vers 02/1986")
    # an evidence dated by its year only
    assert birth_interval(jd(1986, 1, 1), jd(1986, 12, 31), 60, None, None)[:2] == (
        date(1925, 1, 2), date(1926, 12, 31))
    assert minus(date(2000, 3, 31), months=1) == date(2000, 2, 29)


def conclusions(ex, question):
    (q,) = run(ex, f"show question {question}")
    return [(k["code"], k["status"], k["confidence"], k["start"], k["because"],
             [p["person"] for p in k["participants"]]) for k in q.conclusions]


def test_person_from_a_mention_with_an_age_gets_its_birth(ex):
    created = run(ex, "@j = new person from M1 proved")
    assert created[-1].code == "Q5" and created[-1].computed == [{"kind": "ok", "text":
        "conclu K3 · Naissance de Jean Muller : vers 1926, proposée, possible ; calculée "
        "d'après E1 (décès : 31/05/1986, défunt à 60 ans) : naissance entre le 01/06/1925 "
        "et le 31/05/1926"}]
    assert conclusions(ex, "Q2") == [("K3", "proposed", "possible", "vers 1926",
        "calculée d'après E1 (décès : 31/05/1986, défunt à 60 ans) : naissance entre le "
        "01/06/1925 et le 31/05/1926", ["P1"])]
    row = ex.conn.execute("SELECT qualifier, julian_day_min, julian_day_max FROM genealogical_date"
                          " WHERE id_conclusion = 'K3'").fetchone()
    assert tuple(row) == ("between", jd(1925, 6, 1), jd(1926, 5, 31))


def test_a_conclusion_is_made_even_when_the_question_has_one(ex):
    run(ex, "@j = new person from M1 proved\nnew conclusion for Q2 retained proved on 1925 supported by E3")
    (e,) = run(ex, 'from C1:\n    @jean:\n        buried on 03/06/1986 age 60y2d')
    assert e.code == "E4" and "naissance le 01/06/1926" in e.computed[0]["text"]
    assert sorted(k[:4] for k in conclusions(ex, "Q2")) == [
        ("K3", "proposed", "possible", "vers 1926"), ("K4", "retained", "proved", "1925"),
        ("K5", "proposed", "possible", "vers 01/06/1926")]


def test_identification_computes_once(ex):
    run(ex, "@j = new person from M1 proved")
    (c,) = run(ex, "identify mention M2 as P1 retained possible")
    assert [x["text"][:30] for x in c.completions] == ["conclu K4 · Naissance de Jean "]
    run(ex, "reject mention M2 as P1")
    (c,) = run(ex, "retain mention M2 as P1")
    assert not c.completions                # already computed from E1 for Q2
    assert len(conclusions(ex, "Q2")) == 2


def test_no_birth_question_creates_one(ex):
    run(ex, "set default questions none")
    created = run(ex, "new person from M2 proved")
    assert created[0].computed[0]["text"].startswith("conclu K1 · Naissance de P1 (question créée) : "
                                                     "vers 26/07/1928")
    assert ex.conn.execute("SELECT label FROM question WHERE code = 'Q1'").fetchone()[0] == \
        "Naissance de P1"


def test_evidence_without_date(ex):
    run(ex, "new person from M1 proved")
    (e,) = run(ex, 'from C1:\n    @jean:\n        lived at "?" age 40y')
    assert e.computed == [{"kind": "skip", "text": "naissance non calculée d'après E4 (40 ans) : "
                                                  "la preuve n'a pas de date précise"}]


# ------------------------------------------------------------------ Judgment (grammar 0.25)

JUDGMENT = """\
new source "Tribunal de Saverne, jugements 1950":
    new citation locator "PV du 12/03/1950, affaire Roth contre Weber":
        mentions @roth, @weber, @jean, @juge
        @roth:
            sued @weber on 12/03/1950 primary direct
                @jean as Witness age 50y, @juge as Judge
        @jean:
            named given "Jean", family "Muller" primary direct
new person from @jean proved
"""


def test_judgment_witness_gives_a_birth():
    e = Executor(connect(":memory:"))
    out = run(e, JUDGMENT)
    assert out[-1].computed[0]["text"].startswith(
        "conclu K2 · Naissance de Jean Muller : vers 1900, proposée, possible ; calculée "
        "d'après E1 (jugement : 12/03/1950, témoin à 50 ans) : naissance entre le 13/03/1899")


def test_judgment_roles_are_closed():
    e = Executor(connect(":memory:"))
    with pytest.raises(Exception) as err:
        run(e, 'new source "T":\n    new citation locator "x":\n        mentions @a\n'
               '        mentions @b\n        @a:\n            testified @b as Deceased')
    assert "Plaintiff" in str(err.value)


def test_old_base_gets_judgment(tmp_path):
    path = str(tmp_path / "old.db")
    conn = connect(path)
    conn.execute("DELETE FROM fact_type_role WHERE id_fact_type ="
                 " (SELECT id_fact_type FROM fact_type WHERE label = 'Judgment')")
    conn.execute("DELETE FROM fact_type WHERE label = 'Judgment'")
    conn.close()
    e = Executor(connect(path))
    assert run(e, JUDGMENT)[-1].computed

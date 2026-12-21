"""Publication of the banns of a marriage: fact type Banns, verb `announced` (grammar 0.36)."""

import pytest

from genealocli import queries
from helpers import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import Executor
from genealocli.fr import fr
from genealocli.help import help_for

BANNS = """\
new source "Registre paroissial d'Ittenheim" repo D1:
    new citation locator "bans Jean et Anne":
        mentions @jean, @anne, @cure
        @jean:
            announced @anne on 02/06/1955 at "Ittenheim" primary direct
                @cure as Officiant
            named given "Jean", family "Muller" primary direct
        @anne:
            named given "Anne", family "Roth" primary direct
new person from @jean proved
new person from @anne proved
"""


def run(ex, text):
    return list(ex.run(text))


def test_parse_announced():
    ev = parse("@j:\n announced @a on 1955").statements[0].items[0]
    assert ev.fact_type == "Banns"
    assert {(r.code, r.role) for r in ev.involvements} == {("@j", "Husband"), ("@a", "Wife")}


def test_parse_announced_as_husband():
    ev = parse("@a:\n announced @j as Husband").statements[0].items[0]
    assert {(r.code, r.role) for r in ev.involvements} == {("@a", "Wife"), ("@j", "Husband")}


def test_announced_needs_an_object():
    with pytest.raises(DslSyntaxError):
        parse("@j:\n announced on 1955")


def test_banns_evidence_and_couple():
    e = Executor(connect(":memory:"))
    run(e, BANNS)
    row = e.conn.execute("SELECT ft.label FROM evidence ev JOIN fact_type ft"
                         " ON ft.id_fact_type = ev.id_fact_type WHERE ev.code = 'E1'").fetchone()
    assert row[0] == "Banns"
    fam = queries.person_family(e.conn, "P1")
    assert [u["spouse"]["code"] for u in fam["unions"]] == ["P2"]


def test_banns_roles_are_closed():
    e = Executor(connect(":memory:"))
    with pytest.raises(Exception) as err:
        run(e, 'new source "T" repo D1:\n    new citation locator "x":\n        mentions @a, @b, @c\n'
               '        @a:\n            announced @b\n                @c as Deceased')
    assert "Officiant" in str(err.value)


def test_old_base_gets_banns(tmp_path):
    path = str(tmp_path / "old.db")
    conn = connect(path)
    conn.execute("DELETE FROM fact_type_role WHERE id_fact_type ="
                 " (SELECT id_fact_type FROM fact_type WHERE label = 'Banns')")
    conn.execute("DELETE FROM fact_type WHERE label = 'Banns'")
    conn.commit()
    conn.close()
    e = Executor(connect(path))
    run(e, BANNS)
    assert e.conn.execute("SELECT 1 FROM fact_type WHERE label = 'Banns'").fetchone()


def test_french_label_and_help():
    assert fr("Banns") == "Publication des bans"
    for word in ("announced", "bans"):
        topic = help_for(f"help {word}").topic
        assert topic.name == "verbs" and "announced" in topic.syntax


def test_union_gets_the_banns_conclusion():
    e = Executor(connect(":memory:"))
    run(e, BANNS)
    run(e, "new question Banns about P1, P2:\n"
           "    new conclusion retained proved supported by E1")
    (u,) = queries.person_family(e.conn, "P1")["unions"]
    assert u["banns"]["date"] == "02/06/1955" and u["banns"]["status"] == "retained"
    assert u["marriage"] is None


def test_banns_without_conclusion_give_no_date():
    e = Executor(connect(":memory:"))
    run(e, BANNS)
    (u,) = queries.person_family(e.conn, "P1")["unions"]
    assert u["banns"] is None

"""Evidences written in a mention block with a verb (grammar 0.26): `@peter:`
then `buried on 01/02/1665 at "Heiligenstein" primary direct`."""

import pytest

from helpers import connect
from genealocli.dsl.syntax import DslSyntaxError
from genealocli.executor import Executor
from genealocli.results import DslError

BASE = """\
new source "Kirchenbuch Heiligenstein" repo D1:
    new citation locator "f. 12":
        mentions @peter, @anna, @hans
"""
# Codes: S1 C1 M1 (@peter) M2 (@anna) M3 (@hans).


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    run(e, BASE)
    return e


def roles(ex, evidence):
    return ex.conn.execute(
        "SELECT i.id_mention, r.label FROM involvement i JOIN role r USING (id_role)"
        " WHERE i.id_evidence = ? ORDER BY i.id_mention", (evidence,)).fetchall()


def fact(ex, evidence):
    return ex.conn.execute(
        "SELECT ft.label, e.information_quality, e.evidence_kind, e.place_text FROM evidence e"
        " JOIN fact_type ft USING (id_fact_type) WHERE e.code = ?", (evidence,)).fetchone()


def test_example_of_the_request(ex):
    (r,) = run(ex, 'from C1:\n'
                   '    @peter:\n'
                   '        buried on 01/02/1665 at "Heiligenstein" primary direct\n')
    assert (r.kind, r.code) == ("evidence", "E1")
    assert tuple(fact(ex, "E1")) == ("Burial", "primary", "direct", "Heiligenstein")
    assert [tuple(x) for x in roles(ex, "E1")] == [("M1", "Deceased")]
    row = ex.conn.execute("SELECT year, month, day FROM genealogical_date").fetchone()
    assert tuple(row) == (1665, 2, 1)


def test_other_mentions_links_and_ages(ex):
    run(ex, 'from C1:\n'
            '    @peter:\n'
            '        @e = buried on 01/02/1665 age 60y primary direct\n'
            '            @anna as Spouse age 55y, @hans as Witness\n'
            '            @anna as Widow of @peter\n'
            '        named given "Peter" family "Muller"\n')
    # `as Spouse` is a link: a relationship evidence of its own, like `Widow of`
    assert [tuple(x) for x in roles(ex, "E1")] == [("M1", "Deceased"), ("M3", "Witness")]
    ages = ex.conn.execute("SELECT id_mention, years FROM mention_age ORDER BY 1").fetchall()
    assert [tuple(a) for a in ages] == [("M1", 60), ("M2", 55)]
    assert [tuple(r) for r in ex.conn.execute(
        "SELECT r.id_evidence, t.label FROM mention_relation r JOIN relation_type t"
        " USING (id_relation_type) ORDER BY 1")] == [("E2", "Spouse"), ("E3", "Widow")]
    assert tuple(fact(ex, "E2")) == ("Relationship", "primary", "direct", None)
    assert tuple(fact(ex, "E4"))[0] == "Name" and [tuple(x) for x in roles(ex, "E4")] == [
        ("M1", "Holder")]
    assert ex.names["@e"] == "E1"


def test_married_and_sued(ex):
    run(ex, "from C1:\n    @peter:\n        married @anna\n"
            "    @anna:\n        married @hans as Husband\n"
            "    @hans:\n        sued @peter\n")
    assert [tuple(x) for x in roles(ex, "E1")] == [("M1", "Husband"), ("M2", "Wife")]
    assert [tuple(x) for x in roles(ex, "E2")] == [("M2", "Wife"), ("M3", "Husband")]
    assert [tuple(x) for x in roles(ex, "E3")] == [("M1", "Defendant"), ("M3", "Plaintiff")]
    sexes = dict(ex.conn.execute("SELECT code, sex FROM mention").fetchall())
    assert sexes == {"M1": "M", "M2": "F", "M3": "M"}


def test_worked_and_lived(ex):
    run(ex, 'from C1:\n    @hans:\n        worked as "tisserand" on 1850\n'
            '        lived at "Barr" on 1850\n')
    assert tuple(fact(ex, "E1"))[0] == "Occupation"
    assert ex.conn.execute("SELECT value FROM evidence_attribute").fetchone()[0] == "tisserand"
    assert tuple(fact(ex, "E2")) == ("Residence", "undetermined", "undetermined", "Barr")


def test_block_by_code_at_top_level(ex):
    run(ex, "M1:\n    died on 1700\n@peter:\n    buried on 1700\n")
    assert [tuple(fact(ex, e))[0] for e in ("E1", "E2")] == ["Death", "Burial"]


@pytest.mark.parametrize("text, message", [
    ("from S1:\n    M1:\n        born", "only in a citation block"),
    ("M9:\n    born", "unknown code M9"),
    ("C1:\n    born", "C1 is a citation, expected a mention"),
    ('new source "Autre" repo D1:\n    new citation:\n        @peter:\n            born',
     "belongs to citation C1, not C2"),
    ("from C1:\n    @peter:\n        born @x as Father", "unknown name @x"),
    ("from C1:\n    @peter:\n        baptized @anna as Declarant", "not allowed for Baptism"),
    ("from C1:\n    @peter:\n        baptized @anna as Nobody", "unknown role or link 'Nobody'"),
    ("from C1:\n    @peter:\n        baptized @anna as Witness primary", "quality"),
])
def test_errors(ex, text, message):
    with pytest.raises(DslError) as err:
        run(ex, text)
    assert message in str(err.value)


def test_former_evidence_keyword_is_a_plain_syntax_error(ex):
    with pytest.raises(DslSyntaxError) as err:
        run(ex, 'from C1:\n    evidence Burial @peter as Deceased')
    assert err.value.message.startswith("unknown statement 'evidence'")
    assert "buried" not in err.value.message


def test_verbs_follow_roles_py():
    from genealocli.dsl.syntax import VERBS
    from genealocli.roles import FACT_TYPE_ROLES
    # a relationship is written `father of @x`, not with a verb
    assert {fact for fact, _, _ in VERBS.values()} == set(FACT_TYPE_ROLES) - {"Relationship"}
    for verb, (fact, subject, obj) in VERBS.items():
        assert subject in FACT_TYPE_ROLES[fact], verb
        assert obj is None or obj in FACT_TYPE_ROLES[fact], verb

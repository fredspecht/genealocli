"""Roles: closed list by fact type, kinship, migration, completion."""

import sqlite3
from pathlib import Path

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.dsl.syntax import RoleRef, parse
from genealocli.executor import DslError, Executor
from genealocli.roles import FACT_TYPE_ROLES, ROLES

EXAMPLES = Path(__file__).parent.parent / "examples"

BASE = """\
new source "Register":
    new citation locator "f. 1":
        mentions @a, @b, @c, @d, @e, @f
"""


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    run(e, BASE)
    return e


def test_reference_tables_follow_the_list(ex):
    conn = ex.conn
    assert dict(conn.execute("SELECT label, kinship FROM role")) == ROLES
    pairs = set(tuple(r) for r in conn.execute("SELECT ft.label, ro.label FROM fact_type_role"
                             " JOIN fact_type ft USING (id_fact_type) JOIN role ro USING (id_role)"))
    assert pairs == {(t, r) for t, rs in FACT_TYPE_ROLES.items() for r in rs}


def test_role_not_allowed_for_the_fact_type_of_an_evidence(ex):
    with pytest.raises(DslError) as err:
        run(ex, "from C1:\n    M1:\n        born M2 as Judge")
    assert "role Judge is not allowed for Birth; allowed roles: Child, Witness, Declarant" \
        in str(err.value)
    run(ex, "from C1:\n    M1:\n        sued M3 M2 as Judge")


def test_role_not_allowed_for_the_fact_type_of_a_conclusion(ex):
    run(ex, "from C1:\n    M1:\n        born\nnew person from M1 proved\n"
            'new question Marriage "m" about P1')
    with pytest.raises(DslError) as err:
        run(ex, "new conclusion for Q6 possible P1 as Child supported by E1")   # Q1-Q5: default questions
    assert "role Child is not allowed for Marriage" in str(err.value)
    run(ex, "new conclusion for Q6 possible P1 as Husband supported by E1")


def test_old_label_is_an_unknown_role(ex):
    with pytest.raises(DslError) as err:
        run(ex, 'from C1:\n    M1:\n        baptized M2 as "Baptized person"')
    assert "unknown role or link 'Baptized person'" in str(err.value)


def test_a_quoted_role_still_parses():
    (fb,) = parse('from C1:\n    M1:\n        baptized M2 as "Godfather"').statements
    assert fb.items[0].items[0].involvements == (RoleRef("M1", "Baptized"), RoleRef("M2", "Godfather"))


def test_version_3_base_is_upgraded(tmp_path):
    path = tmp_path / "base.db"
    conn = connect(str(path))
    run(Executor(conn), BASE + "        M1:\n            baptized\n")
    conn.close()
    raw = sqlite3.connect(path)       # back to version 3
    raw.execute("UPDATE role SET label = 'Baptized person' WHERE label = 'Baptized'")
    raw.execute("DROP TABLE fact_type_role")
    raw.execute("ALTER TABLE role DROP COLUMN kinship")
    raw.execute("DELETE FROM role WHERE label IN ('Spouse', 'Declarant', 'Officiant',"
                " 'HusbandFather', 'HusbandMother', 'WifeFather', 'WifeMother')")
    raw.execute("PRAGMA user_version = 3")
    raw.commit()
    raw.close()
    conn = connect(str(path))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 12
    assert [tuple(r) for r in conn.execute("SELECT ro.label, ro.kinship FROM involvement JOIN role ro USING (id_role)"
                        )] == [("Baptized", "principal")]
    assert conn.execute("SELECT COUNT(*) FROM fact_type_role").fetchone()[0] == \
        sum(len(r) for r in FACT_TYPE_ROLES.values())


FAMILY = """\
new source "Register":
    new citation locator "f. 1":
        mentions @mh, @mw, @mhf, @mhm, @mwf
        @mh:
            @em = married @mw primary direct
                @mhf as Father of @mh, @mhm as Mother of @mh, @mwf as Father of @mw
        mentions @md, @ms, @mdf
        @md:
            @ed = died primary direct
                @ms as Widower, @mdf as Father
@pa = new person from @mhf proved
@ma = new person from @mhm proved
@h = new person from @mh proved
@w = new person from @mw proved
@wf = new person from @mwf proved
@kid = new person from @md proved
identify mention @ms as @h retained proved
identify mention @mdf as @pa retained proved
new question Marriage "m":
    @km = new conclusion retained proved supported by @em
from @kid_death:
    new conclusion retained proved supported by @ed
"""


def test_family_from_parents_of_spouses_and_from_a_death():
    """The parents of the spouses (links of a marriage), the widower and the
    father of a death: relationship evidences, concluded automatically."""
    ex = Executor(connect(":memory:"))
    run(ex, FAMILY)
    km = ex.names["@km"]
    (h,) = run(ex, "show person P3")
    assert [(p["role"], p["code"]) for p in h.family["parents"]] == [("Father", "P1"), ("Mother", "P2")]
    (married, widowed) = h.family["unions"]
    assert married["spouse"]["code"] == "P4" and married["marriage"]["code"] == km
    assert widowed["spouse"]["code"] == "P6" and widowed["marriage"] is None
    (w,) = run(ex, "show person P4")
    assert [(p["role"], p["code"]) for p in w.family["parents"]] == [("Father", "P5")]
    (pa,) = run(ex, "show person P1")
    u, alone = pa.family["unions"]
    assert u["spouse"]["code"] == "P2" and [c["code"] for c in u["children"]] == ["P3"]
    assert alone["spouse"] is None and [c["code"] for c in alone["children"]] == ["P6"]
    (kid,) = run(ex, "show person P6")
    assert [(p["role"], p["code"]) for p in kid.family["parents"]] == [("Father", "P1")]
    # the father is no participant of the death: the question is only in
    # the dossier of the deceased, which has one participant
    assert not [q for q in pa.questions if q["fact_type"] == "Death" and q["conclusions"]]
    d = next(q for q in kid.questions if q["fact_type"] == "Death" and q["conclusions"])
    assert d["conclusions"][0]["participants"] == [
        {"person": "P6", "role": "Deceased", "own": True}]


@pytest.fixture
def base():
    conn = connect(":memory:")
    list(Executor(conn).run((EXAMPLES / "a_frederic_specht.gen").read_text(encoding="utf-8")))
    return conn


def _texts(text, conn, kind="rôle"):
    """Completions of a kind (the roles by default; links are offered too in an evidence)."""
    return [i["text"] for i in complete(text, len(text), conn)["items"]
            if kind is None or i["kind"] == kind]


def test_completion_offers_the_roles_of_the_fact_type(base):
    assert _texts("from C1:\n    M1:\n        baptized M2 as ", base) == [
        "Baptized", "Officiant", "Witness"]
    assert {"Father", "Godfather"} <= set(_texts("from C1:\n    M1:\n        baptized M2 as ",
                                                 base, "lien"))
    assert _texts("from C1:\n    M1:\n        named M2 as ", base) == ["Holder"]
    assert "Wife" in _texts("from C1:\n    M1:\n        married M3 M2 as ", base)
    # conclusion: the fact type of the question (Q6 is a Baptism, Q1 a Name)
    assert "Baptized" in _texts("from Q6:\n    new conclusion possible P1 as ", base)
    assert "Child" not in _texts("from Q6:\n    new conclusion possible P1 as ", base)
    assert _texts("new conclusion for Q1 possible P1 as ", base) == ["Holder"]
    assert _texts('new question Marriage "m":\n    new conclusion possible P1 as ', base) == [
        "Husband", "Officiant", "Wife", "Witness"]

"""Roles: closed list by fact type, kinship, migration, completion."""

import sqlite3
from pathlib import Path

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.dsl.syntax import RoleRef, parse
from genealocli.executor import DslError, Executor
from genealocli.roles import FACT_TYPE_ROLES, ROLES, kinship

EXAMPLES = Path(__file__).parent.parent / "examples"

BASE = """\
source "Register":
    citation locator "f. 1":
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
    assert {r[0] for r in conn.execute("SELECT label FROM role")} == set(ROLES)
    rows = set(tuple(r) for r in conn.execute("SELECT ft.label, ro.label, x.kinship"
                             " FROM fact_type_role x"
                             " JOIN fact_type ft USING (id_fact_type) JOIN role ro USING (id_role)"))
    assert rows == {(t, r, kinship(t, r)) for t, rs in FACT_TYPE_ROLES.items() for r in rs}
    assert ("Birth", "Child", "principal") in rows and ("Death", "Child", "child") in rows


def test_role_not_allowed_for_the_fact_type_of_an_evidence(ex):
    with pytest.raises(DslError) as err:
        run(ex, "from C1:\n    evidence Birth M1 as Godfather")
    assert "role Godfather is not allowed for Birth; allowed roles: Child, Father, Mother" \
        in str(err.value)
    run(ex, "from C1:\n    evidence Baptism M1 as Baptized, M2 as Godfather")


def test_role_not_allowed_for_the_fact_type_of_a_conclusion(ex):
    run(ex, "from C1:\n    evidence Birth M1 as Child\nperson from M1 proved\n"
            'question Marriage "m" about P1')
    with pytest.raises(DslError) as err:
        run(ex, "conclude Q1 possible P1 as Child supported by E1")
    assert "role Child is not allowed for Marriage" in str(err.value)
    run(ex, "conclude Q1 possible P1 as Husband supported by E1")


def test_old_label_is_an_unknown_role(ex):
    with pytest.raises(DslError) as err:
        run(ex, 'from C1:\n    evidence Baptism M1 as "Baptized person"')
    assert "unknown role 'Baptized person'" in str(err.value)


def test_a_quoted_role_still_parses():
    (fb,) = parse('from C1:\n    evidence Baptism M1 as "Baptized"').statements
    assert fb.items[0].involvements == (RoleRef("M1", "Baptized"),)


def test_version_3_base_is_upgraded(tmp_path):
    path = tmp_path / "base.db"
    conn = connect(str(path))
    run(Executor(conn), BASE + "        evidence Baptism M1 as Baptized\n")
    conn.close()
    raw = sqlite3.connect(path)       # back to version 3
    raw.execute("UPDATE role SET label = 'Baptized person' WHERE label = 'Baptized'")
    raw.execute("DROP TABLE fact_type_role")
    raw.execute("DELETE FROM role WHERE label IN ('Spouse', 'Declarant', 'Officiant',"
                " 'HusbandFather', 'HusbandMother', 'WifeFather', 'WifeMother')")
    raw.execute("PRAGMA user_version = 3")
    raw.commit()
    raw.close()
    conn = connect(str(path))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
    assert [tuple(r) for r in conn.execute(
        "SELECT ro.label, x.kinship FROM involvement JOIN role ro USING (id_role)"
        " JOIN fact_type_role x USING (id_role) JOIN fact_type ft USING (id_fact_type)"
        " WHERE ft.label = 'Baptism'")] == [("Baptized", "principal")]
    assert conn.execute("SELECT COUNT(*) FROM fact_type_role").fetchone()[0] == \
        sum(len(r) for r in FACT_TYPE_ROLES.values())


def test_version_4_base_is_upgraded(tmp_path):
    path = tmp_path / "base.db"
    connect(str(path)).close()
    raw = sqlite3.connect(path)       # back to version 4: kinship on the role
    raw.execute("ALTER TABLE fact_type_role DROP COLUMN kinship")
    raw.execute("ALTER TABLE role ADD COLUMN kinship TEXT")
    raw.execute("UPDATE role SET kinship = 'principal' WHERE label = 'Child'")
    raw.execute("DELETE FROM fact_type_role WHERE id_role = (SELECT id_role FROM role"
                " WHERE label = 'Child') AND id_fact_type IN (SELECT id_fact_type"
                " FROM fact_type WHERE label IN ('Death', 'Burial'))")
    raw.execute("PRAGMA user_version = 4")
    raw.commit()
    raw.close()
    conn = connect(str(path))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
    assert "kinship" not in [r[1] for r in conn.execute("PRAGMA table_info(role)")]
    assert dict(conn.execute(
        "SELECT ft.label, x.kinship FROM fact_type_role x JOIN fact_type ft USING (id_fact_type)"
        " JOIN role ro USING (id_role) WHERE ro.label = 'Child'")) == {
        "Birth": "principal", "Death": "child", "Burial": "child"}


FAMILY = """\
@pa = person
@ma = person
@h = person
@w = person
@wf = person
@kid = person
source "Register":
    citation locator "f. 1":
        mentions @mh, @mw, @mhf, @mhm, @mwf
        @em = evidence Marriage @mh as Husband, @mw as Wife, @mhf as HusbandFather, @mhm as HusbandMother, @mwf as WifeFather
        mentions @md, @ms, @mdf
        @ed = evidence Death @md as Deceased, @ms as Spouse, @mdf as Father
question Marriage "m":
    conclude retained proved @h as Husband, @w as Wife, @pa as HusbandFather, @ma as HusbandMother, @wf as WifeFather supported by @em
question Death "d":
    conclude retained proved @kid as Deceased, @h as Spouse, @pa as Father supported by @ed
"""


def test_family_from_parents_of_spouses_and_from_a_death():
    ex = Executor(connect(":memory:"))
    run(ex, FAMILY)
    (h,) = run(ex, "show P3")
    assert [(p["role"], p["code"]) for p in h.family["parents"]] == [("Father", "P1"), ("Mother", "P2")]
    (married, widowed) = h.family["unions"]
    assert married["spouse"]["code"] == "P4" and married["marriage"]["code"] == "K1"
    assert widowed["spouse"]["code"] == "P6" and widowed["spouse"]["role"] == "Deceased"
    assert widowed["marriage"] is None
    (w,) = run(ex, "show P4")
    assert [(p["role"], p["code"]) for p in w.family["parents"]] == [("Father", "P5")]
    (pa,) = run(ex, "show P1")
    u, alone = pa.family["unions"]
    assert u["spouse"]["code"] == "P2" and [c["code"] for c in u["children"]] == ["P3"]
    assert alone["spouse"] is None and [c["code"] for c in alone["children"]] == ["P6"]
    (kid,) = run(ex, "show P6")
    assert [(p["role"], p["code"]) for p in kid.family["parents"]] == [("Father", "P1")]
    # the father at a death is not the person's own death
    d = next(q for q in pa.questions if q["fact_type"] == "Death")
    assert d["conclusions"][0]["participants"] == [
        {"person": "P1", "role": "Father", "own": False},
        {"person": "P3", "role": "Spouse", "own": False},
        {"person": "P6", "role": "Deceased", "own": True}]


@pytest.fixture
def base():
    conn = connect(":memory:")
    list(Executor(conn).run((EXAMPLES / "a_frederic_specht.gen").read_text(encoding="utf-8")))
    return conn


def _texts(text, conn):
    return [i["text"] for i in complete(text, len(text), conn)["items"]]


def test_completion_offers_the_roles_of_the_fact_type(base):
    assert _texts("from C1:\n    evidence Baptism M1 as ", base) == [
        "Baptized", "Father", "Godfather", "Godmother", "Mother", "Officiant", "Witness"]
    assert _texts("from C1:\n    evidence Name M1 as ", base) == ["Holder"]
    assert "Child" in _texts("from C1:\n    evidence Death M1 as ", base)
    # conclusion: the fact type of the question (Q3 is a Baptism)
    assert "Baptized" in _texts("from Q3:\n    conclude possible P1 as ", base)
    assert "Child" not in _texts("from Q3:\n    conclude possible P1 as ", base)
    assert _texts("conclude Q2 possible P1 as ", base) == ["Holder"]
    assert "HusbandFather" in _texts('question Marriage "m":\n    conclude possible P1 as ', base)


DEATH_CHILDREN = """\
@mother = person
@father = person
@son = person
@daughter = person
source "Register":
    citation locator "f. 1":
        mentions @mb, @mbf, @mbm
        @eb = evidence Birth @mb as Child, @mbf as Father, @mbm as Mother
        mentions @md, @mds, @mdc
        @ed = evidence Death @md as Deceased, @mds as Child, @mdc as Child
question Birth "b":
    conclude retained proved @son as Child, @father as Father, @mother as Mother supported by @eb
question Death "d":
    conclude retained proved @mother as Deceased, @son as Child supported by @ed
"""


def test_children_named_at_a_death():
    ex = Executor(connect(":memory:"))
    run(ex, DEATH_CHILDREN)
    run(ex, "identify M4 as P1 retained proved\nidentify M6 as P4 retained proved")
    (mother,) = run(ex, "show P1")
    union, alone = mother.family["unions"]     # the son is not listed twice
    assert union["spouse"]["code"] == "P2"
    (son,) = union["children"]
    assert son["code"] == "P3" and son["conclusions"] == ["K1", "K2"]
    assert alone["spouse"] is None
    (daughter,) = alone["children"]
    assert daughter["code"] == "P4" and daughter["conclusions"] == [] \
        and daughter["evidence"] == ["E2"]
    # the deceased is a parent of the children; the mother is one link
    (son,) = run(ex, "show P3")
    assert [(p["role"], p["code"]) for p in son.family["parents"]] == [
        ("Father", "P2"), ("Mother", "P1")]
    assert son.family["parents"][1]["conclusions"] == ["K1", "K2"]
    (daughter,) = run(ex, "show P4")
    assert [(p["role"], p["code"]) for p in daughter.family["parents"]] == [("Parent", "P1")]
    # the death of the mother is not the son's own death
    d = next(q for q in son.questions if q["fact_type"] == "Death")
    assert d["conclusions"][0]["participants"] == [
        {"person": "P1", "role": "Deceased", "own": True},
        {"person": "P3", "role": "Child", "own": False}]
    assert son.family["parents"][1]["death"] is None


def test_child_is_allowed_at_a_death_and_a_burial_only(ex):
    run(ex, "from C1:\n    evidence Death M1 as Deceased, M2 as Child")
    run(ex, "from C1:\n    evidence Burial M1 as Deceased, M2 as Child")
    with pytest.raises(DslError) as err:
        run(ex, "from C1:\n    evidence Marriage M1 as Child")
    assert "role Child is not allowed for Marriage" in str(err.value)

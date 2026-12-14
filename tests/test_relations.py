"""Links between mentions (`M1 as Daughter of M2`) and sex (grammar 0.16, schema 5).
Since grammar 0.27 each link is an evidence of relationship of its own."""

import sqlite3

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, RelationRef, RoleRef, parse
from genealocli.executor import DslError, Executor
from genealocli.help import help_for
from genealocli.relations import INVERSE, KIND_LABELS, RELATIONS

BASE = """\
new source "Register":
    new citation locator "baptism Marie":
        mentions @b_marie, @b_pierre, @b_anne
        @b_marie:
            baptized primary direct
                @b_pierre as Father, @b_anne as Mother
    new citation locator "baptism Joseph":
        mentions @j_joseph, @j_pierre, @j_anne, @j_jean
        @j_joseph:
            baptized primary direct
                @j_pierre as Father, @j_anne as Mother, @j_jean as Godfather, @j_jean as Uncle of @j_joseph
    new citation locator "death Pierre":
        mentions @d_pierre, @d_anne, @d_marie, @d_jean
        @d_pierre:
            @ed = died primary direct
                @d_marie as Declarant, @d_anne as Wife of @d_pierre, @d_marie as Daughter of @d_pierre, @d_jean as Brother of @d_pierre
@pierre = new person from @b_pierre proved
@anne = new person from @b_anne proved
@marie = new person from @b_marie proved
@joseph = new person from @j_joseph proved
@jean = new person from @j_jean proved
identify mention @j_pierre as @pierre retained probable
identify mention @j_anne as @anne retained probable
identify mention @d_pierre as @pierre retained probable
identify mention @d_anne as @anne retained probable
identify mention @d_marie as @marie retained probable
identify mention @d_jean as @jean retained probable
"""
# Codes: C1 M1-M3 E1 (baptism), E2 E3 (father, mother); C2 M4-M7 E4 (baptism), E5-E8
# (father, mother, godfather, uncle); C3 M8 (Pierre) M9 (Anne) M10 (Marie) M11 (Jean)
# E9 (death), E10-E12 (wife, daughter, brother).
# Persons: P1 Pierre, P2 Anne, P3 Marie, P4 Joseph, P5 Jean.


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    run(e, BASE)
    return e


# ------------------------------------------------------------------ list

def test_every_kind_has_an_inverse_and_labels():
    for label, (kind, sex, text) in RELATIONS.items():
        assert INVERSE[INVERSE[kind]] == kind
        assert kind in KIND_LABELS and sex in (None, "M", "F") and text.endswith(" de")


def test_reference_table_follows_the_list(ex):
    rows = {r[0]: (r[1], r[2]) for r in ex.conn.execute("SELECT label, kind, sex FROM relation_type")}
    assert rows == {k: (v[0], v[1]) for k, v in RELATIONS.items()}


# ------------------------------------------------------------------ syntax

def test_parse_role_and_link():
    (block,) = parse("from C1:\n    M1:\n        died M2 as Daughter of m1").statements
    (ev,) = block.items[0].items
    assert ev.involvements == (RoleRef("M1", "Deceased"),)
    assert ev.relations == (RelationRef("M2", "Daughter", "M1"),)


def test_subject_with_a_link():
    (block,) = parse("from C1:\n    M2:\n        named M2 as Son of M1").statements
    ev = block.items[0].items[0]
    assert ev.involvements == (RoleRef("M2", "Holder"),) and len(ev.relations) == 1


def test_link_needs_a_mention_after_of():
    with pytest.raises(DslSyntaxError, match="expected a mention code"):
        parse("from C1:\n    M2:\n        named M1 as Son of")


def test_link_in_a_conclusion():
    (k,) = parse("new conclusion for Q1 proved P1 as Father of P2 supported by E1").statements
    assert [(r.code, r.relation, r.target) for r in k.relations] == [("P1", "Father", "P2")]
    assert k.participations == ()


# ------------------------------------------------------------------ storage

def test_links_are_stored_as_written(ex):
    rows = [tuple(r) for r in ex.conn.execute(
        "SELECT x.id_evidence, x.id_mention, t.label, x.id_mention_to FROM mention_relation x"
        " JOIN relation_type t USING (id_relation_type) ORDER BY x.rowid")]
    assert rows == [("E2", "M2", "Father", "M1"), ("E3", "M3", "Mother", "M1"),
                    ("E5", "M5", "Father", "M4"), ("E6", "M6", "Mother", "M4"),
                    ("E7", "M7", "Godfather", "M4"), ("E8", "M7", "Uncle", "M4"),
                    ("E10", "M9", "Wife", "M8"), ("E11", "M10", "Daughter", "M8"),
                    ("E12", "M11", "Brother", "M8")]
    # each link is an evidence of relationship, of the quality of its fact
    assert {tuple(r) for r in ex.conn.execute(
        "SELECT f.label, e.information_quality, e.evidence_kind FROM mention_relation x"
        " JOIN evidence e ON e.code = x.id_evidence JOIN fact_type f USING (id_fact_type)")} \
        == {("Relationship", "primary", "direct")}


def test_sex_of_the_mentions_from_roles_and_links(ex):
    sexes = dict(ex.conn.execute("SELECT code, sex FROM mention"))
    assert sexes["M2"] == "M" and sexes["M3"] == "F"          # Father, Mother
    assert sexes["M7"] == "M"                                  # Godfather, Uncle of
    assert sexes["M9"] == "F" and sexes["M10"] == "F" and sexes["M11"] == "M"
    assert sexes["M1"] is None and sexes["M8"] is None         # Baptized, Deceased


def test_contrary_sex_is_refused(ex):
    with pytest.raises(DslError, match=r"M10 is already female \(E11: Daughter of M8\); "
                                       r"Son of M8 would make it male"):
        run(ex, "from C3:\n    M10:\n        named M10 as Son of M8")
    with pytest.raises(DslError, match="M1 is male"):
        run(ex, "from C1:\n    M1:\n        named M1 as Son of M2, M1 as Daughter of M2")


def test_duplicate_link_in_an_evidence_is_refused(ex):
    with pytest.raises(DslError, match="duplicate link: M10 as Daughter of M8"):
        run(ex, "from C3:\n    M10:\n        named M10 as Daughter of M8, M10 as daughter of M8")
    # the same link in another evidence is another statement of the document
    run(ex, "from C3:\n    M10:\n        named M10 as Daughter of M8")


def test_unknown_link_self_link_and_other_citation(ex):
    with pytest.raises(DslError, match="unknown link 'Foo'; known links: Father, Mother"):
        run(ex, "from C3:\n    M10:\n        named M10 as Foo of M8")
    with pytest.raises(DslError, match="cannot be linked to itself"):
        run(ex, "from C3:\n    M10:\n        named M10 as Daughter of M10")
    with pytest.raises(DslError, match="M1 belongs to citation C1, not C3"):
        run(ex, "from C3:\n    M10:\n        named M10 as Daughter of M1")


def test_version_4_base_is_upgraded(tmp_path):
    path = tmp_path / "base.db"
    conn = connect(str(path))
    run(Executor(conn), BASE)
    conn.close()
    raw = sqlite3.connect(path)       # back to version 4
    raw.execute("DROP TABLE mention_relation")
    raw.execute("DROP TABLE relation_type")
    raw.execute("ALTER TABLE mention DROP COLUMN sex")
    raw.execute("ALTER TABLE role DROP COLUMN sex")
    raw.execute("PRAGMA user_version = 4")
    raw.commit()
    raw.close()
    conn = connect(str(path))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 12
    # (the sex of the mentions came from the links, dropped with the table)
    assert conn.execute("SELECT COUNT(*) FROM relation_type").fetchone()[0] == len(RELATIONS)
    run(Executor(conn), "from C3:\n    M10:\n        named M10 as Daughter of M8")


# ------------------------------------------------------------------ show

def test_show_evidence_lists_the_links(ex):
    (e,) = run(ex, "show evidence E9")
    assert e.fact_type == "Death" and e.relations == []
    (e,) = run(ex, "show evidence E11")
    assert e.fact_type == "Relationship" and e.relations == [
        {"mention": "M10", "relation": "Daughter", "label": "fille de", "target": "M8",
             "target_name": None}]
    c3 = [c for c in e.chain["citations"] if c["code"] == "C3"][0]
    assert [x["code"] for x in c3["evidences"]] == ["E9", "E10", "E11", "E12"]
    assert {m["code"]: m["sex"] for m in c3["mentions"]}["M10"] == "F"


def test_show_mention_gives_links_both_ways_and_sex(ex):
    (m,) = run(ex, "show mention M8")
    assert m.sex == {"value": None, "sources": []}
    assert [(r["label"], r["mention"], r["direct"], r["written"]) for r in m.relations] == [
        ("conjoint de", "M9", False, "M9 épouse de M8"),
        ("père ou mère de", "M10", False, "M10 fille de M8"),
        ("frère ou sœur de", "M11", False, "M11 frère de M8")]
    (m,) = run(ex, "show mention M10")
    assert m.sex == {"value": "F", "sources": [{"evidence": "E11", "label": "fille de",
                                                "target": "M8", "target_name": None}]}
    assert [(r["label"], r["mention"], r["direct"]) for r in m.relations] == [
        ("fille de", "M8", True)]


def test_mention_with_a_link_only_lists_its_evidence(ex):
    run(ex, "from C3:\n    M9:\n        named M10 as Daughter of M9")
    (m,) = run(ex, "show mention M10")
    assert [(e["code"], e["roles"]) for e in m.evidences] == [
        ("E9", ["Declarant"]), ("E11", []), ("E14", [])]


def test_person_sex(ex):
    assert run(ex, "show person P3")[0].sex == {"value": "F", "mentions": [{"mention": "M10", "sex": "F"}]}
    assert run(ex, "show person P4")[0].sex["value"] is None
    run(ex, "from C1:\n    M1:\n        named M1 as Son of M2")       # M1 is Marie's baptism
    sex = run(ex, "show person P3")[0].sex
    assert sex["value"] == "conflict" and {m["mention"] for m in sex["mentions"]} == {"M1", "M10"}


def test_family_from_links(ex):
    jean = run(ex, "show person P5")[0].family
    # concluded automatically (proposed): the conclusion and its evidence
    assert [(s["code"], s["sex"], s["evidence"], s["conclusions"], s["status"])
            for s in jean["siblings"]] == [("P1", "M", ["E12"], ["K9"], "proposed")]
    assert [(o["label"], o["code"], o["evidence"]) for o in jean["others"]] == [
        ("parrain de", "P4", ["E7"]), ("oncle de", "P4", ["E8"])]
    pierre = run(ex, "show person P1")[0].family
    assert [(s["code"], s["evidence"]) for s in pierre["siblings"]] == [("P5", ["E12"])]
    assert pierre["unions"][0]["spouse"]["code"] == "P2"
    assert [c["code"] for c in pierre["unions"][0]["children"]] == ["P3", "P4"]
    joseph = run(ex, "show person P4")[0].family
    assert [(o["label"], o["code"]) for o in joseph["others"]] == [
        ("filleul ou filleule de", "P5"), ("neveu ou nièce de", "P5")]


def test_siblings_from_common_parents(ex):
    marie = run(ex, "show person P3")[0].family
    assert [(p["role"], p["code"]) for p in marie["parents"]] == [("Father", "P1"), ("Mother", "P2")]
    assert [(s["code"], s["evidence"]) for s in marie["siblings"]] == [("P4", ["E5", "E6"])]


def test_parent_from_a_link_only(ex):
    run(ex, "new source \"Census\":\n    new citation:\n        mentions @x, @y\n"
            "        @x:\n            lived at \"Paris\" @y as Son of @x\n"
            "@px = new person from @x proved\n@py = new person from @y proved")
    child = run(ex, "show person P7")[0].family
    assert [(p["role"], p["code"], p["evidence"]) for p in child["parents"]] == [
        ("Parent", "P6", ["E14"])]
    parent = run(ex, "show person P6")[0].family
    assert parent["unions"][0]["spouse"] is None
    assert [c["code"] for c in parent["unions"][0]["children"]] == ["P7"]


# ------------------------------------------------------------------ console

def test_completion_offers_links_in_an_evidence(ex):
    text = "from C3:\n    M8:\n        died M10 as Daugh"
    items = complete(text, len(text), ex.conn)["items"]
    assert [(i["text"], i["kind"]) for i in items] == [("Daughter", "lien"), ("DaughterInLaw", "lien")]
    text = "new conclusion for Q1 proved P1 as Daugh"
    assert complete(text, len(text), ex.conn)["items"] == []


def test_help_links():
    topic = help_for("help relations").topic
    assert topic.name == "relations" and "Daughter (fille de)" in topic.syntax
    assert help_for("aide sexe").topic.name == "relations"


def test_person_mentions_give_roles_and_links(ex):
    """show person P, Mentions: what each mention is in its evidences."""
    ids = {i["mention"]: i["roles"] for i in run(ex, "show person P5")[0].identifications}
    assert [(r["evidence"], r.get("link"), r["mention"]) for r in ids["M7"]] == [
        ("E7", "parrain de", "M4"), ("E8", "oncle de", "M4")]
    assert [(r["evidence"], r.get("link")) for r in ids["M11"]] == [("E12", "frère de")]
    pierre = {i["mention"]: i["roles"] for i in run(ex, "show person P1")[0].identifications}
    assert [(r["evidence"], r.get("link")) for r in pierre["M2"]] == [("E2", "père de")]
    # Only the links written from the mention: none from Pierre's death mention.
    assert pierre["M8"] == [{"evidence": "E9", "role": "Deceased"}]


def test_kinship_question_gives_the_link_it_asks_for(ex):
    """show person P and show Q title a kinship question by its link alone (« Père »),
    the web showing the answer as one pill; the other questions have none."""
    from genealocli.queries import _question_asks, person_dossier, question_sheet
    conn = ex.conn
    asks = [(q["fact_type"], q["asks"], q["about"]) for q in person_dossier(conn, "P3", "P3").questions]
    assert ("Relationship", "Père", ["P3"]) in asks and ("Relationship", "Mère", ["P3"]) in asks
    assert all(a is None for t, a, _ in asks if t != "Relationship")
    q = next(q["code"] for q in person_dossier(conn, "P3", "P3").questions if q["asks"] == "Père")
    assert question_sheet(conn, q, q).asks == "Père"
    # a link between two given persons keeps its label
    two = conn.execute("SELECT q.code FROM question q WHERE (SELECT COUNT(*) FROM question_person"
                       " qp WHERE qp.id_question = q.code) = 2").fetchone()
    assert two and _question_asks(conn, two[0]) is None

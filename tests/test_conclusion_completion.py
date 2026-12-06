"""A person created from a mention (or a retained identification) completes
the conclusions already made from its evidence (grammar rule 5 ter)."""

from genealocli.database import connect
from genealocli.executor import Executor

BASE = """\
source "Register":
    citation locator "baptism Jean":
        mentions @jean, @nico
        evidence Name primary direct @jean as Holder, given "Jean", family "Muller"
        evidence Name primary direct @nico as Holder, given "Nicolas", family "Muller"
        evidence Baptism primary direct @jean as Baptized, @nico as Father, on 12/03/1802
"""
# Codes: S1, C1, M1 Jean, M2 Nicolas, E1-E3.


def make():
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run(BASE))
    # no default question, so that the codes stay short: Q1 is the baptism
    list(ex.run("set default questions none\nperson from M1 proved\nquestion Baptism about P1"))
    return conn, ex


def participants(conn, k):
    return [tuple(r) for r in conn.execute("SELECT p.id_person, r.label FROM participation p JOIN role r"
                        " USING (id_role) WHERE id_conclusion = ? ORDER BY p.rowid",
                        (k,)).fetchall()]


def test_person_from_mention_completes_the_conclusion():
    conn, ex = make()
    (k,) = list(ex.run("conclude Q1 retained proved supported by E3"))
    assert any("M2" in s for s in k.skipped)
    (p2,) = list(ex.run("person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Baptized"), ("P2", "Father")]
    assert p2.completions == [{"kind": "ok", "text": "complété K1 · Baptême de Jean Muller : "
                                                     "Nicolas Muller (P2, père), d'après E3"}]
    assert p2.to_data()["completions"]


def test_other_fact_type_maps_the_role_by_kinship():
    conn, ex = make()
    list(ex.run('question Birth about P1\nconclude Q2 retained proved supported by E3'))
    list(ex.run("person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Child"), ("P2", "Father")]


def test_written_participants_are_not_completed():
    conn, ex = make()
    list(ex.run("conclude Q1 retained proved P1 as Baptized supported by E3"))
    (p2,) = list(ex.run("person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Baptized")]
    assert p2.completions[0]["kind"] == "skip"
    assert "participants écrits" in p2.completions[0]["text"]


def test_rejected_conclusion_is_left_alone():
    conn, ex = make()
    list(ex.run("conclude Q1 rejected proved supported by E3"))
    (p2,) = list(ex.run("person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Baptized")]
    assert p2.completions == [{"kind": "dim", "text": "K1 (écartée) laissée telle quelle"}]


def test_role_already_held_is_not_replaced():
    conn, ex = make()
    list(ex.run("person"))          # P2, written as the father
    list(ex.run("conclude Q1 retained proved supported by E3"))
    conn.execute("INSERT INTO participation SELECT 'K1', 'P2', id_role FROM role"
                 " WHERE label = 'Father'")
    (p3,) = list(ex.run("person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Baptized"), ("P2", "Father")]
    assert p3.completions[0]["kind"] == "skip"
    assert "le rôle père est déjà tenu par P2" in p3.completions[0]["text"]


def test_retained_identification_completes_too():
    conn, ex = make()
    list(ex.run("conclude Q1 retained proved supported by E3"))
    list(ex.run("person"))          # P2
    (c,) = list(ex.run("identify M2 as P2 probable"))
    assert c.completions is None and len(participants(conn, "K1")) == 1
    (c,) = list(ex.run("retain M2 as P2"))
    assert participants(conn, "K1")[-1] == ("P2", "Father")
    assert c.completions[0]["kind"] == "ok"
    # identify again: already a participant, nothing to say
    (c,) = list(ex.run("identify M2 as P2 retained proved"))
    assert c.completions is None


def test_nothing_to_complete_says_nothing():
    conn, ex = make()
    (p2,) = list(ex.run("person from M2 proved"))
    assert p2.completions is None
    assert "completions" not in p2.to_data()


LINKS = """\
set default questions Baptism
source "Register":
    citation locator "baptism Jean":
        mentions @jean, @nico, @anne
        evidence Baptism primary direct @jean as Baptized, {links}
"""


def run_links(links):
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run(LINKS.format(links=links)))
    list(ex.run("person from M1 proved"))
    return conn, ex


def test_link_to_the_baptized_counts_as_the_role():
    conn, ex = run_links("@nico as Father of @jean, @anne as Mother of @jean")
    list(ex.run("person from M3 proved"))                     # P2, the mother
    (k,) = list(ex.run("conclude Q1 retained proved supported by E1"))
    assert participants(conn, "K1") == [("P1", "Baptized"), ("P2", "Mother")]
    assert any("M2 (père) non repris" in s for s in k.skipped)
    (p3,) = [r for r in ex.run("person from M2 proved") if r.kind == "person"]
    assert participants(conn, "K1")[-1] == ("P3", "Father")
    assert p3.completions[0]["kind"] == "ok"


def test_inverse_link_takes_the_sex_of_the_parent():
    # `Son of` gives the sex of the son, not of the parent: no role
    conn, ex = run_links("@jean as Son of @nico")
    list(ex.run("person from M2 proved"))
    list(ex.run("conclude Q1 retained proved supported by E1"))
    assert participants(conn, "K1") == [("P1", "Baptized")]

"""A person created from a mention (or a retained identification) completes
the conclusions already made from its evidence (grammar rule 5 ter)."""

from genealocli.database import connect
from genealocli.executor import Executor

BASE = """\
new source "Register":
    new citation locator "baptism Jean":
        mentions @jean, @nico
        @jean:
            named given "Jean", family "Muller" primary direct
        @nico:
            named given "Nicolas", family "Muller" primary direct
        @jean:
            baptized on 12/03/1802 primary direct
                @nico as Witness
"""
# Codes: S1, C1, M1 Jean, M2 Nicolas, E1-E3.


def make():
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run(BASE))
    # no default question, so that the codes stay short: Q1 is the baptism
    list(ex.run("set default questions none\nnew person from M1 proved\nnew question Baptism about P1"))
    return conn, ex


def participants(conn, k):
    return [tuple(r) for r in conn.execute("SELECT p.id_person, r.label FROM participation p JOIN role r"
                        " USING (id_role) WHERE id_conclusion = ? ORDER BY p.rowid",
                        (k,)).fetchall()]


def test_person_from_mention_completes_the_conclusion():
    conn, ex = make()
    (k,) = list(ex.run("new conclusion for Q1 retained proved supported by E3"))
    assert any("M2" in s for s in k.skipped)
    (p2,) = list(ex.run("new person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Baptized"), ("P2", "Witness")]
    assert p2.completions == [{"kind": "ok", "text": "complété K1 · Baptême de Jean Muller : "
                                                     "Nicolas Muller (P2, témoin), d'après E3"}]
    assert p2.to_data()["completions"]


def test_other_fact_type_maps_the_role_by_kinship():
    conn, ex = make()
    list(ex.run('new question Birth about P1\nnew conclusion for Q2 retained proved supported by E3'))
    (p2,) = list(ex.run("new person from M2 proved"))
    # the baptized is the child; the witness of a baptism has no equivalent
    assert participants(conn, "K1") == [("P1", "Child")]
    assert p2.completions is None


def test_written_participants_are_not_completed():
    conn, ex = make()
    list(ex.run("new conclusion for Q1 retained proved P1 as Baptized supported by E3"))
    (p2,) = list(ex.run("new person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Baptized")]
    assert p2.completions[0]["kind"] == "skip"
    assert "participants écrits" in p2.completions[0]["text"]


def test_rejected_conclusion_is_left_alone():
    conn, ex = make()
    list(ex.run("new conclusion for Q1 rejected proved supported by E3"))
    (p2,) = list(ex.run("new person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Baptized")]
    # left untouched, and not named: rejected conclusions show only in Questions
    assert not p2.completions


def test_role_already_held_is_not_replaced():
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run('set default questions none\nnew source "Register":\n    new citation locator "m":\n'
                '        mentions @jean, @anne\n        @jean:\n'
                '            married @anne primary direct\n'
                'new person from @jean proved\nnew person\nnew question Marriage about P1\n'
                'identify mention M2 as P2 retained proved'))
    list(ex.run("new conclusion for Q1 retained proved supported by E1"))
    assert participants(conn, "K1") == [("P1", "Husband"), ("P2", "Wife")]
    list(ex.run("reject mention M2 as P2"))
    (p3,) = list(ex.run("new person from M2 proved"))
    assert participants(conn, "K1") == [("P1", "Husband"), ("P2", "Wife")]
    assert p3.completions[0]["kind"] == "skip"
    assert "le rôle épouse est déjà tenu par P2" in p3.completions[0]["text"]


def test_retained_identification_completes_too():
    conn, ex = make()
    list(ex.run("new conclusion for Q1 retained proved supported by E3"))
    list(ex.run("new person"))          # P2
    (c,) = list(ex.run("identify mention M2 as P2 probable"))
    assert c.completions is None and len(participants(conn, "K1")) == 1
    (c,) = list(ex.run("retain mention M2 as P2"))
    assert participants(conn, "K1")[-1] == ("P2", "Witness")
    assert c.completions[0]["kind"] == "ok"
    # identify again: already a participant, nothing to say
    (c,) = list(ex.run("identify mention M2 as P2 retained proved"))
    assert c.completions is None


def test_nothing_to_complete_says_nothing():
    conn, ex = make()
    (p2,) = list(ex.run("new person from M2 proved"))
    assert p2.completions is None
    assert "completions" not in p2.to_data()


LINKS = """\
set default questions Baptism
new source "Register":
    new citation locator "baptism Jean":
        mentions @jean, @nico, @anne
        @jean:
            baptized {links} primary direct
"""


def run_links(links):
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run(LINKS.format(links=links)))
    list(ex.run("new person from M1 proved"))
    return conn, ex


def relation_conclusions(conn):
    return [tuple(r) for r in conn.execute(
        "SELECT k.code, q.label, k.status, k.confidence, x.id_person, t.label, x.id_person_to,"
        " k.id_main_evidence FROM conclusion k JOIN question q ON q.code = k.id_question"
        " JOIN conclusion_relation x ON x.id_conclusion = k.code"
        " JOIN relation_type t ON t.id_relation_type = x.id_relation_type ORDER BY k.rowid")]


def test_relationship_is_concluded_when_both_mentions_have_their_person():
    conn, ex = run_links("@nico as Father, @anne as Mother of @jean")
    (p2,) = [r for r in ex.run("new person from M3 proved") if r.kind == "person"]
    assert p2.completions == [{"kind": "ok", "text":
        "conclu K2 · Mère de P1 (question créée) : P2 (P2) mère de P1 (P1), proposée, "
        "probable, d'après E3"}]
    list(ex.run("new person from M2 proved"))
    assert relation_conclusions(conn) == [
        ("K2", "Mère de P1", "proposed", "probable", "P2", "Mother", "P1", "E3"),
        ("K3", "Père de P1", "proposed", "probable", "P3", "Father", "P1", "E2")]
    # the baptism concluded later takes no parent: they are relationships ;
    # it replaces the automatic conclusion K1 of the same evidence
    list(ex.run("new conclusion for Q1 retained proved supported by E1"))
    assert participants(conn, "K1") == [("P1", "Baptized")]


def test_inverse_link_without_the_sex_of_the_parent():
    # `Son of` gives the sex of the son, not of the parent: a question about
    # the two persons, not « Père de … »
    conn, ex = run_links("@jean as Son of @nico")
    list(ex.run("new person from M2 proved"))
    assert relation_conclusions(conn) == [
        ("K2", "P1, fils de P2", "proposed", "probable", "P1", "Son", "P2", "E2")]

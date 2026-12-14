"""Relationship conclusions (grammar rule 5 quater, 0.27): concluded
automatically when both mentions of a relationship evidence have their
person, taken from the evidence or written in `conclude`, shown in the
family."""

import pytest

from genealocli import queries
from genealocli.database import connect
from genealocli.executor import Executor
from genealocli.results import DslError

BASE = """\
new source "Register":
    new citation locator "baptism Jean":
        mentions @b_jean, @b_nico
        @b_jean:
            baptized on 14/02/1785 primary direct
                @b_nico as Father
            named given "Jean", family "Muller" primary direct
    new citation locator "burial Judith":
        mentions @judith, @jean
        @judith:
            buried on 03/11/1821 primary direct
                @jean as Witness, @jean as Son of @judith
            named given "Judith", family "Roth" primary direct
set default questions none
new person from @b_jean proved
new person from @judith proved
new question Burial about P2
"""
# Codes: S1, C1 (M1 Jean, M2 Nicolas, E1 baptism, E2 father, E3 name),
# C2 (M3 Judith, M4 Jean, E4 burial, E5 son, E6 name), P1 Jean, P2 Judith,
# Q1 burial of Judith.


def make(extra=""):
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run(BASE + extra))
    return conn, ex


def links(conn, k):
    return [tuple(r) for r in conn.execute(
        "SELECT x.id_person, t.label, x.id_person_to FROM conclusion_relation x"
        " JOIN relation_type t USING (id_relation_type) WHERE id_conclusion = ?", (k,))]


def child_of_judith(conn):
    (u,) = queries.person_family(conn, "P2")["unions"]
    (c,) = u["children"]
    return c


def count(conn):
    return conn.execute("SELECT COUNT(*) FROM conclusion").fetchone()[0]


def test_link_concluded_when_the_mention_gets_its_person():
    conn, ex = make()
    assert count(conn) == 0
    c = child_of_judith(conn)
    assert c["code"] == "M4" and c["evidence"] == ["E5"] and c["status"] is None
    (i,) = list(ex.run("identify mention M4 as P1 retained probable"))
    assert i.completions == [{"kind": "ok", "text":
        "conclu K1 · Jean Muller, fils de Judith Roth (question créée) : Jean Muller (P1) "
        "fils de Judith Roth (P2), proposée, probable, d'après E5"}]
    assert links(conn, "K1") == [("P1", "Son", "P2")]
    c = child_of_judith(conn)
    assert c["code"] == "P1" and c["conclusions"] == ["K1"] and c["status"] == "proposed"


def test_conclude_takes_the_link_of_the_evidence():
    conn, ex = make("identify mention M4 as P1 retained probable\nreject conclusion K1\n")
    (k,) = list(ex.run("new conclusion for Q2 retained proved supported by E5"))
    assert links(conn, "K2") == [("P1", "Son", "P2")]
    assert k.links == ["lien repris de E5 : Jean Muller (P1) fils de Judith Roth (P2)"]
    assert child_of_judith(conn)["status"] == "retained"


def test_written_link_replaces_the_link_of_the_evidence():
    conn, ex = make("identify mention M4 as P1 retained probable\nnew person\nreject conclusion K1\n")
    (k,) = list(ex.run("new conclusion for Q2 retained proved P3 as Son of P2 supported by E5"))
    assert links(conn, "K2") == [("P3", "Son", "P2")]
    assert k.links[0].startswith("lien écrit : P3 fils de Judith Roth (P2)")
    assert "liens de E5 non repris : liens écrits dans la conclusion" in k.links


def test_written_link_errors():
    conn, ex = make("identify mention M4 as P1 retained probable\n")
    with pytest.raises(DslError, match="linked to itself"):
        list(ex.run("new conclusion for Q2 proved P1 as Son of P1 supported by E5"))
    with pytest.raises(DslError, match="unknown link"):
        list(ex.run("new conclusion for Q2 proved P1 as Nobody of P2 supported by E5"))
    with pytest.raises(DslError, match="duplicate link"):
        list(ex.run("new conclusion for Q2 proved P1 as Son of P2, P1 as Son of P2 supported by E5"))
    # a fact question takes no link: the links are relationships
    with pytest.raises(DslError):
        list(ex.run("new conclusion for Q1 proved P1 as Son of P2 supported by E4"))


def test_rejected_conclusion_does_not_count():
    conn, ex = make("identify mention M4 as P1 retained probable\nreject conclusion K1\n")
    c = child_of_judith(conn)
    assert c["conclusions"] == [] and c["evidence"] == ["E5"]


def test_two_mentions_of_one_person_are_not_concluded():
    conn, ex = make("identify mention M4 as P2 retained possible\n")
    assert count(conn) == 0


def test_burial_conclusion_takes_no_link():
    conn, ex = make("identify mention M4 as P1 retained probable\n")
    list(ex.run("new conclusion for Q1 retained proved supported by E4"))
    assert links(conn, "K2") == []


def test_dossier_lists_the_relationship_in_both_persons():
    conn, ex = make("identify mention M4 as P1 retained probable\n")
    for p in ("P1", "P2"):
        (q,) = [q for q in queries.person_dossier(conn, p, p).questions if q["code"] == "Q2"]
        assert q["fact_type"] == "Relationship"
        assert q["conclusions"][0]["relations"] == [
            {"person": "P1", "name": "Jean Muller", "label": "fils de", "to": "P2",
             "to_name": "Judith Roth"}]

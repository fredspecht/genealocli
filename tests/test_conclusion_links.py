"""Links between persons in the conclusions (grammar rule 5 quater): taken
from the links between mentions of the main evidence, written in `conclude`,
completed when a mention gets its person, shown in the family."""

import sqlite3

import pytest

from genealocli import queries
from genealocli.database import connect
from genealocli.executor import Executor
from genealocli.results import DslError

BASE = """\
source "Register":
    citation locator "baptism Jean":
        mentions @b_jean, @b_nico
        evidence Baptism primary direct @b_jean as Baptized, @b_nico as Father, on 14/02/1785
        evidence Name primary direct @b_jean as Holder, given "Jean", family "Muller"
    citation locator "burial Judith":
        mentions @judith, @jean
        evidence Burial primary direct @judith as Deceased, @jean as Witness, @jean as Son of @judith, on 03/11/1821
        evidence Name primary direct @judith as Holder, given "Judith", family "Roth"
set default questions none
person from @b_jean proved
person from @judith proved
question Burial about P2
"""
# Codes: S1, C1 (M1 Jean, M2 Nicolas, E1-E2), C2 (M3 Judith, M4 Jean, E3 burial, E4),
# P1 Jean, P2 Judith, Q1 burial of Judith.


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


def test_link_taken_from_the_main_evidence():
    conn, ex = make("identify M4 as P1 retained probable\n")
    (k,) = list(ex.run("conclude Q1 retained proved supported by E3"))
    assert links(conn, "K1") == [("P1", "Son", "P2")]
    assert k.links == ["lien repris de E3 : Jean Muller (P1) fils de Judith Roth (P2)"]
    c = child_of_judith(conn)
    assert c["code"] == "P1" and c["conclusions"] == ["K1"] and c["status"] == "retained"


def test_without_conclusion_the_link_is_evidence_only():
    conn, ex = make("identify M4 as P1 retained probable\n")
    c = child_of_judith(conn)
    assert c["conclusions"] == [] and c["evidence"] == ["E3"] and c["status"] is None


def test_link_waits_for_the_person_then_is_completed():
    conn, ex = make()
    (k,) = list(ex.run("conclude Q1 retained proved supported by E3"))
    assert links(conn, "K1") == []
    assert k.links is None
    assert ("lien M4 fils de Judith Roth (P2) non repris : aucune identification retenue "
            "pour M4 ; il sera complété avec elle") in k.skipped
    (i,) = list(ex.run("identify M4 as P1 retained probable"))
    assert links(conn, "K1") == [("P1", "Son", "P2")]
    assert {"kind": "ok", "text": "complété K1 · Inhumation de Judith Roth : lien Jean Muller (P1) "
                                  "fils de Judith Roth (P2), d'après E3"} in i.completions


def test_written_link_replaces_the_links_of_the_evidence():
    conn, ex = make("identify M4 as P1 retained probable\nperson\n")
    (k,) = list(ex.run("conclude Q1 retained proved P3 as Son of P2 supported by E3"))
    assert links(conn, "K1") == [("P3", "Son", "P2")]
    assert k.links[0].startswith("lien écrit : P3 fils de Judith Roth (P2)")
    assert "liens de E3 non repris : liens écrits dans conclude" in k.links
    # the participants are still taken: a separate category
    assert conn.execute("SELECT COUNT(*) FROM participation WHERE id_conclusion = 'K1'").fetchone()[0] == 2


def test_written_links_are_not_completed():
    conn, ex = make("person\n")
    list(ex.run("conclude Q1 retained proved P3 as Son of P2 supported by E3"))
    (i,) = list(ex.run("identify M4 as P1 retained probable"))
    assert links(conn, "K1") == [("P3", "Son", "P2")]
    assert any("liens écrits dans conclude" in l["text"] for l in i.completions)


def test_written_link_errors():
    conn, ex = make()
    with pytest.raises(DslError, match="linked to itself"):
        list(ex.run("conclude Q1 proved P1 as Son of P1 supported by E3"))
    with pytest.raises(DslError, match="unknown link"):
        list(ex.run("conclude Q1 proved P1 as Nobody of P2 supported by E3"))
    with pytest.raises(DslError, match="duplicate link"):
        list(ex.run("conclude Q1 proved P1 as Son of P2, P1 as Son of P2 supported by E3"))


def test_rejected_conclusion_does_not_count():
    conn, ex = make("identify M4 as P1 retained probable\n")
    list(ex.run("conclude Q1 retained proved supported by E3\nreject K1"))
    c = child_of_judith(conn)
    assert c["conclusions"] == [] and c["evidence"] == ["E3"]


def test_two_mentions_of_one_person_are_not_linked():
    conn, ex = make("identify M4 as P2 retained possible\n")
    (k,) = list(ex.run("conclude Q1 retained proved supported by E3"))
    assert links(conn, "K1") == []
    assert "lien M4 fils de M3 non repris : les deux mentions sont identifiées à P2" in k.skipped


def test_link_already_said_by_a_role_is_not_written_twice():
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run("""\
source "Register":
    citation locator "baptism Jean":
        mentions @jean, @nico
        evidence Baptism primary direct @jean as Baptized, @nico as Father of @jean
set default questions none
person from @jean proved
person from @nico proved
question Baptism about P1
conclude Q1 retained proved supported by E1
"""))
    assert [tuple(r) for r in conn.execute(
        "SELECT p.id_person, r.label FROM participation p JOIN role r USING (id_role)")] \
        == [("P1", "Baptized"), ("P2", "Father")]
    assert links(conn, "K1") == []


def test_other_fact_type_still_takes_the_links():
    conn, ex = make("identify M4 as P1 retained probable\nquestion Death about P2\n")
    list(ex.run("conclude Q2 retained probable supported by E3"))
    assert links(conn, "K1") == [("P1", "Son", "P2")]


def test_dossier_lists_the_links_of_a_conclusion():
    conn, ex = make("identify M4 as P1 retained probable\n")
    list(ex.run("conclude Q1 retained proved supported by E3"))
    d = queries.person_dossier(conn, "P2", "P2")
    (q,) = [q for q in d.questions if q["code"] == "Q1"]
    # Jean is only a witness (and son) at the burial: not one of his questions
    assert "Q1" not in [q["code"] for q in queries.person_dossier(conn, "P1", "P1").questions]
    assert q["conclusions"][0]["relations"] == [
        {"person": "P1", "name": "Jean Muller", "label": "fils de", "to": "P2", "to_name": "Judith Roth"}]


def test_migration_takes_the_links_of_existing_conclusions(tmp_path):
    path = str(tmp_path / "old.db")
    conn, ex = make("identify M4 as P1 retained probable\n")
    list(ex.run("conclude Q1 retained proved supported by E3"))
    conn.execute(f"VACUUM INTO '{path}'")
    raw = sqlite3.connect(path)
    raw.execute("DELETE FROM conclusion_relation")
    raw.execute("ALTER TABLE conclusion DROP COLUMN relations_written")
    raw.execute("DROP TABLE conclusion_relation")
    raw.execute("PRAGMA user_version = 6")
    raw.commit()
    raw.close()
    migrated = connect(path)
    assert migrated.execute("PRAGMA user_version").fetchone()[0] == 7
    assert links(migrated, "K1") == [("P1", "Son", "P2")]

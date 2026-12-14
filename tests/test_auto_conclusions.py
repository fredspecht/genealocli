"""A mention that gets its person concludes its evidences on the person's
questions (grammar rule 5 sexies)."""

from genealocli.database import connect
from genealocli.executor import Executor

JOHANN = """\
set default questions Name, Birth, Death, Burial, Occupation
new source "Registre":
    new citation locator "baptême":
        mentions @hans
        @hans:
            named given "Johann" primary direct
new person from M1 proved
new source "Registre des sépultures":
    new citation locator "sépulture":
        mentions @johann
        @johann:
            buried on 28/11/1652 at "Barr" age 49y primary direct
            worked as "Gastgeber zum Hechten" primary direct
            born on about 1603 at "Sainte-Marie-aux-Mines" secondary direct
"""
# Codes: P1, Q1 Name, Q2 Birth, Q3 Death, Q4 Burial, Q5 Occupation; K1 the name
# (E1); M2, E2 burial, E3 occupation, E4 birth.


def run(ex, text):
    return list(ex.run(text))


def conclusions(conn):
    return [tuple(r) for r in conn.execute(
        "SELECT k.code, k.id_question, k.status, k.confidence, k.id_main_evidence"
        " FROM conclusion k ORDER BY k.rowid")]


def make():
    ex = Executor(connect(":memory:"))
    run(ex, JOHANN)
    return ex.conn, ex


def test_identification_concludes_each_evidence():
    conn, ex = make()
    assert conclusions(conn) == [("K1", "Q1", "proposed", "possible", "E1")]
    (c,) = run(ex, "identify mention M2 as P1 retained proved")
    texts = [x["text"] for x in c.completions]
    assert texts[0] == "conclu K2 · Inhumation de Johann d'après E2, proposée, possible : " \
                       "Johann (P1, défunt) ; 28/11/1652"
    assert texts[1] == "K2 : lieu « Barr » non repris (aucun lieu de ce nom)"
    assert texts[2] == "conclu K3 · Profession de Johann d'après E3, proposée, possible : " \
                       "Johann (P1, titulaire) ; profession « Gastgeber zum Hechten »"
    assert texts[3].startswith("conclu K4 · Naissance de Johann d'après E4")
    assert texts[-1].startswith("conclu K5 · Naissance de Johann : vers 1603")   # the age
    assert conclusions(conn)[1:] == [
        ("K2", "Q4", "proposed", "possible", "E2"), ("K3", "Q5", "proposed", "possible", "E3"),
        ("K4", "Q2", "proposed", "possible", "E4"), ("K5", "Q2", "proposed", "possible", "E2")]
    assert [tuple(r) for r in conn.execute(
        "SELECT id_person, id_role FROM participation WHERE id_conclusion = 'K3'")] == [
        ("P1", conn.execute("SELECT id_role FROM role WHERE label = 'Holder'").fetchone()[0])]
    # identify again: already concluded, nothing new
    (c,) = run(ex, "identify mention M2 as P1 retained proved")
    assert c.completions is None


def test_no_question_of_that_type_no_conclusion():
    conn, ex = make()
    run(ex, "set default questions none")
    run(ex, "new person from M2 proved")      # P2, no question but the computed birth
    assert [c[4] for c in conclusions(conn)] == ["E1", "E2"]


def test_proposed_identification_concludes_nothing():
    conn, ex = make()
    (c,) = run(ex, "identify mention M2 as P1 proposed possible")
    assert c.completions is None and len(conclusions(conn)) == 1


def test_conclude_replaces_the_automatic_conclusion():
    conn, ex = make()
    run(ex, "identify mention M2 as P1 retained proved")
    (k,) = run(ex, "new conclusion for Q5 retained proved supported by E3")
    assert k.code == "K3" and k.skipped == ["remplace la conclusion automatique K3 d'après E3"]
    assert ("K3", "Q5", "retained", "proved", "E3") in conclusions(conn)
    assert len(conclusions(conn)) == 5
    # undo gives the automatic conclusion back
    run(ex, "undo")
    assert ("K3", "Q5", "proposed", "possible", "E3") in conclusions(conn)


def test_conclude_on_several_evidences_replaces_each_automatic_one():
    conn, ex = make()
    run(ex, "identify mention M2 as P1 retained proved")
    (k,) = run(ex, "new conclusion for Q2 retained probable supported by E4, E2")
    # K4 (E4) is replaced; K5, the birth computed from the age, is no automatic
    # conclusion of E2 and stays
    assert k.code == "K4"
    assert [c for c in conclusions(conn) if c[1] == "Q2"] == [
        ("K5", "Q2", "proposed", "possible", "E2"), ("K4", "Q2", "retained", "probable", "E4")]


def test_a_changed_conclusion_is_not_replaced():
    conn, ex = make()
    run(ex, "identify mention M2 as P1 retained proved")
    run(ex, "retain conclusion K3")
    (k,) = run(ex, "new conclusion for Q5 proposed probable supported by E3")
    assert k.code == "K6" and not k.skipped


def test_evidence_written_after_the_identification():
    conn, ex = make()
    run(ex, "identify mention M2 as P1 retained proved")
    (e,) = run(ex, 'from C2:\n    @johann:\n        lived at "Barr" primary direct')
    assert e.computed is None                  # no Residence question
    run(ex, "new question Residence about P1")     # Q6
    (e,) = run(ex, 'from C2:\n    @johann:\n        worked as "Wirt" primary direct')
    assert e.computed[0]["text"].startswith("conclu K6 · Profession de Johann d'après E6")


MARRIAGES = """\
set default questions Marriage
new source "Registre":
    new citation locator "mariage 1":
        mentions @jean, @anne
        @jean:
            named given "Jean" primary direct
            married @anne on 12/01/1700 primary direct
    new citation locator "mariage 2":
        mentions @jean2, @cath
        @cath:
            named given "Catherine" primary direct
        @jean2:
            married @cath on 03/05/1710 primary direct
new person from M1 proved
"""
# M1 Jean, M2 Anne, M3 Jean (2), M4 Catherine; E1 name, E2 marriage 1, E3 name,
# E4 marriage 2; P1 Jean, Q1 his Marriage question.


def test_a_marriage_goes_to_the_question_of_the_two_spouses():
    ex = Executor(connect(":memory:"))
    run(ex, MARRIAGES)
    conn = ex.conn
    assert [c[:2] + c[4:] for c in conclusions(conn)] == [("K1", "Q1", "E2")]
    run(ex, "set default questions none\nnew person from M4 proved")     # P2, no question
    run(ex, "new question Marriage about P2\nnew question Marriage about P1, P2")   # Q2, Q3
    (c,) = run(ex, "identify mention M3 as P1 retained proved")
    # Q1, Jean's own question, would do; Q3, of Jean and Catherine, comes first
    assert c.completions[-1]["text"].startswith("conclu K2 · Mariage de Jean et Catherine")
    assert [c[:2] + c[4:] for c in conclusions(conn)] == [("K1", "Q1", "E2"), ("K2", "Q3", "E4")]
    # Catherine takes part: her question Q2 gets nothing
    run(ex, "identify mention M4 as P2 retained proved")
    assert len(conclusions(conn)) == 2


def test_a_question_with_another_spouse_is_not_taken():
    ex = Executor(connect(":memory:"))
    run(ex, MARRIAGES)
    run(ex, "set default questions none\nnew person from M2 proved\nnew person from M4 proved")  # P2, P3
    run(ex, 'new question Marriage about P1, P2')        # Q2: Jean and Anne
    (c,) = run(ex, "identify mention M3 as P1 retained proved")
    # Q1 (Jean alone) is taken, not Q2, the question of Jean and Anne
    assert ("K2", "Q1", "E4") in [c[:2] + c[4:] for c in ex.conn.execute(
        "SELECT code, id_question, status, confidence, id_main_evidence FROM conclusion")]

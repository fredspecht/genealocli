"""Grammar 0.18, rule 5 bis: a conclusion takes from its main evidence what it
does not write (participants, date, place, attributes), category by category."""

import pytest

from genealocli.database import connect
from genealocli.executor import DslError, Executor
from genealocli.results import Created

BASE = '''@itt = place "Ittenheim" type municipality
source "Registre":
    citation locator "a1":
        mentions @m_jean, @m_michel, @m_marie, @m_parrain
        @e1 = evidence Baptism primary direct @m_jean as Baptized, @m_michel as Father, @m_marie as Mother, @m_parrain as Godfather, on 12/03/1755 written "12 mars 1755", at "ittenheim"
        @n1 = evidence Name primary direct @m_jean as Holder, given "Jean", family "Specht"
    citation locator "a2":
        mentions @m_anne, @m_pierre
        @e2 = evidence Burial primary direct @m_anne as Deceased, @m_pierre as Spouse, on about 1785 (julian), at "Strasbourg"
@jean = person from @m_jean proved
@michel = person from @m_michel proved
@marie = person from @m_marie proved
@anne = person from @m_anne proved
@pierre = person from @m_pierre proved
@q_name = question Name "Nom de Jean" about @jean
@q_bapt = question Baptism "Baptême de Jean" about @jean
@q_birth = question Birth "Naissance de Jean" about @jean
@q_burial = question Burial "Inhumation d'Anne" about @anne
@q_death = question Death "Décès d'Anne" about @anne
'''


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    list(e.run(BASE))
    return e


def conclude(ex, text) -> Created:
    return [r for r in ex.run(text) if isinstance(r, Created)][-1]


def participants(ex, k):
    return ex.conn.execute(
        "SELECT p.id_person, r.label FROM participation p JOIN role r USING (id_role)"
        " WHERE id_conclusion = ? ORDER BY p.rowid", (k,)).fetchall()


def dates(ex, k):
    return ex.conn.execute(
        "SELECT d.bound, d.year, d.month, d.day, d.qualifier, c.label, d.original_text"
        " FROM genealogical_date d JOIN calendar c USING (id_calendar)"
        " WHERE id_conclusion = ? ORDER BY bound", (k,)).fetchall()


def place(ex, k):
    return ex.conn.execute("SELECT id_place FROM conclusion WHERE code = ?", (k,)).fetchone()[0]


def attributes(ex, k):
    return ex.conn.execute(
        "SELECT t.label, a.value FROM conclusion_attribute a JOIN attribute_type t"
        " USING (id_attribute_type) WHERE id_conclusion = ? ORDER BY rank", (k,)).fetchall()


def test_same_type_takes_everything(ex):
    k = conclude(ex, "conclude @q_bapt retained proved supported by @e1")
    assert [tuple(r) for r in participants(ex, k.code)] == [
        ("P1", "Baptized"), ("P2", "Father"), ("P3", "Mother")]
    # the date, without the text as written (evidence only)
    assert [tuple(r) for r in dates(ex, k.code)] == [
        ("start", 1755, 3, 12, "exact", "Gregorian", None)]
    assert place(ex, k.code) == "L1"            # "ittenheim": case ignored
    assert k.inherited == ("repris de E1 : Jean Specht (P1, baptisé), P2 (père), P3 (mère) ; "
                           "12/03/1755 ; Ittenheim (L1)")
    # the godfather has no retained identification: left out, and said so
    assert k.skipped == ["M4 (parrain) non repris : aucune identification retenue "
                         "(identify M4 as …)"]
    data = k.to_data()
    assert data["inherited"].startswith("repris de E1") and len(data["skipped"]) == 1


def test_name_attributes_and_person_name(ex):
    k = conclude(ex, "from @q_name:\n    conclude retained proved supported by @n1")
    assert [tuple(r) for r in participants(ex, k.code)] == [("P1", "Holder")]
    assert [tuple(r) for r in attributes(ex, k.code)] == [
        ("Given name", "Jean"), ("Family name", "Specht")]
    assert k.inherited == 'repris de E2 : Jean Specht (P1, titulaire) ; prénom « Jean », nom « Specht »'
    # the name written in the mentions of the person is shown
    k2 = conclude(ex, "conclude @q_bapt retained proved supported by @e1")
    assert k2.inherited.startswith("repris de E1 : Jean Specht (P1, baptisé), P2 (père)")


def test_written_category_replaces_only_itself(ex):
    k = conclude(ex, "conclude @q_bapt proposed probable on about 03/1755 supported by @e1")
    assert [tuple(r)[:5] for r in dates(ex, k.code)] == [("start", 1755, 3, None, "about")]
    assert len(participants(ex, k.code)) == 3 and place(ex, k.code) == "L1"
    assert "12/03/1755" not in k.inherited


def test_written_participants_take_none(ex):
    k = conclude(ex, "conclude @q_bapt proposed possible @jean as Baptized supported by @e1")
    assert [tuple(r) for r in participants(ex, k.code)] == [("P1", "Baptized")]
    assert place(ex, k.code) == "L1" and len(dates(ex, k.code)) == 1
    assert k.skipped is None                    # the godfather was not looked at


def test_nothing_taken_when_all_written(ex):
    k = conclude(ex, "conclude @q_name proved @jean as Holder, given \"Jean\" supported by @n1")
    assert k.inherited is None and k.skipped is None
    assert [tuple(r) for r in attributes(ex, k.code)] == [("Given name", "Jean")]


def test_other_fact_type_takes_participants_by_kinship(ex):
    k = conclude(ex, "conclude @q_birth retained proved on 11/03/1755, at @itt supported by @e1")
    assert [tuple(r) for r in participants(ex, k.code)] == [
        ("P1", "Child"), ("P2", "Father"), ("P3", "Mother")]
    assert [tuple(r)[:4] for r in dates(ex, k.code)] == [("start", 1755, 3, 11)]
    assert k.skipped == ["M4 (parrain) non repris : pas de rôle équivalent pour Naissance"]


def test_other_fact_type_takes_no_date_nor_place(ex):
    k = conclude(ex, "conclude @q_birth proposed possible supported by @e1")
    assert dates(ex, k.code) == [] and place(ex, k.code) is None
    assert len(participants(ex, k.code)) == 3


def test_burial_to_death_keeps_roles(ex):
    k = conclude(ex, "conclude @q_death proposed probable supported by @e2")
    assert [tuple(r) for r in participants(ex, k.code)] == [("P4", "Deceased"), ("P5", "Spouse")]
    assert dates(ex, k.code) == []


def test_place_without_normalized_place_is_left_out(ex):
    k = conclude(ex, "conclude @q_burial retained proved supported by @e2")
    assert place(ex, k.code) is None
    assert k.skipped == ["lieu « Strasbourg » non repris (aucun lieu de ce nom) : "
                         "ajoutez at LIEU"]
    # the date keeps its qualifier and calendar
    assert [tuple(r)[:6] for r in dates(ex, k.code)] == [
        ("start", 1785, None, None, "about", "Julian")]


def test_ambiguous_place_is_left_out(ex):
    list(ex.run('place "Ittenheim" type parish'))
    k = conclude(ex, "conclude @q_bapt retained proved supported by @e1")
    assert place(ex, k.code) is None
    assert any("plusieurs lieux de ce nom : L1, L2" in s for s in k.skipped)


def test_main_mention_without_retained_identification_is_an_error(ex):
    list(ex.run("reject @m_jean as @jean"))
    with pytest.raises(DslError) as err:
        list(ex.run("conclude @q_bapt retained proved supported by @e1"))
    assert "M1 (Baptized)" in str(err.value) and "no retained identification" in str(err.value)
    assert ex.conn.execute("SELECT COUNT(*) FROM conclusion").fetchone()[0] == 0
    # writing the participants is the way out
    k = conclude(ex, "conclude @q_bapt retained proved @jean as Baptized supported by @e1")
    assert participants(ex, k.code)[0][0] == "P1"


def test_values_are_copied(ex):
    k = conclude(ex, "conclude @q_bapt retained proved supported by @e1")
    list(ex.run("reject @m_michel as @michel"))
    assert ("P2", "Father") in [tuple(r) for r in participants(ex, k.code)]

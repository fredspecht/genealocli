"""Ends of the life lines of show P (Chronologie): birth else baptism, death
else burial, from a retained conclusion, a proposed one, then an evidence."""
from genealocli.database import connect
from genealocli.executor import Executor
from genealocli.queries import person_family

SCRIPT = '''
@itt = new place "Ittenheim" type municipality
@src = new source "Registre" type "parish register" classification original
from @src:
    new citation locator "1" text "Baptême de Jean":
        mentions @m1_jean, @m1_pere
        @m1_jean:
            @e1 = baptized on 12/03/1755 at "Ittenheim" primary direct
                @m1_pere as Father
        @m1_pere:
            @n1 = named given "Michel", family "Specht" primary direct
    new citation locator "2" text "Baptême de Pierre":
        mentions @m2_pierre, @m2_pere
        @m2_pierre:
            @e2 = baptized on 20/08/1758 at "Ittenheim" primary direct
                @m2_pere as Father
    new citation locator "3" text "Inhumation de Michel":
        mentions @m3_pere
        @m3_pere:
            @e3 = buried on 05/05/1772 at "Ittenheim" primary direct
@jean = new person from @m1_jean proved
@pere = new person from @m1_pere proved
@pierre = new person from @m2_pierre proved
identify mention @m2_pere as @pere retained proved
identify mention @m3_pere as @pere retained proved
new question Baptism about @jean:
    new conclusion retained proved supported by @e1
new question Burial about @pere:
    new conclusion proposed probable supported by @e3
'''


def test_life_line_falls_back_on_baptism_burial_proposed_and_evidence():
    ex = Executor(connect(":memory:"))
    list(ex.run(SCRIPT))
    f = person_family(ex.conn, "P1")
    # the person: no birth, a retained baptism
    assert {k: f["line"]["birth"][k] for k in ("type", "date", "status")} == \
        {"type": "Baptism", "date": "12/03/1755", "status": "retained"}
    (pere,) = f["parents"]
    # the father: no death, a proposed burial
    assert {k: pere["line"]["death"][k] for k in ("type", "date", "status")} == \
        {"type": "Burial", "date": "05/05/1772", "status": "proposed"}
    (pierre,) = f["siblings"]
    # the brother: no conclusion at all, the baptism evidence of his mention
    assert pierre["line"]["birth"]["type"] == "Baptism" and pierre["line"]["birth"]["status"] == "evidence"
    assert pierre["line"]["birth"]["date"] == "20/08/1758" and pierre["line"]["death"] is None


def test_death_concluded_from_evidences_of_other_types_ends_the_line():
    # Q3 Décès concluded from a residence and a death "before": the conclusion
    # has no principal (participants not inherited), its question is about P1
    ex = Executor(connect(":memory:"))
    list(ex.run('''
@src = new source "Registre" type "parish register" classification original
from @src:
    new citation locator "1" text "Baptême de Jean":
        mentions @m1
        @m1:
            @e1 = baptized on 12/03/1600 at "Ittenheim" primary direct
    new citation locator "2" text "Jean vivant en 1626":
        mentions @m2
        @m2:
            @e2 = lived at "Ittenheim" on 25/06/1626 primary direct
    new citation locator "3" text "Feu Jean en 1646":
        mentions @m3
        @m3:
            @e3 = died on before 10/06/1646 secondary indirect
@jean = new person from @m1 proved
identify mention @m2 as @jean retained probable
identify mention @m3 as @jean retained probable
from @jean_death:
    new conclusion retained possible on between 25/06/1626 and 10/06/1646 supported by @e2, @e3
'''))
    death = person_family(ex.conn, "P1")["line"]["death"]
    assert (death["type"], death["date"], death["status"]) == ("Death", "entre 25/06/1626 et 10/06/1646", "retained")

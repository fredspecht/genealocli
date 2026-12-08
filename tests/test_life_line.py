"""Ends of the life lines of show P (Chronologie): birth else baptism, death
else burial, from a retained conclusion, a proposed one, then an evidence."""
from genealocli.database import connect
from genealocli.executor import Executor
from genealocli.queries import person_family

SCRIPT = '''
@itt = place "Ittenheim" type municipality
@src = source "Registre" type "parish register" classification original
from @src:
    citation locator "1" text "Baptême de Jean":
        mentions @m1_jean, @m1_pere
        @m1_jean:
            @e1 = baptized on 12/03/1755 at "Ittenheim" primary direct
                @m1_pere as Father
        @m1_pere:
            @n1 = named given "Michel", family "Specht" primary direct
    citation locator "2" text "Baptême de Pierre":
        mentions @m2_pierre, @m2_pere
        @m2_pierre:
            @e2 = baptized on 20/08/1758 at "Ittenheim" primary direct
                @m2_pere as Father
    citation locator "3" text "Inhumation de Michel":
        mentions @m3_pere
        @m3_pere:
            @e3 = buried on 05/05/1772 at "Ittenheim" primary direct
@jean = person from @m1_jean proved
@pere = person from @m1_pere proved
@pierre = person from @m2_pierre proved
identify @m2_pere as @pere retained proved
identify @m3_pere as @pere retained proved
question Baptism about @jean:
    conclude retained proved supported by @e1
question Burial about @pere:
    conclude proposed probable supported by @e3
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

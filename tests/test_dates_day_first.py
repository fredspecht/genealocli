"""Dates typed day first (DD/MM/YYYY, MM/YYYY), grammar 0.17; ISO stays accepted."""

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DateSpec, DslSyntaxError, IsoDate, parse
from genealocli.executor import Executor
from genealocli.highlight import Date, GenealogyDslLexer


def date_of(text):
    ev = parse("from C1:\n    M1:\n        born on " + text).statements[0].items[0].items[0]
    return ev.start


@pytest.mark.parametrize("text, expected", [
    ("31/05/1986", IsoDate(1986, 5, 31)),
    ("5/3/1850", IsoDate(1850, 3, 5)),
    ("05/1850", IsoDate(1850, 5)),
    ("3/1850", IsoDate(1850, 3)),
    ("1850", IsoDate(1850)),
    ("1986-05-31", IsoDate(1986, 5, 31)),
    ("1850-05", IsoDate(1850, 5)),
])
def test_day_first_and_iso_give_the_same_date(text, expected):
    assert date_of(text).first == expected


def test_qualifiers_between_and_calendars():
    assert date_of("about 12/03/1850 (julian)") == DateSpec(IsoDate(1850, 3, 12), "about",
                                                            calendar="julian")
    assert date_of("between 03/1850 and 1860-05") == DateSpec(
        IsoDate(1850, 3), "between", IsoDate(1860, 5))
    assert date_of("12/01/0002 (republican)").first == IsoDate(2, 1, 12)


@pytest.mark.parametrize("text", ["12/03/50", "12/03", "1850/03/12", "123/03/1850",
                                  "12/03/1850/1", "12-03-1850"])
def test_invalid_shapes(text):
    with pytest.raises(DslSyntaxError) as err:
        date_of(text)
    assert "DD/MM/YYYY" in err.value.message


def test_until_and_stored_values():
    ex = Executor(connect(":memory:"))
    script = ('new source "Registre" type "church register":\n'
              '    new citation locator "f. 1":\n'
              '        mentions @m\n'
              '        @m:\n            lived at "Barr" on 1/2/1850 until 31/12/1852\n')
    list(ex.run(script))
    rows = ex.conn.execute("SELECT year, month, day FROM genealogical_date"
                           " ORDER BY julian_day_min").fetchall()
    assert [tuple(r) for r in rows] == [(1850, 2, 1), (1852, 12, 31)]


def test_highlight():
    toks = [(t, v) for t, v in GenealogyDslLexer().get_tokens(
        "on about 12/03/1850 (julian) until 05/1860") if v.strip()]
    assert (Date, "12/03/1850") in toks and (Date, "05/1860") in toks

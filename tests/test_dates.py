import pytest

from genealocli.dates import (
    DateError, jdn_gregorian, jdn_julian, jdn_republican, jdn_to_gregorian, to_stored,
)
from genealocli.dsl.syntax import DateSpec, IsoDate


def test_gregorian_matches_sqlite_julianday():
    import sqlite3
    jd = sqlite3.connect(":memory:").execute(
        "SELECT CAST(julianday('1986-05-31') + 0.5 AS INTEGER)").fetchone()[0]
    assert jdn_gregorian(1986, 5, 31) == jd


def test_julian_calendar_offset():
    # 4 October 1582 (Julian) was followed by 15 October 1582 (Gregorian)
    assert jdn_julian(1582, 10, 4) + 1 == jdn_gregorian(1582, 10, 15)


@pytest.mark.parametrize("rep, greg", [
    ((1, 1, 1), (1792, 9, 22)),
    ((2, 1, 12), (1793, 10, 3)),      # 12 vendémiaire an II
    ((4, 1, 1), (1795, 9, 23)),       # after the sextile year III
    ((8, 2, 18), (1799, 11, 9)),      # 18 brumaire an VIII
    ((12, 1, 1), (1803, 9, 24)),
])
def test_republican(rep, greg):
    assert jdn_republican(*rep) == jdn_gregorian(*greg)


def test_ranges():
    year = to_stored(DateSpec(IsoDate(1850)))
    assert jdn_to_gregorian(year.jd_min) == "1850-01-01"
    assert jdn_to_gregorian(year.jd_max) == "1850-12-31"
    before = to_stored(DateSpec(IsoDate(1900, 3), "before"))
    assert before.jd_min is None and jdn_to_gregorian(before.jd_max) == "1900-02-28"
    after = to_stored(DateSpec(IsoDate(1850), "after"))
    assert jdn_to_gregorian(after.jd_min) == "1851-01-01" and after.jd_max is None
    between = to_stored(DateSpec(IsoDate(1850), "between", IsoDate(1860)))
    assert jdn_to_gregorian(between.jd_max) == "1860-12-31"
    about = to_stored(DateSpec(IsoDate(1850), "about"))
    assert about.jd_min < year.jd_min and about.jd_max > year.jd_max


@pytest.mark.parametrize("spec", [
    DateSpec(IsoDate(1900, 2, 29)),
    DateSpec(IsoDate(1986, 13)),
    DateSpec(IsoDate(2, 13, 6), calendar="republican"),   # an II is not sextile
    DateSpec(IsoDate(1860), "between", IsoDate(1850)),
])
def test_invalid(spec):
    with pytest.raises(DateError):
        to_stored(spec)


def test_republican_complementary_day_in_sextile_year():
    to_stored(DateSpec(IsoDate(3, 13, 6), calendar="republican"))


def test_show_format_is_day_first():
    from genealocli.dates import format_stored, jdn_to_calendar
    assert format_stored(1986, 5, 31, "exact", "Gregorian") == "31/05/1986"
    assert format_stored(1850, 5, None, "exact", "Gregorian") == "05/1850"
    assert format_stored(1850, None, None, "about", "Gregorian") == "about 1850"
    assert format_stored(1900, 3, None, "before", "Gregorian") == "before 03/1900"
    assert format_stored(1700, 2, 11, "after", "Julian") == "after 11/02/1700 (julian)"
    assert format_stored(2, 1, 12, "exact", "French Republican") == "12/01/an II"
    between = to_stored(DateSpec(IsoDate(1850, 5), "between", IsoDate(1850, 8)))
    assert format_stored(1850, 5, None, "between", "Gregorian", between.jd_max) \
        == "between 05/1850 and 08/1850"
    rep = to_stored(DateSpec(IsoDate(2, 1, 12), "between", IsoDate(3, 13, 5), "republican"))
    assert format_stored(2, 1, 12, "between", "French Republican", rep.jd_max) \
        == "between 12/01/an II and 05/13/an III"
    assert jdn_to_calendar(jdn_julian(1700, 2, 11), "julian") == (1700, 2, 11)


def test_show_format_in_french():
    from genealocli.dates import format_stored
    assert format_stored(1850, None, None, "about", "Gregorian", lang="fr") == "vers 1850"
    assert format_stored(1900, 3, None, "before", "Gregorian", lang="fr") == "avant 03/1900"
    assert format_stored(1700, 2, 11, "after", "Julian", lang="fr") == "après 11/02/1700 (julien)"
    between = to_stored(DateSpec(IsoDate(1850, 5), "between", IsoDate(1850, 8)))
    assert format_stored(1850, 5, None, "between", "Gregorian", between.jd_max, "fr") \
        == "entre 05/1850 et 08/1850"

"""Mentions identified in their declaration (grammar 0.40):
`mentions @jean as P1 proved, @paul`."""

import pytest

from genealocli.assist import complete
from genealocli.dsl.syntax import DslSyntaxError, Identify, Mentions, parse
from genealocli.executor import Executor
from genealocli.results import DslError
from helpers import connect

BASE = """new source "Acte" repo D1:
    new citation:
        mentions @a
        @a:
            named given "Jean" family "Specht" primary direct
@jean = new person from @a proved
@anne = new person
new citation of S1
"""


@pytest.fixture
def ex():
    ex = Executor(connect())
    list(ex.run(BASE))
    return ex


def run(ex, text):
    return list(ex.run(text))


def identifications(ex):
    return [tuple(r) for r in ex.conn.execute(
        "SELECT id_mention, id_person, status, confidence, justification FROM identification"
        " WHERE id_mention <> 'M1' ORDER BY id_mention")]


def test_syntax():
    text = ('from C1:\n    mentions @jean as P1 proved,\n'
            '        @anne as p2 proposed probable "Même âge" @paul')
    assert parse(text).statements[0].items[0] == Mentions(
        2, ("@jean", "@anne", "@paul"),
        (Identify(2, "@jean", "P1", "proved", "retained"),
         Identify(3, "@anne", "P2", "probable", "proposed", "Même âge")))


@pytest.mark.parametrize("end, message", [
    ("as", "a person code"),
    ("as P1", "a confidence level"),
    ("as P1, @b", "a confidence level"),
])
def test_incomplete(end, message):
    with pytest.raises(DslSyntaxError, match=message):
        parse(f"from C1:\n    mentions @a {end}")


def test_identified_at_once(ex):
    results = run(ex, 'from C2:\n    mentions @j as P1 proved,\n'
                      '        @x as @anne proposed possible "Même âge", @p')
    assert identifications(ex) == [("M2", "P1", "retained", "proved", None),
                                   ("M3", "P2", "proposed", "possible", "Même âge")]
    data = [r.to_data() for r in results]
    assert data[0]["identified"] == {"person": "P1", "name": "Jean Specht",
                                     "status": "retained", "confidence": "proved"}
    assert "identified" not in data[2]
    assert ex.names["@j"] == "M2" and ex.names["@p"] == "M4"


def test_evidence_written_next_is_concluded_as_after_identify(ex):
    def conclusions(mentions):
        other = Executor(connect())
        run(other, BASE)
        run(other, f"from C2:\n    {mentions[0]}\n")
        if len(mentions) > 1:
            run(other, mentions[1])
        run(other, "M2:\n    died on 31/05/1986 primary direct")
        return [tuple(r) for r in other.conn.execute(
            "SELECT code, id_question, status, confidence FROM conclusion ORDER BY code")]
    now = conclusions(["mentions @j as P1 proved"])
    assert now == conclusions(["mentions @j", "identify @j as P1 retained proved"])
    assert len(now) > len(conclusions(["mentions @j"]))


@pytest.mark.parametrize("person, message", [
    ("P9", "unknown code P9"), ("S1", "expected a person"), ("@nobody", "@nobody")])
def test_wrong_person_creates_no_mention(ex, person, message):
    with pytest.raises(DslError, match=message) as err:
        run(ex, f"from C2:\n    mentions @ok,\n        @j as {person} proved")
    assert err.value.line == 3
    assert [r[0] for r in ex.conn.execute("SELECT code FROM mention")] == ["M1", "M2"]
    assert "@j" not in ex.names


def test_undo_takes_both(ex):
    run(ex, "from C2:\n    mentions @j as P1 proved")
    run(ex, "undo")
    assert identifications(ex) == []
    assert ex.conn.execute("SELECT COUNT(*) FROM mention").fetchone()[0] == 1


def offered(ex, text):
    return {i["text"]: i for i in complete(text, len(text), ex.conn, names=ex.names)["items"]}


def test_completion(ex):
    start = "from C2:\n    mentions @j "
    assert "as" in offered(ex, start)
    persons = offered(ex, start + "as ")
    assert {"P1", "P2", "@jean"} <= set(persons) and "M1" not in persons
    assert {"retained", "proposed", "proved", "possible"} <= set(offered(ex, start + "as P1 "))


def test_person_searched_by_name(ex):
    for text in ("from C2:\n    mentions @j as jean spe",
                 "from C2:\n    mentions @i,\n        @j as jean spe"):
        assert list(offered(ex, text)) == ["P1"]


def test_names_declared_on_continuation_lines(ex):
    text = ('from C2:\n    mentions @j as @jean proved "voir @non",\n        @k as P2 probable\n    ')
    items = offered(ex, text)
    assert {"@j:", "@k:"} <= set(items)
    assert not {"@jean:", "@non:"} & set(items)

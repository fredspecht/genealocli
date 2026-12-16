"""Live search of a person by name in the console: `see person jean mul`
offers the persons found in the completion menu (no new syntax)."""

from pathlib import Path

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.executor import Executor
from genealocli.queries import find_persons

EXAMPLES = Path(__file__).parent.parent / "examples"


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def loaded():
    ex = Executor(connect(":memory:"))
    for name in ("a_frederic_specht", "b_third_source", "e_famille"):
        run(ex, (EXAMPLES / f"{name}.gen").read_text(encoding="utf-8"))
    return ex


def codes(ex, text):
    res = complete(text, len(text), ex.conn, names=ex.names)
    return res, [i["text"] for i in res["items"]]


def test_persons_found_in_code_order(loaded):
    res, found = codes(loaded, "see person spe")
    assert res["search"] and found[:2] == ["P1", "P2"] and len(found) > 2
    assert res["start"] == len("see person ")
    first = res["items"][0]
    assert first["name"] == "Frédéric Specht" and first["run"]
    assert "° 31/05/1986, Strasbourg" in first["meta"]


def test_case_accents_and_word_order_are_ignored(loaded):
    for query in ("FRED", "frederic", "specht fréd", '"specht fred'):
        assert codes(loaded, f"see person {query}")[1] == ["P1"], query


def test_quotes_after_the_cursor_are_replaced(loaded):
    text = 'see person "fred"'
    res = complete(text, len(text) - 1, loaded.conn, names=loaded.names)
    assert res["end"] == len(text) and res["start"] == len("see person ")


def test_a_code_keeps_the_code_completion(loaded):
    for text in ("see person p", "see person P1", "see person "):
        res, found = codes(loaded, text)
        assert not res.get("search") and found and all(i["kind"] == "person" for i in res["items"])


def test_no_match(loaded):
    res, found = codes(loaded, "see person dupont")
    assert res["search"] and found == []


def test_other_statements_are_not_searched(loaded):
    res, _ = codes(loaded, "see source spe")
    assert not res.get("search")


def test_mention_names_are_searched_too():
    """A person is found under every spelling of its mentions."""
    ex = Executor(connect(":memory:"))
    run(ex, 'new source "Registre":\n'
            '  new citation locator "f. 1":\n'
            '    mentions @a, @b\n'
            '    @a:\n'
            '      named given "Hans", family "Müller" primary direct\n'
            '    @b:\n'
            '      named given "Jean", family "Muller" primary direct\n')
    run(ex, "@pa = new person from @a probable")
    run(ex, "identify mention @b as @pa proposed possible")
    (p,) = find_persons(ex.conn, "jean muller")
    assert p["name"] == "Hans Müller" and p["also"] == ["Jean Muller"]
    assert find_persons(ex.conn, "  ") == []

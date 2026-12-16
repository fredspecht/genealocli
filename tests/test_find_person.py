"""Grammar 0.34: `see person "Jean Muller"` looks for persons by their name."""

from pathlib import Path

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, See, parse
from genealocli.executor import Executor
from genealocli.results import Dossier, PersonMatches

EXAMPLES = Path(__file__).parent.parent / "examples"


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def loaded():
    ex = Executor(connect(":memory:"))
    for name in ("a_frederic_specht", "b_third_source", "e_famille"):
        run(ex, (EXAMPLES / f"{name}.gen").read_text(encoding="utf-8"))
    return ex


def test_parse_a_name_instead_of_a_code():
    assert parse('see person "Jean Muller"').statements == (See(1, "", "person", "Jean Muller"),)
    assert parse("see person P1").statements == (See(1, "P1", "person"),)


def test_empty_name_and_other_types_are_refused():
    with pytest.raises(DslSyntaxError) as info:
        parse('see person "  "')
    assert "empty name" in info.value.message
    with pytest.raises(DslSyntaxError):
        parse('see source "Registre"')


def test_several_persons_are_listed_in_code_order(loaded):
    (res,) = run(loaded, 'see person "specht"')
    assert isinstance(res, PersonMatches)
    codes = [p["code"] for p in res.persons]
    assert codes[:2] == ["P1", "P2"] and len(codes) > 2
    p1 = res.persons[0]
    assert p1["name"] == "Frédéric Specht"
    assert p1["line"]["birth"]["date"] == "31/05/1986"
    data = res.to_data()
    assert data["result"] == "persons" and data["query"] == "specht"


def test_case_accents_and_word_order_are_ignored(loaded):
    for query in ("FRED", "frederic", "specht fréd"):
        (res,) = run(loaded, f'see person "{query}"')
        assert isinstance(res, Dossier) and res.code == "P1", query


def test_a_single_match_shows_the_dossier(loaded):
    (res,) = run(loaded, 'see person "Joseph Specht"')
    assert isinstance(res, Dossier) and res.name == "Joseph Specht"


def test_no_match(loaded):
    (res,) = run(loaded, 'see person "Dupont"')
    assert isinstance(res, PersonMatches) and res.persons == []


def test_mention_names_are_searched_too():
    """A person with no name concluded is found under the name of its mention,
    and a person is found under every spelling."""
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
    (res,) = run(ex, 'see person "muller"')
    assert isinstance(res, Dossier)
    run(ex, "@pb = new person from @b probable")
    (res,) = run(ex, 'see person "muller"')
    assert isinstance(res, PersonMatches) and len(res.persons) == 2
    first = res.persons[0]
    assert "Jean Muller" in first["also"] or first["name"] == "Jean Muller"
    (res,) = run(ex, 'see person "jean"')
    assert isinstance(res, PersonMatches) and len(res.persons) == 2

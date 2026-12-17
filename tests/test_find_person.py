"""Live search in the console: `find jean mul` offers the persons, mentions,
sources and citations found in the completion menu; `see` takes only a code."""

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


def test_see_takes_only_a_code(loaded):
    """No search by name after `see person`: only the completion of codes."""
    for text in ("see person spe", 'see person "fred', "see person jean mul"):
        res, found = codes(loaded, text)
        assert not res.get("search") and not found, text
    for text in ("see person p", "see person P1", "see person "):
        res, found = codes(loaded, text)
        assert not res.get("search") and found and all(i["kind"] == "person" for i in res["items"])


def test_find_offers_persons(loaded):
    res, _ = codes(loaded, "find frederic")
    (first,) = [i for i in res["items"] if i["kind"] == "person"]
    assert first["text"] == "P1" and first["name"] == "Frédéric Specht"
    assert first["command"] == "see person P1"
    assert "° 31/05/1986, Strasbourg" in first["meta"]
    for query in ("FRED", "specht fréd", '"specht fred'):
        res, _ = codes(loaded, f"find {query}")
        assert [i["text"] for i in res["items"] if i["kind"] == "person"] == ["P1"], query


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


# ---- find: persons, mentions, sources and citations, grouped by type

def test_find_groups_results_by_type(loaded):
    res, _ = codes(loaded, "find jean sp")
    assert res["search"] and res["start"] == len("find ")
    groups = [i["group"] for i in res["items"]]
    assert groups == sorted(groups, key=["Personnes", "Mentions", "Sources", "Citations"].index)
    by = {i["text"]: i for i in res["items"]}
    assert by["P2"]["command"] == "see person P2"
    assert by["M4"]["command"] == "see mention M4" and "P2 Jean Specht" in by["M4"]["meta"]
    assert any(i["group"] == "Citations" for i in res["items"])


def test_find_sources_and_citations(loaded):
    res, _ = codes(loaded, "find ITTENHEIM")
    kinds = {i["kind"] for i in res["items"]}
    assert {"source", "citation"} <= kinds
    src = next(i for i in res["items"] if i["kind"] == "source")
    assert src["command"] == f"see source {src['text']}" and "Ittenheim" in src["name"]


def test_find_citation_text_excerpt(loaded):
    from genealocli.queries import find_all
    found = find_all(loaded.conn, "ehrhart bapteme")
    assert [c["code"] for c in found["citations"]] == ["C4"]
    assert "Ehrhart" in found["citations"][0]["text"]


def test_find_keyword_and_server_message(loaded):
    from genealocli.dsl.syntax import KEYWORDS
    from genealocli.web.server import find_command
    assert "find" in KEYWORDS
    assert find_command("find  jean mul ") == "jean mul" and find_command("find") == ""
    assert find_command("finder x") is None
    res, found = codes(loaded, "fi")
    assert "find" in found

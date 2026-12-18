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
    """No search by name after `see`: only the completion of codes."""
    for text in ("see spe", 'see "fred', "see jean mul"):
        res, found = codes(loaded, text)
        assert not res.get("search") and not found, text
    for text in ("see p", "see P1"):
        res, found = codes(loaded, text)
        assert not res.get("search") and found and all(i["kind"] == "person" for i in res["items"])
    res, found = codes(loaded, "see ")
    assert not res.get("search") and {"person", "source", "citation"} <= {
        i["kind"] for i in res["items"]}


def test_find_offers_persons(loaded):
    res, _ = codes(loaded, "find frederic")
    (first,) = [i for i in res["items"] if i["kind"] == "person"]
    assert first["text"] == "P1" and first["name"] == "Frédéric Specht"
    assert first["command"] == "see P1"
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
    run(ex, "identify @b as @pa proposed possible")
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
    assert by["P2"]["command"] == "see P2"
    assert by["M4"]["command"] == "see M4" and "P2 Jean Specht" in by["M4"]["meta"]
    assert any(i["group"] == "Citations" for i in res["items"])


def test_find_sources_and_citations(loaded):
    res, _ = codes(loaded, "find ITTENHEIM")
    kinds = {i["kind"] for i in res["items"]}
    assert {"source", "citation"} <= kinds
    src = next(i for i in res["items"] if i["kind"] == "source")
    assert src["command"] == f"see {src['text']}" and "Ittenheim" in src["name"]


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


# ---------------------------------------------------------------------------
# Places sought by their name where a place code is expected
# ---------------------------------------------------------------------------

@pytest.fixture
def places():
    ex = Executor(connect(":memory:"))
    run(ex, '@fr = new place "France" type country\n'
            '@br = new place "Bas-Rhin" type department in @fr\n'
            'new place "Saint-Pierre-le-Jeune" type parish in @br\n'
            'new place "Ittenheim" type municipality in @br\n'
            'new place "Saint-Étienne" type municipality in @fr\n'
            'new question Birth "Naissance"')
    return ex


@pytest.mark.parametrize("prefix", ["new conclusion for Q1 proved at ",
                                    "new hypothesis for Q1 at ",
                                    'new place "Barr" in ',
                                    "from Q1:\n  new conclusion proposed possible at "])
def test_place_sought_by_name(places, prefix):
    res, found = codes(places, prefix + "saint")
    assert res["search"] and found == ["L3", "L5"]
    assert res["start"] == len(prefix)
    item = res["items"][0]
    assert item["name"] == "Saint-Pierre-le-Jeune" and item["live"] and "command" not in item
    assert item["meta"] == "parish · Bas-Rhin, France"


def test_place_search_words_and_quotes(places):
    pre = "new conclusion for Q1 proved at "
    for query, expected in (('"saint et', ["L5"]), ("ETIENNE", ["L5"]),
                            ("ittenheim bas-rhin", ["L4"]), ('"saint pierre', ["L3"]),
                            ("bas-rhin", ["L2", "L3", "L4"]), ("nowhere", [])):
        res, found = codes(places, pre + query)
        assert res["search"] and found == expected, query


def test_place_code_keeps_code_completion(places):
    pre = "new conclusion for Q1 proved at "
    for word in ("", "L", "l"):
        res, found = codes(places, pre + word)
        assert not res.get("search") and found and all(i["kind"] == "place" for i in res["items"])
    res, _ = codes(places, pre + "L")
    assert res["items"][0]["name"] == "France"
    for text in (pre + "L1 on 1900", pre + '"Ittenheim" on', "new search in sai",
                 'new source "Registre" repository "stras', "find saint"):
        res, found = codes(places, text)
        assert not any(i["kind"] == "place" for i in res["items"]), text


def test_chosen_place_code_runs(places):
    """The code put in place of the words typed makes a valid statement."""
    res, found = codes(places, "new place \"Barr\" type municipality in bas")
    assert found == ["L2", "L3", "L4"]
    text = "new place \"Barr\" type municipality in " + found[0]
    run(places, text)
    assert places.conn.execute("SELECT id_parent_place FROM place WHERE label = 'Barr'").fetchone()[0] == "L2"

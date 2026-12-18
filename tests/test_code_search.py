"""Wherever the grammar expects a code, words typed instead are a live
search by name: choosing a result puts its code in place of the words."""

from pathlib import Path

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.executor import Executor

EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture(scope="module")
def ex():
    ex = Executor(connect(":memory:"))
    for name in ("a_frederic_specht", "b_third_source", "e_famille"):
        list(ex.run((EXAMPLES / f"{name}.gen").read_text(encoding="utf-8")))
    return ex


def search(ex, text):
    res = complete(text, len(text), ex.conn, names=ex.names)
    return res if res.get("search") else None


def kinds(res):
    return {i["kind"] for i in res["items"]}


@pytest.mark.parametrize("text, kind", [
    ("new conclusion for Q1 proved supported by naissance", "evidence"),
    ("new conclusion for Q1 proved supported by E1, bapteme", "evidence"),
    ("new conclusion for Q1 proved frederic", "person"),
    ("new conclusion for Q1 proved P1 as Father of michel", "person"),
    ("new conclusion for Q1 proved at stras", "place"),
    ("new question Birth about spe", "person"),
    ("new question Birth about P1, spe", "person"),
    ("identify mention specht", "mention"),
    ("retain mention M1 as fred", "person"),
    ("link conclusion K1 replaces naissance", "conclusion"),
    ("link conclusion naissance", "conclusion"),
    ("new hypothesis for naissance", "question"),
    ("close question naissance", "question"),
    ("new citation of registre", "source"),
    ("list citations of registre", "source"),
    ("from Q1:\n  new conclusion proved supported by naissance", "evidence"),
])
def test_search_where_a_code_is_expected(ex, text, kind):
    res = search(ex, text)
    assert res and res["items"] and kinds(res) == {kind}, text
    assert all(i["live"] and "command" not in i for i in res["items"])


def test_span_and_replacement(ex):
    text = "new question Birth about P1, jean spe"
    res = search(ex, text)
    assert text[res["start"]:] == "jean spe"
    assert [i["text"] for i in res["items"]] == ["P2"]
    assert res["items"][0]["name"] == "Jean Specht"
    filled = text[:res["start"]] + "P2"
    assert list(ex.run(filled))     # a valid statement once the code is in


def test_several_kinds_are_grouped(ex):
    res = search(ex, "from naissance frederic")
    assert kinds(res) <= {"source", "citation", "question"}
    assert {i["group"] for i in res["items"]} >= {"Questions"}


def test_mentions_of_the_block_citation_only(ex):
    res = search(ex, "from C1:\n  M1:\n    is father of specht")
    assert [i["text"] for i in res["items"]] == ["M1"]


def test_no_search(ex):
    for text in ("see person fred", "new conclusion for Q1 proved su",
                 "new conclusion for Q1 proved P", "new conclusion for Q1 proved P1",
                 "new conclusion for Q1 proved @fred", "new conclusion for Q1 proved on 1986",
                 'new conclusion for Q1 proved supported by E1 because "naissance',
                 "new question Birth", "new conclusion for Q1 prov"):
        assert search(ex, text) is None, text


def test_code_completion_shows_names(ex):
    res = complete("from Q", 6, ex.conn, names=ex.names)
    assert res["items"][0]["name"] == "Nom de Frédéric Specht"
    res = complete("identify mention M", 18, ex.conn, names=ex.names)
    assert res["items"][0]["name"] == "Frédéric Specht"

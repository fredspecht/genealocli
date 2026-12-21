"""Reference of a source: `reference "…"` or its alias `ref "…"`."""

import pytest

from helpers import connect
from genealocli.dsl.syntax import KEYWORDS, DslSyntaxError, parse
from genealocli.executor import Executor


@pytest.mark.parametrize("kw", ["reference", "ref", "REF"])
def test_parse_reference_and_alias(kw):
    (s,) = parse(f'new source "Registre" repo D1 {kw} "3 E 543/2"').statements
    assert s.reference == "3 E 543/2" and s.repository == "D1"


def test_reference_only_once():
    with pytest.raises(DslSyntaxError, match="duplicate"):
        parse('new source "x" repo D1 reference "a" ref "b"')


def test_ref_is_reserved():
    assert "ref" in KEYWORDS


def test_ref_is_stored():
    ex = Executor(connect(":memory:"))
    list(ex.run('new source "Registre" repo D1 ref "3 E 543/2"'))
    (row,) = ex.conn.execute("SELECT reference FROM source").fetchall()
    assert row[0] == "3 E 543/2"


def test_ref_is_highlighted_as_keyword():
    from pygments.token import Keyword
    from genealocli.highlight import GenealogyDslLexer
    toks = [(t, v) for t, v in GenealogyDslLexer().get_tokens('new source "x" repo D1 ref "y" reference "z"')]
    assert (Keyword, "ref") in toks and (Keyword, "reference") in toks


def test_ref_is_offered_by_completion():
    from genealocli.assist import complete
    items = [i["text"] for i in complete('new source "x" re', len('new source "x" re'))["items"]]
    assert items == ["ref", "reference", "repo", "repository"]
    items = [i["text"] for i in complete('new source "x" ref "a" re', len('new source "x" ref "a" re'))["items"]]
    assert "ref" not in items and "reference" not in items


def test_help_mentions_ref():
    from genealocli.help import KEYWORD_DOC, TOPIC_BY_NAME
    assert "reference" in KEYWORD_DOC["ref"]
    assert "ref" in TOPIC_BY_NAME["source"].signature

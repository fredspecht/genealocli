"""Names: `first "…"` and `last "…"` (grammar 0.41, instead of given / family)."""

import pytest

from helpers import connect
from genealocli.assist import complete
from genealocli.dsl.syntax import KEYWORDS, DslSyntaxError, parse
from genealocli.executor import Executor


def attributes(clauses):
    (block,) = parse(f"@f:\n    named {clauses}").statements
    return [(a.kind, a.value) for a in block.items[0].attributes]


def test_free_order_and_missing_part():
    assert attributes('first "Jean" last "Specht"') == [("first", "Jean"), ("last", "Specht")]
    assert attributes('last "Specht", first "Jean" primary') == [("last", "Specht"), ("first", "Jean")]
    assert attributes('last "Specht"') == [("last", "Specht")]


@pytest.mark.parametrize("old", ["given", "family"])
def test_old_words_are_plain_errors(old):
    assert old not in KEYWORDS
    for text in (f'@f:\n    named {old} "x"', f'new conclusion for Q1 proved {old} "x"',
                 f'new hypothesis for Q1 {old} "x" because "y"'):
        with pytest.raises(DslSyntaxError, match=f"unexpected '{old}'"):
            parse(text)


def test_stored_as_given_and_family_name():
    ex = Executor(connect(":memory:"))
    list(ex.run('@d = new repository "AD"\n'
                'new source "Registre" repo @d:\n'
                '    new citation:\n'
                '        mentions @f\n'
                '        @f:\n'
                '            named last "Specht" first "Jean" primary direct\n'
                'new person from @f proved\n'))
    rows = ex.conn.execute("SELECT aty.label, ea.value FROM evidence_attribute ea "
                           "JOIN attribute_type aty USING (id_attribute_type)").fetchall()
    assert {tuple(r) for r in rows} == {("Given name", "Jean"), ("Family name", "Specht")}


def test_offered_by_completion():
    text = "from C1:\n    @f:\n        named "
    items = [i["text"] for i in complete(text, len(text))["items"]]
    assert "first" in items and "last" in items
    assert "given" not in items and "family" not in items


@pytest.mark.parametrize("names", ['"Frédéric" "Specht"', '"Frédéric", "Specht"',
                                   'first "Frédéric" last "Specht"'])
def test_named_short_and_keyword_forms_are_equivalent(names):
    assert attributes(names + ' nickname "Fred" primary direct') == [
        ("first", "Frédéric"), ("last", "Specht"), ("nickname", "Fred")]


@pytest.mark.parametrize("names", ['"Specht"', '"Specht" primary', '"" "Specht"', '"Jean" ""'])
def test_short_form_needs_both_names(names):
    with pytest.raises(DslSyntaxError, match='named first "…" or named last "…"'):
        attributes(names)


@pytest.mark.parametrize("names", ['"Jean" "Specht" last "Muller"', '"Jean" "Specht" primary first "Paul"'])
def test_short_form_and_keywords_do_not_mix(names):
    with pytest.raises(DslSyntaxError, match="repeats the name"):
        attributes(names)


def test_short_form_is_only_for_named():
    for text in ('@f:\n    born "Jean" "Specht"', '@f:\n    named "Jean" "Paul" "Specht"',
                 'new conclusion for Q1 proved "Jean" "Specht"'):
        with pytest.raises(DslSyntaxError, match="unexpected"):
            parse(text)


def test_completion_after_short_form():
    text = 'from C1:\n    @f:\n        named "Jean" "Specht" '
    items = [i["text"] for i in complete(text, len(text))["items"]]
    assert "primary" in items and "first" not in items and "last" not in items

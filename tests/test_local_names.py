"""Local names (`@nom = …`) are defined only inside a block (grammar 0.17)."""

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import Executor


@pytest.mark.parametrize("text", [
    '@itt = place "Ittenheim"',
    "@p = person",
    '@s = source "Registre"',
    '@s = source "Registre":\n    citation',
    '@q = question Birth "Naissance" about P1',
    '@q = question Birth "Naissance":\n    conclude proved P1 as Child supported by E1',
    '@c = citation of S1 locator "p. 1"',
    "@k = conclude Q1 proved P1 as Child supported by E1",
])
def test_definition_at_top_level_is_a_syntax_error(text):
    with pytest.raises(DslSyntaxError) as info:
        parse(text)
    assert info.value.message == "a local name (@name) can only be defined inside a block"
    assert (info.value.line, info.value.column) == (1, 1)


def test_definition_inside_a_block():
    script = parse('from S1:\n'
                   '    @c = citation locator "p. 1":\n'
                   '        mentions @m\n'
                   '        @e = evidence Birth @m as Child\n'
                   'from Q1:\n'
                   '    @k = conclude proved P1 as Child supported by @e')
    s1, q1 = script.statements
    assert s1.items[0].head.code == "@c"
    assert s1.items[0].items[1].code == "@e"
    assert q1.items[0].code == "@k"


def test_explicit_code_still_allowed_at_top_level():
    assert parse('L7 = place "Ittenheim"').statements[0].code == "L7"


def test_name_defined_in_a_block_is_usable_at_top_level():
    ex = Executor(connect(":memory:"))
    list(ex.run('source "Acte":\n'
                '    @acte = citation:\n'
                '        mentions @jean\n'
                '        @e = evidence Birth @jean as Child\n'
                'person from @jean proved\n'
                'show @e\n'
                'show @acte'))
    assert ex.names == {"@acte": "C1", "@jean": "M1", "@e": "E1"}

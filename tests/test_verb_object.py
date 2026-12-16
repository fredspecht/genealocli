"""Grammar 0.32: every statement is VERB TYPE [CODE] [complements]."""
import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, See, StatusChange, parse
from genealocli.executor import Executor
from genealocli.results import DslError

CONTEXT = """new source "Registre":
    new citation locator "f. 1":
        mentions @jean, @pierre
        @jean:
            born on 1750 primary direct
        @pierre:
            is father of @jean secondary direct
@p = new person from @jean proved
"""


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    list(e.run(CONTEXT))
    return e


def run(ex, text):
    return list(ex.run(text))


# The former forms are plain syntax errors, with no hint to the new ones.
@pytest.mark.parametrize("text", [
    'source "A"', 'place "Barr"', "person", "person from M1 proved", "question Birth",
    "conclude Q1 proved supported by E1", "hypothesize Q1 because \"x\"", 'log Q1 "x"',
    'search S1 for Q1', "see P1", "identify M1 as P1 probable", "retain K1", "retain M1 as P1",
    "link K2 replaces K1", "confirm H1 proved supported by E1", "abandon H1", "reopen Q1",
    "close Q1", 'suspend Q1 because "x"', "search R1 nothing",
])
def test_former_forms_are_syntax_errors(text):
    with pytest.raises(DslSyntaxError) as info:
        parse(text)
    assert "new " not in info.value.message


def test_former_relationship_line_is_a_syntax_error():
    with pytest.raises(DslSyntaxError, match="expected a verb"):
        parse("@a:\n    father of @b")


def test_typed_objects_parse():
    show, retain, ident = parse("see evidence E1\nretain mention M1 as P1\nreject conclusion K1"
                                ).statements
    assert show == See(1, "E1", "evidence")
    assert retain == StatusChange(2, "retain", "M1", "P1", kind="mention")
    assert ident == StatusChange(3, "reject", "K1", None, kind="conclusion")


@pytest.mark.parametrize("text, fragment", [
    ("see place L1", "expected the type"),
    ("retain mention M1", "expected 'as'"),
    ("retain conclusion K1 as P1", "expected end of statement"),
    ("new mention @a", "mentions @jean, @marie"),
    ("new conclusion Q1 proved supported by E1", "needs its question"),
    ("new search S1 for Q1", "'in'"),
    ("new evidence", "the type of the object to create"),
])
def test_syntax_errors(text, fragment):
    with pytest.raises(DslSyntaxError) as info:
        parse(text)
    assert fragment in info.value.message


@pytest.mark.parametrize("text, fragment", [
    ("see person S1", "S1 is a source, expected a person"),
    ("see source @p", "P1 is a person, expected a source"),
    ("identify mention P1 as P1 probable", "P1 is a person, expected a mention"),
    ("retain conclusion M1", "M1 is a mention, expected a conclusion"),
    ("reopen hypothesis Q1", "Q1 is a question, expected a hypothesis"),
    ("close question P1", "P1 is a person, expected a question"),
    ("complete search S1 nothing", "S1 is a source, expected a search"),
    ("new search in Q1 for Q1", "Q1 is a question, expected a source"),
    ("link conclusion E1 replaces K1", "E1 is a evidence, expected a conclusion"),
])
def test_the_type_must_be_that_of_the_code(ex, text, fragment):
    with pytest.raises(DslError) as info:
        run(ex, text)
    assert fragment in info.value.message


def test_new_statements_run(ex):
    run(ex, 'new question Baptism about P1:\n    new hypothesis on 1750 because "x"\n'
            '    new search in S1\n    new note "à voir"')
    run(ex, "new conclusion for Q2 retained proved supported by E1")
    (sheet,) = run(ex, "see question Q2")
    assert sheet.code == "Q2"
    (res,) = run(ex, "complete search R1 nothing")
    assert "R1 is now done" in res.message


def test_show_is_no_longer_a_keyword():
    """Grammar 0.33: `see` replaces `show`, which is a plain syntax error."""
    assert parse("see person P1").statements == (See(1, "P1", "person"),)
    with pytest.raises(DslSyntaxError) as info:
        parse("show person P1")
    assert "unknown statement 'show'" in info.value.message

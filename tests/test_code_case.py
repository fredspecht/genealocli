"""Codes are case-insensitive: `show c1` is `show C1`. They are stored in
upper case; local names (@nom) and keywords are not affected."""

from pathlib import Path

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.dsl.syntax import parse
from genealocli.executor import DslError, Executor
from genealocli.results import CitationSheet, Dossier, SourceSheet

EXAMPLES = Path(__file__).parent.parent / "examples"


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def loaded():
    ex = Executor(connect(":memory:"))
    for name in ("a_frederic_specht", "b_third_source"):
        run(ex, (EXAMPLES / f"{name}.gen").read_text(encoding="utf-8"))
    return ex


def test_parser_upper_cases_codes_but_not_local_names():
    (show,) = parse("show citation c1").statements
    assert show.code == "C1"
    (show,) = parse("show person @Jean").statements
    assert show.code == "@Jean"
    (lst,) = parse("LIST citations OF s1").statements
    assert lst.of == "S1"
    (src,) = parse('s9 = new source "T"').statements
    assert src.code == "S9"


def test_show_lower_case_code(loaded):
    (lower,) = run(loaded, "show citation c1")
    (upper,) = run(loaded, "show citation C1")
    assert isinstance(lower, CitationSheet)
    assert lower == upper
    assert isinstance(run(loaded, "show person p1")[0], Dossier)
    assert isinstance(run(loaded, "show source s1")[0], SourceSheet)


def test_list_of_lower_case_code(loaded):
    assert run(loaded, "list citations of s1") == run(loaded, "list citations of S1")
    assert run(loaded, "list evidences of p1") == run(loaded, "list evidences of P1")
    assert run(loaded, "list questions of p1") == run(loaded, "list questions of P1")


def test_references_in_statements_ignore_case(loaded):
    results = run(loaded, 'from s1:\n  new citation locator "p. 99"')
    assert results[-1].code.startswith("C")
    (created,) = run(loaded, 'identify mention m1 as p1 probable')
    assert created is not None


def test_manual_code_stored_upper_case_and_unique():
    ex = Executor(connect(":memory:"))
    (created,) = run(ex, 'zz = new source "A la main"')
    assert created.code == "ZZ"
    with pytest.raises(DslError, match="already used"):
        run(ex, 'ZZ = new source "Autre"')


def test_existing_lower_case_code_is_still_found():
    """A base written before this change may hold a code in lower case."""
    ex = Executor(connect(":memory:"))
    ex.conn.execute("INSERT INTO source (code, title) VALUES ('moi', 'Ancienne')")
    (sheet,) = run(ex, "show source moi")
    assert isinstance(sheet, SourceSheet)
    assert sheet.code == "moi"


def test_completion_ignores_case(loaded):
    items = [i["text"] for i in complete("show person p", 13, loaded.conn)["items"]]
    assert "P1" in items

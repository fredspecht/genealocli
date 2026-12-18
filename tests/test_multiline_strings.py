"""Grammar 0.34: strings between triple quotes run over several lines
(transcriptions of citations)."""

import pytest

from genealocli.assist import complete, signature
from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import Executor
from genealocli.web.server import highlight_tokens, is_complete

BLOCK = '''new source "Registre paroissial d'Ittenheim":
    new citation locator "folio 12" text """
        L'an mil sept cent quatre-vingt-six, le vingt octobre,
          a été baptisé « Jean », dit "le jeune"
        """:
        mentions @jean
        @jean:
            baptized on 20/10/1786 primary direct
'''


def citation(text):
    return parse(text).statements[0]


def test_text_keeps_its_line_breaks_without_indentation():
    source = parse(BLOCK).statements[0]
    block = source.items[0]
    assert block.head.locator == "folio 12"
    assert block.head.text == ("L'an mil sept cent quatre-vingt-six, le vingt octobre,\n"
                               '  a été baptisé « Jean », dit "le jeune"')
    assert [type(i).__name__ for i in block.items] == ["Mentions", "MentionBlock"]
    assert block.items[0].line == 6


def test_text_starting_on_the_quotes_line_and_clauses_after():
    c = citation('new citation of S1 text """Ligne 1\n      ligne 2\n   ligne 3""" locator "f° 2"')
    assert c.text == "Ligne 1\n   ligne 2\nligne 3"
    assert c.locator == "f° 2"


def test_triple_quotes_on_one_line_and_blank_lines_inside():
    assert citation('new citation of S1 text """dit "oui" \\ non"""').text == 'dit "oui" \\ non'
    c = citation('new citation of S1 text """\n    a\n\n    b\n    """')
    assert c.text == "a\n\nb"


def test_lines_of_the_text_escape_indentation_rules():
    c = citation('new citation of S1 text """\nTémoins :\n\tPierre\n"""')
    assert c.text == "Témoins :\n\tPierre"


def test_statement_after_a_multiline_string():
    script = parse('new citation of S1 text """\n  a\n  b\n  """\nlist sources')
    assert len(script.statements) == 2


def test_unterminated_triple_string():
    with pytest.raises(DslSyntaxError) as exc:
        parse('new citation of S1 text """abc\ndef')
    assert exc.value.message == 'unterminated string (missing closing """)'
    assert (exc.value.line, exc.value.column) == (1, 25)


def test_ordinary_strings_stay_on_one_line():
    with pytest.raises(DslSyntaxError) as exc:
        parse('new citation of S1 text "abc\ndef"')
    assert "unterminated string" in exc.value.message


def test_stored_with_its_line_breaks():
    ex = Executor(connect(":memory:"))
    list(ex.run(BLOCK))
    text = ex.conn.execute("SELECT transcription FROM citation").fetchone()[0]
    assert text.count("\n") == 1 and text.startswith("L'an mil")


def test_console_waits_for_the_closing_quotes():
    assert not is_complete('new citation of S1 text """\n  Témoins :')
    assert is_complete('new citation of S1 text """\n  Témoins :\n  """')
    assert not is_complete('new citation of S1 text """\n  a\n  """:\n    mentions @a')


def test_no_completion_inside_the_text():
    text = 'new citation of S1 text """\n  baptisé le vingt oct'
    assert complete(text, len(text))["items"] == []
    text = 'new citation of S1 text """\n  a\n  """ loc'
    assert [i["text"] for i in complete(text, len(text))["items"]] == ["locator"]
    assert signature('new citation of S1 text """\nlist\n""" ')["keyword"] == "citation"


def test_highlight_whole_text_as_a_string():
    text = 'new citation of S1 text """\n  le "jeune"\n  """'
    tokens = highlight_tokens(text)
    assert ["string", '"""\n  le "jeune"\n  """'] in tokens
    tokens = highlight_tokens('new citation of S1 text """\n  en cours')
    assert tokens[-1] == ["string", '"""\n  en cours']

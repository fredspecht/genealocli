"""Lexer classes and a scripted REPL session."""

from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from genealocli.database import connect
from genealocli.highlight import Code, Confidence, Date, GenealogyDslLexer, Label, Status
from genealocli.render import plain
from genealocli.repl import Repl, is_complete
from pygments.token import Keyword, String


def tokens(text):
    return [(t, v) for t, v in GenealogyDslLexer().get_tokens(text) if v.strip()]


def test_token_classes():
    toks = tokens('K1 = conclude retained proved P1 as Child, on about 1986-05-31 (julian) '
                  'supported by E1 because "x"')
    assert toks[0] == (Code, "K1")
    assert (Keyword, "conclude") in toks
    assert (Status, "retained") in toks and (Confidence, "proved") in toks
    assert (Label, "Child") in toks
    assert (Date, "about") in toks and (Date, "1986-05-31") in toks and (Date, "julian") in toks
    assert (String, '"x"') in toks


def test_about_persons_is_a_keyword_not_a_date():
    toks = tokens('Q1 = question Birth "Birth of X" about P1')
    assert (Keyword, "about") in toks and (Code, "P1") in toks


def test_is_complete():
    assert is_complete("list sources")
    assert not is_complete("from S1:")
    assert not is_complete("from S1:\n    citation")
    assert is_complete("from S1:\n    citation\n")


class RecordingRepl(Repl):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.printed = []

    def out(self, fragments):
        self.printed.append(plain(fragments))


def test_repl_session():
    keys = ('S1 = source "Parish register"\r'
            'from S1:\r'
            'C1 = citation locator "f. 12"\r'
            '\r'
            'list citations of S1\r'
            'show S1\r'
            'show S9\r'
            '.quit\r')
    with create_pipe_input() as inp:
        inp.send_text(keys)
        with create_app_session(input=inp, output=DummyOutput()):
            repl = RecordingRepl(connect(":memory:"), ":memory:")
            repl.run()
    out = "".join(repl.printed)
    assert "created source S1" in out
    assert "created citation C1" in out
    assert "Citations de S1 (1)" in out and "f. 12" in out
    assert "S1 Source  Parish register" in out
    assert "unknown code S9" in out


def test_repl_help_and_toolbar():
    from genealocli.repl import toolbar_text
    keys = 'help citation\r.help\rcitaton of S1\r.quit\r'
    with create_pipe_input() as inp:
        inp.send_text(keys)
        with create_app_session(input=inp, output=DummyOutput()):
            repl = RecordingRepl(connect(":memory:"), ":memory:")
            repl.run()
    out = "".join(repl.printed)
    assert "citation : citer un passage d'une source" in out
    assert "Couche source" in out
    assert "Vouliez-vous dire « citation » ?" in out
    bar = plain(toolbar_text("list ci", 7))
    assert "list citations [of SOURCE]" in bar and "help list" in bar
    assert "help" in plain(toolbar_text("", 0))

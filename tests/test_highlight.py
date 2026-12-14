"""Lexer classes, block rule, history file and launch options of the web console."""

from pygments.token import Keyword, String

from genealocli.cli import build_parser
from genealocli.highlight import Code, Confidence, Date, GenealogyDslLexer, Label, Status
from genealocli.web.server import append_history, is_complete, read_history


def tokens(text):
    return [(t, v) for t, v in GenealogyDslLexer().get_tokens(text) if v.strip()]


def test_token_classes():
    toks = tokens('K1 = new conclusion retained proved P1 as Child, on about 1986-05-31 (julian) '
                  'supported by E1 because "x"')
    assert toks[0] == (Code, "K1")
    assert (Keyword, "conclusion") in toks
    assert (Status, "retained") in toks and (Confidence, "proved") in toks
    assert (Label, "Child") in toks
    assert (Date, "about") in toks and (Date, "1986-05-31") in toks and (Date, "julian") in toks
    assert (String, '"x"') in toks


def test_about_persons_is_a_keyword_not_a_date():
    toks = tokens('Q1 = new question Birth "Birth of X" about P1')
    assert (Keyword, "about") in toks and (Code, "P1") in toks


def test_is_complete():
    assert is_complete("list sources")
    assert not is_complete("from S1:")
    assert not is_complete("from S1:\n    new citation")
    assert is_complete("from S1:\n    new citation\n")


def test_history_file_keeps_its_format(tmp_path):
    path = tmp_path / "history"
    # an entry written by the former terminal console (prompt_toolkit)
    path.write_text("\n# 2026-12-01 10:00:00.000000\n+list sources\n", encoding="utf-8")
    append_history(path, 'from S1:\n    new citation locator "f. 12"')
    append_history(path, "show person P1")
    assert read_history(path) == ["list sources", 'from S1:\n    new citation locator "f. 12"', "show person P1"]


def test_launch_options():
    args = build_parser().parse_args([])
    assert (args.db, args.port, args.host, args.no_browser) == ("genealogy.db", 8765, "127.0.0.1", False)
    args = build_parser().parse_args(["--db", "x.db", "web", "--port", "0", "--load", "a.gen"])
    assert (args.db, args.port, args.load) == ("x.db", 0, ["a.gen"])

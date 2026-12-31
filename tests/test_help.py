"""Help: topics, examples, signatures, contextual completion, error hints."""

import pytest

from genealocli.assist import complete, current_statement, signature
from helpers import connect
from genealocli.dsl.syntax import DslSyntaxError, parse
from genealocli.executor import DslError, Executor
from genealocli.help import (GROUPS, STATEMENT_TOPIC, TOPIC_BY_NAME, TOPICS, find, help_for,
                             is_help_command)
from genealocli.web.server import Console, find_command

CLAUSE_STARTS = ("on ", "occupation ")


def _as_statement(example: str) -> str:
    """Date and attribute examples are clauses: put them in an evidence."""
    if example.startswith(CLAUSE_STARTS):
        return f"from C1:\n    M1:\n        E9 = born {example}\n"
    return example


@pytest.mark.parametrize("topic", TOPICS, ids=lambda t: t.name)
def test_examples_parse(topic):
    for example in topic.examples:
        if not is_help_command(example) and find_command(example) is None:   # find: console only
            parse(_as_statement(example))


def test_full_example_runs_on_an_empty_base():
    conn = connect(":memory:")
    ex = Executor(conn)
    for example in TOPIC_BY_NAME["example"].examples:
        list(ex.run(example + "\n"))
    (d,) = ex.run("see P1")
    assert d.name == "Frédéric Specht"
    assert "K1" in [k["code"] for q in d.questions for k in q["conclusions"]]


def test_topics_are_consistent():
    for t in TOPICS:
        assert t.group in GROUPS
        for other in t.see:
            assert other in TOPIC_BY_NAME, (t.name, other)
    for kw, name in STATEMENT_TOPIC.items():
        assert TOPIC_BY_NAME[name].signature, kw


@pytest.mark.parametrize("query, name", [
    ("citation", "citation"), ("personne", "person"), ("créer une personne", "person"),
    ("comment créer une citation", "citation"), ("Preuve", "verbs"), ("buried", "verbs"), ("lieu", "place"),
    ("date", "dates"), ("reject", "retain"), ("prénom", "attributes"), ("exemple", "example"),
    ("supported", "conclusion"), ("new", "new"), ("confiance", "values"),
])
def test_find(query, name):
    assert find(query).name == name


def test_help_command_forms():
    for line in ("help", "  help citation", ".help", ".help person", "aide personne", "? dates"):
        assert is_help_command(line), line
    for line in ('help = new source "x" repo D1', "ls sources", "from S1:\n    help"):
        assert not is_help_command(line), line
    assert help_for("help").kind == "index"
    assert help_for("aide créer une citation").topic.name == "citation"
    missing = help_for("help sorce")
    assert missing.kind == "notfound" and missing.suggestions[0] == "source"


def test_topic_and_index_data_for_the_web():
    data = help_for("help citation").to_data()
    assert data["kind"] == "topic" and any("new citation of S1" in e for e in data["examples"])
    index = help_for("help").to_data()
    assert "Couche preuve" in str(index) and "verbs" in str(index)


# --------------------------------------------------------------------------- typing

def test_current_statement_and_signature():
    block = 'from C1:\n    M1:\n        E1 = born\n            M2 as Father'
    assert current_statement(block) == "born"
    assert signature(block)["topic"] == "verbs"
    assert current_statement("from C1:\n    ") == "from"
    assert current_statement("") is None
    assert current_statement('K1 = new conclusion for Q1 proved') == "conclusion"
    assert signature('new person from M1')["topic"] == "person"
    assert signature('new ')["topic"] == "new"
    sig = signature("ls ci")
    assert sig["topic"] == "ls" and "citations" in sig["signature"]
    assert "ls questions [of PERSONNE]" in signature("ls q")["signature"]
    assert "ls evidences [of CODE]" in signature("ls e")["signature"]


@pytest.fixture
def base():
    conn = connect(":memory:")
    list(Executor(conn).run(open("examples/a_frederic_specht.gen", encoding="utf-8").read()))
    return conn


def _texts(text, conn, kind=None):
    return [i["text"] for i in complete(text, len(text), conn)["items"]
            if kind is None or i["kind"] == kind]


def test_completion_follows_the_grammar(base):
    assert _texts("ls ", base) == ["citations", "evidences", "hypotheses", "places", "questions",
                                     "repositories", "searches", "sources", "todo", "bases"]
    assert sorted(_texts("ls evidences of ", base)) == ["C1", "C2", "P1", "S1", "S2"]
    assert _texts("ls citations of ", base) == ["S1", "S2"]
    assert _texts("ls questions of ", base) == ["P1"]
    # grammar 0.35: the code alone, of any type that has a sheet
    see = _texts("see ", base)
    assert {"P1", "S1", "S2", "C1", "M1", "Q1"} <= set(see) and "person" not in see
    assert not any(c.startswith("L") or c.startswith("K") for c in see)
    assert _texts("see P", base) == ["P1"]
    assert _texts("see S", base) == ["S1", "S2"]
    retain = _texts("retain ", base)
    assert {"M1", "M2"} <= set(retain) and "mention" not in retain
    assert all(c[0] in "KM" for c in retain)
    assert "as" in _texts("retain M1 ", base)
    assert _texts("new ", base) == ["citation", "conclusion", "hypothesis", "note", "person",
                                    "place", "question", "repo", "repository", "search", "source", "base"]
    assert _texts("K9 = new conclusion for Q1 retained ", base) == [
        "improbable", "possible", "probable", "proved"]
    assert "replaces" in _texts("link K1 ", base)
    assert "derives from" in _texts("link K1 ", base)
    assert _texts('new source "x" ', base) == ["classif", "classification", "ref", "reference", "repo", "repository", "type", "url"]
    assert _texts('new source "x', base) == []          # inside a string


def test_completion_in_blocks(base):
    assert _texts("from S1:\n    ", base) == ["from", "new"]
    assert _texts("from S1:\n    new ", base) == ["citation"]
    assert _texts("from C1:\n    ", base) == ["M1:", "mentions"]
    assert _texts("from C2:\n    ", base) == ["M2:", "mentions"]
    assert _texts("from Q1:\n    ", base) == ["new"]
    assert _texts("from Q1:\n    new ", base) == ["conclusion", "hypothesis", "note", "search"]
    verbs = _texts("from C1:\n    M1:\n        ", base)
    assert verbs == ["announced", "baptized", "born", "buried", "died", "is", "judged", "lived", "married",
                     "named", "sued", "testified", "worked"]
    assert _texts("from C1:\n    M1:\n        bu", base) == ["buried"]
    roles = _texts("from C1:\n    M1:\n        E9 = born M2 as ", base, kind="rôle")
    assert "Child" in roles and "Baptized" not in roles and "Godfather" not in roles
    after = _texts("from C1:\n    M1:\n        E9 = born ", base)
    assert "M1" in after and "primary" in after and "P1" not in after
    assert _texts("from C1:\n    M1:\n        married ", base, kind="mention")[:1] == ["M1"]


def test_completion_of_code_lists(base):
    text = "K9 = new conclusion for Q1 proved P1 as Child supported by "
    assert _texts(text, base) == ["E1", "E2", "E3", "E4", "E5"]
    assert _texts('Q9 = new question Birth "x" about P1, ', base) == ["P1", "on", "until"]


def test_completion_falls_back_after_an_error(base):
    assert "P1" in _texts("foo bar P", base)


# --------------------------------------------------------------------------- errors

def _error(conn, text):
    with pytest.raises((DslSyntaxError, DslError)) as info:
        list(Executor(conn).run(text))
    return info.value


def test_hint_for_a_misspelled_statement(base):
    exc = _error(base, 'citaton of S1')
    assert "Vouliez-vous dire « new citation » ?" in exc.hint
    assert "Aide : help citation" in exc.hint
    assert "help citation" in exc.pretty()


def test_hint_for_a_misspelled_clause_and_value(base):
    assert "« sources »" in _error(base, "ls sourcs").hint
    exc = _error(base, "from C1:\n    M1:\n        E9 = bron on 1986\n")
    assert "« born »" in exc.hint and "help verbs" in exc.hint
    exc = _error(base, "from C1:\n    M1:\n        born on 1986 primry\n")
    assert "« primary »" in exc.hint and "help verbs" in exc.hint


def test_hint_for_an_unknown_code(base):
    exc = _error(base, "see P9")
    assert "« P1 »" in exc.hint and "help see" in exc.hint


def test_web_help_and_error_hint(base):
    console = Console(base, ":memory:")
    data = console.run("help verbs", remember=False)["results"][0]
    assert data["kind"] == "topic" and data["example_tokens"] and data["syntax_tokens"]
    err = console.run("citaton of S1", remember=False)["error"]
    assert err["topic"] == "citation" and "Vouliez-vous dire" in err["hint"]


def test_completion_of_local_names_and_creation_blocks(base):
    assert _texts('new source "x" repo D1:\n    ', base) == ["from", "new"]
    assert _texts('new source "x" repo D1:\n    new citation:\n        ', base) == ["mentions"]
    assert _texts('new source "x" repo D1:\n    new citation:\n        mentions @a\n        ', base) == [
        "@a:", "mentions"]
    assert _texts('new question Birth "x" about P1:\n    ', base) == ["new"]
    # a name defined earlier in the text being typed
    assert "@z" in _texts("from C1:\n    mentions @z\n    M1:\n        born @", base)
    # names of the session, offered where their kind is expected
    names = {"@fred": "P1", "@m": "M1"}
    texts = [i["text"] for i in complete("see @", 5, base, names=names)["items"]]
    assert texts == ["@fred", "@m"]
    texts = [i["text"] for i in complete("identify @", 10, base, names=names)["items"]]
    assert texts == ["@m"]
    texts = [i["text"] for i in complete("ls questions of @", 17, base, names=names)["items"]]
    assert texts == ["@fred"]


def test_signature_with_a_local_name():
    sig = signature('@acte = new source "a" repo D1', 18)
    assert sig["topic"] == "source" and sig["signature"].startswith("[@nom =]")


def test_web_shows_the_given_code_and_name():
    console = Console(connect(":memory:"), ":memory:")
    res = console.run('@acte = new source "A" repo D1:\n    new citation locator "p. 1"\n')
    assert [(r["kind"], r["code"], r["name"]) for r in res["results"]] == [
        ("source", "S1", "@acte"), ("citation", "C1", None)]
    items = console.complete("from @", 6)["items"]
    assert [i["text"] for i in items] == ["@acte"]


def test_completion_after_a_mentions_line(base):
    text = "from C1:\n    mentions @jean, @paul\n    @jean:\n        married @"
    assert _texts(text, base) == ["@jean", "@paul"]


def test_show_gets_no_hint_towards_see(base):
    """No backward compatibility: `show` does not point to `see`."""
    exc = _error(base, "show person P1")
    assert "see" not in (exc.hint or "")


def test_list_gets_no_hint_towards_ls(base):
    """Grammar 0.39: `ls` replaces `list`, without a pointer to the new word."""
    exc = _error(base, "list sources")
    assert "unknown statement 'list'" in exc.message
    assert exc.hint == "Aide : help"

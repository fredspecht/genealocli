"""`person ... with questions`, `set default questions`, and the web offer."""

import sqlite3

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.dsl.syntax import DslSyntaxError, Person, SetDefaultQuestions, parse
from genealocli.executor import DslError, Executor
from genealocli.web.server import Console

CONTEXT = '''source "Mariage Muller-Roth":
    citation locator "acte 12":
        mentions @m_jean, @m_anne, @m_x
        evidence Name primary direct @m_jean as Holder, given "Jean", family "Muller"
        evidence Name primary direct @m_anne as Holder, given "Anne", family "Roth"
'''


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    list(e.run(CONTEXT))
    return e


def created(results, kind="question"):
    return [(r.code, r.name, r.label) for r in results if r.kind == kind]


# ------------------------------------------------------------------ syntax

@pytest.mark.parametrize("text, mode, types", [
    ("person", None, ()),
    ("person from M1 proved", None, ()),
    ('person from M1 proved "x" with questions Name, Birth', "list", ("Name", "Birth")),
    ("person with questions Name Birth, Death", "list", ("Name", "Birth", "Death")),
    ('person with questions "Custom type"', "list", ("Custom type",)),
    ("person from M1 probable with questions default", "default", ()),
    ("person, with questions none", "none", ()),
])
def test_parse_with_questions(text, mode, types):
    node = parse(text).statements[0]
    assert isinstance(node, Person)
    assert (node.with_questions, node.questions) == (mode, types)


@pytest.mark.parametrize("text, fragment", [
    ("person with questions", "expected a fact type"),
    ("person with Name", "expected 'questions'"),
    ("person with questions Name, birth, Name", "listed twice"),
    ("person with questions Name,", "a fact type after ','"),
    ("person from M1 proved Birth", "'with questions' or the end"),
    ("set questions Name", "expected 'default'"),
    ("@x = set default questions Name", "cannot be given a code"),
])
def test_syntax_errors(text, fragment):
    with pytest.raises(DslSyntaxError) as info:
        parse(text)
    assert fragment in info.value.message


def test_parse_set_default_questions():
    assert parse("set default questions Name, Birth").statements[0] == \
        SetDefaultQuestions(1, ("Name", "Birth"))
    assert parse("set default questions none").statements[0].fact_types == ()


def test_with_and_set_are_reserved():
    with pytest.raises(DslSyntaxError):
        parse("with = person")


# ------------------------------------------------------------------ execution

def test_explicit_list_creates_questions_in_person_order(ex):
    res = list(ex.run("@jean = person from @m_jean proved with questions death, Marriage, Name"))
    assert (res[0].kind, res[0].code, res[0].name) == ("person", "P1", "@jean")
    assert created(res) == [
        ("Q1", "@jean_name", "Nom de Jean Muller"),
        ("Q2", "@jean_marriage", "Mariage de Jean Muller"),
        ("Q3", "@jean_death", "Décès de Jean Muller"),
    ]
    rows = ex.conn.execute(
        "SELECT q.code, ft.label, qp.id_person FROM question q JOIN fact_type ft USING (id_fact_type)"
        " JOIN question_person qp ON qp.id_question = q.code"
        " ORDER BY q.code COLLATE code_order").fetchall()
    assert [tuple(r) for r in rows] == [("Q1", "Name", "P1"), ("Q2", "Marriage", "P1"),
                                        ("Q3", "Death", "P1")]
    # the local names of the questions open their blocks at once
    out = list(ex.run("from @jean_name:\n    conclude proved @jean as Holder supported by E1"))
    assert out[0].kind == "conclusion"


def test_default_questions_and_setting(ex):
    res = list(ex.run("person from @m_anne proved with questions default"))
    assert created(res) == [("Q1", None, "Nom d'Anne Roth"), ("Q2", None, "Naissance d'Anne Roth"),
                            ("Q3", None, "Décès d'Anne Roth")]
    changed = list(ex.run("set default questions Burial, Name, Baptism"))[0]
    assert changed.message == "default questions: Name, Baptism, Burial"
    res = list(ex.run("person with questions default"))
    assert [r[2] for r in created(res)] == ["Nom de P2", "Baptême de P2", "Inhumation de P2"]
    list(ex.run("set default questions none"))
    assert created(list(ex.run("person with questions default"))) == []


def test_no_clause_and_none_create_no_question(ex):
    res = list(ex.run("person from @m_jean proved"))
    assert len(res) == 1 and res[0].offer_questions
    res = list(ex.run("person from @m_anne proved with questions none"))
    assert len(res) == 1 and not res[0].offer_questions
    assert ex.conn.execute("SELECT COUNT(*) FROM question").fetchone()[0] == 0


def test_unknown_type_writes_nothing(ex):
    with pytest.raises(DslError) as info:
        list(ex.run("@p = person from @m_jean proved with questions Name, Bith"))
    assert "unknown fact type 'Bith'" in info.value.message
    assert ex.conn.execute("SELECT COUNT(*) FROM person").fetchone()[0] == 0
    assert "@p" not in ex.names
    with pytest.raises(DslError):
        list(ex.run("set default questions Bith"))


def test_created_question_gives_its_label():
    e = Executor(connect(":memory:"))
    res = list(e.run("person with questions Birth"))
    data = res[1].to_data()
    assert (data["kind"], data["code"], data["label"]) == ("question", "Q1", "Naissance de P1")


def test_old_base_gets_the_default_column(tmp_path):
    path = tmp_path / "old.db"
    connect(str(path)).close()
    raw = sqlite3.connect(path)
    raw.execute("ALTER TABLE fact_type DROP COLUMN default_question")
    raw.commit()
    raw.close()
    conn = connect(str(path))
    rows = conn.execute("SELECT label FROM fact_type WHERE default_question = 1 ORDER BY 1")
    assert [r[0] for r in rows] == ["Birth", "Death", "Name"]


# ------------------------------------------------------------------ completion

def test_completion_offers_fact_types():
    conn = connect(":memory:")
    items = lambda t: [i["text"] for i in complete(t, len(t), conn)["items"]]
    assert items("person from M1 proved w") == ["with"]
    assert items("person with ") == ["questions"]
    first = items("person with questions ")
    assert first[:2] == ["default", "none"] and "Birth" in first
    assert "Name" not in items("person with questions Name, ")
    assert items("set default questions B") == ["Baptism", "Birth", "Burial"]


# ------------------------------------------------------------------ web offer

def test_web_offer_only_without_clause(tmp_path):
    c = Console(connect(":memory:", check_same_thread=False), ":memory:")
    c.run(CONTEXT, remember=False)
    res = c.run("person from M1 proved", remember=False)["results"]
    offer = res[0]["offer"]
    assert offer["person"] == "P1" and offer["name"] == "Jean Muller"
    assert [t["type"] for t in offer["types"]][:6] == \
        ["Name", "Birth", "Baptism", "Marriage", "Death", "Burial"]
    assert [t["type"] for t in offer["types"] if t["default"]] == ["Name", "Birth", "Death"]
    assert offer["types"][1] == {"type": "Birth", "label": "Naissance", "default": True,
                                 "question": "Naissance de Jean Muller"}
    res = c.run("person from M2 proved with questions Name", remember=False)["results"]
    assert "offer" not in res[0] and res[1]["label"] == "Nom d'Anne Roth"
    # what the card sends is ordinary DSL
    res = c.run('question Birth "Naissance de Jean Muller" about P1', remember=False)
    assert res["results"][0]["code"] == "Q2" and "error" not in res


def test_web_load_makes_no_offer(tmp_path):
    script = tmp_path / "s.gen"
    script.write_text("person\n", encoding="utf-8")
    c = Console(connect(":memory:", check_same_thread=False), ":memory:")
    res = c.run(f".load {script}", remember=False)
    assert "offer" not in res["results"][0]

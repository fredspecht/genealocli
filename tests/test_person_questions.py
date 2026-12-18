"""Every new person gets the default questions (`set default questions`).
Grammar 0.21: the `with questions` clause and the web card are gone."""

import sqlite3

import pytest

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.dsl.syntax import KEYWORDS, DslSyntaxError, Person, SetDefaultQuestions, parse
from genealocli.executor import DslError, Executor
from genealocli.web.server import Console

CONTEXT = '''new source "Mariage Muller-Roth":
    new citation locator "acte 12":
        mentions @m_jean, @m_anne, @m_x
        @m_jean:
            named given "Jean", family "Muller" primary direct
        @m_anne:
            named given "Anne", family "Roth" primary direct
'''


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    list(e.run(CONTEXT))
    return e


def created(results, kind="question"):
    return [(r.code, r.name, r.label) for r in results if r.kind == kind]


# ------------------------------------------------------------------ syntax

@pytest.mark.parametrize("text", ["new person", "new person from M1 proved", 'new person from M1 proved "x"'])
def test_parse_person(text):
    node = parse(text).statements[0]
    assert isinstance(node, Person)
    assert not hasattr(node, "with_questions")


@pytest.mark.parametrize("text, fragment", [
    # the removed clause is a plain syntax error, with no hint to the old form
    ("new person with questions Name, Birth", "expected the end of the statement"),
    ("new person from M1 probable with questions default", "expected the end of the statement"),
    ("new person, with questions none", "expected the end of the statement"),
    ("new person from M1 proved Birth", "expected the end of the statement"),
    ("set questions Name", "expected 'default'"),
    ("set default questions Name, birth, Name", "listed twice"),
    ("set default questions Name,", "a fact type after ','"),
    ("@x = set default questions Name", "cannot be given a code"),
])
def test_syntax_errors(text, fragment):
    with pytest.raises(DslSyntaxError) as info:
        parse(text)
    assert fragment in info.value.message
    assert "with questions" not in info.value.message


def test_parse_set_default_questions():
    assert parse("set default questions Name, Birth").statements[0] == \
        SetDefaultQuestions(1, ("Name", "Birth"))
    assert parse("set default questions none").statements[0].fact_types == ()


def test_set_is_reserved_and_with_is_not():
    with pytest.raises(DslSyntaxError):
        parse("set = new person")
    assert "with" not in KEYWORDS


# ------------------------------------------------------------------ execution

def test_person_gets_the_default_questions(ex):
    res = list(ex.run("@jean = new person from @m_jean proved"))
    assert (res[0].kind, res[0].code, res[0].name) == ("person", "P1", "@jean")
    assert created(res) == [
        ("Q1", "@jean_name", "Nom de Jean Muller"),
        ("Q2", "@jean_birth", "Naissance de Jean Muller"),
        ("Q3", "@jean_death", "Décès de Jean Muller"),
        ("Q4", "@jean_father", "Père de Jean Muller"),
        ("Q5", "@jean_mother", "Mère de Jean Muller"),
    ]
    rows = ex.conn.execute(
        "SELECT q.code, ft.label, qp.id_person FROM question q JOIN fact_type ft USING (id_fact_type)"
        " JOIN question_person qp ON qp.id_question = q.code"
        " ORDER BY q.code COLLATE code_order").fetchall()
    assert [tuple(r) for r in rows] == [("Q1", "Name", "P1"), ("Q2", "Birth", "P1"),
                                        ("Q3", "Death", "P1"), ("Q4", "Relationship", "P1"),
                                        ("Q5", "Relationship", "P1")]
    # the local names of the questions open their blocks at once
    out = list(ex.run("from @jean_name:\n    new conclusion proved @jean as Holder supported by E1"))
    assert out[0].kind == "conclusion"
    # without a mention nor a local name: label with the code, no names
    res = list(ex.run("new person"))
    assert created(res) == [("Q6", None, "Nom de P2"), ("Q7", None, "Naissance de P2"),
                            ("Q8", None, "Décès de P2"), ("Q9", None, "Père de P2"),
                            ("Q10", None, "Mère de P2")]


def test_setting_changes_the_questions_of_the_next_persons(ex):
    res = list(ex.run("new person from @m_anne proved"))
    assert created(res) == [("Q1", None, "Nom d'Anne Roth"), ("Q2", None, "Naissance d'Anne Roth"),
                            ("Q3", None, "Décès d'Anne Roth"), ("Q4", None, "Père d'Anne Roth"),
                            ("Q5", None, "Mère d'Anne Roth")]
    changed = list(ex.run("set default questions Burial, Name, Baptism"))[0]
    assert changed.message == "default questions: Name, Baptism, Burial"
    res = list(ex.run("new person"))
    assert [r[2] for r in created(res)] == ["Nom de P2", "Baptême de P2", "Inhumation de P2"]
    list(ex.run("set default questions none"))
    res = list(ex.run("new person from @m_jean proved"))
    assert len(res) == 1 and created(res) == []


def test_person_data_has_no_offer(ex):
    data = list(ex.run("new person"))[0].to_data()
    assert "offer_questions" not in data and "offer" not in data


def test_unknown_type_in_setting_writes_nothing(ex):
    with pytest.raises(DslError) as info:
        list(ex.run("set default questions Name, Bith"))
    assert "unknown fact type 'Bith'" in info.value.message
    assert [r[0] for r in ex.conn.execute(
        "SELECT label FROM fact_type WHERE default_question = 1 ORDER BY 1")] == \
        ["Birth", "Death", "Name", "Relationship"]


def test_created_question_gives_its_label():
    e = Executor(connect(":memory:"))
    res = list(e.run("new person"))
    data = res[2].to_data()
    assert (data["kind"], data["code"], data["label"]) == ("question", "Q2", "Naissance de P1")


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

def test_completion_offers_no_clause_after_person():
    conn = connect(":memory:")
    items = lambda t: [i["text"] for i in complete(t, len(t), conn)["items"]]
    assert "with" not in items("new person from M1 proved w")
    assert items("set default questions ")[:1] == ["none"]
    assert "default" not in items("set default questions ")
    assert "Name" not in items("set default questions Name, ")
    assert items("set default questions B") == ["Banns", "Baptism", "Birth", "Burial"]


# ------------------------------------------------------------------ web console

def test_web_creates_the_questions_without_a_card():
    c = Console(connect(":memory:", check_same_thread=False), ":memory:")
    c.run(CONTEXT, remember=False)
    res = c.run("new person from M1 proved", remember=False)["results"]
    assert "offer" not in res[0]
    assert [(r["code"], r["label"]) for r in res[1:]] == [
        ("Q1", "Nom de Jean Muller"), ("Q2", "Naissance de Jean Muller"), ("Q3", "Décès de Jean Muller"),
        ("Q4", "Père de Jean Muller"), ("Q5", "Mère de Jean Muller")]


def test_web_load_creates_the_questions_too(tmp_path):
    script = tmp_path / "s.gen"
    script.write_text("new person\n", encoding="utf-8")
    c = Console(connect(":memory:", check_same_thread=False), ":memory:")
    res = c.run(f".load {script}", remember=False)
    assert [r["code"] for r in res["results"]] == ["P1", "Q1", "Q2", "Q3", "Q4", "Q5"]

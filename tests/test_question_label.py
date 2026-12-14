"""`question TYPE [\"libellé\"] ...`: the label may be omitted (grammar 0.19)."""

import pytest

from genealocli.database import connect
from genealocli.dsl.syntax import Question, parse
from genealocli.executor import Executor
from genealocli.highlight import Code, GenealogyDslLexer, Label
from pygments.token import Keyword

CONTEXT = '''new source "Mariage Muller-Roth":
    new citation locator "acte 12":
        mentions @m_jean, @m_anne
        @m_jean:
            named given "Jean", family "Muller" primary direct
        @m_anne:
            named given "Anne", family "Roth" primary direct
@jean = new person from @m_jean proved
@anne = new person from @m_anne proved
@x = new person
'''


@pytest.fixture
def ex():
    e = Executor(connect(":memory:"))
    list(e.run(CONTEXT))
    return e


def label(ex, code):
    return ex.conn.execute("SELECT label FROM question WHERE code = ?", (code,)).fetchone()[0]


@pytest.mark.parametrize("text, lbl, about", [
    ("new question Birth about P1", None, ("P1",)),
    ('new question Birth "Naissance" about P1', "Naissance", ("P1",)),
    ("new question Birth", None, ()),
    ("@q = new question Marriage about P1, P2:\n    new conclusion possible P1 as Spouse supported by E1", None,
     ("P1", "P2")),
])
def test_parse(text, lbl, about):
    st = parse(text).statements[0]
    q = st if isinstance(st, Question) else st.head
    assert isinstance(q, Question)
    assert (q.label, q.about) == (lbl, about)


@pytest.mark.parametrize("text, expected", [
    ("new question Birth about @jean", "Naissance de Jean Muller"),
    ("new question Name about @anne", "Nom d'Anne Roth"),
    ("new question Death about @x", "Décès de P3"),
    ("new question Marriage about @jean, @anne", "Mariage de Jean Muller et Anne Roth"),
    ("new question Marriage about @jean, @anne, @x", "Mariage de Jean Muller, Anne Roth et P3"),
    ("new question Birth", "Naissance"),
    ('new question Birth "Ma question" about @jean', "Ma question"),
])
def test_generated_label(ex, text, expected):
    res = list(ex.run(text))[-1]
    assert label(ex, res.code) == expected
    # the generated label is shown in the creation message, not a written one
    assert res.label == (None if '"' in text else expected)


def test_block_without_label(ex):
    res = list(ex.run("new question Birth about @jean:\n"
                      "    new conclusion proposed possible @jean as Child supported by E1\n"))
    assert label(ex, res[0].code) == "Naissance de Jean Muller"
    assert res[1].kind == "conclusion"


def test_highlight_without_label():
    toks = [(t, v) for t, v in GenealogyDslLexer().get_tokens("new question Birth about P1")
            if v.strip()]
    assert toks == [(Keyword, "new"), (Keyword, "question"), (Label, "Birth"), (Keyword, "about"), (Code, "P1")]

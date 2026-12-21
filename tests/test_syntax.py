"""Syntax layer: doc examples A-D and error cases (ported from test_dsl_syntax.py).

The checks run at import and are collected; test_syntax_suite asserts none failed."""
import re, sys
from pathlib import Path
from genealocli.dsl.syntax import *

DOC = Path(__file__).parent.parent.joinpath("docs", "genealogy_dsl_grammar.md").read_text(encoding="utf-8")
blocks = re.findall(r"```\n(.*?)```", DOC, re.S)
by_start = {b.lstrip().split("\n")[0].split()[0]: b for b in blocks}
A = next(b for b in blocks if b.startswith("@strasbourg = new place"))
B = next(b for b in blocks if b.startswith('@family = new repository'))
B2 = next(b for b in blocks if b.startswith("reject K1"))
D = next(b for b in blocks if b.startswith("list sources"))

failures = []
def check(name, cond):
    if not cond:
        failures.append(name)

a = parse(A)
check("A parses", len(a.statements) == 11)
check("A repositories", [r.code for r in a.statements[2:4]] == ["@town_hall", "@parish"])
a = Script(a.statements[:2] + a.statements[4:])
check("A place with local name", a.statements[0].code == "@strasbourg")
fb = a.statements[2]
s1 = fb.head
check("A source opens its block", isinstance(fb, FromBlock) and fb.owner is None
      and isinstance(s1, Source) and s1.code is None and s1.classification == "original")
cb = fb.items[0]
check("A nested citation block", isinstance(cb, FromBlock) and isinstance(cb.head, Citation)
      and cb.head.text.startswith("Frédéric") and cb.head.source is None)
check("A mention name", cb.items[0] == Mentions(9, ("@m_birth",)))
mb = cb.items[1]
check("A mention block", isinstance(mb, MentionBlock) and mb.mention == "@m_birth"
      and len(mb.items) == 2)
ev1 = mb.items[0]
check("A evidence", ev1.verb == "born" and ev1.subject == "@m_birth" and ev1.code == "@e_birth" and ev1.fact_type == "Birth" and ev1.quality == "primary"
      and ev1.kind == "direct" and ev1.start.written == "31 May 1986"
      and ev1.start.first == IsoDate(1986, 5, 31) and ev1.place_text == "Strasbourg"
      and ev1.involvements == (RoleRef("@m_birth", "Child"),))
ev2 = mb.items[1]
check("A attributes", [x.kind for x in ev2.attributes] == ["given", "family"])
ev5 = a.statements[3].items[0].items[1].items[2]
check("A baptized role", ev5.involvements == (RoleRef("@m_baptism", "Baptized"),))
p1 = a.statements[4]
check("A person from", isinstance(p1, Person) and p1.mention == "@m_birth"
      and p1.code == "@fred" and p1.confidence == "proved")
idf = a.statements[5]
check("A identify (continuation)", isinstance(idf, Identify) and idf.status == "retained"
      and idf.justification.startswith("Same name"))
q1 = a.statements[6]
check("A question opens its block", isinstance(q1.head, Question) and q1.head.about == ("@fred",))
k1 = q1.items[0]
check("A conclude", isinstance(k1, Conclude) and k1.question is None and k1.status == "retained"
      and k1.place is None and k1.start is None and k1.supported_by == ("@e_birth", "@e_birth2")
      and k1.participations == () and k1.because.startswith("The civil"))

b = parse(B)
check("B parses", len(b.statements) == 4)
b = Script(b.statements[1:])
k4 = b.statements[2].items[0]
check("B competing conclusion", k4.code is None and k4.status == "proposed"
      and k4.supported_by == ("@e_bible",))
check("B bare citation block", isinstance(b.statements[0].items[0].head, Citation))
b2 = parse(B2)
check("B2 revision", [type(x).__name__ for x in b2.statements] == ["StatusChange", "StatusChange", "Link"]
      and b2.statements[2].kind == "replaces" and b2.statements[2].because)
d = parse(D)
check("D queries", d.statements == (ListQuery(1, "sources"), ListQuery(2, "places"),
      ListQuery(3, "citations", "S1"), ListQuery(4, "questions", "P1"), ListQuery(5, "evidences", "P1"),
      See(6, "P1"), See(7, "S1"), See(8, "C1")))
check("list evidences", parse("list evidences of C1").statements[0] == ListQuery(1, "evidences", "C1"))
check("list questions", parse("list questions").statements[0] == ListQuery(1, "questions"))
check("explicit code still accepted", parse('S9 = new source "x" repo D1').statements[0].code == "S9")
check("from a local name", parse('from @acte:\n    new citation').statements[0].owner == "@acte")

check("mentions list", parse('from C1:\n    mentions @jean, @paul @jack').statements[0].items[0]
      == Mentions(2, ("@jean", "@paul", "@jack")))

def ev(line):
    return parse('from C1:\n    M1:\n        ' + line).statements[0].items[0].items[0]

def dates(txt):
    return ev(f'E1 = born on {txt}').start
check("date year", dates("1850").first == IsoDate(1850))
check("date month", dates("1850-03").first == IsoDate(1850, 3))
check("date about", dates("about 1850").qualifier == "about")
check("date before", dates("before 1900-03").qualifier == "before")
check("date between", (lambda x: x.second == IsoDate(1860) and x.qualifier == "between")(dates("between 1850 and 1860")))
check("date julian", dates("1700-02-11 (julian)").calendar == "julian")
check("date republican written", (lambda x: x.calendar == "republican" and x.written == "12 vendémiaire an II")(
      dates('0002-01-12 (republican) written "12 vendémiaire an II"')))

check("case-insensitive keywords", isinstance(parse('LIST Sources').statements[0], ListQuery))
check("blank lines, CRLF", len(parse('list sources\r\n\r\n\r\nlist places\r\n').statements) == 2)
check("empty script", parse("").statements == ())
check("new place coords/in", parse('L3 = new place "X" type town in L1 coords 48.58 7.75').statements[0].coords == (48.58, 7.75))
check("custom attribute", ev('E1 = named attribute"Title" "Dr"').attributes
      == (Attribute("custom", "Dr", "Title"),))
check("worked as", ev('E1 = worked as "baker"').attributes == (Attribute("occupation", "baker"),))
check("supported by list then role", parse('from Q1:\n K = new conclusion possible supported by E1, E2, P1 as Child').statements[0].items[0].supported_by == ("E1", "E2"))
check("escapes", parse(r'S = new source "a \"b\" \\ c" repo D1').statements[0].title == 'a "b" \\ c')

def fails(name, text, line, frag):
    try:
        parse(text)
        ok, msg = False, "no error"
    except DslSyntaxError as e:
        ok = e.line == line and frag in e.message
        msg = e.pretty()
    if not ok:
        failures.append(f"{name}: {msg}")

fails("unknown statement", "foo bar", 1, "unknown statement")
fails("unterminated string", 'new source "abc', 1, "unterminated")
fails("missing title", "new source type x", 1, "expected a title")
fails("bad classification", 'new source "x" repo D1 classification copy', 1, "original")
fails("former origin keyword", 'new source "x" repo D1 origin original', 1, "unexpected")
fails("duplicate clause", 'new source "x" repo D1 type "a" type "b"', 1, "duplicate")
fails("new citation needs of", 'new citation locator "x"', 1, "'of'")
fails("bad date", "from C1:\n M1:\n     E = born on 1986-5-3", 3, "invalid date")
fails("bad calendar", "from C1:\n M1:\n     E = born on 1986 (maya)", 3, "calendar")
fails("written on conclusion", 'from Q1:\n K = new conclusion possible on 1986 written "x" supported by E1', 2, "only allowed on evidence")
fails("former evidence keyword", "from C1:\n E = evidence Birth M1 as Child", 2, "unknown statement 'evidence'")
fails("verb outside a mention block", "from C1:\n born on 1986", 2, "mention block")
fails("verb at top level", "buried on 1986", 1, "mention block")
fails("mention block without lines", "from C1:\n M1:\nlist sources", 2, "indented block")
fails("not a verb in a mention block", "from C1:\n M1:\n  mentions @a", 3, "expected a verb")
fails("married needs a mention", "M1:\n married on 1700", 2, "mention code after 'married'")
fails("married as Child", "M1:\n married M2 as Child", 2, "Husband or Wife")
fails("sued as", "M1:\n sued M2 as Defendant", 2, "unexpected 'as'")
fails("married self", "M1:\n married m1", 2, "its own")
fails("worked needs as", 'M1:\n worked "x"', 2, "'as'")
fails("lived needs at", 'M1:\n lived "x"', 2, "'at'")
fails("subject with another role", "M1:\n buried M1 as Witness", 2, "subject of 'buried' (Deceased)")
fails("object with another role", "M1:\n married M2, M2 as Witness", 2, "object of 'married' (Wife)")
fails("duplicate age", "M1:\n died age 60y M1 as Deceased age 61y", 2, "duplicate age")
fails("block in mention block", "M1:\n @a = new citation:\n  mentions @a", 2, "expected a verb")
fails("new conclusion for w/o supported by", "from Q1:\n new conclusion proved because \"x\"", 2, "supported by")
fails("new conclusion for needs question outside block", "new conclusion proved supported by E1", 1, "needs its question")
fails("new conclusion for has question in block", "from Q1:\n new conclusion for Q1 proved supported by E1", 2, "takes no question")
fails("new citation outside block w/o of", "new citation", 1, "'of'")
fails("mentions outside block (2)", "mentions @a", 1, "only allowed inside")
fails("new source inside block", 'from S1:\n new source "x" repo D1', 2, "not allowed inside")
fails("empty block", "from S1:\nlist sources", 1, "indented block")
fails("tab indent", "from S1:\n\tcitation", 2, "tabs")
fails("bad indent top", "  list sources", 1, "indentation")
fails("inconsistent indent", "from C1:\n    mentions @a\n  mentions @b", 3, "indentation")
fails("keyword as code", "source = new source \"x\" repo D1", 1, "reserved")
fails("code on query", "X = list sources", 1, "cannot be given a code")
fails("trailing garbage", "list sources now", 1, "end of statement")
fails("of on places", "list places of L1", 1, "end of statement")
fails("unknown list", "list persons", 1, "'evidences'")
fails("dangling comma", 'S = new source "x" repo D1 type "a",', 1, "after ','")
fails("bad character", "list sources @", 1, "unexpected character")
fails("bad escape", r'S = new source "a\n" repo D1', 1, "escape")
fails("error line in block", 'from S1:\n    C1 = new citation locator "a"\n    C2 = new citation oops', 3, "unexpected")
fails("mentions without name", "from C1:\n    mentions", 2, "local name")
fails("mentions with a code", "from C1:\n    mentions M1", 2, "local name")
fails("mentions duplicate", "from C1:\n    mentions @a, @a", 2, "duplicate name")
fails("mentions given a code", "from C1:\n    @a = mentions @b", 2, "cannot be given a code")
fails("mentions outside block", "mentions @a", 1, "only allowed inside")
fails("ending colon elsewhere", "list sources:", 1, "only 'from CODE:'")
fails("colon on a place", 'new place "x":\n    new citation', 1, "only 'from CODE:'")
fails("creation block not indented", 'new source "x" repo D1:\nlist sources', 1, "indented block")
fails("mentions block in citation block", 'new source "x" repo D1:\n    new citation:\n        mentions @a:\n            mentions @b', 3, "only 'from CODE:'")
fails("old form @x = mention", "from C1:\n    @jean = mention", 2, "write: mentions @jean")
fails("old form M1 = mention", "from C1:\n    M1 = mention", 2, "write: mentions @nom")
fails("old form anonymous mention", "from C1:\n    mention", 2, "no longer a statement")
fails("verb as code", "from C1:\n    born = new person", 2, "reserved")
check("married as Husband", parse("M1:\n married M2 as Husband").statements[0].items[0].involvements
      == (RoleRef("M1", "Wife"), RoleRef("M2", "Husband")))
check("sued", parse("M1:\n sued M2").statements[0].items[0].involvements
      == (RoleRef("M1", "Plaintiff"), RoleRef("M2", "Defendant")))
check("age of subject and object", parse("M1:\n married M2 age 21y, M1 as Husband age 25y").statements[0]
      .items[0].ages == (MentionAge("M2", 21), MentionAge("M1", 25)))
check("same role repeated once", parse("M1:\n buried age 60y M1 as deceased").statements[0]
      .items[0].involvements == (RoleRef("M1", "Deceased"),))
check("worked and lived", [e.fact_type for e in parse('M1:\n worked as "x"\n lived at "Barr"')
                           .statements[0].items] == ["Occupation", "Residence"])
check("subject age", parse("@p:\n buried age 60y on 1665").statements[0].items[0].ages
      == (MentionAge("@p", 60),))
check("every verb", {VERBS[v][0] for v in VERBS} == {"Birth", "Baptism", "Banns", "Marriage",
      "Death", "Burial", "Name", "Occupation", "Residence", "Judgment"})



def test_syntax_suite():
    assert failures == []

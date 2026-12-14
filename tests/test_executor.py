"""Semantic layer: running the grammar examples against SQLite, and rule errors."""

import re
from pathlib import Path

import pytest

from genealocli.database import connect
from genealocli.executor import DslError, Executor
from genealocli.fr import fr
from genealocli.results import (CitationSheet, Created, Dossier, EvidenceSheet, MentionSheet, QuestionSheet,
                                SourceSheet, Table)

EXAMPLES = Path(__file__).parent.parent / "examples"


def run(ex, text):
    return list(ex.run(text))


@pytest.fixture
def ex():
    return Executor(connect(":memory:"))


@pytest.fixture
def loaded(ex):
    for name in ("a_frederic_specht", "b_third_source"):
        run(ex, (EXAMPLES / f"{name}.gen").read_text(encoding="utf-8"))
    return ex


def test_example_a_creates_codes(ex):
    results = run(ex, (EXAMPLES / "a_frederic_specht.gen").read_text(encoding="utf-8"))
    codes = [r.code for r in results if isinstance(r, Created)]
    assert codes[:5] == ["L1", "L2", "S1", "C1", "M1"]
    assert "K3" in codes
    n = ex.conn.execute("SELECT COUNT(*) FROM conclusion_evidence").fetchone()[0]
    assert n == 5


def test_list_queries(loaded):
    sources, places, cits, all_cits = run(
        loaded, "list sources\nlist places\nlist citations of S1\nlist citations")
    assert [r[0] for r in sources.rows] == ["S1", "S2", "S3"]
    assert sources.rows[0][3] == "originale"
    assert places.rows[0][:3] == ("L1", "Strasbourg", "municipality")
    assert [r[0] for r in cits.rows] == ["C1"]
    assert [r[0] for r in all_cits.rows] == ["C1", "C2", "C3"]
    assert isinstance(sources, Table)


def test_list_evidences(loaded):
    all_e, of_c1, of_s2, of_p1 = run(
        loaded, "list evidences\nlist evidences of C1\nlist evidences of S2\nlist evidences of P1")
    assert all_e.title == "Preuves"
    assert all_e.columns == ["code", "type", "qualité", "nature", "date", "lieu", "citation"]
    assert [r[0] for r in all_e.rows] == ["E1", "E2", "E3", "E4", "E5", "E6"]
    assert all_e.rows[0] == ("E1", "Naissance", "primaire", "directe", "31/05/1986", "Strasbourg", "C1")
    assert [r[0] for r in of_c1.rows] == ["E1", "E2"]
    assert of_s2.title == "Preuves de S2" and [r[0] for r in of_s2.rows] == ["E3", "E4", "E5"]
    assert of_p1.columns[-1] == "rôle"
    assert of_p1.rows[4][0] == "E5" and of_p1.rows[4][-1] == "baptisé"


def test_list_evidences_of_a_person_skips_rejected_identifications(loaded):
    run(loaded, """from C1:
    mentions @m_dad
    M1:
        @e_dad = born primary direct
            @m_dad as Father
@dad = new person from @m_dad probable "Father named in the birth record."
identify mention M2 as @dad rejected improbable "Not the father."
""")
    (of_dad,) = run(loaded, "list evidences of @dad")
    # the father is a link: an evidence of relationship of its own
    assert [(r[0], r[1], r[-1]) for r in of_dad.rows] == [("E8", "Relation", "père de M1")]


def test_list_questions_of_a_person(loaded):
    run(loaded, """from C1:
    mentions @m_dad
    M1:
        @e_dad = born primary direct
            @m_dad as Father
@dad = new person from @m_dad probable "Father named in the birth record."
from Q2:
    new conclusion proposed possible
        P1 as Child
        supported by @e_dad""")
    all_q, of_p1, of_dad = run(loaded, "list questions\nlist questions of P1\nlist questions of @dad")
    assert all_q.columns == ["code", "type", "libellé", "conclusions", "retenue"]
    # the default questions of each person (Name, Birth, Death, father,
    # mother), then Baptism
    assert [r[0] for r in all_q.rows] == [f"Q{i}" for i in range(1, 12)]
    assert all_q.rows[1] == ("Q2", "Naissance", "Naissance de Frédéric Specht", 3, "K1")
    assert all_q.rows[3] == ("Q4", "Relation", "Père de Frédéric Specht", 1, None)
    assert all_q.rows[7] == ("Q8", "Naissance", "Naissance de P2", 0, None)
    assert of_p1.title == "Questions de P1"
    # by priority of the fact type: Name, Birth, Baptism, Death, Relationship
    assert [r[0] for r in of_p1.rows] == ["Q1", "Q2", "Q6", "Q3", "Q4", "Q5"]
    # the father is no participant of the birth: it is not one of his
    # questions; his link is concluded on « Père de Frédéric Specht » (Q4)
    assert of_dad.title == "Questions de P2"
    assert [r[0] for r in of_dad.rows] == ["Q7", "Q8", "Q9", "Q10", "Q11"]
    # Same definition as the Questions section of show.
    dossier = run(loaded, "show person P2")[0]
    assert [q["code"] for q in dossier.questions] == ["Q7", "Q8", "Q9", "Q10", "Q11"]
    assert dossier.family["parents"] or dossier.family["unions"]


def test_person_questions_need_an_own_role(loaded):
    """A conclusion adds the question to the person only through a role that
    makes the fact theirs (Child, Husband...), not Witness..."""
    run(loaded, """from C1:
    mentions @m_dad, @m_wit
    M1:
        @e_dad = born primary direct
            @m_dad as Father, @m_wit as Witness
@dad = new person from @m_dad probable
@wit = new person from @m_wit probable
new question Birth "Naissance du témoin" about @wit
from Q2:
    new conclusion proposed possible
        P1 as Child, @wit as Witness
        supported by @e_dad""")
    of_p1, of_dad, of_wit = run(loaded, "list questions of P1\nlist questions of @dad\n"
                                        "list questions of @wit")
    assert "Q2" in [r[0] for r in of_p1.rows]
    assert "Q2" not in [r[0] for r in of_dad.rows]
    # a question `about` the person stays, whatever the roles
    assert "Q2" not in [r[0] for r in of_wit.rows]
    assert "Naissance du témoin" in [r[2] for r in of_wit.rows]


def test_show_person(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    (d,) = run(loaded, "show person P1")
    assert isinstance(d, Dossier)
    assert d.name == "Frédéric Specht"
    assert [i["mention"] for i in d.identifications] == ["M1", "M2", "M3"]
    assert [q["code"] for q in d.questions][:4] == ["Q1", "Q2", "Q6", "Q3"]
    q1 = d.questions[1]
    assert q1["code"] == "Q2"
    k1, k4 = q1["conclusions"]
    assert k1["status"] == "rejected" and k4["status"] == "retained"
    assert k4["links"][0]["type"] == "replaces" and k4["links"][0]["target"] == "K1"
    assert [e["code"] for e in k1["evidence"]] == ["E1", "E3"]
    assert k1["place"]["label"] == "Strasbourg"
    assert k1["start"] == "31/05/1986" and k1["evidence"][0]["stance"] == "supports"
    assert k1["participants"] == [{"person": "P1", "role": "Child", "own": True}]
    assert d.to_data()["result"] == "person"


def test_show_identifications_give_locator_and_source_title(loaded):
    (d,) = run(loaded, "show person P1")
    i = d.identifications[0]
    assert (i["mention"], i["locator"], i["title"], i["status"], i["confidence"]) == (
        "M1", "birth record (example)", "Civil birth record (example)", "retained", "proved")
    # a citation without locator is shown by its code
    run(loaded, 'from S1:\n    new citation:\n        mentions @m\n'
                '        @m:\n            born primary direct\n'
                'identify mention @m as P1 proposed possible "test"')
    (d,) = run(loaded, "show person P1")
    i = d.identifications[-1]
    assert i["locator"] is None and re.fullmatch(r"C\d+", i["citation"])
    assert (i["title"], i["status"], i["confidence"]) == (
        "Civil birth record (example)", "proposed", "possible")


def test_questions_of_a_person_are_sorted_by_fact_type(loaded):
    run(loaded, 'new question Occupation "Occupation" about P1\n'
                'new question Burial "Burial" about P1\n'
                'new question Marriage "Marriage" about P1\n'
                'new question Residence "Residence" about P1')
    expected = ["Nom", "Naissance", "Baptême", "Mariage", "Décès", "Inhumation",
                "Relation", "Relation",      # father, mother
                "Profession", "Résidence"]   # other types last, in creation order
    (d,) = run(loaded, "show person P1")
    assert [fr(q["fact_type"]) for q in d.questions] == expected
    (t,) = run(loaded, "list questions of P1")
    assert [r[1] for r in t.rows] == expected
    (t,) = run(loaded, "list questions")   # without a person: creation order
    assert [r[0] for r in t.rows] == sorted((r[0] for r in t.rows), key=lambda c: int(c[1:]))


def test_show_citation(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    (c,) = run(loaded, "show citation C1")
    assert isinstance(c, CitationSheet) and c.source["code"] == "S1"
    assert [m["code"] for m in c.mentions] == ["M1"]
    assert c.mentions[0]["name"] == "Frédéric Specht"
    assert c.mentions[0]["identifications"][0]["person"] == "P1"
    e1 = c.evidences[0]
    assert e1["code"] == "E1" and e1["date"] == "31/05/1986" and e1["written"] == "31 May 1986"
    assert e1["roles"] == [{"mention": "M1", "role": "Child"}]
    assert [k["code"] for k in e1["conclusions"]][:1] == ["K1"]
    assert c.to_data()["result"] == "citation"


def test_show_evidence(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    (e,) = run(loaded, "show evidence E1")
    assert isinstance(e, EvidenceSheet) and e.citation["code"] == "C1" and e.source["code"] == "S1"
    assert e.date == "31/05/1986" and e.written == "31 May 1986"
    assert e.roles == [{"mention": "M1", "role": "Child"}]
    assert [k["code"] for k in e.conclusions][:1] == ["K1"]
    assert e.to_data()["result"] == "evidence"


def test_show_question(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    run(loaded, "from Q2:\n    new conclusion proposed possible P1 as Child, on 1986-05-29 supported by E1 refuted by E6\n"
                "link conclusion K5 derives from K3")
    (q,) = run(loaded, "show question q2")
    assert isinstance(q, QuestionSheet) and q.code == "Q2" and q.fact_type == "Birth"
    assert q.persons == [{"code": "P1", "name": "Frédéric Specht"}]
    # retained, then proposed, then rejected; code order within a status
    assert [(k["code"], k["status"]) for k in q.conclusions] == [
        ("K4", "retained"), ("K5", "proposed"), ("K1", "rejected")]
    k1 = q.conclusions[2]
    assert [(e["code"], e["stance"], e["main"]) for e in k1["evidence"]] == [
        ("E1", "supports", True), ("E3", "supports", False)]
    assert k1["linked_by"] == [{"type": "replaces", "source": "K4",
                                "reason": "Re-examination of the registers."}]
    k5 = q.conclusions[1]
    assert [(e["code"], e["stance"]) for e in k5["evidence"]] == [("E1", "supports"), ("E6", "refutes")]
    # each evidence once, in the order of the flow, with its citation and source
    assert [e["code"] for e in q.evidences] == ["E6", "E1", "E3"]
    assert q.evidences[1]["citation"] == {"code": "C1", "locator": "birth record (example)"}
    assert q.evidences[1]["source"] == {"code": "S1", "title": "Civil birth record (example)"}
    assert q.mentions["M1"]["persons"][0]["code"] == "P1"
    # a conclusion of another question named by a link
    assert [(k["code"], k["question"], k["fact_type"]) for k in q.linked] == [("K3", "Q6", "Baptism")]
    assert q.to_data()["result"] == "question"


def test_show_source(loaded):
    (s,) = run(loaded, "show source S1")
    assert isinstance(s, SourceSheet) and s.title == "Civil birth record (example)"
    assert s.classification == "original" and s.source_type == "civil registration"
    assert s.citations == [{"code": "C1", "locator": "birth record (example)",
                            "text": "Frédéric Specht, born 31 May 1986 in Strasbourg",
                            "mentions": 1, "evidences": 2}]
    assert s.to_data()["result"] == "source"


def test_show_mention(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    (m,) = run(loaded, "show mention M2")
    assert isinstance(m, MentionSheet)
    assert m.citation == {"code": "C2", "locator": "baptism record (example)"}
    assert m.source == {"code": "S2", "title": "Baptism record (example)"}
    assert m.name == "Frédéric Specht" and m.local_names == ["@m_baptism"]
    assert [(e["code"], e["roles"]) for e in m.evidences] == [
        ("E3", ["Child"]), ("E4", ["Holder"]), ("E5", ["Baptized"])]
    assert m.identifications[0]["person"] == "P1"
    assert m.identifications[0]["name"] == "Frédéric Specht"
    assert (m.identifications[0]["status"], m.identifications[0]["confidence"]) == (
        "retained", "probable")
    assert m.to_data()["result"] == "mention"


def test_show_mention_without_name_or_identification(loaded):
    run(loaded, 'from C3:\n    mentions @x\n')
    (m,) = run(loaded, "show mention @x")
    assert m.code == "M4" and m.name is None and m.local_names == ["@x"]
    assert m.citation["code"] == "C3"
    assert m.evidences == [] and m.identifications == []
    # in another session the mention has no local name
    other = Executor(loaded.conn)
    assert run(other, "show mention M4")[0].local_names == []


def test_generated_codes_continue_numbering(loaded):
    (r,) = run(loaded, 'new source "Census 1851"')
    assert r.code == "S4" and r.generated
    (r,) = run(loaded, 'new place "Paris"')
    assert r.code == "L3"


@pytest.mark.parametrize("text, fragment", [
    ('S1 = new source "dup"', "already used by a source"),
    ('X1 = new place "x" in S1', "S1 is a source, expected a place"),
    ("list citations of C1", "C1 is a citation, expected a source"),
    ("list questions of S1", "S1 is a source, expected a person"),
    ("list questions of P9", "unknown code P9"),
    ("list evidences of Q1", "Q1 is a question, expected a citation or source or person"),
    ("show person S1", "S1 is a source, expected a person"),
    ("show person P9", "unknown code P9"),
    ("from P1:\n    mentions @x", "needs a source, citation or question"),
    ("from C1:\n    new citation", "not allowed in 'from C1:'"),
    ("from S1:\n    from C2:\n        mentions @x", "does not belong to source S1"),
    ("from C1:\n    M2:\n        born", "belongs to citation C2, not C1"),
    ("from C1:\n    mentions @x\n    M1:\n        born @x as Judge", "not allowed for Birth"),
    ("M9:\n    born", "unknown code M9"),
    ("from S1:\n    M1:\n        born", "only in a citation block"),
    ("from C1:\n    mentions @x\n    M1:\n        born @x as Foo", "unknown role or link 'Foo'"),
    ("from C1:\n    mentions @x\n    M1:\n        born @x as Witness secondary", "not after a role"),
    ("from C1:\n    M1:\n        born on 1986-02-30", "day 30 out of range"),
    ("from Q2:\n    new conclusion retained possible supported by E6", "already has a retained conclusion (K1)"),
    ("retain conclusion K4", "first write: reject conclusion K1"),
    ("link conclusion K4 replaces K2", "different questions"),
    ("retain conclusion M2", "M2 is a mention, expected a conclusion"),
    ("identify mention M1 as P1 retained possible", None),
    ("new person from M1 proved", "already identified as P1"),
    ("from Q2:\n    new conclusion possible supported by E1 refuted by E1", "both support and refute"),
])
def test_semantic_errors(loaded, text, fragment):
    if fragment is None:
        run(loaded, text)   # updating an existing identification is allowed
        return
    with pytest.raises(DslError) as info:
        run(loaded, text)
    assert fragment in info.value.message


def test_statement_is_atomic_and_script_stops(loaded):
    before = loaded.conn.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
    script = ('S9 = new source "kept"\n'
              "from C1:\n"
              "    M1:\n        E99 = born on 1986-13-01\n"
              'S10 = new source "never run"\n')
    with pytest.raises(DslError) as info:
        run(loaded, script)
    assert info.value.line == 4
    conn = loaded.conn
    assert conn.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] == before
    assert conn.execute("SELECT 1 FROM source WHERE code = 'S9'").fetchone()
    assert not conn.execute("SELECT 1 FROM source WHERE code = 'S10'").fetchone()


def test_dates_are_stored(loaded):
    run(loaded, 'from C3:\n    M3:\n        E20 = born on 0002-01-12 (republican)'
                'written "12 vendémiaire an II"')
    row = loaded.conn.execute(
        "SELECT d.year, d.month, d.day, d.julian_day_min, d.original_text, c.label"
        " FROM genealogical_date d JOIN calendar c USING (id_calendar)"
        " WHERE d.id_evidence = 'E20'").fetchone()
    assert tuple(row)[:3] == (2, 1, 12)
    assert row[4] == "12 vendémiaire an II" and row[5] == "French Republican"
    from genealocli.dates import jdn_gregorian
    assert row[3] == jdn_gregorian(1793, 10, 3)


def test_retain_flow_and_identification_status(loaded):
    run(loaded, "reject conclusion K1\nretain conclusion K4\nlink conclusion K4 replaces K1")
    status = dict(loaded.conn.execute("SELECT code, status FROM conclusion").fetchall())
    assert status["K1"] == "rejected" and status["K4"] == "retained"
    run(loaded, "retain mention M3 as P1")
    st = loaded.conn.execute(
        "SELECT status FROM identification WHERE id_mention = 'M3'").fetchone()[0]
    assert st == "retained"


# ---------------------------------------------------------------- codes given by the application

def test_creation_without_code_and_local_names(ex):
    results = run(ex, 'new source "Acte" classification original:\n'
                      '    new citation locator "n° 1":\n'
                      '        mentions @fred\n'
                      '        @fred:\n            born on 1986-05-31 primary direct\n'
                      '@p = new person from @fred proved\n'
                      'show person @p')
    created = [r for r in results if isinstance(r, Created)]
    assert [(r.kind, r.code, r.name) for r in created] == [
        ("source", "S1", None), ("citation", "C1", None), ("mention", "M1", "@fred"),
        ("evidence", "E1", None), ("person", "P1", "@p"), ("question", "Q1", "@p_name"),
        ("question", "Q2", "@p_birth"), ("question", "Q3", "@p_death"),
        ("question", "Q4", "@p_father"), ("question", "Q5", "@p_mother")]
    assert all(r.generated for r in created)
    assert created[2].to_data()["name"] == "@fred"
    assert isinstance(results[-1], Dossier) and results[-1].code == "P1"
    # the names live as long as the session (the executor)
    (r,) = run(ex, "from C1:\n    @fred:\n        named given \"F\" primary direct")
    assert r.code == "E2"
    assert ex.names == {"@fred": "M1", "@p": "P1", "@p_name": "Q1", "@p_birth": "Q2",
                        "@p_death": "Q3", "@p_father": "Q4", "@p_mother": "Q5"}


def test_local_name_can_open_a_block_and_be_rebound(ex):
    run(ex, '@acte = new source "A"\nfrom @acte:\n    new citation locator "p. 1"')
    assert ex.conn.execute("SELECT code FROM citation").fetchone()[0] == "C1"
    run(ex, '@acte = new source "B"')
    assert ex.names["@acte"] == "S2"


def test_block_of_a_new_question(ex):
    run(ex, 'new source "A":\n    new citation:\n        mentions @m\n'
            '        @m:\n            @e = born\n'
            '@p = new person from @m proved\n'
            'new question Birth "Naissance" about @p:\n'
            '    new conclusion retained proved @p as Child supported by @e')
    # K1: the automatic conclusion of the default Birth question (rule 5 sexies)
    assert [tuple(r) for r in ex.conn.execute("SELECT code, status FROM conclusion"
                                              " ORDER BY code")] == [("K1", "proposed"),
                                                                     ("K2", "retained")]


@pytest.mark.parametrize("text, fragment", [
    ("show person @nobody", "unknown name @nobody"),
])
def test_local_name_errors(ex, text, fragment):
    with pytest.raises(DslError) as e:
        run(ex, text)
    assert fragment in e.value.message


def test_failed_statement_binds_no_name(ex):
    with pytest.raises(DslError):
        run(ex, '@x = new place "P" in L9')
    assert "@x" not in ex.names


def test_mentions_creates_one_mention_per_name(ex):
    results = run(ex, 'new source "Acte de mariage":\n'
                      '    new citation locator "n° 12":\n'
                      '        mentions @jean, @marie @temoin\n'
                      '        @jean:\n            married @marie primary direct\n'
                      'new person from @temoin possible')
    mentions = [(r.code, r.name) for r in results if isinstance(r, Created) and r.kind == "mention"]
    assert mentions == [("M1", "@jean"), ("M2", "@marie"), ("M3", "@temoin")]
    assert ex.names["@temoin"] == "M3"
    assert ex.conn.execute("SELECT COUNT(*) FROM mention WHERE id_citation = 'C1'").fetchone()[0] == 3


def test_mentions_only_in_a_citation_block(ex):
    with pytest.raises(DslError) as e:
        run(ex, 'new source "A":\n    mentions @x')
    assert "only in a citation block" in e.value.message


def test_show_source_gives_its_url(loaded):
    run(loaded, 'S8 = new source "Registre" type "parish register" url "https://archives.example/r?id=1"')
    (s,) = run(loaded, "show source S8")
    assert s.url == "https://archives.example/r?id=1"
    assert s.to_data()["url"] == s.url
    (s,) = run(loaded, "show source S1")
    assert s.url is None


def test_show_citation_gives_the_source_url(ex):
    run(ex, 'new source "Register" url "https://archives.example/r1":\n'
            '    new citation locator "f. 12"\n')
    (c,) = run(ex, "show citation C1")
    assert c.source == {"code": "S1", "title": "Register", "url": "https://archives.example/r1"}
    (c,) = run(ex, 'new source "No url":\n    new citation locator "p. 1"\n') and run(ex, "show citation C2")
    assert c.source["url"] is None


def test_show_sheets_carry_the_chain_of_their_source(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    run(loaded, 'from C3:\n    mentions @x\n')
    chain = {"source": {"code": "S3", "title": "Family bible (example)"},
             "citations": [{"code": "C3", "locator": None, "mentions": [
                 {"code": "M3", "name": None, "sex": None, "persons": [
                     {"code": "P1", "name": "Frédéric Specht", "status": "proposed",
                      "confidence": "possible"}]},
                 {"code": "M4", "name": None, "sex": None, "persons": []}]}]}
    for code in ("S3", "C3", "M3"):
        kind = {"S": "source", "C": "citation", "M": "mention"}[code[0]]
        (sheet,) = run(loaded, f"show {kind} {code}")
        assert sheet.chain == chain and sheet.to_data()["chain"] == chain


def test_show_person_gives_the_family(ex):
    run(ex, (EXAMPLES / "e_famille.gen").read_text(encoding="utf-8"))
    (d,) = run(ex, "show person P1")
    f = d.family
    # the parents: relationship evidences of the baptism, concluded
    # automatically (proposed, probable) once the mentions have their persons
    assert [(p["role"], p["code"], p["conclusions"], p["evidence"], p["status"])
            for p in f["parents"]] == [("Father", "P2", ["K2"], ["E2"], "proposed"),
                                       ("Mother", "P3", ["K4"], ["E3"], "proposed")]
    first, second = f["unions"]
    assert first["spouse"]["code"] == "P4" and first["spouse"]["role"] == "Wife"
    assert first["spouse"]["death"] == {"type": "Burial", "date": "14/02/1785",
                                      "place": "Ittenheim", "conclusion": "K22"}
    assert first["marriage"]["code"] == "K9" and first["marriage"]["date"] == "17/11/1778"
    assert [c["code"] for c in first["children"]] == ["P5", "P6", "P7"]
    assert first["children"][0]["birth"]["date"] == "02/09/1779"
    assert second["spouse"]["code"] == "P8"
    proposed = second["children"][1]
    assert proposed["code"] == "P10" and proposed["status"] == "proposed"
    assert proposed["confidence"] == "probable"
    assert d.to_data()["family"] == f
    run(ex, "retain conclusion K30")
    (d,) = run(ex, "show person P1")
    assert d.family["unions"][1]["children"][1]["status"] == "retained"


def test_family_of_a_parent_without_marriage_and_of_a_child(ex):
    run(ex, (EXAMPLES / "e_famille.gen").read_text(encoding="utf-8"))
    (michel,) = run(ex, "show person P2")
    (u,) = michel.family["unions"]
    assert michel.family["parents"] == []
    assert u["marriage"] is None and u["spouse"]["code"] == "P3"
    assert [c["code"] for c in u["children"]] == ["P1"]
    (child,) = run(ex, "show person P5")
    assert [p["code"] for p in child.family["parents"]] == ["P1", "P4"]
    assert child.family["unions"] == []


def test_rejected_conclusions_give_no_family_link(ex):
    run(ex, (EXAMPLES / "e_famille.gen").read_text(encoding="utf-8"))
    run(ex, "reject conclusion K24")
    (d,) = run(ex, "show person P1")
    second = d.family["unions"][1]
    # the conclusion is rejected, the evidence still states the marriage
    assert second["marriage"]["from"] == "evidence" and second["marriage"]["status"] is None
    assert [c["code"] for c in second["children"]] == ["P9", "P10", "P11"]


def test_family_links_read_in_evidence_without_conclusion(ex):
    run(ex, (EXAMPLES / "e_famille.gen").read_text(encoding="utf-8"))
    # the automatic conclusions of Thérèse's parents are rejected: the links
    # rest on the evidences of relationship only
    run(ex, "reject conclusion K34\nreject conclusion K35")
    (therese,) = run(ex, "show person P11")
    assert [(p["role"], p["code"], p["conclusions"], p["evidence"], p["status"])
            for p in therese.family["parents"]] == [
        ("Father", "P1", [], ["E33"], None), ("Mother", "P8", [], ["E34"], None)]
    (jean,) = run(ex, "show person P1")
    last = jean.family["unions"][1]["children"][-1]
    assert (last["code"], last["conclusions"], last["evidence"]) == ("P11", [], ["E33"])
    # a link also concluded lists its evidence, its status comes from the conclusions
    first = jean.family["unions"][0]["children"][0]
    assert first["conclusions"] == ["K11"] and first["evidence"] == ["E10"]
    assert first["status"] == "proposed"
    # a rejected identification links no person: the mention, with no person
    # left, stands for itself
    run(ex, "identify mention M25 as P1 rejected possible")
    (therese,) = run(ex, "show person P11")
    assert [(p["code"], p.get("mention")) for p in therese.family["parents"]] == \
        [("M25", True), ("P8", None)]

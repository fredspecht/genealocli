"""Semantic layer: running the grammar examples against SQLite, and rule errors."""

import re
from pathlib import Path

import pytest

from genealocli.database import connect
from genealocli.executor import DslError, Executor
from genealocli.fr import fr
from genealocli.render import plain, render
from genealocli.results import CitationSheet, Created, Dossier, MentionSheet, SourceSheet, Table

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
    @e_dad = evidence Birth primary direct
        @m_dad as Father
@dad = person from @m_dad probable "Father named in the birth record."
identify M2 as @dad rejected improbable "Not the father."
""")
    (of_dad,) = run(loaded, "list evidences of @dad")
    assert [(r[0], r[-1]) for r in of_dad.rows] == [("E7", "père")]


def test_list_questions_of_a_person(loaded):
    run(loaded, """from C1:
    mentions @m_dad
    @e_dad = evidence Birth primary direct
        @m_dad as Father
@dad = person from @m_dad probable "Father named in the birth record."
question Birth "Birth of the father" about @dad
from Q1:
    conclude proposed possible
        P1 as Child, @dad as Father
        supported by @e_dad""")
    all_q, of_p1, of_dad = run(loaded, "list questions\nlist questions of P1\nlist questions of @dad")
    assert all_q.columns == ["code", "type", "libellé", "conclusions", "retenue"]
    assert [r[0] for r in all_q.rows] == ["Q1", "Q2", "Q3", "Q4"]
    assert all_q.rows[0] == ("Q1", "Naissance", "Birth of Frédéric Specht", 3, "K1")
    assert all_q.rows[3] == ("Q4", "Naissance", "Birth of the father", 0, None)
    assert of_p1.title == "Questions de P1"
    # by priority of the fact type: Name (Q2), Birth (Q1), Baptism (Q3)
    assert [r[0] for r in of_p1.rows] == ["Q2", "Q1", "Q3"]
    # Q4 is about the father; Q1 makes him a participant (as Father).
    assert of_dad.title == "Questions de P2"
    assert [r[0] for r in of_dad.rows] == ["Q1", "Q4"]   # same type: creation order
    # Same definition as the Questions section of show.
    dossier = run(loaded, "show P2")[0]
    assert [q["code"] for q in dossier.questions] == ["Q1", "Q4"]


def test_show_person(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    (d,) = run(loaded, "show P1")
    assert isinstance(d, Dossier)
    assert d.name == "Frédéric Specht"
    assert [i["mention"] for i in d.identifications] == ["M1", "M2", "M3"]
    assert [q["code"] for q in d.questions][:3] == ["Q2", "Q1", "Q3"]
    q1 = d.questions[1]
    assert q1["code"] == "Q1"
    k1, k4 = q1["conclusions"]
    assert k1["status"] == "rejected" and k4["status"] == "retained"
    assert k4["links"][0]["type"] == "replaces" and k4["links"][0]["target"] == "K1"
    assert [e["code"] for e in k1["evidence"]] == ["E1", "E3"]
    assert k1["place"]["label"] == "Strasbourg"
    text = plain(render(d))
    assert text.startswith("P1  Frédéric Specht\n") and "remplace K1" in text
    assert "Names" not in text
    # question titles give the fact type only; status and confidence end the conclusion title
    assert "\n    Q1  Naissance\n" in text and "Birth of" not in text
    assert "\n      K1  31/05/1986, Strasbourg (L1)  [écartée, " in text
    assert "soutenue par E1 (Naissance, primaire, directe" in text
    assert "participants : P1 comme enfant" in text
    assert d.to_data()["result"] == "person"


def test_show_identifications_give_locator_and_source_title(loaded):
    text = plain(render(run(loaded, "show P1")[0]))
    assert "M1  birth record (example), Civil birth record (example)  [retenue, prouvée]" in text
    # a citation without locator is shown by its code
    run(loaded, 'from S1:\n    citation:\n        mentions @m\n'
                '        evidence Birth primary direct @m as Child\n'
                'identify @m as P1 proposed possible "test"')
    text = plain(render(run(loaded, "show P1")[0]))
    assert re.search(r"\n    M\d+  C\d+, Civil birth record \(example\)  \[proposée, possible\]\n", text)


def test_questions_of_a_person_are_sorted_by_fact_type(loaded):
    run(loaded, 'question Occupation "Occupation" about P1\n'
                'question Burial "Burial" about P1\n'
                'question Death "Death" about P1\n'
                'question Marriage "Marriage" about P1\n'
                'question Residence "Residence" about P1')
    expected = ["Nom", "Naissance", "Baptême", "Mariage", "Décès", "Inhumation",
                "Profession", "Résidence"]   # other types last, in creation order
    (d,) = run(loaded, "show P1")
    assert [fr(q["fact_type"]) for q in d.questions] == expected
    (t,) = run(loaded, "list questions of P1")
    assert [r[1] for r in t.rows] == expected
    (t,) = run(loaded, "list questions")   # without a person: creation order
    assert [r[0] for r in t.rows] == sorted((r[0] for r in t.rows), key=lambda c: int(c[1:]))


def test_show_citation(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    (c,) = run(loaded, "show C1")
    assert isinstance(c, CitationSheet) and c.source["code"] == "S1"
    assert [m["code"] for m in c.mentions] == ["M1"]
    assert c.mentions[0]["name"] == "Frédéric Specht"
    assert c.mentions[0]["identifications"][0]["person"] == "P1"
    e1 = c.evidences[0]
    assert e1["code"] == "E1" and e1["date"] == "31/05/1986" and e1["written"] == "31 May 1986"
    assert e1["roles"] == [{"mention": "M1", "role": "Child"}]
    assert [k["code"] for k in e1["conclusions"]][:1] == ["K1"]
    text = plain(render(c))
    assert text.startswith("C1  ")
    assert "M1  Frédéric Specht  identifiée à P1 [retenue, prouvée]" in text
    assert 'E1  Naissance  31/05/1986 (« 31 May 1986 »), Strasbourg  (primaire, directe)' in text
    assert "soutient K1 (Q1 Naissance)" in text and "rôles : M1 comme enfant" in text
    assert c.to_data()["result"] == "citation"


def test_show_source(loaded):
    (s,) = run(loaded, "show S1")
    assert isinstance(s, SourceSheet) and s.title == "Civil birth record (example)"
    assert s.classification == "original" and s.source_type == "civil registration"
    assert s.citations == [{"code": "C1", "locator": "birth record (example)",
                            "text": "Frédéric Specht, born 31 May 1986 in Strasbourg",
                            "mentions": 1, "evidences": 2}]
    assert s.persons == [{"code": "P1", "name": "Frédéric Specht", "via": [
        {"mention": "M1", "citation": "C1", "status": "retained", "confidence": "proved"}]}]
    text = plain(render(s))
    assert text.startswith("S1  Civil birth record (example)\n")
    assert "type civil registration · classification originale" in text
    assert "C1  birth record (example)  (1 mention, 2 preuves)" in text
    assert "P1  Frédéric Specht  par M1 (C1) [retenue, prouvée]" in text
    assert s.to_data()["result"] == "source"


def test_show_mention(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    (m,) = run(loaded, "show M2")
    assert isinstance(m, MentionSheet)
    assert m.citation == {"code": "C2", "locator": "baptism record (example)"}
    assert m.source == {"code": "S2", "title": "Baptism record (example)"}
    assert m.name == "Frédéric Specht" and m.local_names == ["@m_baptism"]
    assert [(e["code"], e["roles"]) for e in m.evidences] == [
        ("E3", ["Child"]), ("E4", ["Holder"]), ("E5", ["Baptized person"])]
    assert m.identifications[0]["person"] == "P1"
    assert m.identifications[0]["name"] == "Frédéric Specht"
    text = plain(render(m))
    assert text.startswith("M2  Frédéric Specht  nom local @m_baptism\n")
    assert "  Citation C2  baptism record (example)\n" in text
    assert "  Source S2  Baptism record (example)\n" in text
    assert "E5  Baptême  20/10/1986, Ittenheim  comme baptisé  (primaire, directe)" in text
    assert "P1  Frédéric Specht  [retenue, probable]" in text
    assert m.to_data()["result"] == "mention"


def test_show_mention_without_name_or_identification(loaded):
    run(loaded, 'from C3:\n    mentions @x\n')
    (m,) = run(loaded, "show @x")
    assert m.code == "M4" and m.name is None and m.local_names == ["@x"]
    text = plain(render(m))
    assert text.startswith("M4  (sans nom)  nom local @x\n")
    assert "  Citation C3\n" in text
    assert "Preuves\n    (aucune)" in text and "(non identifiée)" in text
    # in another session the mention has no local name
    other = Executor(loaded.conn)
    assert run(other, "show M4")[0].local_names == []


def test_generated_codes_continue_numbering(loaded):
    (r,) = run(loaded, 'source "Census 1851"')
    assert r.code == "S4" and r.generated
    (r,) = run(loaded, 'place "Paris"')
    assert r.code == "L3"


@pytest.mark.parametrize("text, fragment", [
    ('S1 = source "dup"', "already used by a source"),
    ('X1 = place "x" in S1', "S1 is a source, expected a place"),
    ("list citations of C1", "C1 is a citation, expected a source"),
    ("list questions of S1", "S1 is a source, expected a person"),
    ("list questions of P9", "unknown code P9"),
    ("list evidences of Q1", "Q1 is a question, expected a citation or source or person"),
    ("show L1", "not yet supported"),
    ("show P9", "unknown code P9"),
    ("from P1:\n    mentions @x", "needs a source, citation or question"),
    ("from C1:\n    citation", "not allowed in 'from C1:'"),
    ("from S1:\n    from C2:\n        mentions @x", "does not belong to source S1"),
    ("from C1:\n    evidence Birth M2 as Child", "belongs to citation C2, not C1"),
    ("from C1:\n    evidence Birthday M1 as Child", "unknown fact type 'Birthday'"),
    ("from C1:\n    evidence Birth M1 as Cousin", "unknown role 'Cousin'"),
    ("from C1:\n    evidence Birth M1 as Child on 1986-02-30", "day 30 out of range"),
    ("from Q1:\n    conclude retained possible supported by E6", "already has a retained conclusion (K1)"),
    ("retain K4", "first write: reject K1"),
    ("link K4 replaces K2", "different questions"),
    ("retain M2", "as PERSON"),
    ("identify M1 as P1 retained possible", None),
    ("person from M1 proved", "already identified as P1"),
    ("from Q1:\n    conclude possible supported by E1 refuted by E1", "both support and refute"),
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
    script = ('S9 = source "kept"\n'
              "from C1:\n"
              "    E99 = evidence Birth M1 as Child on 1986-13-01\n"
              'S10 = source "never run"\n')
    with pytest.raises(DslError) as info:
        run(loaded, script)
    assert info.value.line == 3
    conn = loaded.conn
    assert conn.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] == before
    assert conn.execute("SELECT 1 FROM source WHERE code = 'S9'").fetchone()
    assert not conn.execute("SELECT 1 FROM source WHERE code = 'S10'").fetchone()


def test_dates_are_stored(loaded):
    run(loaded, 'from C3:\n    E20 = evidence Birth M3 as Child on 0002-01-12 (republican) '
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
    run(loaded, "reject K1\nretain K4\nlink K4 replaces K1")
    status = dict(loaded.conn.execute("SELECT code, status FROM conclusion").fetchall())
    assert status["K1"] == "rejected" and status["K4"] == "retained"
    run(loaded, "retain M3 as P1")
    st = loaded.conn.execute(
        "SELECT status FROM identification WHERE id_mention = 'M3'").fetchone()[0]
    assert st == "retained"


# ---------------------------------------------------------------- codes given by the application

def test_creation_without_code_and_local_names(ex):
    results = run(ex, 'source "Acte" classification original:\n'
                      '    citation locator "n° 1":\n'
                      '        mentions @fred\n'
                      '        evidence Birth primary direct @fred as Child, on 1986-05-31\n'
                      '@p = person from @fred proved\n'
                      'show @p')
    created = [r for r in results if isinstance(r, Created)]
    assert [(r.kind, r.code, r.name) for r in created] == [
        ("source", "S1", None), ("citation", "C1", None), ("mention", "M1", "@fred"),
        ("evidence", "E1", None), ("person", "P1", "@p")]
    assert all(r.generated for r in created)
    assert "created mention M1 (@fred)" in plain(render(created[2]))
    assert isinstance(results[-1], Dossier) and results[-1].code == "P1"
    # the names live as long as the session (the executor)
    (r,) = run(ex, "from C1:\n    evidence Name primary direct @fred as Holder, given \"F\"")
    assert r.code == "E2"
    assert ex.names == {"@fred": "M1", "@p": "P1"}


def test_local_name_can_open_a_block_and_be_rebound(ex):
    run(ex, '@acte = source "A"\nfrom @acte:\n    citation locator "p. 1"')
    assert ex.conn.execute("SELECT code FROM citation").fetchone()[0] == "C1"
    run(ex, '@acte = source "B"')
    assert ex.names["@acte"] == "S2"


def test_block_of_a_new_question(ex):
    run(ex, 'source "A":\n    citation:\n        mentions @m\n'
            '        @e = evidence Birth @m as Child\n'
            '@p = person from @m proved\n'
            'question Birth "Naissance" about @p:\n'
            '    conclude retained proved @p as Child supported by @e')
    assert tuple(ex.conn.execute("SELECT code, status FROM conclusion").fetchone()) == ("K1", "retained")


@pytest.mark.parametrize("text, fragment", [
    ("show @nobody", "unknown name @nobody"),
])
def test_local_name_errors(ex, text, fragment):
    with pytest.raises(DslError) as e:
        run(ex, text)
    assert fragment in e.value.message


def test_failed_statement_binds_no_name(ex):
    with pytest.raises(DslError):
        run(ex, '@x = place "P" in L9')
    assert "@x" not in ex.names


def test_mentions_creates_one_mention_per_name(ex):
    results = run(ex, 'source "Acte de mariage":\n'
                      '    citation locator "n° 12":\n'
                      '        mentions @jean, @marie @temoin\n'
                      '        evidence Marriage primary direct @jean as Husband, @marie as Wife\n'
                      'person from @temoin possible')
    mentions = [(r.code, r.name) for r in results if isinstance(r, Created) and r.kind == "mention"]
    assert mentions == [("M1", "@jean"), ("M2", "@marie"), ("M3", "@temoin")]
    assert ex.names["@temoin"] == "M3"
    assert ex.conn.execute("SELECT COUNT(*) FROM mention WHERE id_citation = 'C1'").fetchone()[0] == 3


def test_mentions_only_in_a_citation_block(ex):
    with pytest.raises(DslError) as e:
        run(ex, 'source "A":\n    mentions @x')
    assert "only in a citation block" in e.value.message


def test_show_source_url_is_a_consulter_link(loaded):
    from genealocli.render import ESCAPE, without_links
    run(loaded, 'S8 = source "Registre" type "parish register" url "https://archives.example/r?id=1\x1b"')
    (s,) = run(loaded, "show S8")
    frags = render(s)
    assert ("class:link", "Consulter") in frags
    escapes = [t for st, t in frags if st == ESCAPE]
    assert escapes == ["\x1b]8;;https://archives.example/r?id=1\x1b\\", "\x1b]8;;\x1b\\"]
    text = plain(frags)
    assert "type parish register · https://archives.example/r?id=1\n" in text
    assert "Consulter" not in text and "Consulter" not in plain(without_links(frags))


def test_show_source_without_url_has_no_link(loaded):
    (s,) = run(loaded, "show S1")
    assert not any(st == "class:link" for st, _ in render(s))


def test_show_citation_gives_the_source_url(ex):
    run(ex, 'source "Register" url "https://archives.example/r1":\n'
            '    citation locator "f. 12"\n')
    (c,) = run(ex, "show C1")
    assert c.source == {"code": "S1", "title": "Register", "url": "https://archives.example/r1"}
    (c,) = run(ex, 'source "No url":\n    citation locator "p. 1"\n') and run(ex, "show C2")
    assert c.source["url"] is None


def test_show_sheets_carry_the_chain_of_their_source(loaded):
    run(loaded, (EXAMPLES / "b_revision.gen").read_text(encoding="utf-8"))
    run(loaded, 'from C3:\n    mentions @x\n')
    chain = {"source": {"code": "S3", "title": "Family bible (example)"},
             "citations": [{"code": "C3", "locator": None, "mentions": [
                 {"code": "M3", "name": None, "persons": [
                     {"code": "P1", "name": "Frédéric Specht", "status": "proposed",
                      "confidence": "possible"}]},
                 {"code": "M4", "name": None, "persons": []}]}]}
    for code in ("S3", "C3", "M3"):
        (sheet,) = run(loaded, f"show {code}")
        assert sheet.chain == chain and sheet.to_data()["chain"] == chain

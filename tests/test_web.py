"""Web console: JSON API over the existing parser and executor."""

import json
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from genealocli.database import connect
from genealocli.web.server import Console, highlight_tokens, is_complete, make_server

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def console(tmp_path):
    conn = connect(":memory:", check_same_thread=False)
    c = Console(conn, ":memory:", history_file=tmp_path / "history")
    c.run((EXAMPLES / "a_frederic_specht.gen").read_text(encoding="utf-8"), remember=False)
    return c


def test_highlight_round_trip_and_classes():
    text = 'from S1:\n    K1 = new conclusion retained proved\n        P1 as Child, on 1986-05-31 "x"\n'
    tokens = highlight_tokens(text)
    assert "".join(t for _, t in tokens) == text
    classes = {t.strip(): c for c, t in tokens if t.strip()}
    assert classes["from"] == "keyword" and classes["S1"] == "code"
    assert classes["retained"] == "status" and classes["proved"] == "confidence"
    assert classes["1986-05-31"] == "date" and classes['"x"'] == "string"


def test_is_complete_matches_terminal():
    assert is_complete("list sources")
    assert not is_complete("from S1:\n    new citation")
    assert is_complete("from S1:\n    new citation\n")


def test_run_query_and_codes(console):
    res = console.run("list citations of S1")
    table = res["results"][0]
    assert table["result"] == "table" and table["columns"] == ["code", "source", "référence", "texte"]
    assert table["rows"][0]["code"] == "C1"
    assert res["codes"]["P1"] == "person" and res["codes"]["S1"] == "source"


def test_run_questions_of_person(console):
    table = console.run("list questions of P1")["results"][0]
    assert table["title"] == "Questions de P1"
    assert table["columns"] == ["code", "type", "libellé", "conclusions", "retenue"]
    assert table["rows"][0]["code"] == "Q1" and table["rows"][0]["retenue"] == "K2"   # Name first


def test_run_evidences_of_citation(console):
    table = console.run("list evidences of C1")["results"][0]
    assert table["title"] == "Preuves de C1"
    assert table["rows"][0]["code"] == "E1" and table["rows"][0]["date"] == "31/05/1986"
    assert table["rows"][0]["citation"] == "C1"


def test_run_person(console):
    person = console.run("see person P1")["results"][0]
    assert person["result"] == "person" and person["name"] == "Frédéric Specht"


def test_run_citation(console):
    sheet = console.run("see citation C1")["results"][0]
    assert sheet["result"] == "citation" and sheet["source"]["code"] == "S1"
    assert sheet["evidences"][0]["conclusions"][0]["stance"] == "supports"


def test_run_evidence(console):
    sheet = console.run("see evidence E1")["results"][0]
    assert sheet["result"] == "evidence" and sheet["citation"]["code"] == "C1"
    assert sheet["source"]["code"] == "S1" and sheet["chain"]["source"]["code"] == "S1"
    current = next(c for c in sheet["chain"]["citations"] if c["code"] == "C1")
    assert "E1" in [e["code"] for e in current["evidences"]]


def test_meta_gives_the_french_labels(console):
    labels = console.meta()["labels"]
    assert labels["retained"] == "retenue" and labels["Birth"] == "Naissance"


def test_run_source(console):
    sheet = console.run("see source S1")["results"][0]
    mention = console.run("see mention M1")["results"][0]
    assert mention["result"] == "mention" and mention["citation"]["code"] == "C1"
    assert sheet["result"] == "source" and sheet["citations"][0]["code"] == "C1"
    assert "persons" not in sheet


def test_errors_keep_results_before(console):
    res = console.run('S9 = new source "A"\nsee person S9')
    assert res["results"][0] == {"result": "created", "kind": "source", "code": "S9",
                                 "line": 1, "generated": False, "name": None}
    assert res["error"]["kind"] == "semantic" and res["error"]["line"] == 2
    syntax = console.run("list place")["error"]
    assert syntax["kind"] == "syntax" and syntax["column"] == 6


def test_commands(console, tmp_path):
    assert console.run(".help")["results"][0]["result"] == "help"
    assert console.run(".clear")["client"] == "clear"
    script = tmp_path / "q.gen"
    script.write_text("list places\n", encoding="utf-8")
    res = console.run(f".load {script}")
    assert res["results"][0]["title"] == "Lieux" and res["loaded"]["path"] == str(script)
    assert "cannot read" in console.run(".load /nonexistent.gen")["error"]["message"]
    assert "unknown command" in console.run(".nope")["error"]["message"]


def test_history_is_shared_file(console):
    console.run("list sources")
    console.run("from S1:\n    new citation locator \"p\"\n")
    assert console.history()[-2:] == ["list sources", 'from S1:\n    new citation locator "p"']


def test_complete(console):
    res = console.complete("see person P", 12)
    assert res["start"] == 11
    assert res["items"] == [{"text": "P1", "kind": "person", "meta": "personne",
                            "name": "Frédéric Specht"}]
    assert res["items"] == [{"text": "P1", "kind": "person", "meta": "personne",
                            "name": "Frédéric Specht"}]
    assert [i["text"] for i in console.complete("see ", 4)["items"]] == [
        "citation", "evidence", "hypothesis", "mention", "note", "person", "question", "search",
        "source"]
    assert [i["text"] for i in console.complete("see question ", 13)["items"]] == [
        "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "@fred_name", "@fred_birth", "@fred_death",
        "@fred_father", "@fred_mother"]
    assert console.complete("help ci", 7)["items"] == []


@pytest.fixture
def server(console):
    srv = make_server(console, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def _post(url, data, ctype="application/json", host=None):
    req = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": ctype})
    if host:
        req.add_header("Host", host)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_http(server):
    with urllib.request.urlopen(server + "/") as r:
        assert b"genealocli" in r.read()
    with urllib.request.urlopen(server + "/app.js") as r:
        assert r.headers["Content-Type"].startswith("text/javascript")
    meta = json.loads(urllib.request.urlopen(server + "/api/meta").read())
    assert meta["codes"]["S1"] == "source"
    assert _post(server + "/api/run", {"text": "list sources"})["results"][0]["title"] == "Sources"
    assert _post(server + "/api/complete", {"text": "li", "pos": 2})["items"][0]["text"] == "link"


def test_http_serif_style(server):
    """The serif style (button Aa) and the fonts it embeds are served."""
    with urllib.request.urlopen(server + "/") as r:
        page = r.read()
    assert b'href="serif.css"' in page and b'id="style-toggle"' in page
    with urllib.request.urlopen(server + "/serif.css") as r:
        css = r.read().decode("utf-8")
    assert "html.serif" in css
    for font in re.findall(r"url\(([^)]+\.woff2)\)", css):
        with urllib.request.urlopen(server + "/" + font) as r:
            assert r.headers["Content-Type"] == "font/woff2" and r.read()


def test_http_refuses_foreign_requests(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        _post(server + "/api/run", {"text": "list sources"}, ctype="text/plain")
    assert exc.value.code == 415
    with pytest.raises(urllib.error.HTTPError) as exc:
        _post(server + "/api/run", {"text": "list sources"}, host="evil.example:8765")
    assert exc.value.code == 403
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(server + "/../pyproject.toml")
    assert exc.value.code == 404


def test_show_source_without_citations(server):
    """see source S of a source without citations: the chain holds no citation and
    the console shows a message instead of a tree reduced to the source."""
    _post(server + "/api/run", {"text": 'new source "Registre vide"'})
    res = _post(server + "/api/run", {"text": "see source S3"})["results"][0]
    assert res["chain"] == {"source": {"code": "S3", "title": "Registre vide"}, "citations": []}
    with urllib.request.urlopen(server + "/app.js") as r:
        js = r.read().decode("utf-8")
    assert "Aucune citation liée à cette source." in js
    assert "!chain.citations.length" in js


def test_person_sheet_v2_client(server):
    """see person P (web): family names clickable as one pill, mentions as a table
    (mention first), questions read question → conclusion ← evidences with one
    conclusion (retained, else the first proposed) and evidences by stance."""
    with urllib.request.urlopen(server + "/app.js") as r:
        js = r.read().decode("utf-8")
    assert "function famLink(code, name)" in js and "const mentionLink" in js
    assert '["mention", "rôle", "preuve", "citation", "évaluation", "justification"]' in js
    assert "function statusSign(status)" in js and "st-icon" not in js
    assert 'const ORDER = { retained: 0, proposed: 1, rejected: 2 };' in js
    assert "OTHER_STATUS" not in js
    assert "pqArrow" not in js  # plus de flèches : colonne preuves (soutenue par, réfutée par, autres)

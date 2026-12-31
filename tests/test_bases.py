"""Several bases: ls bases, use, new base, and one base per request."""

import json
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from genealocli import cli
from genealocli.assist import complete, complete_base
from genealocli.bases import Memory, base_command
from genealocli.help import help_for
from genealocli.web.server import Bases, highlight_tokens, make_server


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "bases").mkdir()
    return tmp_path / "bases"


@pytest.fixture
def bases(folder, tmp_path):
    b = Bases.start(str(folder / "specht.db"), Memory(tmp_path / "home"))
    assert b.run("", "new base muller-roth")["base"] == "muller-roth"
    b.run("", "use specht")
    return b


def names(bases):
    return [b["name"] for b in bases.list()]


def test_base_command():
    assert base_command(" LS  bases ") == ("ls", "")
    assert base_command("use muller-roth") == ("use", "muller-roth")
    assert base_command('new base "Muller Roth"') == ("new", "Muller Roth")
    assert base_command("use") == ("use", "") and base_command("new base") == ("new", "")
    for text in ("ls sources", "new source", "user x", "use a\nls sources", "new based"):
        assert base_command(text) is None


def test_ls_bases_lists_the_genealogy_bases_of_the_folder(bases, folder):
    (folder / "notes.db").write_text("not a base")
    sqlite3.connect(folder / "vide.db").close()
    other = sqlite3.connect(folder / "autre.db")
    other.execute("CREATE TABLE t (x)")
    other.commit()
    other.close()
    bases.run("specht", "new person")
    res = bases.run("specht", "ls bases")["results"][0]
    assert res["current"] == "specht"
    assert [(b["name"], b["persons"], b["modified"]) for b in res["items"]] == [
        ("muller-roth", 0, "aujourd'hui"), ("specht", 1, "aujourd'hui")]
    for name in ("notes", "vide", "autre"):
        assert "n'est pas une base" in bases.run("", f"use {name}")["error"]["message"]


def test_each_base_has_its_objects_names_undo_and_history(bases):
    bases.run("specht", "@a = new person")
    bases.run("muller-roth", '@a = new repository "Mairie"')
    assert bases.get("specht").executor.names["@a"] == "P1"
    assert bases.get("muller-roth").executor.names["@a"] == "D1"
    bases.run("muller-roth", "undo")
    assert "P1" in bases.get("specht").codes() and bases.get("muller-roth").codes() == {}
    assert "@a = new person" in bases.get("specht").history()
    assert "@a = new person" not in bases.get("muller-roth").history()


def test_requests_name_their_base_whatever_the_last_used(bases):
    bases.run("", "use muller-roth")
    bases.run("specht", "new person")          # another browser tab
    assert "P1" in bases.get("specht").codes() and not bases.get("muller-roth").codes()


def test_use_errors_and_case(bases, folder):
    assert bases.run("", "use MULLER-roth")["base"] == "muller-roth"
    assert "aucune base « x »" in bases.run("", "use x")["error"]["message"]
    assert not (folder / "x.db").exists()
    assert "donnez le nom" in bases.run("", "use")["error"]["message"]


@pytest.mark.parametrize("name", ["../x", "a/b", ".x", "a\\b", "C:x", "x.", '"'])
def test_new_base_refuses_unsafe_names(bases, name):
    assert "se compose de" in bases.run("", f"new base {name}")["error"]["message"]


def test_new_base_never_replaces_a_file(bases, folder):
    (folder / "Notes.db").write_text("mine")
    for name in ("specht", "SPECHT", "specht.db", "notes"):
        assert "existe déjà" in bases.run("", f"new base {name}")["error"]["message"]
    assert (folder / "Notes.db").read_text() == "mine"
    assert bases.run("", "new base Généalogie de l est")["base"] == "Généalogie de l est"


def test_a_removed_base_is_not_created_again(bases, folder):
    (folder / "muller-roth.db").unlink()
    assert "aucune base" in bases.run("muller-roth", "new person")["error"]["message"]
    assert not (folder / "muller-roth.db").exists() and names(bases) == ["specht"]


def test_scripts_refuse_the_commands_on_bases(bases, folder):
    script = folder / "s.gen"
    for text in ("use muller-roth", "new base x", "ls bases"):
        script.write_text(text)
        assert bases.run("specht", f".load {script}")["error"]
        assert bases.run("specht", text, script=True)["error"]
    assert bases.current == "specht" and not (folder / "x.db").exists()


def test_memory_base_beside_the_others(folder, monkeypatch, tmp_path):
    Bases.start(str(folder / "a.db"), Memory(None))
    monkeypatch.chdir(folder)
    b = Bases.start(":memory:", Memory(tmp_path / "home"))
    assert names(b) == [":memory:", "a"]
    assert b.run("", "use a")["base"] == "a" and b.run("", "use :memory:")["base"] == ":memory:"


def test_start_opens_the_last_base_used(folder, tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(cli, "HOME", tmp_path / "home")
    monkeypatch.setattr(cli, "OLD_HISTORY", tmp_path / "old")
    monkeypatch.setattr("genealocli.web.server.serve", lambda b, **_: started.append(b))
    monkeypatch.chdir(folder)
    (tmp_path / "old").write_text("\n# d\n+ls sources\n")

    assert cli.main([]) == 0
    assert started[-1].current == "genealogy"                       # nothing used yet
    assert started[-1].get().history() == ["ls sources"]            # keeps the common history
    started[-1].run("", "new base essais")
    assert started[-1].get().history() == []
    cli.main([])
    assert started[-1].current == "essais"
    cli.main(["--db", "genealogy.db"])
    assert started[-1].current == "genealogy" and "ls sources" in started[-1].get().history()
    (folder / "genealogy.db").unlink()
    cli.main([])                                                    # the last one is gone
    assert started[-1].current == "genealogy" and started[-1].get().codes() == {}


def test_complete(bases):
    offered = complete_base("use mul", 7, bases.list)
    assert offered["search"] and [i["command"] for i in offered["items"]] == ['use "muller-roth"']
    assert len(complete_base("use ", 4, bases.list)["items"]) == 2
    assert complete_base("ls sources", 10, bases.list) is None
    conn = bases.get().conn
    assert "use" in [i["text"] for i in complete("us", 2, conn)["items"]]
    assert "bases" in [i["text"] for i in complete("ls ba", 5, conn)["items"]]
    assert "base" in [i["text"] for i in complete("new ba", 6, conn)["items"]]


def test_highlight_and_help():
    for text in ("use", "ls bases", "new base"):
        assert {c for c, t in highlight_tokens(text) if t.strip()} == {"keyword"}
    assert highlight_tokens("use muller-roth")[0] == ["keyword", "use"]
    for query in ("help use", "help bases", "help base", "help new base"):
        assert help_for(query).topic.name == "bases", query


def test_http_requests_carry_their_base(bases):
    srv = make_server(bases, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"

    def get(path):
        return json.loads(urllib.request.urlopen(url + path).read())

    try:
        req = urllib.request.Request(url + "/api/run", json.dumps(
            {"text": "new person", "base": "muller-roth"}).encode(), {"Content-Type": "application/json"})
        urllib.request.urlopen(req).read()
        assert "P1" in get("/api/meta?base=muller-roth")["codes"]
        meta = get("/api/meta?base=specht")
        assert meta["codes"] == {} and meta["db"] == "specht" and meta["path"].endswith("specht.db")
        with pytest.raises(urllib.error.HTTPError) as exc:
            get("/api/meta?base=" + urllib.parse.quote("../x"))
        assert exc.value.code == 404
    finally:
        srv.shutdown()
        srv.server_close()

"""Relatives read in the evidences that no person stands for yet: shown in the
family of `show P` and offered under a new person in the web console."""

from genealocli.database import connect
from genealocli.executor import Executor
from genealocli.queries import linked_mentions, person_family
from genealocli.web.server import Console

BASE = """\
new source "Register":
    new citation locator "baptism Marie":
        mentions @b_marie, @b_pierre, @b_anne
        @b_marie:
            named given "Marie", family "Muller" primary direct
        @b_pierre:
            named given "Pierre", family "Muller" primary direct
        @b_marie:
            baptized primary direct
                @b_pierre as Father, @b_anne as Mother
    new citation locator "death Pierre":
        mentions @d_pierre, @d_jean, @d_louis
        @d_jean:
            named given "Jean", family "Muller" primary direct
        @d_pierre:
            died primary direct
                @d_jean as Son of @d_pierre, @d_louis as Brother of @d_pierre
"""
# Codes: C1 M1 Marie, M2 Pierre, M3 Anne, E1-E2 names, E3 baptism,
# E4 father, E5 mother; C2 M4 Pierre, M5 Jean, M6 Louis, E6 name, E7 death, E8 son, E9 brother.


def make():
    conn = connect(":memory:")
    ex = Executor(conn)
    list(ex.run(BASE))
    return conn, ex


def test_family_shows_relatives_still_mentions():
    conn, ex = make()
    list(ex.run("new person from M1 proved"))
    f = person_family(conn, "P1")
    assert [(p["role"], p["code"], p["name"], p.get("mention"), p["evidence"])
            for p in f["parents"]] == [("Father", "M2", "Pierre Muller", True, ["E4"]),
                                       ("Mother", "M3", None, True, ["E5"])]
    # once the father is a person, he replaces his mention
    list(ex.run("new person from M2 proved"))
    f = person_family(conn, "P1")
    assert [(p["code"], p.get("mention")) for p in f["parents"]] == [("P2", None), ("M3", True)]
    # the other parent of his children stays a mention too
    (u,) = person_family(conn, "P2")["unions"]
    assert u["spouse"]["code"] == "M3" and u["spouse"]["mention"]
    assert [c["code"] for c in u["children"]] == ["P1"]


def test_links_between_mentions_give_relatives_still_mentions():
    conn, ex = make()
    list(ex.run("new person from M4 proved"))
    f = person_family(conn, "P1")
    assert [(c["code"], c["name"], c["mention"]) for u in f["unions"] for c in u["children"]] == \
        [("M5", "Jean Muller", True)]
    assert [(s["code"], s["mention"]) for s in f["siblings"]] == [("M6", True)]
    assert linked_mentions(conn, "P1") == [
        {"mention": "M5", "name": "Jean Muller", "links": ["fils"], "evidence": ["E8"]},
        {"mention": "M6", "name": None, "links": ["frère"], "evidence": ["E9"]}]


def test_linked_mentions_labels():
    conn, ex = make()
    list(ex.run("new person from M1 proved"))
    assert linked_mentions(conn, "P1") == [
        {"mention": "M2", "name": "Pierre Muller", "links": ["père"], "evidence": ["E4"]},
        {"mention": "M3", "name": None, "links": ["mère"], "evidence": ["E5"]}]
    list(ex.run("new person from M2 proved\nnew person from M3 proved"))
    assert linked_mentions(conn, "P1") == []


def test_web_offers_the_linked_persons():
    c = Console(connect(":memory:", check_same_thread=False), ":memory:")
    c.run(BASE, remember=False)
    res = c.run("new person from M1 proved", remember=False)["results"]
    linked = res[0]["linked"]
    assert linked["person"] == "P1"
    assert [m["mention"] for m in linked["mentions"]] == ["M2", "M3"]
    # what the card sends is ordinary DSL; computed once the whole text ran
    res = c.run("new person from M2 proved\nnew person from M3 proved", remember=False)["results"]
    persons = [r for r in res if r["result"] == "created" and r["kind"] == "person"]
    assert [r["code"] for r in persons] == ["P2", "P3"]
    assert all("linked" not in r for r in res)
    # each one comes with its default questions (Name, Birth, Death, Father, Mother)
    assert [r["code"] for r in res if r["kind"] == "question"] == [f"Q{n}" for n in range(6, 16)]
    # a person created without a mention offers nothing
    res = c.run("new person", remember=False)["results"]
    assert "linked" not in res[0]
    # a loaded file offers nothing either (offer=False)
    assert "linked" not in c.execute("new person from M4 proved", offer=False)["results"][0]

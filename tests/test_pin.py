"""pin / unpin: console commands of the web console, outside the grammar."""

from genealocli.assist import complete
from genealocli.database import connect
from genealocli.dsl.syntax import console_command
from genealocli.help import help_for
from genealocli.web.server import Console, highlight_tokens


def test_console_command():
    assert console_command("pin") == "pin"
    assert console_command("  UNPIN \n") == "unpin"
    assert console_command("unpin  ALL") == "unpin all"
    assert console_command("pin P1") is None
    assert console_command("unpin P1") is None
    assert console_command("show person P1") is None


def test_web_run_hands_pin_to_the_browser(tmp_path):
    c = Console(connect(":memory:", check_same_thread=False), ":memory:",
                history_file=tmp_path / "history")
    assert c.run("pin") == {"results": [], "client": "pin"}
    assert c.run("unpin") == {"results": [], "client": "unpin"}
    assert c.run("unpin all") == {"results": [], "client": "unpin all"}


def test_pin_is_highlighted_alone_on_its_line():
    for text in ("pin", "unpin ", "PIN"):
        assert [c for c, t in highlight_tokens(text) if t.strip()] == ["keyword"]
    assert {c for c, t in highlight_tokens("unpin all") if t.strip()} == {"keyword"}


def test_pin_is_completed_at_the_start_only():
    assert [i["text"] for i in complete("pi", 2)["items"]] == ["pin"]
    assert "unpin" in [i["text"] for i in complete("u", 1)["items"]]
    assert "pin" not in [i["text"] for i in complete("show person pi", 14)["items"]]
    assert [i["text"] for i in complete("unpin ", 6)["items"]] == ["all"]
    assert [i["text"] for i in complete("unpin a", 7)["items"]] == ["all"]


def test_help_pin_opens_the_console_topic():
    assert help_for("help pin").topic.name == "console"
    assert help_for("help unpin").topic.name == "console"
    assert "unpin all" in help_for("help unpin").topic.syntax


def test_help_says_pin_moves_the_result():
    topic = help_for("help pin").topic
    assert "déplace" in topic.syntax
    assert "quitte la conversation" in topic.text
    assert "ne revient pas" in topic.text

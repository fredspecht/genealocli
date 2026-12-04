"""Interactive loop (REPL) to type DSL statements with syntax highlighting."""

from __future__ import annotations

import json
import sqlite3
import sys
from typing import Optional
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.history import FileHistory, InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.shortcuts import print_formatted_text
from prompt_toolkit.styles import Style

from .assist import complete, signature
from .dsl.syntax import console_command
from .executor import DslError, DslSyntaxError, Executor
from .help import help_for, is_help_command
from .highlight import STYLE, GenealogyDslLexer
from .render import dsl_fragments, render, without_links

TOOLBAR_IDLE = ("help : aide   help SUJET : syntaxe et exemples   "
                "help example : scénario complet   Tab : compléter")


class DslCompleter(Completer):
    """Completes what the grammar accepts at the cursor: keywords, codes of
    the expected kind, fact types, roles (see assist.complete)."""

    def __init__(self, conn: sqlite3.Connection, names: Optional[dict] = None) -> None:
        self.conn = conn
        self.names = names if names is not None else {}

    def get_completions(self, document, complete_event):
        text = document.text
        if text.strip().startswith(".") or is_help_command(text):
            return
        res = complete(text, document.cursor_position, self.conn, names=self.names)
        for item in res["items"]:
            yield Completion(item["text"], -len(res["word"]), display=item["text"],
                             display_meta=item["meta"])


def toolbar_text(text: str, pos: int) -> list:
    """Bottom bar: the syntax of the statement being typed."""
    if is_help_command(text):
        return [("class:toolbar.dim", "help SUJET : source, citation, evidence, person, "
                                      "conclude, dates, example…")]
    sig = signature(text, pos)
    if sig is None:
        return [("class:toolbar.dim", TOOLBAR_IDLE)]
    return dsl_fragments(sig["signature"]) + [("class:toolbar.dim", f"   · help {sig['topic']}")]


def is_complete(text: str) -> bool:
    """A buffer is ready to run when it has no open block, or ends with an
    empty line after a block."""
    lines = text.split("\n")
    opens_block = any(line.rstrip().endswith(":") for line in lines)
    if not opens_block:
        return True
    return len(lines) > 1 and lines[-1].strip() == ""


def _bindings() -> KeyBindings:
    kb = KeyBindings()

    @kb.add("enter")
    def _(event):
        buf = event.current_buffer
        text = buf.document.text
        if text.strip().startswith(".") or not text.strip() or is_complete(text):
            buf.validate_and_handle()
            return
        _newline(buf)

    @kb.add("escape", "enter")
    def _(event):
        _newline(event.current_buffer)

    return kb


def _newline(buf) -> None:
    """New line, indented like the current one, plus 4 after a ':'."""
    line = buf.document.current_line_before_cursor
    indent = len(line) - len(line.lstrip(" "))
    if line.rstrip().endswith(":"):
        indent += 4
    elif not line.strip():
        indent = max(0, indent - 4)
    buf.insert_text("\n" + " " * indent)


def terminal_links() -> bool:
    """Can the terminal take OSC 8 hyperlinks? Not the legacy Windows console
    (no VT mode): there the url is printed in full instead of « Consulter »."""
    if sys.platform != "win32":
        return True
    try:
        from prompt_toolkit.output.windows10 import is_win_vt100_enabled
        return is_win_vt100_enabled()
    except Exception:
        return False


class Repl:
    def __init__(self, conn: sqlite3.Connection, db_label: str, history_file=None,
                 json_output: bool = False) -> None:
        self.conn = conn
        self.db_label = db_label
        self.executor = Executor(conn)
        self.json_output = json_output
        self.style = Style.from_dict(STYLE)
        self.links = terminal_links()
        history = FileHistory(str(history_file)) if history_file else InMemoryHistory()
        self.session = PromptSession(
            lexer=PygmentsLexer(GenealogyDslLexer),
            style=self.style,
            history=history,
            completer=DslCompleter(conn, self.executor.names),
            complete_while_typing=False,
            bottom_toolbar=self._toolbar,
            multiline=True,
            key_bindings=_bindings(),
            prompt_continuation=lambda width, n, soft: FormattedText(
                [("class:continuation", "...".rjust(width - 1) + " ")]),
            include_default_pygments_style=False,
        )

    def _toolbar(self):
        doc = self.session.default_buffer.document
        return toolbar_text(doc.text, doc.cursor_position)

    def out(self, fragments) -> None:
        if not self.links:
            fragments = without_links(fragments)
        print_formatted_text(FormattedText(fragments), style=self.style, end="")

    def run(self) -> None:
        self.out([("class:title", "genealocli"),
                  ("", f"  DSL console, base: {self.db_label}\n"),
                  ("class:dim", "Tapez help pour l'aide, help example pour un exemple complet, "
                                ".quit pour quitter.\n")])
        while True:
            try:
                text = self.session.prompt([("class:prompt", "gen> ")])
            except KeyboardInterrupt:
                continue
            except EOFError:
                break
            stripped = text.strip()
            if not stripped:
                continue
            if is_help_command(stripped):
                self.out(render(help_for(stripped)))
                continue
            if console_command(stripped):
                self.out([("class:dim", f"{console_command(stripped)} : "
                                        "disponible seulement dans la console web\n")])
                continue
            if stripped.startswith("."):
                if self.command(stripped) is False:
                    break
                continue
            self.execute(text)

    def command(self, line: str):
        name, _, arg = line.partition(" ")
        name = name.lower()
        if name in (".quit", ".exit", ".q"):
            return False
        if name == ".json":
            self.json_output = not self.json_output
            self.out([("class:dim", f"JSON output {'on' if self.json_output else 'off'}\n")])
        elif name == ".load":
            path = Path(arg.strip()).expanduser()
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                self.out([("class:error", f"cannot read {path}: {exc}\n")])
                return None
            self.execute(text)
        else:
            self.out([("class:error", f"unknown command {name}; type help\n")])
        return None

    def execute(self, text: str) -> bool:
        try:
            for result in self.executor.run(text):
                if self.json_output:
                    self.out([("", json.dumps(result.to_data(), ensure_ascii=False, indent=2) + "\n")])
                else:
                    self.out(render(result))
        except (DslSyntaxError, DslError) as exc:
            self.out([("class:error", exc.pretty() + "\n")])
            return False
        return True

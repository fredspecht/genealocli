"""Interactive loop (REPL) to type DSL statements with syntax highlighting."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.history import FileHistory, InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.shortcuts import print_formatted_text
from prompt_toolkit.styles import Style

from .database import all_codes
from .dsl.syntax import KEYWORDS
from .executor import DslError, DslSyntaxError, Executor
from .highlight import STYLE, GenealogyDslLexer
from .render import render

_WORD = re.compile(r"[A-Za-z0-9_-]+")

HELP = """\
Type DSL statements; they are written to the base as soon as they are valid.

  Enter            runs a one-line statement
  a line ending with ':' (from S1:) opens a block: finish it with an empty line
  Alt+Enter / Esc Enter   new line inside a statement (continuation lines)
  Tab              completes keywords and existing codes
  Up / Down        history

Queries:  list sources | list places | list citations [of S1] | show P1

Commands:
  .help            this help
  .load FILE       run a script file
  .json            toggle JSON output of the results
  .quit            leave (Ctrl-D works too)
"""


class DslCompleter(Completer):
    """Completes keywords and the codes already in the base."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get_completions(self, document, complete_event):
        word = document.get_word_before_cursor(pattern=_WORD)
        if not word:
            return
        low = word.lower()
        for code in all_codes(self.conn):
            if code.startswith(word) and code != word:
                yield Completion(code, -len(word), display_meta="code")
        for kw in sorted(KEYWORDS):
            if kw.startswith(low) and kw != low:
                yield Completion(kw, -len(word), display_meta="keyword")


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


class Repl:
    def __init__(self, conn: sqlite3.Connection, db_label: str, history_file=None,
                 json_output: bool = False) -> None:
        self.conn = conn
        self.db_label = db_label
        self.executor = Executor(conn)
        self.json_output = json_output
        self.style = Style.from_dict(STYLE)
        history = FileHistory(str(history_file)) if history_file else InMemoryHistory()
        self.session = PromptSession(
            lexer=PygmentsLexer(GenealogyDslLexer),
            style=self.style,
            history=history,
            completer=DslCompleter(conn),
            complete_while_typing=False,
            multiline=True,
            key_bindings=_bindings(),
            prompt_continuation=lambda width, n, soft: FormattedText(
                [("class:continuation", "...".rjust(width - 1) + " ")]),
            include_default_pygments_style=False,
        )

    def out(self, fragments) -> None:
        print_formatted_text(FormattedText(fragments), style=self.style, end="")

    def run(self) -> None:
        self.out([("class:title", "genealocli"),
                  ("", f"  DSL console, base: {self.db_label}\n"),
                  ("class:dim", "Type .help for help, .quit to leave.\n")])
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
        if name == ".help":
            self.out([("", HELP)])
        elif name == ".json":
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
            self.out([("class:error", f"unknown command {name}; type .help\n")])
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

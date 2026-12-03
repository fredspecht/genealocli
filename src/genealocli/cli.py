"""Command line entry point: `genealocli [--db FILE] [run|check|highlight FILE]`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .database import connect
from .dsl.syntax import DslSyntaxError, parse
from .executor import DslError, Executor
from .render import plain, render

DEFAULT_DB = "genealogy.db"


def _read(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8")


def _cmd_run(args) -> int:
    conn = connect(args.db)
    executor = Executor(conn)
    try:
        for result in executor.run(_read(args.file)):
            if args.json:
                print(json.dumps(result.to_data(), ensure_ascii=False))
            else:
                print(plain(render(result)), end="")
    except (DslSyntaxError, DslError) as exc:
        print(exc.pretty(), file=sys.stderr)
        return 1
    return 0


def _cmd_check(args) -> int:
    try:
        script = parse(_read(args.file))
    except DslSyntaxError as exc:
        from .assist import hint_for
        exc.hint = hint_for(exc)
        print(exc.pretty(), file=sys.stderr)
        return 1
    print(f"OK: {len(script.statements)} top-level statement(s)")
    return 0


def _cmd_help(args) -> int:
    from .help import help_for

    result = help_for("help " + " ".join(args.subject))
    if args.json:
        print(json.dumps(result.to_data(), ensure_ascii=False, indent=2))
    else:
        print(plain(render(result)), end="")
    return 0 if result.kind != "notfound" else 1


def _cmd_highlight(args) -> int:
    from pygments import highlight
    from pygments.formatters import Terminal256Formatter

    from .highlight import GenealogyDslLexer, pygments_style

    print(highlight(_read(args.file), GenealogyDslLexer(), Terminal256Formatter(style=pygments_style())), end="")
    return 0


def _cmd_repl(args) -> int:
    from .repl import Repl

    conn = connect(args.db)
    history = None if args.db == ":memory:" else Path.home() / ".genealocli_history"
    repl = Repl(conn, args.db, history_file=history, json_output=args.json)
    for path in args.load or []:
        repl.command(f".load {path}")
    repl.run()
    return 0


def _cmd_web(args) -> int:
    from .web.server import serve

    conn = connect(args.db, check_same_thread=False)
    history = None if args.db == ":memory:" else Path.home() / ".genealocli_history"
    if args.load:
        from .executor import Executor
        executor = Executor(conn)
        for path in args.load:
            try:
                for _ in executor.run(_read(path)):
                    pass
            except (DslSyntaxError, DslError) as exc:
                print(f"{path}: {exc.pretty()}", file=sys.stderr)
                return 1
    try:
        serve(conn, args.db, host=args.host, port=args.port,
              open_browser=not args.no_browser, history_file=history)
    except OSError as exc:
        print(f"cannot listen on {args.host}:{args.port}: {exc.strerror or exc}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="genealocli",
        description="Interactive console for the evidence-centred genealogy DSL.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--db", default=DEFAULT_DB,
                   help=f"SQLite file (created if missing; default {DEFAULT_DB}; "
                        "':memory:' for a throw-away base)")
    p.add_argument("--json", action="store_true", help="print results as JSON")
    sub = p.add_subparsers(dest="command")

    r = sub.add_parser("repl", help="interactive console (default)")
    r.add_argument("--load", action="append", metavar="FILE",
                   help="run a script before the prompt (repeatable)")
    r.set_defaults(func=_cmd_repl)

    x = sub.add_parser("run", help="run a script file ('-' for stdin)")
    x.add_argument("file")
    x.set_defaults(func=_cmd_run)

    c = sub.add_parser("check", help="check the syntax of a script, without the base")
    c.add_argument("file")
    c.set_defaults(func=_cmd_check)

    w = sub.add_parser("web", help="console in the web browser")
    w.add_argument("--port", type=int, default=8765, help="port (default 8765; 0 picks a free one)")
    w.add_argument("--host", default="127.0.0.1",
                   help="address to listen on (default 127.0.0.1, this computer only)")
    w.add_argument("--no-browser", action="store_true", help="do not open the browser")
    w.add_argument("--load", action="append", metavar="FILE",
                   help="run a script before starting (repeatable)")
    w.set_defaults(func=_cmd_web)

    a = sub.add_parser("help", help="aide sur le DSL, en français (help SUJET)")
    a.add_argument("subject", nargs="*", help="sujet : source, citation, evidence, person, "
                                              "conclude, dates, example…")
    a.set_defaults(func=_cmd_help)

    h = sub.add_parser("highlight", help="print a script with syntax highlighting")
    h.add_argument("file")
    h.set_defaults(func=_cmd_highlight)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        args.load = None
        return _cmd_repl(args)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

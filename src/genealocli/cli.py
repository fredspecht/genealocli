"""Entry point: starts the web console, `genealocli [web] [--db FILE] [--port N]`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .database import connect
from .dsl.syntax import DslSyntaxError
from .executor import DslError, Executor

DEFAULT_DB = "genealogy.db"
HISTORY_FILE = Path.home() / ".genealocli_history"


def _cmd_web(args) -> int:
    from .web.server import serve

    conn = connect(args.db, check_same_thread=False)
    history = None if args.db == ":memory:" else HISTORY_FILE
    if args.load:
        executor = Executor(conn)
        for path in args.load:
            try:
                for _ in executor.run(Path(path).read_text(encoding="utf-8")):
                    pass
            except OSError as exc:
                print(f"{path}: {exc.strerror or exc}", file=sys.stderr)
                return 1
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


def _web_options(p: argparse.ArgumentParser, default=None) -> None:
    """The options of the server. `default` is SUPPRESS on the `web`
    sub-command, so that options given before it are not overwritten."""
    def d(value):
        return value if default is None else default
    p.add_argument("--db", default=d(DEFAULT_DB),
                   help=f"SQLite file (created if missing; default {DEFAULT_DB}; "
                        "':memory:' for a throw-away base)")
    p.add_argument("--port", type=int, default=d(8765), help="port (default 8765; 0 picks a free one)")
    p.add_argument("--host", default=d("127.0.0.1"),
                   help="address to listen on (default 127.0.0.1, this computer only)")
    p.add_argument("--no-browser", action="store_true", default=d(False),
                   help="do not open the browser")
    p.add_argument("--load", action="append", metavar="FILE", default=d(None),
                   help="run a script before starting (repeatable)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="genealocli",
        description="Web console for the evidence-centred genealogy DSL.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    _web_options(p)
    sub = p.add_subparsers(dest="command")
    w = sub.add_parser("web", help="start the web console (default)")
    _web_options(w, default=argparse.SUPPRESS)
    return p


def main(argv=None) -> int:
    return _cmd_web(build_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())

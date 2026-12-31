"""Entry point: starts the web console, `genealocli [web] [--db FILE] [--port N]`."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .bases import Memory
from .dsl.syntax import DslSyntaxError
from .executor import DslError

DEFAULT_DB = "genealogy.db"
HOME = Path.home() / ".genealocli"                  # last base used, history of each base
OLD_HISTORY = Path.home() / ".genealocli_history"   # one history for all bases, before


def _cmd_web(args) -> int:
    from .web.server import Bases, serve

    memory = Memory(HOME, OLD_HISTORY)
    try:
        bases = Bases.start(args.db or memory.last() or DEFAULT_DB, memory)
    except (OSError, sqlite3.Error) as exc:
        print(f"cannot open the base: {exc}", file=sys.stderr)
        return 1
    if args.load:
        executor = bases.get().executor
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
        serve(bases, host=args.host, port=args.port, open_browser=not args.no_browser)
    except OSError as exc:
        print(f"cannot listen on {args.host}:{args.port}: {exc.strerror or exc}", file=sys.stderr)
        return 1
    return 0


def _web_options(p: argparse.ArgumentParser, default=None) -> None:
    """The options of the server. `default` is SUPPRESS on the `web`
    sub-command, so that options given before it are not overwritten."""
    def d(value):
        return value if default is None else default
    p.add_argument("--db", default=d(None),
                   help=f"SQLite file (created if missing; by default the last base used, "
                        f"else {DEFAULT_DB}; ':memory:' for a throw-away base)")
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

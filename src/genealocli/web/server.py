"""Local web console: a small HTTP server that runs the DSL for the browser.

It runs the parser, the executor and the lexer of the DSL and adds a JSON API
in front of them:

  GET  /api/meta?base=NAME       base name, codes in the base with their kind
  GET  /api/history?base=NAME    history of the commands of the base
  POST /api/highlight {text,pos} tokens of the text, with their colour class,
                                 and the syntax of the statement at the cursor
  POST /api/complete {text,pos}  what the grammar accepts at the cursor
  POST /api/run {text}           runs statements or a console command

Several bases can be open at once: each request names its own (`base`), so
that two browser tabs work on two bases. Without a name, the last base used.

Standard library only (http.server). The server listens on 127.0.0.1 by
default and refuses requests whose Host is not local, so that another web
page cannot reach it through DNS rebinding.
"""

from __future__ import annotations

import datetime
import json
import re
import sqlite3
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Optional

from pygments.token import Comment, Error, Keyword, Literal, Name, Number, Operator, Punctuation, String

from .. import __version__
from ..fr import LABELS
from ..assist import complete, complete_base, hint_topic, signature
from ..bases import MEMORY, BaseError, Folder, Memory, base_command, base_name
from ..database import CODED_TABLES, connect, resolve
from ..queries import linked_mentions
from ..dsl.syntax import KEYWORDS, console_command, in_triple_string, mask_triple_strings
from ..executor import DslError, DslSyntaxError, Executor
from ..help import help_for, is_help_command
from ..highlight import Code, Confidence, Date, GenealogyDslLexer, Label, MetaCommand, Status

# Most specific token types first: Status is a sub-type of Keyword, etc.
_TOKEN_CLASSES = [
    (Status, "status"), (Confidence, "confidence"), (Keyword, "keyword"),
    (Code, "code"), (Label, "label"), (Date, "date"), (String, "string"),
    (Number, "number"), (MetaCommand, "meta"), (Error, "error"),
    (Operator, "punct"), (Punctuation, "punct"), (Comment, "meta"),
    (Name, "label"), (Literal, "date"),
]


def token_class(ttype) -> str:
    for parent, name in _TOKEN_CLASSES:
        if ttype in parent:
            return name
    return ""


def highlight_tokens(text: str) -> list:
    """[[class, text], ...]; joining the texts gives `text` back exactly."""
    out: list = []
    for ttype, value in GenealogyDslLexer(stripnl=False, ensurenl=False).get_tokens(text):
        cls = token_class(ttype)
        if out and out[-1][0] == cls:
            out[-1][1] += value
        else:
            out.append([cls, value])
    return out


_FIND_LINE = re.compile(r"find(?:\s+(.*))?", re.I | re.S)


def find_command(text: str) -> Optional[str]:
    """The words of `find WORDS` (quotes dropped), or None."""
    m = _FIND_LINE.fullmatch(text.strip())
    return None if m is None else (m.group(1) or "").strip().strip('"').strip()


def is_complete(text: str) -> bool:
    """A block ends with an empty line; a string between triple quotes (a
    transcription) is not complete until its closing quotes."""
    if in_triple_string(text):
        return False
    lines = mask_triple_strings(text).split("\n")
    if not any(line.rstrip().endswith(":") for line in lines):
        return True
    return len(lines) > 1 and lines[-1].strip() == ""


def read_history(path: Path) -> list:
    """Entries of a history file, oldest first. Each entry is a line
    `# date` followed by its lines, each prefixed with `+`."""
    entries: list = []
    lines: list = []
    with open(path, "rb") as f:
        for raw in f:
            line = raw.decode("utf-8", errors="replace")
            if line.startswith("+"):
                lines.append(line[1:])
            elif lines:
                entries.append("".join(lines)[:-1])
                lines = []
    if lines:
        entries.append("".join(lines)[:-1])
    return entries


def append_history(path: Path, text: str) -> None:
    with open(path, "ab") as f:
        out = f"\n# {datetime.datetime.now()}\n"
        out += "".join(f"+{line}\n" for line in text.split("\n"))
        f.write(out.encode("utf-8"))


def help_data(line: str) -> dict:
    """Help result, with the DSL parts already coloured for the browser."""
    data = help_for(line).to_data()
    if data["kind"] == "topic":
        data["syntax_tokens"] = highlight_tokens(data["syntax"])
        data["example_tokens"] = [highlight_tokens(e) for e in data["examples"]]
    return data


def signature_data(text: str, pos: int) -> Optional[dict]:
    sig = signature(text, pos)
    if sig is not None:
        sig["tokens"] = highlight_tokens(sig["signature"])
    return sig


class Console:
    """The state of one web console: a base, its executor and its history."""

    def __init__(self, conn: sqlite3.Connection, db_label: str,
                 history_file: Optional[Path] = None, path: Optional[Path] = None) -> None:
        self.conn = conn
        self.db_label = db_label
        self.path = path            # None for a base in memory
        self.executor = Executor(conn)
        self.history_file = history_file
        self.lock = threading.Lock()

    # ------------------------------------------------------------ queries

    def codes(self) -> dict:
        """{code: kind} for every code in the base."""
        out = {}
        for table, (_, kind) in CODED_TABLES.items():
            for (code,) in self.conn.execute(f"SELECT code FROM {table} ORDER BY code COLLATE code_order"):
                out[code] = kind
        return out

    def meta(self) -> dict:
        with self.lock:
            return {"version": __version__, "db": self.db_label,
                    "path": str(self.path or self.db_label), "codes": self.codes(),
                    "keywords": sorted(KEYWORDS), "labels": LABELS}

    def complete(self, text: str, pos: int) -> dict:
        if text.strip().startswith(".") or is_help_command(text):
            return {"start": pos, "word": "", "items": []}
        with self.lock:
            return complete(text, pos, self.conn, names=self.executor.names)

    # ------------------------------------------------------------ history

    def history(self) -> list:
        """Oldest first. The file keeps the format of the former terminal
        console (prompt_toolkit's FileHistory), so earlier entries remain."""
        if not self.history_file or not self.history_file.exists():
            return []
        return read_history(self.history_file)

    def remember(self, text: str) -> None:
        if not self.history_file:
            return
        try:
            append_history(self.history_file, text)
        except OSError:
            pass

    # ------------------------------------------------------------ running

    def run(self, text: str, remember: bool = True) -> dict:
        stripped = text.strip()
        if not stripped:
            return {"results": []}
        if remember:
            self.remember(text.rstrip("\n"))
        if is_help_command(stripped):
            return {"results": [help_data(stripped)]}
        if console_command(stripped):
            return {"results": [], "client": console_command(stripped)}
        if find_command(stripped) is not None:
            return self.find(find_command(stripped))
        if stripped.startswith("."):
            return self.command(stripped)
        return self.execute(text)

    def find(self, query: str) -> dict:
        """`find WORDS` sent as is: its results are offered in the completion
        menu while typing; sent, it only says so (and how many there are)."""
        from ..queries import find_all
        if not query:
            return {"results": [], "error": {"message": "find : tapez quelques lettres d'un nom, "
                                                        "d'un titre ou d'un texte après find"}}
        n = sum(len(v) for v in find_all(self.conn, query).values())
        if not n:
            return {"results": [], "error": {"message": f"find : aucun résultat pour « {query} »"}}
        return {"results": [], "error": {"message": (
            f"find : {n} résultat{'s' if n > 1 else ''} pour « {query} » ; choisissez-en un "
            "dans le menu qui s'ouvre pendant la saisie (Haut / Bas, puis Entrée)")}}

    def command(self, line: str) -> dict:
        name, _, arg = line.partition(" ")
        name = name.lower()
        if name in (".clear", ".json"):
            return {"results": [], "client": name[1:]}
        if name == ".load":
            path = Path(arg.strip()).expanduser()
            if not arg.strip():
                return {"results": [], "error": {"message": ".load needs a file name"}}
            try:
                script = path.read_text(encoding="utf-8")
            except OSError as exc:
                return {"results": [], "error": {"message": f"cannot read {path}: {exc.strerror or exc}"}}
            out = self.execute(script, offer=False)
            out["loaded"] = {"path": str(path), "tokens": highlight_tokens(script)}
            return out
        if name in (".quit", ".exit", ".q"):
            return {"results": [], "error": {"message": "close the browser tab to leave; "
                                                        "stop the server with Ctrl-C"}}
        return {"results": [], "error": {"message": f"unknown command {name}; type help"}}

    def execute(self, text: str, offer: bool = True) -> dict:
        """Runs DSL text. With `offer`, a new person comes with its relatives
        still mentions, that the console offers to create."""
        results: list = []
        error = None
        with self.lock:
            try:
                for result in self.executor.run(text):
                    results.append(result.to_data())
            except DslSyntaxError as exc:
                error = {"kind": "syntax", "message": exc.message, "line": exc.line,
                         "column": exc.column, "source": exc.source_line,
                         "hint": exc.hint, "topic": hint_topic(exc)}
            except DslError as exc:
                error = {"kind": "semantic", "message": exc.message, "line": exc.line,
                         "source": exc.source_line, "hint": exc.hint, "topic": hint_topic(exc)}
            if offer:
                # The relatives of each new person read in the evidences that
                # no person stands for yet, once the whole text has run: the
                # console offers to create them.
                for data in results:
                    if data["result"] == "created" and data["kind"] == "person":
                        found = resolve(self.conn, data["code"])
                        linked = linked_mentions(self.conn, found[1]) if found else []
                        if linked:
                            data["linked"] = {"person": data["code"], "mentions": linked}
            # undo / redo: the input cancelled or played again, coloured
            for data in results:
                if data["result"] == "undone" and data["input"]:
                    data["tokens"] = highlight_tokens(data["input"])
            change_set = self.executor.last_change_set
            codes = self.codes()
        out = {"results": results, "codes": codes}
        if change_set is not None:
            out["change_set"] = change_set   # the entry that `undo` greys
        if error:
            out["error"] = error
        return out


class Bases:
    """The consoles of the bases of one folder, each opened when first used."""

    def __init__(self, first: Console, folder: Optional[Folder] = None,
                 memory: Optional[Memory] = None) -> None:
        self.folder = folder or Folder(str(first.path or MEMORY))
        self.memory = memory or Memory(None)
        self.lock = threading.RLock()
        self.consoles = {first.db_label: first}
        self.current = first.db_label         # the last one used
        self._used(first)

    @classmethod
    def start(cls, db: str, memory: Memory) -> "Bases":
        """Opens (and creates if needed) the base given on the command line."""
        folder = Folder(db)
        return cls(cls._open(folder.start, memory), folder, memory)

    @staticmethod
    def _open(path: Optional[Path], memory: Memory) -> Console:
        conn = connect(str(path or MEMORY), check_same_thread=False)
        return Console(conn, base_name(path) if path else MEMORY, memory.history(path), path)

    def _used(self, console: Console) -> None:
        self.current = console.db_label
        if console.path:
            self.memory.use(console.path)

    def get(self, name: str = "") -> Console:
        """The console of a base (the last used without a name). Raises
        BaseError when it does not exist, or no longer does."""
        with self.lock:
            name = name or self.current
            console = self.consoles.get(name)
            if console and (console.path is None or console.path.is_file()):
                return console
            if console:                    # its file was removed or renamed
                del self.consoles[name]
                with console.lock:
                    console.conn.close()
            path = self.folder.find(name)
            name = base_name(path)         # `name` may differ by its case
            if name not in self.consoles:
                try:
                    self.consoles[name] = self._open(path, self.memory)
                except sqlite3.Error as exc:
                    raise BaseError(f"impossible d'ouvrir {path.name} : {exc}") from exc
            return self.consoles[name]

    def create(self, name: str) -> Console:
        with self.lock:
            path = self.folder.new(name)
            try:
                console = self._open(path, self.memory)
            except sqlite3.Error as exc:
                raise BaseError(f"impossible de créer {path.name} : {exc}") from exc
            self.consoles[console.db_label] = console
            return console

    def list(self) -> list:
        with self.lock:
            items = self.folder.list()
            memory = self.consoles.get(MEMORY)
            if memory:
                with memory.lock:
                    n = memory.conn.execute("SELECT COUNT(*) FROM person").fetchone()[0]
                items.insert(0, {"name": MEMORY, "path": MEMORY, "persons": n, "modified": "non enregistrée"})
            return items

    def run(self, base: str, text: str, remember: bool = True, script: bool = False) -> dict:
        """Runs a text on a base, or a command on the bases themselves. A
        `script` (a file dropped on the page) cannot hold these commands."""
        try:
            console = self.get(base)
            command = None if script else base_command(text)
            if command is None:
                self._used(console)
                return console.run(text, remember)
            if remember:
                console.remember(text.strip())
            verb, name = command
            if verb == "ls":
                return {"results": [{"result": "bases", "current": console.db_label,
                                     "folder": str(self.folder.path), "items": self.list()}]}
            if not name:
                raise BaseError("use : donnez le nom de la base à ouvrir (ls bases les liste)" if verb == "use"
                                else "new base : donnez le nom de la base à créer (new base muller-roth)")
            console = self.get(name) if verb == "use" else self.create(name)
            self._used(console)
            return {"results": [], "client": "use", "base": console.db_label, "created": verb == "new"}
        except (BaseError, OSError) as exc:
            return {"results": [], "error": {"message": str(exc), "topic": "bases"}}

    def complete(self, base: str, text: str, pos: int) -> dict:
        return complete_base(text, pos, self.list) or self.get(base).complete(text, pos)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

_STATIC_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
                 ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}


def _static(name: str) -> Optional[bytes]:
    root = resources.files("genealocli.web").joinpath("static")
    if "/" in name or name.startswith("."):
        return None
    item = root.joinpath(name)
    return item.read_bytes() if item.is_file() else None


class Handler(BaseHTTPRequestHandler):
    bases: Bases
    check_host = True
    server_version = f"genealocli/{__version__}"

    def log_message(self, fmt, *args):  # quiet: only errors are printed
        pass

    def _host_ok(self) -> bool:
        if not self.check_host:
            return True
        host = self.headers.get("Host") or ""
        host = host.split("]")[0] + "]" if host.startswith("[") else host.rsplit(":", 1)[0]
        return host in _LOCAL_HOSTS

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "forbidden host"}, HTTPStatus.FORBIDDEN)
        path, _, query = self.path.partition("?")
        if path in ("/api/meta", "/api/history"):
            try:
                console = self.bases.get(urllib.parse.parse_qs(query).get("base", [""])[0])
            except (BaseError, OSError) as exc:
                return self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return self._json(console.meta() if path == "/api/meta" else {"items": console.history()})
        name = "index.html" if path == "/" else path.lstrip("/")
        body = _static(name)
        if body is None:
            return self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        ctype = _STATIC_TYPES.get(Path(name).suffix, "application/octet-stream")
        self._send(200, body, ctype)

    def do_POST(self):
        if not self._host_ok():
            return self._json({"error": "forbidden host"}, HTTPStatus.FORBIDDEN)
        # A JSON body cannot be sent cross-origin without a preflight, which
        # this server never answers: other web sites cannot post here.
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._json({"error": "expected JSON"}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(length) or b"{}")
            text = str(data.get("text", ""))
            base = str(data.get("base") or "")
        except (ValueError, AttributeError):
            return self._json({"error": "bad JSON"}, HTTPStatus.BAD_REQUEST)
        path = self.path.split("?", 1)[0]
        if path == "/api/run":
            return self._json(self.bases.run(base, text, remember=bool(data.get("remember", True)),
                                             script=bool(data.get("script", False))))
        if path == "/api/highlight":
            pos = int(data.get("pos", len(text)))
            return self._json({"tokens": highlight_tokens(text), "complete": is_complete(text),
                               "signature": signature_data(text, max(0, min(pos, len(text))))})
        if path == "/api/complete":
            pos = int(data.get("pos", len(text)))
            try:
                return self._json(self.bases.complete(base, text, max(0, min(pos, len(text)))))
            except (BaseError, OSError) as exc:
                return self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        return self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)


def make_server(bases: Bases, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    handler = type("ConsoleHandler", (Handler,), {
        "bases": bases,
        "check_host": host in ("127.0.0.1", "localhost", "::1"),
    })
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def serve(bases: Bases, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    server = make_server(bases, host, port)
    shown = "localhost" if host in ("127.0.0.1", "::1") else host
    url = f"http://{shown}:{server.server_address[1]}/"
    print(f"genealocli web console on {url}  (base: {bases.get().path or MEMORY})")
    print("Ctrl-C to stop.")
    if open_browser:
        threading.Timer(0.3, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()

"""Several bases: the .db files of one folder, that of the base opened at
start, and the console commands that go from one to the other:

  ls bases           the bases of the folder
  use NAME           opens another base
  new base NAME      creates a base next to the others, and opens it

Like `pin`, these commands are outside the grammar: they are entered alone,
and a script refuses them (a script runs on one base).
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import sqlite3
import urllib.request
from pathlib import Path
from typing import Optional

MEMORY = ":memory:"

_LS = re.compile(r"ls\s+bases", re.I)
_USE = re.compile(r"use(?:[ \t]+([^\n]*))?", re.I)
_NEW = re.compile(r"new\s+base(?:[ \t]+([^\n]*))?", re.I)
# Letters (accents included), digits, space, _ - and dot: a safe file name
# everywhere, that cannot leave the folder.
_NAME = re.compile(r"\w(?:[\w .-]*[\w-])?")


class BaseError(Exception):
    """A base that cannot be opened or created; the message is in French."""


def base_command(text: str) -> Optional[tuple]:
    """('ls', ''), ('use', name) or ('new', name) for a command on bases
    alone on its line, else None. The name may be between quotes."""
    text = text.strip()
    if _LS.fullmatch(text):
        return ("ls", "")
    for verb, regex in (("use", _USE), ("new", _NEW)):
        m = regex.fullmatch(text)
        if m:
            name = (m.group(1) or "").strip()
            if len(name) > 1 and name[0] == name[-1] == '"':
                name = name[1:-1].strip()
            return (verb, name)
    return None


def base_name(path: Path) -> str:
    """specht.db is `specht`; a file of another extension keeps its full name."""
    return path.stem if path.suffix.lower() == ".db" else path.name


def _persons(path: Path) -> Optional[int]:
    """Number of persons, read without changing the file; None when the file
    is not a genealogy base."""
    try:
        conn = sqlite3.connect(f"file:{urllib.request.pathname2url(str(path))}?mode=ro", uri=True, timeout=1)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not {"source", "citation", "person"} <= tables:
                return None
            return conn.execute("SELECT COUNT(*) FROM person").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def _day(path: Path) -> str:
    day = datetime.date.fromtimestamp(path.stat().st_mtime)
    return "aujourd'hui" if day == datetime.date.today() else day.strftime("%d/%m/%Y")


class Folder:
    """The bases next to the one opened at start (`start`: its path, or
    :memory: for a throw-away base beside those of the current folder)."""

    def __init__(self, start: str) -> None:
        self.start = None if start == MEMORY else Path(start).expanduser().absolute()
        self.path = self.start.parent if self.start else Path.cwd()

    def files(self) -> dict:
        """{name: path} of the files that may be bases, by name."""
        found = {p for p in self.path.iterdir()
                 if p.suffix.lower() == ".db" and not p.name.startswith(".") and p.is_file()}
        if self.start and self.start.is_file():
            found.add(self.start)
        return {base_name(p): p for p in sorted(found, key=lambda p: p.name.casefold())}

    def list(self) -> list:
        """[{'name', 'path', 'persons', 'modified'}] of the genealogy bases."""
        out = []
        for name, path in self.files().items():
            persons = _persons(path)
            if persons is not None:
                out.append({"name": name, "path": str(path), "persons": persons, "modified": _day(path)})
        return out

    def find(self, name: str) -> Path:
        """The file of a base, by its name (any case when only one fits)."""
        files = self.files()
        if name not in files:
            close = [n for n in files if n.casefold() == name.casefold()]
            if len(close) != 1:
                raise BaseError(f"aucune base « {name} » dans {self.path} ; "
                                "ls bases les liste, new base en crée une")
            name = close[0]
        if _persons(files[name]) is None:
            raise BaseError(f"{files[name].name} n'est pas une base de genealocli, ou n'est pas lisible")
        return files[name]

    def new(self, name: str) -> Path:
        """The file of a base to create; refuses a name already taken."""
        if name.lower().endswith(".db"):
            name = name[:-3]
        if not _NAME.fullmatch(name):
            raise BaseError("un nom de base se compose de lettres, de chiffres, d'espaces, "
                            "de points, de - et de _ (new base muller-roth)")
        path = self.path / f"{name}.db"
        taken = {p.name.casefold() for p in self.path.iterdir()}
        if path.name.casefold() in taken:
            raise BaseError(f"une base « {name} » existe déjà ; use {name} l'ouvre")
        return path


class Memory:
    """What is kept between two starts, in `folder` (~/.genealocli): the last
    base used and the history of the commands of each base. With no folder,
    nothing is kept."""

    def __init__(self, folder: Optional[Path], old_history: Optional[Path] = None) -> None:
        self.folder = folder
        self.old_history = old_history       # one file for all bases, until several existed
        self.data: dict = {}
        if folder:
            try:
                data = json.loads((folder / "state.json").read_text(encoding="utf-8"))
                self.data = data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                pass

    def _set(self, key: str, value: str) -> None:
        if not self.folder or self.data.get(key) == value:
            return
        self.data[key] = value
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / "state.json").write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def last(self) -> Optional[str]:
        """The last base used, if its file is still there."""
        path = self.data.get("last")
        return path if isinstance(path, str) and Path(path).is_file() else None

    def use(self, path: Path) -> None:
        self._set("last", str(path))

    def history(self, path: Optional[Path]) -> Optional[Path]:
        """The history file of a base. The first base opened keeps the file
        that was common to all of them."""
        if not self.folder or path is None:
            return None
        if self.old_history and self.old_history.exists():
            if "old_history" not in self.data:
                self._set("old_history", str(path))
            if self.data["old_history"] == str(path):
                return self.old_history
        folder = self.folder / "history"
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        digest = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:8]
        return folder / f"{base_name(path)}-{digest}"

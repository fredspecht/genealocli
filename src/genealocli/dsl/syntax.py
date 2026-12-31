"""Syntax layer of the genealogy DSL (grammar version 0.41).

Turns DSL text into an AST made of frozen dataclasses. Hand-written lexer and
recursive-descent parser, no third-party dependency (Python >= 3.9).

What this layer checks
  * the syntax of every statement and clause (see genealogy_dsl_grammar.md);
  * indentation: `from CODE:` blocks and continuation lines;
  * the shape of dates (YYYY, YYYY-MM, YYYY-MM-DD, MM/YYYY, DD/MM/YYYY),
    calendars and qualifiers;
  * the rules that depend on the statement alone: an evidence is a verb line
    of a mention block (`@peter:` then `buried on 1665 …`), whose subject takes
    no other role, a conclusion has a `supported by` clause, a source a `repository` clause, no single-valued
    clause is repeated, `written` is only used on evidence dates.

What it does not check (semantic layer, which needs the database)
  * that codes exist, are unique, or have the right kind for their position;
  * value ranges (month 1-12, day 1-31, republican month 13, coordinates);
  * that block items are allowed for the owner of the block (a `citation`
    inside `from Q1:` for instance).

Usage
    from dsl_syntax import parse, DslSyntaxError
    script = parse(text)            # -> Script(statements=(...))
    try: ...
    except DslSyntaxError as e:     # e.line, e.column, e.message, e.pretty()

Command line: python dsl_syntax.py [file]   (reads stdin without argument)
"""

from __future__ import annotations

import dataclasses

import re
import sys
from dataclasses import dataclass
from typing import Optional

__all__ = [
    "parse", "DslSyntaxError", "KEYWORDS", "CONSOLE_COMMANDS", "console_command",
    "Script", "FromBlock", "Repository", "Source", "Citation", "Place", "Mention", "Mentions", "Evidence", "MentionBlock", "VERBS",
    "Person", "SetDefaultQuestions", "Undo", "Redo", "Identify", "Question", "Conclude", "Confirm", "Hypothesize", "HypothesisChange", "Search", "Log", "QuestionState", "StatusChange", "Link",
    "ListQuery", "See", "RoleRef", "Attribute", "DateSpec", "IsoDate", "MentionAge",
]


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------

class DslSyntaxError(Exception):
    """Syntax error with a 1-based line and column."""

    def __init__(self, message: str, line: int, column: int,
                 source_line: Optional[str] = None) -> None:
        super().__init__(f"line {line}, column {column}: {message}")
        self.message = message
        self.line = line
        self.column = column
        self.source_line = source_line
        self.statement: Optional[str] = None   # keyword of the statement being read
        self.hint: Optional[str] = None        # suggestion, set by the help layer

    def pretty(self) -> str:
        head = f"Syntax error, line {self.line}, column {self.column}: {self.message}"
        if self.source_line is not None:
            head = f"{head}\n  {self.source_line}\n  {' ' * (self.column - 1)}^"
        if self.hint:
            head += "\n  " + self.hint.replace("\n", "\n  ")
        return head


# --------------------------------------------------------------------------
# AST
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class IsoDate:
    year: int
    month: Optional[int] = None
    day: Optional[int] = None


@dataclass(frozen=True)
class DateSpec:
    first: IsoDate
    qualifier: Optional[str] = None     # about | before | after | between
    second: Optional[IsoDate] = None    # only with "between"
    calendar: Optional[str] = None      # gregorian | julian | republican
    written: Optional[str] = None       # date as written in the document


@dataclass(frozen=True)
class RoleRef:
    """`CODE as ROLE`: a mention (in an evidence) or a person (in a conclusion).
    In an evidence, a link word without `of` (`@pierre as Father`) is a link
    towards the subject; `quality` and `kind` are those written right after
    it (`@anne as Wife secondary`)."""
    code: str
    role: str
    quality: Optional[str] = None
    kind: Optional[str] = None


@dataclass(frozen=True)
class RelationRef:
    """`CODE as RELATION of CODE`: a link between two mentions, in an
    evidence (`@marie as Daughter of @pierre`), or between two persons, in a
    conclusion (`P1 as Son of P2`). In an evidence, `quality` and `kind` are
    those written right after it: each link is an evidence of its own."""
    code: str
    relation: str
    target: str
    quality: Optional[str] = None
    kind: Optional[str] = None


@dataclass(frozen=True)
class MentionAge:
    """`age 57y10m5d` in an evidence: the age of the mention of the `CODE as
    ...` clause just before it, as the document gives it. Each part is None
    when not written (`60y`: months and days None)."""
    code: str
    years: Optional[int] = None
    months: Optional[int] = None
    days: Optional[int] = None

    @property
    def text(self) -> str:
        """The age as typed (lower case): 60y, 57y10m5d, 3m."""
        return "".join(f"{v}{u}" for v, u in ((self.years, "y"), (self.months, "m"),
                                               (self.days, "d")) if v is not None)


@dataclass(frozen=True)
class Attribute:
    kind: str                           # first | last | nickname | occupation | custom
    value: str
    type_name: Optional[str] = None     # attribute type label, only for "custom"


@dataclass(frozen=True)
class Repository:
    """Where sources are kept (archives, library...)."""
    line: int
    code: Optional[str]
    name: str
    address: Optional[str] = None
    url: Optional[str] = None


@dataclass(frozen=True)
class Source:
    line: int
    code: Optional[str]
    title: str
    source_type: Optional[str] = None
    classification: Optional[str] = None  # original | derivative | authored
    reference: Optional[str] = None
    url: Optional[str] = None
    repository: Optional[str] = None    # repository code, mandatory


@dataclass(frozen=True)
class Citation:
    line: int
    code: Optional[str]
    source: Optional[str]               # None inside a "from <source>:" block
    locator: Optional[str] = None
    text: Optional[str] = None


@dataclass(frozen=True)
class Place:
    line: int
    code: Optional[str]
    label: str
    place_type: Optional[str] = None
    parent: Optional[str] = None
    coords: Optional[tuple] = None      # (latitude, longitude)


@dataclass(frozen=True)
class Mention:
    """One mention. Not a statement of its own: `mentions @a, @b` gives one
    Mention per name to the executor."""
    line: int
    code: Optional[str]
    identify: Optional[Identify] = None     # `@a as P1 proved`


@dataclass(frozen=True)
class Mentions:
    """`mentions @jean as P1 proved, @paul`: one mention per local name, in a
    citation block; a name may be identified at once with an existing person."""
    line: int
    names: tuple                        # local names, at least one
    identified: tuple = ()              # Identify, for the names followed by `as`


@dataclass(frozen=True)
class Evidence:
    line: int
    code: Optional[str]
    fact_type: str
    involvements: tuple = ()            # tuple of RoleRef (mention code, role)
    relations: tuple = ()               # tuple of RelationRef (mention, link, mention)
    ages: tuple = ()                    # tuple of MentionAge, one per mention at most
    quality: Optional[str] = None       # primary | secondary
    kind: Optional[str] = None          # direct | indirect
    start: Optional[DateSpec] = None
    end: Optional[DateSpec] = None
    place_text: Optional[str] = None    # place as written
    attributes: tuple = ()
    note: Optional[str] = None
    verb: Optional[str] = None          # the verb that wrote it (born, buried…)
    subject: Optional[str] = None       # the mention of its block (`@peter:`)


@dataclass(frozen=True)
class MentionBlock:
    """`@peter:` (or `M7:`): the evidences whose subject is a mention, one
    per verb line (`buried on 01/02/1665 at "Heiligenstein" primary direct`)."""
    line: int
    mention: str
    items: tuple = ()


@dataclass(frozen=True)
class Person:
    line: int
    code: Optional[str]
    mention: Optional[str] = None       # "new person from M1 ..."
    confidence: Optional[str] = None
    justification: Optional[str] = None


@dataclass(frozen=True)
class Undo:
    """`undo`: cancels the last input that changed the base (grammar 0.28)."""
    line: int


@dataclass(frozen=True)
class Redo:
    """`redo`: runs again the last input cancelled by `undo`."""
    line: int


@dataclass(frozen=True)
class SetDefaultQuestions:
    """`set default questions Name, Birth, Death` (or `none`)."""
    line: int
    fact_types: tuple = ()


@dataclass(frozen=True)
class Identify:
    line: int
    mention: str
    person: str
    confidence: str
    status: Optional[str] = None
    justification: Optional[str] = None


@dataclass(frozen=True)
class Question:
    line: int
    code: Optional[str]
    fact_type: str
    label: Optional[str]                # None: generated from the type and the persons
    about: tuple = ()                   # person codes
    start: Optional[DateSpec] = None    # bound in time (grammar 0.37): `on DATE`
    end: Optional[DateSpec] = None      # `until DATE`


@dataclass(frozen=True)
class Conclude:
    line: int
    code: Optional[str]
    question: Optional[str]             # None inside a "from <question>:" block
    confidence: str
    status: Optional[str] = None
    participations: tuple = ()          # tuple of RoleRef (person code, role)
    relations: tuple = ()               # tuple of RelationRef (person, link, person)
    start: Optional[DateSpec] = None
    end: Optional[DateSpec] = None
    place: Optional[str] = None         # place code
    attributes: tuple = ()
    note: Optional[str] = None
    supported_by: tuple = ()            # evidence codes, first one = main evidence
    refuted_by: tuple = ()
    because: Optional[str] = None


@dataclass(frozen=True)
class Confirm(Conclude):
    """`confirm H1 [status] confidence … supported by E…`: a conclusion on the
    question of the hypothesis, which becomes confirmed (`question` is None,
    `hypothesis` holds the code)."""
    hypothesis: Optional[str] = None


@dataclass(frozen=True)
class Hypothesize:
    """`hypothesize [QUESTION] … because "…"`: an answer that no evidence
    supports (grammar 0.30). Same clauses as `conclude`, without status,
    confidence, `supported by` nor `refuted by`; `because` is mandatory.
    Where to look is a search to do (`search … for H1`, grammar 0.31)."""
    line: int
    code: Optional[str]
    question: Optional[str]             # None inside a "from <question>:" block
    participations: tuple = ()
    relations: tuple = ()
    start: Optional[DateSpec] = None
    end: Optional[DateSpec] = None
    place: Optional[str] = None
    attributes: tuple = ()
    note: Optional[str] = None
    because: Optional[str] = None


@dataclass(frozen=True)
class HypothesisChange:
    """`abandon H1 [refuted by E…|R…] [because "…"]`, `reopen H1` (or
    `reopen Q1`, a closed or suspended question)."""
    line: int
    verb: str                           # abandon | reopen
    target: str                         # hypothesis code (reopen: or question code)
    refuted_by: tuple = ()              # evidence codes, or searches that found nothing
    because: Optional[str] = None


@dataclass(frozen=True)
class Search:
    """`search SOURCE|"what"|R… [for Q…|H…] [locator "…"] [dated DATE]
    [found [C…] | nothing | pending | unavailable] [note "…"]` (grammar 0.31).
    Without a result, a search to do; `search R5 <result>` gives the result
    of a search to do or pending."""
    line: int
    code: Optional[str]
    target: Optional[str] = None        # a source code, or a search code (R…)
    label: Optional[str] = None         # what is searched, without a source
    for_: tuple = ()                    # question and hypothesis codes
    locator: Optional[str] = None
    dated: Optional["IsoDate"] = None
    result: Optional[str] = None        # found | nothing | pending | unavailable
    found: tuple = ()                   # citation codes
    note: Optional[str] = None
    complete: bool = False              # `complete R…`: target is a search


@dataclass(frozen=True)
class Log:
    """`log [QUESTION] "text" [dated DATE]`: a dated note on a question."""
    line: int
    code: Optional[str]
    question: Optional[str]             # None inside a "from <question>:" block
    text: str = ""
    dated: Optional["IsoDate"] = None


@dataclass(frozen=True)
class QuestionState:
    """`close Q1 [because "…"]`, `suspend Q1 because "…"`."""
    line: int
    verb: str                           # close | suspend
    target: str
    because: Optional[str] = None


@dataclass(frozen=True)
class StatusChange:
    line: int
    verb: str                           # retain | reject | propose
    target: str                         # conclusion code, or mention code with `person`
    person: Optional[str] = None


@dataclass(frozen=True)
class Link:
    line: int
    source: str
    kind: str                           # replaces | derives_from
    target: str
    because: Optional[str] = None


@dataclass(frozen=True)
class ListQuery:
    line: int
    what: str                           # repositories | sources | places | citations | questions | evidences
                                        # | hypotheses | searches | todo
    of: Optional[str] = None            # source (citations), person (questions),
                                        # citation, source or person (evidences)


@dataclass(frozen=True)
class See:
    line: int
    code: str


@dataclass(frozen=True)
class FromBlock:
    """`from CODE:` block, or a creation ending with ':' (`source "T":`).

    In the second form `owner` is None and `head` is the statement that
    creates the owner of the block (a source, citation or question).
    """
    line: int
    owner: Optional[str]
    items: tuple = ()
    head: Optional[object] = None


@dataclass(frozen=True)
class Script:
    statements: tuple = ()


# --------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------

STATUSES = ("retained", "proposed", "rejected")
CONFIDENCES = ("proved", "probable", "possible", "improbable")
CLASSIFICATIONS = ("original", "derivative", "authored")
CALENDARS = ("gregorian", "julian", "republican")
QUALIFIERS = ("about", "before", "after")

# Reserved words: they cannot be used as codes. A NAME (fact type, role,
# attribute type) may be any word, keywords included (e.g. `Occupation`).
KEYWORDS = frozenset("""
    new source citation place from mention mentions person question conclusion
    evidence hypothesis complete is
    identify retain reject propose link ls see find
    of type classification classif reference ref url repository repo address locator text in coords
    as on until at age note first last nickname occupation attribute
    primary secondary direct indirect
    about before after between and written
    supported refuted by because replaces derives
    retained proposed rejected proved probable possible improbable
    original derivative authored gregorian julian republican
    repositories sources places citations questions evidences
    set default none
    undo redo
    born baptized announced married died buried named worked lived testified sued judged
    confirm abandon reopen hypotheses
    search for dated found nothing pending unavailable close suspend searches todo
""".split())

SEARCH_RESULTS = ("found", "nothing", "pending", "unavailable")

# Verbs of the evidence lines of a mention block: verb -> (fact type, role of
# the subject, role of the object or None). `married`, `announced` (the
# publication of the banns of a marriage) and `sued` take an object
# (`married @anne`, `announced @anne`, `sued @hans`); `married @jean as
# Husband` (or `announced @jean as Husband`) gives the role of the object,
# the subject taking the other one.
VERBS = {
    "born": ("Birth", "Child", None),
    "baptized": ("Baptism", "Baptized", None),
    "announced": ("Banns", "Husband", "Wife"),
    "married": ("Marriage", "Husband", "Wife"),
    "died": ("Death", "Deceased", None),
    "buried": ("Burial", "Deceased", None),
    "named": ("Name", "Holder", None),
    "worked": ("Occupation", "Holder", None),
    "lived": ("Residence", "Holder", None),
    "testified": ("Judgment", "Witness", None),
    "sued": ("Judgment", "Plaintiff", "Defendant"),
    "judged": ("Judgment", "Judge", None),
}
_MARRIAGE_SWAP = {"husband": ("Wife", "Husband"), "wife": ("Husband", "Wife")}

# Console commands of the web console, outside the grammar: `pin` puts the
# result of the last command in the right panel, `unpin` removes the last
# pin, `unpin all` removes them all.
CONSOLE_COMMANDS = ("pin", "unpin", "unpin all")


def normalize_code(word: str) -> str:
    """Codes are case-insensitive: `see c1` is `see C1`. They are stored
    and compared in upper case. Local names (`@fred`) are left as typed."""
    return word if word.startswith("@") else word.upper()


def console_command(text: str) -> Optional[str]:
    """`pin`, `unpin` or `unpin all` alone on a line (any case, any
    spacing), else None. Returns the command with single spaces."""
    words = " ".join(text.lower().split())
    return words if words in CONSOLE_COMMANDS else None


_TOP = {
    "new": "_new",
    "identify": "_identify", "retain": "_status_change",
    "reject": "_status_change", "propose": "_status_change",
    "link": "_link", "ls": "_ls", "see": "_see",
    "set": "_set",
    "undo": "_undo", "redo": "_undo",
    "confirm": "_confirm",
    "abandon": "_hypothesis_change", "reopen": "_hypothesis_change",
    "complete": "_complete", "close": "_question_state",
    "suspend": "_question_state",
}
_BLOCK = {"new": "_new", "mentions": "_mentions"}
# `new TYPE …`: the type of the object created -> parser method.
_NEW_TOP = {
    "repository": "_repository", "repo": "_repository",
    "source": "_source", "citation": "_citation", "place": "_place",
    "person": "_person", "question": "_question", "conclusion": "_conclude",
    "hypothesis": "_hypothesize", "search": "_search", "note": "_log",
}
_NEW_BLOCK = {
    "citation": "_citation", "conclusion": "_conclude", "hypothesis": "_hypothesize",
    "search": "_search", "note": "_log",
}
_ASSIGNABLE = frozenset({"new", "confirm"})
_BLOCK_ALLOWED = ("new citation, mentions, a mention block (@nom:), new conclusion, "
                  "new hypothesis, new search, new note, from")

# Statements that may end with ':' to open the block of the object they create.
_BLOCK_OWNERS = (Source, Citation, Question)

_EVIDENCE_EXPECTED = ("a clause: 'MENTION as ROLE', 'MENTION as LINK of MENTION', primary, secondary, direct, "
                      "indirect, on, until, at, age, first, last, nickname, "
                      "occupation, attribute, note")
_HYPOTHESIZE_EXPECTED = ("a clause: 'CODE as ROLE', 'CODE as LINK of CODE', on, until, at, first, "
                         "last, nickname, occupation, attribute, note, because")
_SEARCH_EXPECTED = ("a clause: for, locator, dated, found, nothing, pending, unavailable, note")
_CONCLUDE_EXPECTED = ("a clause: 'CODE as ROLE', 'CODE as LINK of CODE', on, until, at, first, last, "
                      "nickname, occupation, attribute, note, supported by, "
                      "refuted by, because")


# --------------------------------------------------------------------------
# Lexer
# --------------------------------------------------------------------------

_SPLIT_LINES = re.compile(r"\r\n|\r|\n")
_TRIPLE = '"""'

_TOKEN_RE = re.compile(
    r"""
    (?P<WS>[ \t]+)
  | (?P<WORD>@?[A-Za-z][A-Za-z0-9_-]*)
  | (?P<AGE>(?=\d+[yYmMdD])(?:\d+[yY])?(?:\d+[mM])?(?:\d+[dD])?(?![A-Za-z0-9_]))
  | (?P<NUM>-?[0-9][0-9.\-/]*)
  | (?P<STRING>"(?:[^"\\]|\\.)*")
  | (?P<SYM>[=:,()])
    """,
    re.VERBOSE,
)
_ISO_RE = re.compile(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?")
# Day first, as dates are displayed: DD/MM/YYYY or MM/YYYY (day and month on
# one or two digits, year always on four, as in ISO).
_DMY_RE = re.compile(r"(?:(\d{1,2})/)?(\d{1,2})/(\d{4})")
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
_AGE_RE = re.compile(r"(?:(\d+)y)?(?:(\d+)m)?(?:(\d+)d)?")
_AGE_FORMS = "an age: years, months, days (60y, 6m, 15d, 57y10m5d)"


_TRIPLE_RE = re.compile(r'"""[\s\S]*?"""')


def mask_triple_strings(text: str) -> str:
    """`text` with each string between triple quotes turned into an ordinary
    string of the same length, on one line (`"___"`): the line-based tools
    of the console (completion, signature, block detection) then see the
    statement as if the transcription were written on a single line, and
    every position stays where it was."""
    return _TRIPLE_RE.sub(lambda m: '"' + "_" * (len(m.group()) - 2) + '"', text)


def in_triple_string(text: str) -> bool:
    """Does `text` end inside a string between triple quotes not yet closed?"""
    return _TRIPLE in mask_triple_strings(text)


def _triple_text(parts: list) -> str:
    """Text of a string between triple quotes, from its physical lines: a
    first line left empty after the opening quotes and a last line left
    empty before the closing ones are dropped, the indentation common to
    the other lines is removed (the first line, when it holds text right
    after the opening quotes, keeps its own), trailing spaces are cut."""
    lines = [p.rstrip() for p in parts]
    keep_first = len(lines) > 1 and lines[0].strip() != ""
    if len(lines) > 1 and not lines[0].strip():
        lines = lines[1:]
    if len(lines) > 1 and not lines[-1].strip():
        lines = lines[:-1]
    if len(lines) == 1:
        return lines[0].strip() if len(parts) > 1 else parts[0]
    rest = lines[1:] if keep_first else lines
    margin = min((len(l) - len(l.lstrip(" ")) for l in rest if l.strip()), default=0)
    rest = [l[margin:] for l in rest]
    return "\n".join([lines[0].strip()] + rest if keep_first else rest)


@dataclass(frozen=True)
class _Token:
    kind: str       # WORD | STRING | NUM | one of = : , ( )
    value: str      # unescaped content for STRING, raw text otherwise
    raw: str
    line: int
    col: int


@dataclass
class _Line:
    """A logical line: a statement with its continuation lines merged."""
    line: int
    indent: int
    tokens: list


def _describe(tok: Optional[_Token]) -> str:
    if tok is None:
        return "end of statement"
    if tok.kind == "STRING":
        return "a string"
    return f"'{tok.raw}'"


class _Cursor:
    """Reads the tokens of one logical line."""

    def __init__(self, parser: "_Parser", tokens: list) -> None:
        self.p = parser
        self.t = tokens
        self.i = 0

    def peek(self, k: int = 0) -> Optional[_Token]:
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def at_end(self) -> bool:
        return self.i >= len(self.t)

    def next(self, expected: str = "more input") -> _Token:
        if self.at_end():
            self.fail_end(expected)
        tok = self.t[self.i]
        self.i += 1
        return tok

    def fail_end(self, expected: str):
        last = self.t[-1]
        self.p.err(f"unexpected end of statement; expected {expected}",
                   line=last.line, col=last.col + len(last.raw))

    def unexpected(self, expected: str, tok: Optional[_Token] = None):
        tok = tok if tok is not None else self.peek()
        if tok is None:
            self.fail_end(expected)
        self.p.err(f"unexpected {_describe(tok)}; expected {expected}", tok)

    @staticmethod
    def is_word(tok: Optional[_Token], *words: str) -> bool:
        return (tok is not None and tok.kind == "WORD"
                and tok.value.lower() in words)

    def accept(self, *words: str) -> Optional[str]:
        tok = self.peek()
        if self.is_word(tok, *words):
            self.i += 1
            return tok.value.lower()
        return None

    def expect(self, word: str) -> _Token:
        tok = self.peek()
        if not self.is_word(tok, word):
            self.unexpected(f"'{word}'", tok)
        self.i += 1
        return tok

    def expect_sym(self, sym: str) -> _Token:
        tok = self.peek()
        if tok is None or tok.kind != sym:
            self.unexpected(f"'{sym}'", tok)
        self.i += 1
        return tok

    def expect_end(self) -> None:
        tok = self.peek()
        if tok is None:
            return
        if tok.kind == ":":
            self.p.err("unexpected ':'; only 'from CODE:' or the creation of a source, "
                       "citation or question can open a block", tok)
        self.p.err(f"unexpected {_describe(tok)}; expected end of statement", tok)

    def one_of(self, options: tuple, what: str) -> str:
        tok = self.peek()
        if not self.is_word(tok, *options):
            self.unexpected(what, tok)
        self.i += 1
        return tok.value.lower()

    def code(self, what: str = "a code") -> str:
        tok = self.peek()
        if tok is None:
            self.fail_end(what)
        if tok.kind != "WORD":
            self.unexpected(what, tok)
        if tok.value.lower() in KEYWORDS:
            self.p.err(f"unexpected reserved word '{tok.raw}'; expected {what}", tok)
        self.i += 1
        return normalize_code(tok.value)

    def name(self, what: str = "a name") -> str:
        tok = self.peek()
        if tok is None:
            self.fail_end(what)
        if tok.kind not in ("WORD", "STRING") or tok.raw.startswith("@"):
            self.unexpected(what, tok)
        self.i += 1
        return tok.value

    def string(self, what: str = "a string") -> str:
        tok = self.peek()
        if tok is None:
            self.fail_end(what)
        if tok.kind != "STRING":
            self.unexpected(what, tok)
        self.i += 1
        return tok.value

    def number(self, what: str = "a number") -> float:
        tok = self.peek()
        if tok is None:
            self.fail_end(what)
        if tok.kind != "NUM":
            self.unexpected(what, tok)
        if not _NUM_RE.fullmatch(tok.raw):
            self.p.err(f"invalid number '{tok.raw}'", tok)
        self.i += 1
        return float(tok.raw)


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------

class _Parser:
    def __init__(self, text: str) -> None:
        if text.startswith("﻿"):
            text = text[1:]
        self.src_lines = _SPLIT_LINES.split(text)
        self.statement: Optional[str] = None
        self.lines = self._logical_lines()
        self.pos = 0

    # ---- errors ----------------------------------------------------------

    def err(self, message: str, tok: Optional[_Token] = None, *,
            line: Optional[int] = None, col: Optional[int] = None):
        if tok is not None:
            line, col = tok.line, tok.col
        src = None
        if line is not None and 1 <= line <= len(self.src_lines):
            src = self.src_lines[line - 1]
        exc = DslSyntaxError(message, line or 1, col or 1, src)
        exc.statement = self.statement
        raise exc

    # ---- lexing and logical lines ----------------------------------------

    def _tokenize(self, raw: str, line_no: int, start: int) -> tuple:
        """Tokens of the physical line `line_no` (1-based), from column
        `start`. A string between triple quotes may run over the next
        physical lines: returns (tokens, number of the last line read)."""
        tokens = []
        pos = start
        while pos < len(raw):
            if raw.startswith(_TRIPLE, pos):
                tok, raw, line_no, pos = self._triple(raw, line_no, pos)
                tokens.append(tok)
                continue
            m = _TOKEN_RE.match(raw, pos)
            if m is None:
                ch = raw[pos]
                if ch == '"':
                    self.err("unterminated string (missing closing quote)",
                             line=line_no, col=pos + 1)
                self.err(f"unexpected character {ch!r}", line=line_no, col=pos + 1)
            kind, text = m.lastgroup, m.group()
            if kind != "WS":
                if kind == "STRING":
                    tokens.append(_Token("STRING", self._unescape(text, line_no, pos + 1),
                                         text, line_no, pos + 1))
                elif kind == "SYM":
                    tokens.append(_Token(text, text, text, line_no, pos + 1))
                else:
                    tokens.append(_Token(kind, text, text, line_no, pos + 1))
            pos = m.end()
        return tokens, line_no

    def _triple(self, raw: str, line_no: int, pos: int) -> tuple:
        """A string between triple quotes, starting at `raw[pos]`: its text
        keeps its line breaks and needs no escape. Returns (token, the
        physical line where it ends, its number, position after it)."""
        first_line, col = line_no, pos + 1
        parts = []
        cur = pos + len(_TRIPLE)
        while True:
            end = raw.find(_TRIPLE, cur)
            if end >= 0:
                parts.append(raw[cur:end])
                break
            parts.append(raw[cur:])
            if line_no >= len(self.src_lines):
                self.err('unterminated string (missing closing """)',
                         line=first_line, col=col)
            raw = self.src_lines[line_no]
            line_no += 1
            cur = 0
        rawtext = "\n".join(parts)
        return (_Token("STRING", _triple_text(parts), _TRIPLE + rawtext + _TRIPLE,
                       first_line, col),
                raw, line_no, end + len(_TRIPLE))

    def _unescape(self, raw: str, line_no: int, col: int) -> str:
        body = raw[1:-1]
        out = []
        i = 0
        while i < len(body):
            ch = body[i]
            if ch != "\\":
                out.append(ch)
                i += 1
                continue
            nxt = body[i + 1]
            if nxt not in ('"', "\\"):
                self.err(f"invalid escape sequence '\\{nxt}' "
                         "(only \\\" and \\\\ are allowed)",
                         line=line_no, col=col + 1 + i)
            out.append(nxt)
            i += 2
        return "".join(out)

    def _logical_lines(self) -> list:
        logical = []
        no = 0
        while no < len(self.src_lines):
            raw = self.src_lines[no]
            no += 1
            if raw.strip() == "":
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            if raw[indent] == "\t":
                self.err("tabs are not allowed for indentation; use spaces",
                         line=no, col=indent + 1)
            first = no
            tokens, no = self._tokenize(raw, no, indent)
            prev = logical[-1] if logical else None
            # A deeper line continues the previous statement, unless that
            # statement opens a block (ends with ':').
            if prev is not None and indent > prev.indent and prev.tokens[-1].kind != ":":
                prev.tokens.extend(tokens)
            else:
                logical.append(_Line(first, indent, tokens))
        return logical

    # ---- script, blocks, statements ---------------------------------------

    def parse_script(self) -> Script:
        statements = []
        while self.pos < len(self.lines):
            ln = self.lines[self.pos]
            if ln.indent != 0:
                self.err("unexpected indentation (it matches no enclosing block); top-level statements start "
                         "in column 1", ln.tokens[0])
            statements.append(self._item(in_block=False))
        # `undo` and `redo` act on whole inputs: they are entered alone.
        if len(statements) > 1:
            for node in statements:
                if isinstance(node, (Undo, Redo)):
                    word = type(node).__name__.lower()
                    self.statement = word
                    self.err(f"'{word}' must be entered alone, not with other statements",
                             line=node.line, col=1)
        return Script(tuple(statements))

    def _item(self, in_block: bool):
        ln = self.lines[self.pos]
        self.pos += 1
        cur = _Cursor(self, ln.tokens)
        self.statement = None
        if cur.is_word(cur.peek(), "from"):
            self.statement = "from"
            return self._from_block(ln, cur)
        head = ln.tokens[0]
        if (len(ln.tokens) == 2 and ln.tokens[1].kind == ":" and head.kind == "WORD"
                and head.value.lower() not in KEYWORDS):
            return self._mention_block(ln)
        # A creation that ends with ':' opens the block of the new object.
        colon = None
        if len(ln.tokens) > 1 and ln.tokens[-1].kind == ":":
            colon = ln.tokens[-1]
            cur.t = ln.tokens[:-1]
        node = self._statement(cur, in_block)
        cur.expect_end()
        if colon is not None:
            if not isinstance(node, _BLOCK_OWNERS):
                self.err("unexpected ':'; only 'from CODE:' or the creation of a source, "
                         "citation or question can open a block", colon)
            tok = colon
            nxt = self.lines[self.pos] if self.pos < len(self.lines) else None
            if nxt is None or nxt.indent <= ln.indent:
                self.err(f"expected an indented block after '{self.statement} …:'", tok)
            head_kw = self.statement
            items = tuple(self._block())
            self.statement = head_kw
            return FromBlock(node.line, None, items, head=node)
        return node

    def _from_block(self, ln: _Line, cur: _Cursor) -> FromBlock:
        kw = cur.next()
        owner = cur.code("the code of a source, citation or question")
        colon = cur.expect_sym(":")
        cur.expect_end()
        nxt = self.lines[self.pos] if self.pos < len(self.lines) else None
        if nxt is None or nxt.indent <= ln.indent:
            self.err(f"expected an indented block after 'from {owner}:'", colon)
        return FromBlock(kw.line, owner, tuple(self._block()))

    def _block(self) -> list:
        indent = self.lines[self.pos].indent
        items = []
        while self.pos < len(self.lines):
            ln = self.lines[self.pos]
            if ln.indent < indent:
                break
            if ln.indent > indent:
                self.err("inconsistent indentation", ln.tokens[0])
            items.append(self._item(in_block=True))
        return items

    def _statement(self, cur: _Cursor, in_block: bool):
        first = cur.peek()
        code = None
        nxt = cur.peek(1)
        if first.kind == "WORD" and nxt is not None and nxt.kind == "=":
            if first.value.lower() in KEYWORDS:
                self.err(f"'{first.raw}' is a reserved word and cannot be used "
                         "as a code", first)
            code = normalize_code(first.value)
            cur.next()
            cur.next()
        tok = cur.peek()
        if tok is None:
            cur.fail_end("a statement keyword")
        if tok.kind != "WORD":
            cur.unexpected("a statement keyword", tok)
        kw = tok.value.lower()
        if kw == "mention":
            # Former form `@x = mention`: mentions are created with `mentions`.
            example = f"mentions {code}" if code and code.startswith("@") else "mentions @nom"
            self.err(f"'mention' is no longer a statement; write: {example} "
                     "(one or more names: mentions @jean, @marie)", tok)
        if kw in VERBS:
            self.err(f"'{tok.raw}' starts an evidence line of a mention block: write "
                     f"the mention first (@nom: then {kw} … on the next line)", tok)
        table = _BLOCK if in_block else _TOP
        method = table.get(kw)
        if method is None:
            if kw == "from":
                self.err("a 'from' block cannot be given a code", tok)
            if in_block and kw in _TOP:
                self.err(f"'{tok.raw}' is not allowed inside a 'from' block; "
                         f"allowed there: {_BLOCK_ALLOWED}", tok)
            if not in_block and kw in _BLOCK:
                self.err(f"'{tok.raw}' is only allowed inside a 'from' block", tok)
            allowed = ", ".join(sorted(set(_BLOCK) | {"from"} if in_block
                                       else set(_TOP) | {"from"}))
            self.err(f"unknown statement '{tok.raw}'; expected one of: {allowed}", tok)
        self.statement = kw
        if code is not None and kw not in _ASSIGNABLE:
            self.err(f"'{tok.raw}' cannot be given a code", tok)
        cur.next()
        if kw == "new":
            types = _NEW_BLOCK if in_block else _NEW_TOP
            what = "the type of the object to create: " + ", ".join(types)
            type_tok = cur.peek()
            if type_tok is None:
                cur.fail_end(what)
            word = type_tok.value.lower() if type_tok.kind == "WORD" else None
            if word not in types:
                if in_block and word in _NEW_TOP:
                    self.err(f"'new {type_tok.raw}' is not allowed inside a 'from' block; "
                             f"allowed there: {_BLOCK_ALLOWED}", type_tok)
                if word == "mention":
                    self.err("mentions are created with 'mentions' in a citation block: "
                             "mentions @jean, @marie", type_tok)
                cur.unexpected(what, type_tok)
            cur.next()
            self.statement = word
            return getattr(self, types[word])(cur, type_tok, code, in_block)
        return getattr(self, method)(cur, tok, code, in_block)

    # ---- clause machinery --------------------------------------------------

    def _clauses(self, cur: _Cursor, handlers: dict, expected: str,
                 fallback=None) -> None:
        """Reads clauses until the end of the statement. Commas between
        clauses are optional."""
        while not cur.at_end():
            if cur.peek().kind == ",":
                cur.next()
                if cur.at_end():
                    cur.fail_end("a clause after ','")
            tok = cur.peek()
            handler = handlers.get(tok.value.lower() if tok.kind == "WORD" else None)
            if handler is not None:
                cur.next()
                handler(tok)
            elif fallback is None or not fallback(tok):
                cur.unexpected(expected, tok)

    def _once(self, got: dict, key: str, tok: _Token, label: Optional[str] = None):
        if key in got:
            self.err(f"duplicate {label or repr(tok.raw.lower())} clause", tok)

    def _string_clause(self, cur: _Cursor, got: dict, key: str, what: str):
        def handler(tok):
            self._once(got, key, tok)
            got[key] = cur.string(what)
        return handler

    def _code_list(self, cur: _Cursor, what: str) -> tuple:
        """CODE { "," CODE }. A comma followed by `CODE as ...` or by a
        keyword ends the list: it separates two clauses."""
        codes = [cur.code(what)]
        while True:
            comma, nxt, after = cur.peek(), cur.peek(1), cur.peek(2)
            if (comma is not None and comma.kind == "," and nxt is not None
                    and nxt.kind == "WORD" and nxt.value.lower() not in KEYWORDS
                    and not cur.is_word(after, "as")):
                cur.next()
                codes.append(cur.code(what))
            else:
                return tuple(codes)

    def _common_handlers(self, cur: _Cursor, got: dict, allow_written: bool) -> dict:
        """Clauses shared by evidence and conclusions."""
        def on(tok):
            self._once(got, "start", tok)
            got["start"] = self._date(cur, allow_written)

        def until(tok):
            self._once(got, "end", tok)
            got["end"] = self._date(cur, allow_written)

        def attr(tok):
            value = cur.string(f"a string after '{tok.raw}'")
            got["attributes"].append(Attribute(tok.value.lower(), value))

        def custom_attr(tok):
            type_name = cur.name("an attribute type")
            value = cur.string(f"a string after the attribute type '{type_name}'")
            got["attributes"].append(Attribute("custom", value, type_name))

        return {
            "on": on, "until": until,
            "first": attr, "last": attr, "nickname": attr, "occupation": attr,
            "attribute": custom_attr,
            "note": self._string_clause(cur, got, "note", "a string after 'note'"),
        }

    def _role_clause(self, cur: _Cursor, bucket: list, relations: Optional[list] = None):
        """Fallback clause `CODE as ROLE`; with `relations` (in an evidence),
        also `CODE as RELATION of CODE`."""
        def fallback(tok):
            if (tok.kind == "WORD" and tok.value.lower() not in KEYWORDS
                    and cur.is_word(cur.peek(1), "as")):
                cur.next()
                cur.next()
                name = cur.name("a role" if relations is None else "a role or a link")
                if relations is not None and cur.accept("of"):
                    relations.append(RelationRef(tok.value, name, cur.code("a mention code")))
                else:
                    bucket.append(RoleRef(tok.value, name))
                return True
            return False
        return fallback

    # ---- dates ----------------------------------------------------------------

    def _iso(self, cur: _Cursor) -> IsoDate:
        what = "a date (DD/MM/YYYY, MM/YYYY, YYYY, YYYY-MM or YYYY-MM-DD)"
        tok = cur.peek()
        if tok is None:
            cur.fail_end(what)
        if tok.kind != "NUM":
            cur.unexpected(what, tok)
        m = _ISO_RE.fullmatch(tok.raw)
        if m is not None:
            year, month, day = m.groups()
        else:
            m = _DMY_RE.fullmatch(tok.raw)
            if m is None:
                self.err(f"invalid date '{tok.raw}'; expected DD/MM/YYYY, MM/YYYY, "
                         "YYYY, YYYY-MM or YYYY-MM-DD (year on four digits)", tok)
            day, month, year = m.groups()
        cur.next()
        return IsoDate(int(year), int(month) if month else None,
                       int(day) if day else None)

    def _date(self, cur: _Cursor, allow_written: bool) -> DateSpec:
        qualifier = cur.accept(*QUALIFIERS)
        if qualifier is None and cur.accept("between"):
            qualifier = "between"
        first = self._iso(cur)
        second = None
        if qualifier == "between":
            cur.expect("and")
            second = self._iso(cur)
        calendar = None
        tok = cur.peek()
        if tok is not None and tok.kind == "(":
            cur.next()
            calendar = cur.one_of(CALENDARS,
                                  "a calendar (gregorian, julian, republican)")
            cur.expect_sym(")")
        written = None
        tok = cur.peek()
        if cur.is_word(tok, "written"):
            if not allow_written:
                self.err("'written' is only allowed on evidence dates", tok)
            cur.next()
            written = cur.string("a string after 'written'")
        return DateSpec(first, qualifier, second, calendar, written)

    # ---- source layer ---------------------------------------------------------

    def _repository(self, cur, kw, code, in_block):
        name = cur.string("a name (string)")
        got: dict = {}
        self._clauses(cur, {
            "address": self._string_clause(cur, got, "address", "a string after 'address'"),
            "url": self._string_clause(cur, got, "url", "a string after 'url'"),
        }, "a clause: address, url")
        return Repository(kw.line, code, name, **got)

    def _source(self, cur, kw, code, in_block):
        title = cur.string("a title (string)")
        got: dict = {}

        def classification(tok):
            self._once(got, "classification", tok, "'classification'")
            got["classification"] = cur.one_of(
                CLASSIFICATIONS, "'original', 'derivative' or 'authored'")

        def repository(tok):
            self._once(got, "repository", tok, "'repository'")
            got["repository"] = cur.code("a repository code")

        handlers = {
            "type": self._string_clause(cur, got, "source_type", "a string after 'type'"),
            "url": self._string_clause(cur, got, "url", "a string after 'url'"),
        }
        # `classif`, `ref` and `repo` are short aliases of `classification`,
        # `reference` and `repository`; one clause of each pair at most
        handlers["classification"] = handlers["classif"] = classification
        handlers["reference"] = handlers["ref"] = self._string_clause(
            cur, got, "reference", "a string after 'reference'")
        handlers["repository"] = handlers["repo"] = repository
        self._clauses(cur, handlers, "a clause: type, classification, reference, repository, url")
        if "repository" not in got:
            self.err("a source needs a 'repository' clause: the code of the repository that keeps it "
                     "(new repository \"name\" creates one)", kw)
        return Source(kw.line, code, title, **got)

    def _citation(self, cur, kw, code, in_block):
        source = None if in_block else None
        if not in_block:
            cur.expect("of")
            source = cur.code("a source code")
        got: dict = {}
        handlers = {
            "locator": self._string_clause(cur, got, "locator", "a string after 'locator'"),
            "text": self._string_clause(cur, got, "text", "a string after 'text'"),
        }
        self._clauses(cur, handlers, "a clause: locator, text")
        return Citation(kw.line, code, source, **got)

    def _place(self, cur, kw, code, in_block):
        label = cur.string("a label (string)")
        got: dict = {}

        def parent(tok):
            self._once(got, "parent", tok)
            got["parent"] = cur.code("a place code")

        def coords(tok):
            self._once(got, "coords", tok)
            lat = cur.number("a latitude")
            lon = cur.number("a longitude")
            got["coords"] = (lat, lon)

        def place_type(tok):
            self._once(got, "place_type", tok)
            got["place_type"] = cur.name("a place type")

        handlers = {
            "type": place_type,
            "in": parent,
            "coords": coords,
        }
        self._clauses(cur, handlers, "a clause: type, in, coords")
        return Place(kw.line, code, label, **got)

    # ---- evidence layer ----------------------------------------------------------

    def _mentions(self, cur, kw, code, in_block):
        names, identified = [], []
        while True:
            tok = cur.peek()
            if tok is None:
                cur.fail_end("a local name (@name)" if not names else "a local name after ','")
            if tok.kind != "WORD" or not tok.raw.startswith("@"):
                cur.unexpected("a local name (@name)", tok)
            if tok.value in names:
                self.err(f"duplicate name {tok.value}", tok)
            names.append(tok.value)
            cur.next()
            if cur.accept("as"):
                # retained unless said otherwise, like `new person from`
                identified.append(self._identification(cur, tok.line, tok.value, "retained"))
            if cur.at_end():
                break
            if cur.peek().kind == ",":
                cur.next()
        return Mentions(kw.line, tuple(names), tuple(identified))

    def _mention_block(self, ln: _Line) -> MentionBlock:
        """`@peter:` then one evidence per verb line, the mention as subject."""
        head, colon = ln.tokens
        subject = normalize_code(head.value)
        self.statement = None
        nxt = self.lines[self.pos] if self.pos < len(self.lines) else None
        if nxt is None or nxt.indent <= ln.indent:
            self.err(f"expected an indented block after '{head.raw}:' (one line per "
                     "evidence, starting with a verb: buried on 01/02/1665)", colon)
        indent = nxt.indent
        items = []
        while self.pos < len(self.lines):
            line = self.lines[self.pos]
            if line.indent < indent:
                break
            if line.indent > indent:
                self.err("inconsistent indentation", line.tokens[0])
            self.pos += 1
            cur = _Cursor(self, line.tokens)
            self.statement = "verbs"
            first, after = cur.peek(), cur.peek(1)
            code = None
            if first.kind == "WORD" and after is not None and after.kind == "=":
                if first.value.lower() in KEYWORDS:
                    self.err(f"'{first.raw}' is a reserved word and cannot be used "
                             "as a code", first)
                code = normalize_code(first.value)
                cur.next()
                cur.next()
            tok = cur.peek()
            if tok is None:
                cur.fail_end("a verb")
            verb = tok.value.lower() if tok.kind == "WORD" else None
            if verb == "is":
                # `is father of @joseph primary direct`: an evidence of relationship
                self.statement = "of"
                cur.next()
                link = cur.peek()
                if (link is None or link.kind != "WORD" or link.value.lower() in KEYWORDS
                        or link.raw.startswith("@")):
                    cur.unexpected("a link (is father of @nom)", link)
                cur.next()
                items.append(self._relation_line(cur, link, code, subject))
                cur.expect_end()
                continue
            if verb not in VERBS:
                cur.unexpected("a verb: " + ", ".join(VERBS) + ", or a link: is father of @nom", tok)
            self.statement = verb
            cur.next()
            items.append(self._verb_line(cur, tok, code, subject))
            cur.expect_end()
        self.statement = None
        return MentionBlock(head.line, subject, tuple(items))

    def _verb_line(self, cur, kw, code, subject):
        verb = kw.value.lower()
        fact_type, subject_role, object_role = VERBS[verb]
        got: dict = {"involvements": [], "relations": [], "attributes": []}
        handlers = self._common_handlers(cur, got, allow_written=True)
        mains = {subject: subject_role}         # mention -> role given by the verb
        last: list = [subject]
        if object_role is not None:
            obj = cur.code(f"a mention code after '{kw.raw}' ({kw.raw} @nom)")
            if normalize_code(obj) == subject:
                self.err(f"the subject {subject} cannot be its own '{verb}' object", kw)
            if cur.is_word(cur.peek(), "as"):
                as_tok = cur.next()
                if verb not in ("married", "announced"):
                    self.err(f"unexpected 'as' after the object of '{verb}'", as_tok)
                role_tok = cur.peek()
                role = cur.name("Husband or Wife")
                if role.lower() not in _MARRIAGE_SWAP:
                    self.err(f"expected Husband or Wife, not '{role}'", role_tok)
                subject_role, object_role = _MARRIAGE_SWAP[role.lower()]
                mains[subject] = subject_role
            mains[obj] = object_role
            last[0] = obj
        got["involvements"].extend(RoleRef(m, r) for m, r in mains.items())
        if verb == "worked":
            cur.expect("as")
            got["attributes"].append(Attribute("occupation",
                                               cur.string('the occupation (worked as "tisserand")')))
        elif verb == "lived":
            cur.expect("at")
            got["place_text"] = cur.string('the place as written (lived at "Barr")')
        elif verb == "named" and cur.peek() is not None and cur.peek().kind == "STRING":
            got["attributes"].extend(self._full_name(cur))

            def name_twice(tok):
                self.err(f"'{tok.raw}' repeats the name already written after '{kw.raw}'", tok)
            handlers.update({"first": name_twice, "last": name_twice})

        def quality(tok):
            self._once(got, "quality", tok, "quality (primary/secondary)")
            got["quality"] = tok.value.lower()

        def kind(tok):
            self._once(got, "kind", tok, "kind (direct/indirect)")
            got["kind"] = tok.value.lower()

        ages: dict = {}

        def age(tok):
            # The age is that of the last mention named: the subject, the
            # object of the verb, or the mention of the last `MENTION as …`.
            code = last[0]
            if code in ages:
                self.err(f"duplicate age for {code}", tok)
            ages[code] = self._age(cur, code)

        handlers.update({
            "primary": quality, "secondary": quality,
            "direct": kind, "indirect": kind,
            "at": self._string_clause(cur, got, "place_text",
                                      "a string (place as written)"),
            "age": age,
        })
        roles = got["involvements"]
        role_clause = self._role_clause(cur, roles, got["relations"])

        def fallback(tok):
            # remembers the mention of the last `MENTION as ...` clause, for `age`
            count, links = len(roles), len(got["relations"])
            if not role_clause(tok):
                return False
            last[0] = tok.value
            quality, kind = self._ref_quality(cur)
            if quality or kind:
                bucket = roles if len(roles) > count else got["relations"]
                bucket[-1] = dataclasses.replace(bucket[-1], quality=quality, kind=kind)
            if len(roles) > count:
                added = roles.pop()
                main = mains.get(normalize_code(added.code))
                if main is None:
                    roles.append(added)
                elif main.lower() != added.role.lower():
                    which = "subject" if normalize_code(added.code) == subject else "object"
                    self.err(f"{added.code} is the {which} of '{verb}' ({main}); "
                             f"it cannot also be {added.role}", cur.t[cur.i - 1])
            return True

        self._clauses(cur, handlers, _EVIDENCE_EXPECTED, fallback=fallback)
        got["ages"] = tuple(ages.values())
        got["involvements"] = tuple(roles)
        got["relations"] = tuple(got["relations"])
        got["attributes"] = tuple(got["attributes"])
        return Evidence(kw.line, code, fact_type, verb=verb, subject=subject, **got)

    def _full_name(self, cur: _Cursor) -> list:
        """`named "Frédéric" "Specht"`: the first name then the last name,
        always both. A single string would not say which one it is."""
        start = cur.peek()
        first = cur.string()
        comma, after = cur.peek(), cur.peek(1)
        if comma is not None and comma.kind == "," and after is not None and after.kind == "STRING":
            cur.next()
        tok = cur.peek()
        last = cur.string() if tok is not None and tok.kind == "STRING" else ""
        if not first.strip() or not last.strip():
            self.err('expected the first name then the last name (named "Frédéric" "Specht"); '
                     'for only one of them, write named first "…" or named last "…"', start)
        return [Attribute("first", first), Attribute("last", last)]

    def _relation_line(self, cur, kw, code, subject):
        """`LINK of MENTION` in a mention block: the subject is LINK of the
        mention (`father of @joseph`), an evidence of type Relationship."""
        cur.expect("of")
        target = cur.code(f"a mention code after '{kw.raw} of'")
        if normalize_code(target) == subject:
            self.err(f"the subject {subject} cannot be linked to itself", kw)
        got: dict = {}

        def quality(tok):
            self._once(got, "quality", tok, "quality (primary/secondary)")
            got["quality"] = tok.value.lower()

        def kind(tok):
            self._once(got, "kind", tok, "kind (direct/indirect)")
            got["kind"] = tok.value.lower()

        ages: dict = {}

        def age(tok):
            if subject in ages:
                self.err(f"duplicate age for {subject}", tok)
            ages[subject] = self._age(cur, subject)

        handlers = {"primary": quality, "secondary": quality, "direct": kind, "indirect": kind,
                    "age": age,
                    "note": self._string_clause(cur, got, "note", "a string after 'note'")}
        self._clauses(cur, handlers, "a clause: primary, secondary, direct, indirect, age, note")
        return Evidence(kw.line, code, "Relationship", relations=(RelationRef(subject, kw.value, target),),
                        ages=tuple(ages.values()), verb="of", subject=subject, **got)

    def _ref_quality(self, cur: _Cursor):
        """primary/secondary and direct/indirect written right after a
        `MENTION as …` clause: (quality, kind), each None when not written."""
        quality = kind = None
        while cur.peek() is not None and cur.peek().kind == "WORD":
            word = cur.peek().value.lower()
            if word in ("primary", "secondary") and quality is None:
                quality = word
            elif word in ("direct", "indirect") and kind is None:
                kind = word
            else:
                break
            cur.next()
        return quality, kind

    def _age(self, cur: _Cursor, code: str) -> MentionAge:
        tok = cur.peek()
        if tok is None:
            cur.fail_end(_AGE_FORMS)
        if tok.kind == "NUM" and _NUM_RE.fullmatch(tok.raw) and "." not in tok.raw:
            self.err(f"age '{tok.raw}' needs a unit: {tok.raw}y (years), {tok.raw}m "
                     f"(months) or {tok.raw}d (days)", tok)
        if tok.kind != "AGE":
            cur.unexpected(_AGE_FORMS, tok)
        cur.next()
        years, months, days = (int(x) if x is not None else None
                               for x in _AGE_RE.fullmatch(tok.raw.lower()).groups())
        return MentionAge(code, years, months, days)

    # ---- conclusion layer ----------------------------------------------------------

    def _person(self, cur, kw, code, in_block):
        mention = confidence = justification = None
        if cur.accept("from"):
            mention = cur.code("a mention code")
            confidence = cur.one_of(CONFIDENCES, "a confidence level "
                                    "(proved, probable, possible, improbable)")
            tok = cur.peek()
            if tok is not None and tok.kind == "STRING":
                justification = cur.string()
        if not cur.at_end():
            cur.unexpected("the end of the statement", cur.peek())
        return Person(kw.line, code, mention, confidence, justification)

    def _fact_type_list(self, cur) -> tuple:
        """NAME { [","] NAME } up to the end of the statement, no repeats."""
        names, seen = [], set()
        while True:
            tok = cur.peek()
            name = cur.name("a fact type (Name, Birth, Death...)")
            if name.lower() in seen:
                self.err(f"fact type '{name}' is listed twice", tok)
            seen.add(name.lower())
            names.append(name)
            if cur.at_end():
                return tuple(names)
            if cur.peek().kind == ",":
                cur.next()
                if cur.at_end():
                    cur.fail_end("a fact type after ','")

    def _undo(self, cur, kw, code, in_block):
        return (Undo if kw.value.lower() == "undo" else Redo)(kw.line)

    def _set(self, cur, kw, code, in_block):
        cur.expect("default")
        cur.expect("questions")
        if cur.accept("none"):
            return SetDefaultQuestions(kw.line, ())
        return SetDefaultQuestions(kw.line, self._fact_type_list(cur))

    def _identify(self, cur, kw, code, in_block):
        mention = cur.code("a mention code")
        cur.expect("as")
        return self._identification(cur, kw.line, mention)

    def _identification(self, cur, line, mention, default_status=None):
        """What follows `as`: PERSON [STATUS] CONFIDENCE ["justification"]."""
        person = cur.code("a person code")
        status = cur.accept(*STATUSES)
        confidence = cur.one_of(CONFIDENCES, "a confidence level "
                                "(proved, probable, possible, improbable)")
        justification = None
        tok = cur.peek()
        if tok is not None and tok.kind == "STRING":
            justification = cur.string()
        return Identify(line, mention, person, confidence, status or default_status, justification)

    def _question(self, cur, kw, code, in_block):
        fact_type = cur.name("a fact type")
        label = None
        tok = cur.peek()
        if tok is not None and tok.kind == "STRING":
            label = cur.string()
        got: dict = {}

        def about(tok):
            self._once(got, "about", tok)
            got["about"] = self._code_list(cur, "a person code")

        def on(tok):
            self._once(got, "start", tok)
            got["start"] = self._date(cur, allow_written=False)

        def until(tok):
            self._once(got, "end", tok)
            got["end"] = self._date(cur, allow_written=False)

        self._clauses(cur, {"about": about, "on": on, "until": until},
                      "'about', 'on' or 'until'")
        return Question(kw.line, code, fact_type, label, **got)

    def _conclude(self, cur, kw, code, in_block):
        tok = cur.peek()
        question = None
        starts_with_level = (cur.is_word(tok, *STATUSES) or cur.is_word(tok, *CONFIDENCES))
        if in_block:
            if tok is not None and tok.kind == "WORD" and not starts_with_level:
                self.err("inside a 'from' block, a conclusion takes no question: "
                         "write 'new conclusion [status] confidence ...'", tok)
        else:
            if tok is None:
                cur.fail_end("'for QUESTION'")
            if not cur.is_word(tok, "for"):
                self.err("outside a 'from' block, a conclusion needs its question: "
                         "write 'new conclusion for QUESTION [status] confidence ...'",
                         tok or kw)
            cur.next()
            question = cur.code("a question code")
        status = cur.accept(*STATUSES)
        confidence = cur.one_of(CONFIDENCES, "a confidence level "
                                "(proved, probable, possible, improbable)")
        got: dict = {"attributes": []}
        participations: list = []
        relations: list = []
        handlers = self._common_handlers(cur, got, allow_written=False)

        def at(tok_):
            self._once(got, "place", tok_)
            got["place"] = cur.code("a place code")

        def supported(tok_):
            self._once(got, "supported_by", tok_, "'supported by'")
            cur.expect("by")
            got["supported_by"] = self._code_list(cur, "an evidence code")

        def refuted(tok_):
            self._once(got, "refuted_by", tok_, "'refuted by'")
            cur.expect("by")
            got["refuted_by"] = self._code_list(cur, "an evidence code")

        handlers.update({
            "at": at, "supported": supported, "refuted": refuted,
            "because": self._string_clause(cur, got, "because",
                                           "a string after 'because'"),
        })
        self._clauses(cur, handlers, _CONCLUDE_EXPECTED,
                      fallback=self._role_clause(cur, participations, relations))
        if "supported_by" not in got:
            self.err(f"{'confirm' if kw.value.lower() == 'confirm' else 'a conclusion'} "
                     "needs a 'supported by' clause", kw)
        got["attributes"] = tuple(got["attributes"])
        return Conclude(kw.line, code, question, confidence, status,
                        participations=tuple(participations), relations=tuple(relations),
                        **got)

    def _hypothesize(self, cur, kw, code, in_block):
        tok = cur.peek()
        question = None
        if not in_block:
            if tok is None:
                cur.fail_end("'for QUESTION'")
            if not cur.is_word(tok, "for"):
                self.err("outside a 'from' block, an hypothesis needs its question: "
                         "write 'new hypothesis for QUESTION … because \"…\"'", tok or kw)
            cur.next()
            question = cur.code("a question code")
        elif cur.is_word(tok, "for"):
            self.err("inside a 'from' block, an hypothesis takes no question: "
                     "write 'new hypothesis … because \"…\"'", tok)
        elif cur.is_word(tok, *STATUSES) or cur.is_word(tok, *CONFIDENCES):
            self.err("an hypothesis has no status nor confidence: they measure "
                     "evidences; write 'new hypothesis … because \"…\"'", tok)
        got: dict = {"attributes": []}
        participations: list = []
        relations: list = []
        handlers = self._common_handlers(cur, got, allow_written=False)

        def at(tok_):
            self._once(got, "place", tok_)
            got["place"] = cur.code("a place code")

        def evidence_clause(tok_):
            self.err(f"an hypothesis has no evidence ('{tok_.raw} by'): when an evidence "
                     "supports it, write 'confirm H… [status] confidence supported "
                     "by E…'; when one refutes it, 'abandon H… refuted by E…'", tok_)

        def level(tok_):
            self.err("an hypothesis has no status nor confidence: they measure "
                     "evidences", tok_)

        handlers.update({
            "at": at, "supported": evidence_clause, "refuted": evidence_clause,
            "because": self._string_clause(cur, got, "because", "a string after 'because'"),
            **{w: level for w in STATUSES + CONFIDENCES},
        })
        self._clauses(cur, handlers, _HYPOTHESIZE_EXPECTED,
                      fallback=self._role_clause(cur, participations, relations))
        if "because" not in got:
            self.err("an hypothesis needs a 'because' clause: the reasoning stands in for "
                     "the evidence", kw)
        got["attributes"] = tuple(got["attributes"])
        return Hypothesize(kw.line, code, question, participations=tuple(participations),
                           relations=tuple(relations), **got)

    def _confirm(self, cur, kw, code, in_block):
        hypothesis = cur.code("an hypothesis code")
        tok = cur.peek()
        if tok is not None and not (cur.is_word(tok, *STATUSES) or cur.is_word(tok, *CONFIDENCES)):
            cur.unexpected("a status or a confidence level (proved, probable, possible, "
                           "improbable)", tok)
        node = self._conclude(cur, kw, code, True)
        return Confirm(**{f.name: getattr(node, f.name) for f in dataclasses.fields(Conclude)},
                       hypothesis=hypothesis)

    def _hypothesis_change(self, cur, kw, code, in_block):
        verb = kw.value.lower()
        target = cur.code("an hypothesis code" if verb == "abandon"
                          else "an hypothesis or question code")
        got: dict = {}
        if verb == "abandon":
            def refuted(tok_):
                self._once(got, "refuted_by", tok_, "'refuted by'")
                cur.expect("by")
                got["refuted_by"] = self._code_list(cur, "an evidence or search code")
            self._clauses(cur, {"refuted": refuted,
                                "because": self._string_clause(cur, got, "because",
                                                               "a string after 'because'")},
                          "refuted by, because")
        return HypothesisChange(kw.line, verb, target, **got)

    # ---- research log (grammar 0.31) -------------------------------------------

    def _search(self, cur, kw, code, in_block, complete=False):
        target = label = None
        if complete:
            target = cur.code("a search code (R…)")
        else:
            if not cur.is_word(cur.peek(), "in"):
                cur.unexpected("'in' then a source code or a string: where the search is "
                               "made (new search in S1 …)")
            cur.next()
            tok = cur.peek()
            if tok is not None and tok.kind == "STRING":
                label = cur.string()
            elif tok is None or tok.kind != "WORD" or tok.value.lower() in KEYWORDS:
                cur.unexpected("a source code or a string: where the search is made",
                               tok) if tok is not None else cur.fail_end(
                    "a source code or a string")
            else:
                target = cur.code("a source code")
        got: dict = {}

        def for_(tok_):
            self._once(got, "for_", tok_)
            got["for_"] = self._code_list(cur, "a question or hypothesis code")

        def dated(tok_):
            self._once(got, "dated", tok_)
            got["dated"] = self._iso(cur)

        def result(tok_):
            word = tok_.value.lower()
            if "result" in got:
                self.err(f"a search has one result; '{tok_.raw}' follows '{got['result']}'", tok_)
            got["result"] = word
            if word == "found":
                nxt = cur.peek()
                if nxt is not None and nxt.kind == "WORD" and nxt.value.lower() not in KEYWORDS:
                    got["found"] = self._code_list(cur, "a citation code")

        handlers = {
            "for": for_, "dated": dated,
            "locator": self._string_clause(cur, got, "locator", "a string after 'locator'"),
            "note": self._string_clause(cur, got, "note", "a string after 'note'"),
            **{w: result for w in SEARCH_RESULTS},
        }
        self._clauses(cur, handlers, _SEARCH_EXPECTED)
        if "dated" in got and "result" not in got:
            self.err("a search to do has no date yet: give 'dated' with its result "
                     "(found, nothing, pending, unavailable)", kw)
        return Search(kw.line, code, target, label, complete=complete, **got)

    def _complete(self, cur, kw, code, in_block):
        return self._search(cur, kw, code, in_block, complete=True)

    def _log(self, cur, kw, code, in_block):
        question = None
        tok = cur.peek()
        if not in_block:
            if tok is None:
                cur.fail_end("'for QUESTION'")
            if not cur.is_word(tok, "for"):
                self.err("outside a 'from' block, a note needs its question: "
                         "write 'new note for QUESTION \"…\"'", tok or kw)
            cur.next()
            question = cur.code("a question code")
        elif cur.is_word(tok, "for"):
            self.err("inside a 'from' block, a note takes no question: "
                     "write 'new note \"…\"'", tok)
        text = cur.string("the text of the note, a string")
        dated = None
        if cur.accept("dated"):
            dated = self._iso(cur)
        return Log(kw.line, code, question, text, dated)

    def _question_state(self, cur, kw, code, in_block):
        verb = kw.value.lower()
        target = cur.code("a question code")
        because = None
        if cur.accept("because"):
            because = cur.string("a string after 'because'")
        elif verb == "suspend":
            self.err("suspend needs a 'because' clause: why the research waits", kw)
        return QuestionState(kw.line, verb, target, because)

    # ---- revision -------------------------------------------------------------------

    def _status_change(self, cur, kw, code, in_block):
        target = cur.code("a conclusion or mention code")
        person = None
        if cur.accept("as"):                # a mention: the identification to change
            person = cur.code("a person code")
        return StatusChange(kw.line, kw.value.lower(), target, person)

    def _link(self, cur, kw, code, in_block):
        source = cur.code("a conclusion code")
        verb = cur.one_of(("replaces", "derives"), "'replaces' or 'derives from'")
        if verb == "derives":
            cur.expect("from")
        kind = "derives_from" if verb == "derives" else "replaces"
        target = cur.code("a conclusion code")
        because = cur.string("a string after 'because'") if cur.accept("because") else None
        return Link(kw.line, source, kind, target, because)

    # ---- queries ---------------------------------------------------------------------

    def _ls(self, cur, kw, code, in_block):
        what = cur.one_of(("repositories", "sources", "places", "citations", "questions", "evidences",
                           "hypotheses", "searches", "todo"),
                          "'repositories', 'sources', 'places', 'citations', 'questions', 'evidences', "
                          "'hypotheses', 'searches' or 'todo'")
        of = None
        if what == "sources" and cur.accept("of"):
            of = cur.code("a repository code")
        elif what == "citations" and cur.accept("of"):
            of = cur.code("a source code")
        elif what in ("questions", "hypotheses") and cur.accept("of"):
            of = cur.code("a person code")
        elif what == "evidences" and cur.accept("of"):
            of = cur.code("a citation, source or person code")
        elif what in ("searches", "todo") and cur.accept("of"):
            of = cur.code("a person, question or source code")
        return ListQuery(kw.line, what, of)

    def _see(self, cur, kw, code, in_block):
        return See(kw.line, cur.code("a person, repository, source, citation, mention, evidence, question, "
                                    "hypothesis, search or note code"))


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def parse(text: str) -> Script:
    """Parse a DSL script. Raises DslSyntaxError on the first syntax error."""
    return _Parser(text).parse_script()


def _main(argv: list) -> int:
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = sys.stdin.read()
    try:
        script = parse(text)
    except DslSyntaxError as exc:
        print(exc.pretty(), file=sys.stderr)
        return 1
    print(f"OK: {len(script.statements)} top-level statement(s)")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))

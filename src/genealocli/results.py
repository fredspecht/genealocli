"""Structured results of the statements.

Every result is turned into plain data (`to_data`), sent as JSON to the web
console, which draws it (grammar rule 13).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class Created:
    """An object was created; its code is shown immediately (grammar rule 1)."""
    kind: str
    code: str
    line: int
    generated: bool = False
    name: Optional[str] = None      # local name given with `@name = ...`
    label: Optional[str] = None     # generated label of a question
    # A conclusion: what it took from its main evidence, and what it could
    # not take (French lines, rule 5 bis).
    inherited: Optional[str] = None
    skipped: Optional[list] = None
    # A conclusion: its links between persons, written or taken (rule 5 quater).
    links: Optional[list] = None
    # A person created from a mention: the conclusions completed with it
    # (rule 5 ter), [{kind: ok|skip|dim, text}].
    completions: Optional[list] = None
    # The births computed from the ages of a mention (rule 4 quater), on the
    # evidence, or on the last question of a person created from a mention.
    computed: Optional[list] = None
    # A mention identified in its declaration (`@jean as P1 proved`):
    # {person, name, status, confidence}.
    identified: Optional[dict] = None

    def to_data(self) -> dict:
        data = {"result": "created", **asdict(self)}
        for key in ("inherited", "skipped", "links", "completions", "computed", "identified"):
            if data[key] is None:
                del data[key]
        if data["label"] is None:
            del data["label"]
        return data


@dataclass
class Changed:
    """A status change, an identification or a link."""
    message: str
    line: int
    # A retained identification: the conclusions completed (rule 5 ter).
    completions: Optional[list] = None

    def to_data(self) -> dict:
        data = {"result": "changed", **asdict(self)}
        if data["completions"] is None:
            del data["completions"]
        return data


@dataclass
class Undone:
    """`undo` or `redo`: the input cancelled or played again and the codes
    concerned. `change_set` is None when there was nothing to do."""
    action: str                     # "undo" | "redo"
    line: int
    change_set: Optional[int] = None
    entered_at: Optional[str] = None   # "08/12/2026 à 16:02"
    input: Optional[str] = None
    removed: list = field(default_factory=list)
    restored: list = field(default_factory=list)
    modified: list = field(default_factory=list)

    def to_data(self) -> dict:
        return {"result": "undone", **asdict(self)}


@dataclass
class Table:
    """Rows of a `ls` query, in creation order."""
    title: str
    columns: list
    rows: list
    line: int = 0

    def to_data(self) -> dict:
        return {"result": "table", "title": self.title, "columns": list(self.columns),
                "rows": [dict(zip(self.columns, r)) for r in self.rows]}


@dataclass
class Dossier:
    """Tree returned by `see P1`."""
    code: str
    name: Optional[str] = None  # retained name, shown next to the code
    # the retained names of the Name questions bounded in time (grammar
    # 0.37): name, bound (« après 1918 »), question
    other_names: list = field(default_factory=list)
    identifications: list = field(default_factory=list)
    questions: list = field(default_factory=list)
    family: dict = field(default_factory=dict)  # parents, unions, siblings, others
    sex: dict = field(default_factory=dict)     # value (M, F, None, conflict), mentions
    line: int = 0

    def to_data(self) -> dict:
        data = asdict(self)
        data.pop("line")
        return {"result": "person", **data}


@dataclass
class CitationSheet:
    """Tree returned by `see C1`: a citation, its mentions and its evidences."""
    code: str
    source: dict = field(default_factory=dict)      # code, title, url
    locator: Optional[str] = None
    text: Optional[str] = None
    mentions: list = field(default_factory=list)
    evidences: list = field(default_factory=list)
    chain: dict = field(default_factory=dict)        # source -> citations -> mentions -> persons
    line: int = 0

    def to_data(self) -> dict:
        data = asdict(self)
        data.pop("line")
        return {"result": "citation", **data}


@dataclass
class RepositorySheet:
    """Sheet returned by `see D1`: a repository and the sources it keeps."""
    code: str
    name: str
    address: Optional[str] = None
    url: Optional[str] = None
    # code, title, source_type, reference, citations (their number)
    sources: list = field(default_factory=list)
    line: int = 0

    def to_data(self) -> dict:
        data = asdict(self)
        data.pop("line")
        return {"result": "repository", **data}


@dataclass
class SourceSheet:
    """Sheet returned by `see S1`: a source, its citations and the chain tree."""
    code: str
    title: str
    source_type: Optional[str] = None
    classification: Optional[str] = None
    reference: Optional[str] = None
    url: Optional[str] = None
    repository: Optional[dict] = None               # code, name
    citations: list = field(default_factory=list)
    chain: dict = field(default_factory=dict)        # source -> citations -> mentions -> persons
    searches: list = field(default_factory=list)     # the searches made in it (grammar 0.31)
    line: int = 0

    def to_data(self) -> dict:
        data = asdict(self)
        data.pop("line")
        return {"result": "source", **data}


@dataclass
class MentionSheet:
    """Tree returned by `see M1`: a mention, where it comes from, the
    evidences it takes part in and the persons it is identified with."""
    code: str
    citation: dict = field(default_factory=dict)    # code, locator
    source: dict = field(default_factory=dict)      # code, title
    name: Optional[str] = None                      # name as written (Name evidence)
    local_names: list = field(default_factory=list)  # `@fred` names of the session
    evidences: list = field(default_factory=list)
    identifications: list = field(default_factory=list)
    chain: dict = field(default_factory=dict)        # source -> citations -> mentions -> persons
    sex: dict = field(default_factory=dict)          # value (M, F or None), sources
    relations: list = field(default_factory=list)    # links, both ways
    line: int = 0

    def to_data(self) -> dict:
        data = asdict(self)
        data.pop("line")
        return {"result": "mention", **data}


@dataclass
class EvidenceSheet:
    """Tree returned by `see E1`: an evidence, its citation and source,
    the mentions taking part in it (with their role and persons) and the
    conclusions it supports or refutes."""
    code: str
    fact_type: str = ""
    quality: Optional[str] = None
    kind: Optional[str] = None
    date: Optional[str] = None
    written: Optional[str] = None
    end: Optional[str] = None
    place: Optional[str] = None
    note: Optional[str] = None
    attributes: list = field(default_factory=list)
    roles: list = field(default_factory=list)        # mention, role
    relations: list = field(default_factory=list)    # mention, relation, label, target
    ages: dict = field(default_factory=dict)         # mention -> age in French (« 60 ans »)
    conclusions: list = field(default_factory=list)
    citation: dict = field(default_factory=dict)     # code, locator, text
    source: dict = field(default_factory=dict)       # code, title, url
    chain: dict = field(default_factory=dict)        # source -> citations (+ evidences) -> mentions
    line: int = 0

    def to_data(self) -> dict:
        data = asdict(self)
        data.pop("line")
        return {"result": "evidence", **data}


@dataclass
class QuestionSheet:
    """Sheet returned by `see Q1`: the path of a research, drawn as a flow
    question -> conclusions -> evidences -> citations -> mentions -> persons."""
    code: str
    label: str = ""
    fact_type: str = ""
    asks: Optional[str] = None                       # « Père »: link asked by a kinship question
    bound: Optional[str] = None                      # « en 1785 »: bound in time (grammar 0.37)
    group: list = field(default_factory=list)        # other questions of its group: code, label, bound
    persons: list = field(default_factory=list)      # code, name
    conclusions: list = field(default_factory=list)  # retained first; evidence with stance and main
    linked: list = field(default_factory=list)       # conclusions of other questions in the links
    hypotheses: list = field(default_factory=list)   # open first; no evidence, refuted_by only
    evidences: list = field(default_factory=list)    # in the order of the flow, with citation and source
    mentions: dict = field(default_factory=dict)     # mention code -> name, sex, persons
    journal: dict = field(default_factory=dict)      # state, todo, entries (grammar 0.31)
    line: int = 0

    def to_data(self) -> dict:
        data = asdict(self)
        data.pop("line")
        return {"result": "question", **data}


class DslError(Exception):
    """Semantic error (unknown code, rule of the model...) with its line."""

    def __init__(self, message: str, line: int, source_line: Optional[str] = None):
        super().__init__(f"line {line}: {message}")
        self.message = message
        self.line = line
        self.source_line = source_line
        self.statement: Optional[str] = None   # keyword of the failing statement
        self.hint: Optional[str] = None        # suggestion, set by the help layer

    def pretty(self) -> str:
        head = f"Error, line {self.line}: {self.message}"
        if self.source_line:
            head = f"{head}\n  {self.source_line.strip()}"
        if self.hint:
            head += "\n  " + self.hint.replace("\n", "\n  ")
        return head

"""Help while typing: signature of the current statement, contextual
completion, and suggestions attached to errors. Used by the web console.

Contextual completion asks the parser itself: a candidate word is valid at the
cursor if parsing the text up to the cursor followed by that word fails later
than the word (or not at all). The grammar is thus written only once.
"""

from __future__ import annotations

import difflib
import re
import sqlite3
from typing import Optional

from .database import CODED_TABLES
from .dsl.syntax import (CONSOLE_COMMANDS, KEYWORDS, VERBS, DslSyntaxError, in_triple_string,
                         mask_triple_strings, normalize_code, parse)
from .help import KEYWORD_DOC, KIND_LABEL, STATEMENT_TOPIC, TOPIC_BY_NAME
from .results import DslError

_WORD_BEFORE = re.compile(r"@?[A-Za-z][A-Za-z0-9_-]*$|@$")
# The keyword of a statement; for `new TYPE`, the type (`new conclusion` -> conclusion).
_STMT_LINE = re.compile(r"\s*(?:@?[A-Za-z][A-Za-z0-9_-]*\s*=\s*)?(?:new\s+(?=[A-Za-z]))?([A-Za-z]+)",
                        re.I)
# `@fred = person`: a local name defined in the text being typed.
_NAME_DEF = re.compile(r"(@[A-Za-z][A-Za-z0-9_-]*)\s*=\s*(?:new\s+)?([A-Za-z]+)", re.I)
# `mentions @jean as P1 proved, @paul`: several mentions named in one statement.
_MENTIONS_LINE = re.compile(r"\s*mentions\b", re.I)
# A name in it: a mention, or after `as` the person it is identified with.
_MENTIONS_NAME = re.compile(r"(\bas\s+)?(@[A-Za-z][A-Za-z0-9_-]*)", re.I)
_KIND_OF_KEYWORD = {"repository": "repository", "repo": "repository", "source": "source", "citation": "citation", "place": "place",
                    "mention": "mention", "person": "person",
                    "question": "question", "conclusion": "conclusion",
                    "hypothesis": "hypothesis", "confirm": "conclusion",
                    "search": "search", "note": "note", "is": "evidence",
                    **{verb: "evidence" for verb in VERBS}}
_PROBE = "Zq9probe"
# `retain M1 as P1`: the code before `as` is a mention (or a conclusion), not a
# role holder.
_IDENTIFICATION = re.compile(r"(?:^|\n)\s*(?:identify|retain|reject|propose)\s+\S*$", re.I)
# Types a block takes after `new` (the parser takes all, the executor checks).
_NEW_IN_BLOCK = {"source": {"citation"},
                 "question": {"conclusion", "hypothesis", "search", "note"}}
_NEW_LINE = re.compile(r"^\s*(?:@?[A-Za-z][A-Za-z0-9_-]*\s*=\s*)?new\s+$", re.I)
_NEW_TYPES = ("repository", "source", "citation", "place", "person", "question", "conclusion", "hypothesis",
              "search", "note")

# Errors raised at the statement keyword once the statement is over: they do
# not mean that the last word is wrong.
_END_RULES = ("a source needs a 'repository'", "a conclusion needs a 'supported by'", "confirm needs a 'supported by'",
              "an hypothesis needs a 'because'", "suspend needs a 'because'",
              "expected an indented block")

# Words of the "expected ..." messages of the parser -> kinds of codes.
_EXPECTED_KINDS = (
    ("source, citation or question", ("source", "citation", "question")),
    ("conclusion or mention", ("conclusion", "mention")),
    ("citation, source or person", ("citation", "source", "person")),
    ("person, repository, source, citation, mention, evidence, question, hypothesis, search or note",
     ("person", "repository", "source", "citation", "mention", "evidence", "question", "hypothesis",
      "search", "note")),
    ("hypothesis or question code", ("hypothesis", "question")),
    ("question or hypothesis code", ("question", "hypothesis")),
    ("evidence or search code", ("evidence", "search")),
    ("person, question or source code", ("person", "question", "source")),
    ("source or search code", ("source", "search")),
    ("repository code", ("repository",)),
    ("search code", ("search",)), ("note code", ("note",)),
    ("citation code", ("citation",)),
    ("hypothesis code", ("hypothesis",)),
    ("person code", ("person",)), ("source code", ("source",)),
    ("mention code", ("mention",)), ("evidence code", ("evidence",)),
    ("question code", ("question",)), ("place code", ("place",)),
    ("conclusion code", ("conclusion",)),
)

# Reference lists of the base offered for a NAME, by the word before it.
_NAME_TABLES = {"question": "fact_type", "as": "role",
                "attribute": "attribute_type"}
_NAME_LABEL = {"fact_type": "type de fait", "role": "rôle",
               "attribute_type": "type d'attribut", "relation_type": "lien"}

_LIST_TAIL = re.compile(r"\b(by|about)\s+[A-Za-z0-9_\-]+(?:\s*,\s*[A-Za-z0-9_\-]+)*\s*,\s*$",
                        re.I)
_BLOCK_ITEMS = {"source": {"new", "from"}, "citation": {"mentions"},
                "question": {"new"}, "mention": set(VERBS) | {"is"}}
_FROM_LINE = re.compile(r"\s*from\s+(@?[A-Za-z][A-Za-z0-9_-]*)\s*:\s*$", re.I)
# A mention block: `@peter:` or `M7:`.
_MENTION_HEAD = re.compile(r"\s*(@?[A-Za-z][A-Za-z0-9_-]*)\s*:\s*$")
# A creation that opens its own block: `source "Acte":`, `@q = question ...:`.
_HEAD_LINE = re.compile(r"\s*(?:@?[A-Za-z][A-Za-z0-9_-]*\s*=\s*)?new\s+(source|citation|question)\b.*:\s*$",
                        re.I)

# `set default questions Name, `: a list of fact types being typed.
_QUESTION_LIST = re.compile(r"\b(default)\s+questions\b((?:\s*,?\s*(?:\w+|\"[^\"]*\"))*)\s*,?\s*$",
                            re.I)

_LIFE_SIGN = {"Birth": "°", "Baptism": "b.", "Death": "†", "Burial": "(†)"}


def _person_item(p: dict) -> dict:
    life = [f"{_LIFE_SIGN.get(x['type'], '')} {x['date']}" + (f", {x['place']}" if x["place"] else "")
            for x in (p["line"]["birth"], p["line"]["death"]) if x]
    meta = " · ".join(life)
    if p["also"]:
        meta += (" · " if meta else "") + "aussi écrit " + ", ".join(p["also"])
    return {"text": p["code"], "kind": "person", "name": p["name"] or "(aucun nom conclu)",
            "meta": meta, "run": True}


def _repository_item(d: dict) -> dict:
    n = d["sources"]
    return {"text": d["code"], "kind": "repository", "name": _cut(d["name"], 70),
            "meta": " · ".join(filter(None, (_cut(d["address"], 40),
                                             f"{n} source{'s' if n > 1 else ''}")))}


# `find jean mul`: the live search in persons, mentions, repositories, sources
# and citations.
_FIND = re.compile(r"^(\s*find\s+)(.*\S.*)$", re.I)
FIND_GROUPS = (("persons", "person", "Personnes"), ("mentions", "mention", "Mentions"),
               ("repositories", "repository", "Dépôts"), ("sources", "source", "Sources"), ("citations", "citation", "Citations"))
FIND_LIMIT = 20


def _cut(text: Optional[str], width: int = 60) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= width else text[:width - 1] + "…"


def find_search(text: str, pos: int, conn: Optional[sqlite3.Connection]) -> Optional[dict]:
    """The results offered while `find WORDS` is typed, grouped by type:
    {'start', 'end', 'word', 'items', 'search'}; each item carries its group
    and the command that opens its sheet (`see P1`). None when the
    line is not a find."""
    text = mask_triple_strings(text)
    before = text[:pos]
    if in_triple_string(before):
        return None
    line_start = before.rfind("\n") + 1
    m = _FIND.match(before[line_start:])
    if m is None or conn is None:
        return None
    from .queries import find_all     # late import: queries is heavy
    found = find_all(conn, m.group(2).strip('"'))
    items = []
    for key, kind, group in FIND_GROUPS:
        for x in found[key][:FIND_LIMIT]:
            if kind == "person":
                item = _person_item(x)
            elif kind == "mention":
                who = ", ".join(f"{p['code']} {p['name'] or ''}".strip() for p in x["persons"])
                item = {"text": x["code"], "kind": kind, "name": x["name"],
                        "meta": " · ".join(filter(None, (_cut(x["locator"] or x["citation"], 30),
                                                         _cut(x["source"], 40),
                                                         f"→ {who}" if who else None)))}
            elif kind == "repository":
                item = _repository_item(x)
            elif kind == "source":
                item = {"text": x["code"], "kind": kind, "name": _cut(x["title"], 70),
                        "meta": " · ".join(filter(None, (_cut(x["reference"], 30),
                                                         _cut(x["repository"], 40))))}
            else:
                item = {"text": x["code"], "kind": kind, "name": _cut(x["locator"] or x["text"], 50),
                        "meta": " · ".join(filter(None, (_cut(x["source"], 40),
                                                         x["text"] and x["locator"] and _cut(x["text"], 60))))}
            item.update(group=group, run=True, command=f"see {x['code']}")
            items.append(item)
    start = line_start + len(m.group(1))
    return {"start": start, "end": len(text) if "\n" not in text[pos:] else pos,
            "word": text[start:pos], "items": items, "search": True}


# Where the grammar expects a code, the words typed instead are a search
# by name (`at saint pi`, `supported by naissance jean`, `retain M1
# as jean mul`); choosing a result puts its code in place of the words.
_CODE_LIKE = re.compile(r"@|[A-Za-z]+\d+$")
_SEARCH_GROUP = {"person": "Personnes", "mention": "Mentions", "repository": "Dépôts", "source": "Sources",
                 "citation": "Citations", "place": "Lieux", "question": "Questions",
                 "evidence": "Preuves", "conclusion": "Conclusions",
                 "hypothesis": "Hypothèses", "search": "Démarches", "note": "Notes"}


def _code_kinds(prefix: str) -> Optional[tuple]:
    """Kinds of the codes that the grammar expects right after `prefix`, or
    None when it expects no code there. A participant (`CODE as ROLE`) is a
    person, or a mention in an evidence."""
    if not _valid_before(prefix):
        return None
    any_word = _valid(prefix, _PROBE)
    if any_word and _valid(prefix, "sources"):
        return None                       # a name (fact type, role…)
    if any_word:
        expected = _expected(prefix)
        for needle, kinds in _EXPECTED_KINDS:
            if needle in expected:
                return _link_target(prefix, kinds)
        lst = _LIST_TAIL.search(prefix)
        if lst:
            return ("evidence",) if lst.group(1).lower() == "by" else ("person",)
    if (_valid(prefix + _PROBE + " as ", "Child") and not _IDENTIFICATION.search(prefix)):
        return ("mention",) if current_statement(prefix + _PROBE) in VERBS else ("person",)
    return None


_LABEL_SQL = {
    "place": "SELECT code, label FROM place",
    "question": "SELECT code, label FROM question",
    "repository": "SELECT code, name FROM repository",
    "source": "SELECT code, title FROM source",
    "citation": "SELECT code, locator FROM citation WHERE locator IS NOT NULL",
    "mention": "SELECT id_mention, TRIM(COALESCE(given_name, '') || ' ' || COALESCE(family_name, ''))"
               " FROM v_mention_name",
    "person": "SELECT id_person, TRIM(COALESCE(given_name, '') || ' ' || COALESCE(family_name, ''))"
              " FROM v_person_name WHERE status <> 'rejected' ORDER BY status = 'retained'",
}


def _code_labels(conn, kinds) -> dict:
    """{code: name} for the codes of these kinds, shown in the completion."""
    out: dict = {}
    for kind in kinds:
        if kind in _LABEL_SQL:
            out.update((c, _cut(n, 50)) for c, n in conn.execute(_LABEL_SQL[kind]) if n)
    return out


_OF_END = re.compile(r"\bof\s*$", re.I)


def _link_target(prefix: str, kinds: tuple) -> tuple:
    """`P1 as Father of …`: in a conclusion or an hypothesis the link joins
    two persons (the parser says "mention code" for every link)."""
    if kinds == ("mention",) and _OF_END.search(prefix):
        stmt = current_statement(prefix + _PROBE)
        if stmt not in VERBS and stmt != "is" and stmt is not None:
            return ("person",)
    return kinds


def _block_citation(prefix: str, names: Optional[dict]) -> Optional[str]:
    """The citation of the `from C1:` block that holds the cursor, if any."""
    lines = prefix.split("\n")
    indent = _indent(lines[-1]) if lines[-1].strip() else len(lines[-1])
    for line in reversed(lines[:-1]):
        if line.strip() and _indent(line) < indent:
            m = _FROM_LINE.match(line)
            if m:
                return normalize_code((names or {}).get(m.group(1), m.group(1)))
            indent = _indent(line)
    return None


def _found_items(conn, kind: str, query: str) -> list:
    """The completion items of the objects of a kind found by `query`."""
    from . import queries as q     # late import: queries is heavy
    from .fr import fr
    items = []
    if kind == "person":
        items = [_person_item(x) for x in q.find_persons(conn, query)]
        for it in items:
            it.pop("run", None)
    elif kind == "mention":
        for x in q.find_mentions(conn, query):
            who = ", ".join(f"{p['code']} {p['name'] or ''}".strip() for p in x["persons"])
            items.append({"text": x["code"], "kind": kind, "name": x["name"],
                          "meta": " · ".join(filter(None, (_cut(x["locator"] or x["citation"], 30),
                                                           _cut(x["source"], 40),
                                                           f"→ {who}" if who else None)))})
    elif kind == "repository":
        items = [_repository_item(x) for x in q.find_repositories(conn, query)]
    elif kind == "source":
        items = [{"text": x["code"], "kind": kind, "name": _cut(x["title"], 70),
                  "meta": " · ".join(filter(None, (_cut(x["reference"], 30), _cut(x["repository"], 40))))}
                 for x in q.find_sources(conn, query)]
    elif kind == "citation":
        items = [{"text": x["code"], "kind": kind, "name": _cut(x["locator"] or x["text"], 50),
                  "meta": " · ".join(filter(None, (_cut(x["source"], 40),
                                                   x["text"] and x["locator"] and _cut(x["text"], 60))))}
                 for x in q.find_citations(conn, query)]
    elif kind == "place":
        items = [{"text": x["code"], "kind": kind, "name": x["label"],
                  "meta": " · ".join(filter(None, (x["type"], ", ".join(x["path"]))))}
                 for x in q.find_places(conn, query)]
    elif kind == "question":
        items = [{"text": x["code"], "kind": kind, "name": _cut(x["label"], 60),
                  "meta": {"closed": "close", "suspended": "suspendue"}.get(x["state"], "")}
                 for x in q.find_questions(conn, query)]
    elif kind == "evidence":
        items = [{"text": x["code"], "kind": kind,
                  "name": " · ".join(filter(None, (fr(x["fact"]), _cut(", ".join(x["names"]), 40)))),
                  "meta": " · ".join(filter(None, (x["citation"] + (f" {_cut(x['locator'], 25)}" if x["locator"] else ""),
                                                   _cut(x["source"], 35), _cut(x["place"], 25))))}
                 for x in q.find_evidences(conn, query)]
    elif kind == "conclusion":
        items = [{"text": x["code"], "kind": kind, "name": _cut(x["label"], 60),
                  "meta": " · ".join(filter(None, (x["question"], fr(x["status"]), fr(x["confidence"]),
                                                   x["place"])))}
                 for x in q.find_conclusions(conn, query)]
    elif kind == "hypothesis":
        items = [{"text": x["code"], "kind": kind, "name": _cut(x["label"], 60),
                  "meta": " · ".join(filter(None, (x["question"], _cut(x["because"], 50))))}
                 for x in q.find_hypotheses(conn, query)]
    elif kind == "search":
        items = [{"text": x["code"], "kind": kind, "name": _cut(x["what"], 60),
                  "meta": " · ".join(filter(None, (_cut(x["locator"], 40), x["result"])))}
                 for x in q.find_searches(conn, query)]
    elif kind == "note":
        items = [{"text": x["code"], "kind": kind, "name": _cut(x["text"], 60), "meta": x["question"]}
                 for x in q.find_notes(conn, query)]
    return items[:FIND_LIMIT]


def code_search(text: str, pos: int, conn: Optional[sqlite3.Connection],
                names: Optional[dict] = None) -> Optional[dict]:
    """The objects offered while words are typed where the grammar expects a
    code: {'start', 'end', 'word', 'items', 'search'}; each item is `live`
    (the menu follows the typing) and choosing one puts its code in place of
    the words typed. None when the cursor is not on such a search: a code
    being typed (`P`, `P1`, `@fred`) or a keyword keeps the completion, and
    `see` takes only a code (find searches)."""
    if conn is None:
        return None
    text = mask_triple_strings(text)
    if in_triple_string(text[:pos]):
        return None
    before = text[:pos]
    line_start = before.rfind("\n") + 1
    line = before[line_start:]
    if not line.strip() or line[-1:] == '"' and line.count('"') % 2 == 0:
        return None
    if current_statement(before) == "see":
        return None
    # candidate starts: the words before the cursor, back to a keyword or a string
    if line.count('"') % 2 == 1:
        q = line.rfind('"')
        if q > 0 and not line[q - 1].isspace():
            return None
        starts = [q]
    else:
        starts = []
        for m in reversed(list(re.finditer(r"\S+", line))):
            tok = m.group(0).rstrip(",")
            if '"' in tok or tok.lower() in KEYWORDS or tok.endswith(":") or "," in m.group(0):
                break
            starts.append(m.start())
    # the longest span first: in `at saint pierre`, `pierre` alone would be a
    # participant after the place `saint`
    for start in reversed(starts):
        prefix = before[:line_start + start]
        query = line[start:]
        words = query.strip('"').split()
        if not words or _CODE_LIKE.match(words[0]):
            continue
        kinds = _code_kinds(prefix)
        if kinds is None:
            continue
        if len(words) == 1 and not query.endswith(" ") and not query.startswith('"'):
            w = words[0]
            if any(k.startswith(w.lower()) and _valid(prefix, k) for k in KEYWORDS):
                return None          # a keyword being typed
            if any(_code_match(code, w) or code.upper() == w.upper()
                   for code, kind in _codes(conn).items() if kind in kinds):
                return None          # the start of a code (`L`, `P`)
        items = []
        own = None
        if "mention" in kinds:
            cit = _block_citation(prefix, names)
            if cit is not None:
                own = {r[0] for r in conn.execute(
                    "SELECT code FROM mention WHERE id_citation = ?", (cit,))} or None
        for kind in kinds:
            for it in _found_items(conn, kind, query.strip('"')):
                if kind == "mention" and own is not None and it["text"] not in own:
                    continue
                it["live"] = True
                if len(kinds) > 1:
                    it["group"] = _SEARCH_GROUP[kind]
                items.append(it)
        start = line_start + start
        return {"start": start, "end": pos, "word": text[start:pos], "items": items,
                "search": True}
    return None


_MULTI = {"supported": "supported by", "refuted": "refuted by", "derives": "derives from"}


# ---------------------------------------------------------------------------
# Signature of the statement being typed
# ---------------------------------------------------------------------------

# `repository D1` on a continuation line: a clause of the source above.
_REPOSITORY_CLAUSE = re.compile(r"\s+repo(?:sitory)?\b", re.I)


def current_statement(text: str, pos: Optional[int] = None) -> Optional[str]:
    """Keyword of the statement under the cursor, looking up through its
    continuation lines. On a fresh line inside a block it is 'from' (the
    block tells what may come next); None outside any statement."""
    before = mask_triple_strings(text if pos is None else text[:pos])
    lines = before.split("\n")
    current = lines[-1]
    if not current.strip():
        if not current or len(lines) == 1:
            return None
        indent = len(current)
        for line in reversed(lines[:-1]):
            if line.strip() and len(line) - len(line.lstrip()) < indent:
                m = _STMT_LINE.match(line)
                return "from" if m and m.group(1).lower() == "from" else None
        return None
    for line in reversed(lines):
        if not line.strip():
            return None
        m = _STMT_LINE.match(line)
        if m and m.group(1).lower() in STATEMENT_TOPIC and not _REPOSITORY_CLAUSE.match(line):
            return m.group(1).lower()
        if not line[:1].isspace():
            return None
    return None


def signature(text: str, pos: Optional[int] = None) -> Optional[dict]:
    """{'keyword', 'topic', 'signature', 'summary'} for the statement under the
    cursor, or None."""
    kw = current_statement(text, pos)
    if kw is None:
        return None
    topic = TOPIC_BY_NAME[STATEMENT_TOPIC[kw]]
    return {"keyword": kw, "topic": topic.name, "signature": topic.signature,
            "summary": topic.summary}


# ---------------------------------------------------------------------------
# Completion
# ---------------------------------------------------------------------------

def _position(prefix: str) -> tuple:
    line = prefix.count("\n") + 1
    return line, len(prefix) - (prefix.rfind("\n") + 1) + 1


def _valid(prefix: str, word: str) -> bool:
    """Does `word`, typed after `prefix`, keep the text valid up to itself?"""
    try:
        parse(prefix + word)
    except DslSyntaxError as exc:
        if exc.message.startswith(_END_RULES):
            return True
        return (exc.line, exc.column) > _position(prefix)
    return True


def _expected(prefix: str) -> str:
    try:
        parse(prefix + "\n" if prefix.rstrip().endswith(":") else prefix)
    except DslSyntaxError as exc:
        return exc.message
    return ""


def _in_string(prefix: str) -> bool:
    line = prefix[prefix.rfind("\n") + 1:]
    return len(re.findall(r'(?<!\\)"', line)) % 2 == 1


def _labels(conn: Optional[sqlite3.Connection], table: str) -> list:
    if conn is None:
        return []
    return [r[0] for r in conn.execute(f"SELECT label FROM {table} ORDER BY 1")]


def _codes(conn: Optional[sqlite3.Connection]) -> dict:
    out: dict = {}
    if conn is None:
        return out
    for table, (_, kind) in CODED_TABLES.items():
        for (code,) in conn.execute(f"SELECT code FROM {table} ORDER BY code COLLATE code_order"):
            out[code] = kind
    return out


def _names(text: str, names: Optional[dict], codes: dict) -> dict:
    """{name: kind} for the local names of the session and of the text typed."""
    out = {n: codes.get(c) for n, c in (names or {}).items() if codes.get(c)}
    for m in _NAME_DEF.finditer(text):
        kind = _KIND_OF_KEYWORD.get(m.group(2).lower())
        if kind:
            out[m.group(1)] = kind
    for name in _declared_mentions(text):
        out[name] = "mention"
    return out


def _declared_mentions(text: str) -> list:
    """Local names declared by `mentions`, on its line and the continuation
    lines (more indented) under it."""
    found, indent = [], None
    for line in text.split("\n"):
        if _MENTIONS_LINE.match(line):
            indent = _indent(line)
        elif indent is None or not line.strip() or _indent(line) <= indent:
            indent = None
            continue
        bare = re.sub(r'"(?:\\.|[^"\\])*"?', '""', line)      # not in a justification
        found += [name for as_, name in _MENTIONS_NAME.findall(bare) if not as_]
    return found


_USE = re.compile(r"\s*use\s+(\S.*)?$", re.I)


def complete_base(text: str, pos: int, bases) -> Optional[dict]:
    """The bases offered after `use` while its name is typed; choosing one
    opens it. `bases` lists them. None for any other text."""
    m = _USE.match(text) if pos == len(text) and "\n" not in text else None
    if m is None:
        return None
    word = (m.group(1) or "").strip().strip('"')
    found = [b for b in bases() if word.casefold() in b["name"].casefold()]
    # the name typed in full, then those that begin with the word
    found.sort(key=lambda b: (b["name"].casefold() != word.casefold(),
                              not b["name"].casefold().startswith(word.casefold())))
    return {"start": m.start(1) if m.group(1) else pos, "word": word, "search": True,
            "items": [{"text": b["name"], "kind": "base", "run": True, "command": f'use "{b["name"]}"',
                       "meta": f"{b['persons']} personne{'s' if b['persons'] > 1 else ''} · {b['modified']}"}
                      for b in found]}


def complete(text: str, pos: int, conn: Optional[sqlite3.Connection] = None,
             codes: Optional[dict] = None, names: Optional[dict] = None) -> dict:
    """Completions at `pos`: {'start', 'word', 'items': [{'text', 'kind', 'meta'}]}.

    Only what the grammar accepts at the cursor is offered: keywords, codes
    of the expected kind, or the fact types, roles and attribute types of
    the base. Falls back to every keyword and code when the text before the
    cursor has an error of its own.
    Inside a string between triple quotes (a transcription), nothing.
    """
    text = mask_triple_strings(text)
    before = text[:pos]
    if in_triple_string(before):
        m = _WORD_BEFORE.search(before)
        return {"start": pos - len(m.group(0)) if m else pos, "word": m.group(0) if m else "",
                "items": []}
    found = find_search(text, pos, conn) or code_search(text, pos, conn, names)
    if found is not None:
        return found
    m = _WORD_BEFORE.search(before)
    word = m.group(0) if m else ""
    start = pos - len(word)
    prefix = before[:start]
    out = {"start": start, "word": word, "items": []}
    if _in_string(prefix) or (start > 0 and prefix[-1:].isalnum()):
        return out
    if prefix.split() == ["unpin"] and "\n" not in prefix:     # unpin all
        if "all".startswith(word.lower()) and word.lower() != "all":
            out["items"] = [{"text": "all", "kind": "keyword", "meta": KEYWORD_DOC["unpin all"]}]
        return out
    # the console commands `ls bases`, `new base`, alone on the first line
    bases_word = {"ls": "bases", "new": "base"}.get(prefix.strip().lower()) if "\n" not in text else None
    codes = _codes(conn) if codes is None else codes
    codes = {**codes, **_names(prefix, names, codes)}
    if not _valid_before(prefix):
        return _fallback(out, word, codes)
    low = word.lower()
    items: list = []

    keywords = [k for k in sorted(KEYWORDS) if k.startswith(low) and _valid(prefix, k)]
    any_word = _valid(prefix, _PROBE)
    name_pos = any_word and _valid(prefix, "sources")
    role_pos = (not name_pos and _valid(prefix + _PROBE + " as ", "Child")
                and not _IDENTIFICATION.search(prefix))

    if name_pos:
        prev = re.findall(r"[A-Za-z]+", prefix)
        table = _NAME_TABLES.get(prev[-1].lower()) if prev else None
        listed: set = set()
        qlist = _QUESTION_LIST.search(prefix[prefix.rfind("\n") + 1:])
        if qlist:
            table = "fact_type"
            listed = {w.strip('"').lower() for w in re.findall(r'\w+|"[^"]*"', qlist.group(2))}
            if not listed:     # right after `questions`: default, none
                if "none".startswith(low):
                    items.append({"text": "none", "kind": "keyword",
                                  "meta": KEYWORD_DOC.get("none", "")})
        allowed = None
        if table == "role":
            fact = _context_fact_type(prefix, conn, names)
            allowed = _allowed_roles(conn, fact) if fact else None
        if table:
            for label in _labels(conn, table):
                if label.lower() in listed or (allowed is not None and label not in allowed):
                    continue
                shown = label if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", label) \
                    else f'"{label}"'
                if label.lower().startswith(low) or shown.startswith(word):
                    items.append({"text": shown, "kind": _NAME_LABEL[table],
                                  "meta": _NAME_LABEL[table]})
        if table == "role" and current_statement(before) in VERBS and conn is not None:
            # in an evidence, `MENTION as LINK of MENTION` too
            for label, _, _, text in _relation_labels(conn):
                if label.lower().startswith(low):
                    items.append({"text": label, "kind": "lien",
                                  "meta": f"preuve de relation : {text} le sujet "
                                          f"(ou of MENTION)"})
        keywords = []
    elif any_word or role_pos:
        kinds = None
        expected = _expected(prefix)
        for needle, ks in _EXPECTED_KINDS:
            if needle in expected:
                kinds = _link_target(prefix, ks)
                break
        if kinds is None:
            lst = _LIST_TAIL.search(prefix)
            if lst and any_word:
                kinds = ("evidence",) if lst.group(1).lower() == "by" else ("person",)
        base_kinds = kinds or ()
        if role_pos:
            stmt = current_statement(before)
            kinds = (kinds or ()) + (("mention",) if stmt in VERBS else ("person",))
        role_kinds = set(kinds[len(base_kinds):]) if role_pos and kinds else set()
        # a code comes with its name (`L3  Barr`, `P1  Frédéric Specht`)
        places = _code_labels(conn, kinds) if conn is not None and kinds else {}
        for code, kind in codes.items():
            if _code_match(code, word) and (kinds is None or kind in kinds):
                meta = KIND_LABEL.get(kind, kind)
                item = {"text": code, "kind": kind,
                        "meta": meta + (" (puis as ROLE)" if kind in role_kinds else "")}
                label = places.get(code) or places.get((names or {}).get(code))
                if label:
                    item["name"] = label
                items.append(item)

    line = prefix[prefix.rfind("\n") + 1:]
    if _NEW_LINE.match(line) and "\n" in prefix:
        # `new ` at the start of a block item: only the types of that block
        head = _block_owner(prefix[:len(prefix) - len(line)] + " " * _indent(line))
        if head is not None:
            kind = head[2:] if head.startswith("@:") else codes.get(normalize_code(head))
            allowed = _NEW_IN_BLOCK.get(kind)
            if allowed is not None:
                keywords = [k for k in keywords if k in allowed]
    owner = _block_owner(prefix)
    if owner is not None:
        kind = owner[2:] if owner.startswith("@:") else codes.get(normalize_code(owner))
        allowed = _BLOCK_ITEMS.get(kind)
        if allowed is not None:
            keywords = [k for k in keywords if k in allowed]
        if kind == "citation":
            # a mention block: `@peter:` then its evidences; the mentions of
            # the citation, or the names of the text when it is being created
            own = None
            if not owner.startswith("@:") and conn is not None:
                cit = codes.get(normalize_code(owner)) and normalize_code(
                    (names or {}).get(owner, owner))
                own = {r[0] for r in conn.execute(
                    "SELECT code FROM mention WHERE id_citation = ?", (cit,))}
            for code, ckind in codes.items():
                if ckind != "mention" or not (_code_match(code, word) or not word):
                    continue
                if not code.startswith("@") and (own is None or code not in own):
                    continue
                items.append({"text": code + ":", "kind": "mention",
                              "meta": "bloc de mention (puis un verbe : born, buried…)"})

        if kind == "mention" and conn is not None and word:
            # `is father of @joseph`: an evidence of relationship
            for label, _, _, text in _relation_labels(conn):
                if label.lower().startswith(low) or f"is {label.lower()}".startswith(low):
                    items.append({"text": f"is {label.lower()} of", "kind": "lien",
                                  "meta": f"preuve de relation : {text} (puis MENTION)"})

    for k in keywords:
        if k == low:
            continue
        kind = ("status" if k in ("retained", "proposed", "rejected") else
                "confidence" if k in ("proved", "probable", "possible", "improbable")
                else "keyword")
        items.append({"text": _MULTI.get(k, k), "kind": kind,
                      "meta": KEYWORD_DOC.get(k, "")})
    if bases_word and bases_word.startswith(low) and bases_word != low:
        items.append({"text": bases_word, "kind": "keyword", "meta": KEYWORD_DOC[bases_word]})
    if not prefix.strip():       # console commands, alone on the first line
        items += [{"text": k, "kind": "keyword", "meta": KEYWORD_DOC.get(k, "")}
                  for k in CONSOLE_COMMANDS if " " not in k and k.startswith(low) and k != low]
        for k in ("find", "use"):
            if k.startswith(low) and low != k and "\n" not in prefix:
                items.append({"text": k, "kind": "keyword", "meta": KEYWORD_DOC.get(k, "")})

    out["items"] = items
    return out


_CONCLUDE_Q = re.compile(r"\bconclusion\s+for\s+(@?[A-Za-z][A-Za-z0-9_-]*)", re.I)
_QUESTION_HEAD = re.compile(
    r'\s*(?:@?[A-Za-z][A-Za-z0-9_-]*\s*=\s*)?new\s+question\s+("[^"]*"|[A-Za-z]\w*)', re.I)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _question_type(prefix: str, conn, names: Optional[dict], ref: str) -> Optional[str]:
    """Fact type of a question named by its code or a local name."""
    if ref.startswith("@"):
        m = re.search(rf"{re.escape(ref)}\s*=\s*new\s+question\s+(\"[^\"]*\"|[A-Za-z]\w*)",
                      prefix, re.I)
        if m:
            return m.group(1).strip('"')
        ref = (names or {}).get(ref)
        if not ref:
            return None
    if conn is None:
        return None
    row = conn.execute("SELECT ft.label FROM question q JOIN fact_type ft USING (id_fact_type)"
                       " WHERE q.code = ? COLLATE NOCASE", (normalize_code(ref),)).fetchone()
    return row[0] if row else None


def _context_fact_type(prefix: str, conn, names: Optional[dict]) -> Optional[str]:
    """Fact type of the evidence or conclusion being typed: given by the
    verb of the evidence (`buried`), or that of the question of the
    conclusion (`new conclusion for Q1`, `from Q1:`, `new question Birth ...:`)."""
    lines = prefix.split("\n")
    for i in range(len(lines) - 1, -1, -1):
        m = _STMT_LINE.match(lines[i])
        if m and (m.group(1).lower() in VERBS or m.group(1).lower() == "conclusion"):
            break
    else:
        return None
    stmt = "\n".join(lines[i:])
    if m.group(1).lower() in VERBS:
        return VERBS[m.group(1).lower()][0]
    q = _CONCLUDE_Q.search(stmt)
    if q:
        fact = _question_type(prefix, conn, names, q.group(1))
        if fact:
            return fact
    for line in reversed(lines[:i]):
        if line.strip() and _indent(line) < _indent(lines[i]):
            f = _FROM_LINE.match(line)
            if f:
                return _question_type(prefix, conn, names, f.group(1))
            h = _QUESTION_HEAD.match(line)
            return h.group(1).strip('"') if h else None
    return None


def _relation_labels(conn) -> list:
    """Links between mentions (relations.py): label, kind, sex, French label."""
    from .relations import RELATIONS
    return [(r[0], r[1], r[2], RELATIONS.get(r[0], (None, None, r[0]))[2]) for r in conn.execute(
        "SELECT label, kind, sex FROM relation_type ORDER BY id_relation_type")]


def _allowed_roles(conn, fact: str) -> Optional[set]:
    """Roles allowed for a fact type, or None when the type is unknown."""
    if conn is None:
        return None
    rows = conn.execute("SELECT ro.label FROM fact_type_role x JOIN fact_type ft USING (id_fact_type)"
                        " JOIN role ro USING (id_role) WHERE ft.label = ? COLLATE NOCASE",
                        (fact,)).fetchall()
    return {r[0] for r in rows} or None


def _block_owner(prefix: str) -> Optional[str]:
    """Code of the block when the cursor starts a new item in it."""
    lines = prefix.split("\n")
    current = lines[-1]
    if len(lines) == 1 or current.strip():
        return None
    indent = len(current)
    for line in reversed(lines[:-1]):
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            m = _FROM_LINE.match(line)
            if m:
                return m.group(1)
            m = _HEAD_LINE.match(line)
            if m:
                return "@:" + m.group(1).lower()
            return "@:mention" if _MENTION_HEAD.match(line) else None
    return None


def _valid_before(prefix: str) -> bool:
    """False when the text before the cursor already has an error."""
    try:
        parse(prefix)
    except DslSyntaxError as exc:
        if exc.message.startswith(_END_RULES) or "unexpected end" in exc.message:
            return True
        stripped = prefix.rstrip()
        if stripped.endswith(",") and (exc.line, exc.column) == _position(stripped[:-1]):
            return True   # a list of codes waiting for its next code
        return (exc.line, exc.column) >= _position(prefix)
    return True


def _code_match(code: str, word: str) -> bool:
    """A code completes the word being typed, case ignored (`p` offers P1);
    a local name (@fred) keeps its case."""
    if not code.startswith("@"):
        code, word = code.upper(), word.upper()
    return code.startswith(word) and code != word


def _fallback(out: dict, word: str, codes: dict) -> dict:
    if not word:
        return out
    low = word.lower()
    items = [{"text": c, "kind": k, "meta": KIND_LABEL.get(k, k)}
             for c, k in codes.items() if _code_match(c, word)]
    items += [{"text": k, "kind": "keyword", "meta": KEYWORD_DOC.get(k, "")}
              for k in sorted(KEYWORDS) if k.startswith(low) and k != low]
    out["items"] = items
    return out


# ---------------------------------------------------------------------------
# Error hints
# ---------------------------------------------------------------------------

def _word_at(line: Optional[str], column: int) -> str:
    if not line or column < 1:
        return ""
    m = re.match(r"[A-Za-z][A-Za-z0-9_-]*", line[column - 1:])
    return m.group(0) if m else ""


def _close(word: str, choices, cutoff: float = 0.6) -> Optional[str]:
    found = difflib.get_close_matches(word, list(choices), n=1, cutoff=cutoff)
    return found[0] if found else None


# Former keywords close enough to a current one to be "corrected" into it:
# a replaced keyword is a plain syntax error, without a pointer (grammar 0.39).
_RETIRED = {"list"}


def hint_for(exc, conn: Optional[sqlite3.Connection] = None) -> Optional[str]:
    """A French suggestion for a syntax or semantic error, or None."""
    parts: list = []
    stmt = getattr(exc, "statement", None)
    msg = exc.message

    if isinstance(exc, DslSyntaxError):
        word = _word_at(exc.source_line, exc.column)
        if word and msg.startswith("unknown statement"):
            guess = None if word.lower() in _RETIRED else _close(word.lower(), STATEMENT_TOPIC)
            if guess and guess != word.lower():
                # a creation is written `new TYPE` (grammar 0.32)
                shown = f"new {guess}" if guess in _NEW_TYPES else guess
                parts.append(f"Vouliez-vous dire « {shown} » ?")
                stmt = guess
        elif word and word.lower() not in KEYWORDS and msg.startswith("unexpected"):
            guess = _close(word.lower(), KEYWORDS, 0.75)
            if guess:
                parts.append(f"Vouliez-vous dire « {guess} » ?")
    else:
        m = re.match(r"unknown code (\S+)", msg)
        if m and conn is not None:
            guess = _close(m.group(1), _codes(conn), 0.5)
            if guess:
                parts.append(f"Vouliez-vous dire « {guess} » ?")
        m = re.match(r"unknown [a-z ]+ '([^']*)'; known values: (.*)$", msg)
        if m:
            guess = _close(m.group(1).lower(), {v.lower(): v for v in m.group(2).split(", ")})
            if guess:
                values = {v.lower(): v for v in m.group(2).split(", ")}
                parts.append(f"Vouliez-vous dire « {values[guess]} » ?")

    if stmt in STATEMENT_TOPIC:
        topic = TOPIC_BY_NAME[STATEMENT_TOPIC[stmt]]
        parts.append(f"Syntaxe : {topic.signature}")
        parts.append(f"Aide : help {topic.name}")
    elif msg.startswith("unknown statement"):
        parts.append("Aide : help")
    return "\n".join(parts) if parts else None


def hint_topic(exc) -> Optional[str]:
    """Topic of the help to open for an error."""
    hint = getattr(exc, "hint", None) or ""
    m = re.search(r"Aide : help(?: (\S+))?", hint)
    if not m:
        return None
    return m.group(1) or ""

"""Semantic layer of the DSL: checks a parsed script against the base and runs it.

No visible transaction (grammar rule 12): each statement is validated, then
written at once inside a short internal transaction. A `from` block writes
nothing by itself, each of its items is a statement. The script stops at the
first error; statements already run stay in the base.
"""

from __future__ import annotations

import dataclasses
import re
from datetime import date
import sqlite3
from contextlib import contextmanager
from typing import Iterator, Optional

from . import conclusion_links, journal, queries, question_bounds, relationships, research_log
from .database import CODED_TABLES, next_code, repository_key, resolve
from .dates import DateError, jdn_gregorian, jdn_to_calendar, to_stored
from .dsl.syntax import (
    Citation, Conclude, Confirm, DslSyntaxError, Hypothesize, HypothesisChange, Log, QuestionState, Search, Evidence, FromBlock, MentionBlock, Identify, Link,
    ListQuery, Mention, MentionAge, Mentions, Person, Place, Question, RelationRef, Repository, RoleRef, SetDefaultQuestions, See,
    Redo, Source, StatusChange, Undo, DateSpec, IsoDate,
    parse,
)
from .age_birth import birth_interval, dmy
from .fr import age_text, fr
from .results import Changed, Created, DslError, Undone
from .roles import FACT_TYPE_ROLES, OWN_ROLES, RELATIONSHIP
from .relations import RELATIONS

ATTRIBUTE_LABELS = {
    "given": "Given name",
    "family": "Family name",
    "nickname": "Nickname",
    "occupation": "Occupation",
}
# French words of the attribute types, in the creation message of a conclusion.
ATTRIBUTE_FR = {"Given name": "prénom", "Family name": "nom", "Nickname": "surnom",
                "Occupation": "profession"}


# Fields of the statement nodes that hold a reference to an existing object
# (a code or a local name), as opposed to the code given to a new object.
_REF_FIELDS = frozenset({
    "repository", "source", "parent", "mention", "person", "about", "question", "place",
    "supported_by", "refuted_by", "target", "of", "involvements", "participations", "relations",
    "ages", "subject", "hypothesis", "for_", "found",
})


class Executor:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self._src_lines: list = []
        # Local names (`@fred = person`, `mentions @fred`) -> code given by the application.
        # They live as long as the executor: the script, or the console session.
        self.names: dict = {}
        # The change set of the last input that changed the base (undo / redo).
        self.last_change_set: Optional[int] = None

    # ------------------------------------------------------------------ public

    def run(self, text: str) -> Iterator:
        """Parses then runs a script, yielding one result per statement.

        Raises DslSyntaxError before anything is written if the script does
        not parse, or DslError at the first statement that fails.
        """
        self.last_change_set = None
        try:
            script = parse(text)
            self._src_lines = text.splitlines()
            if len(script.statements) == 1 and isinstance(script.statements[0], (Undo, Redo)):
                yield self._undo(script.statements[0])
                return
            # The whole input is one change set: `undo` cancels it at once.
            # Even when a statement fails, what was written before it is kept
            # and can be undone.
            rec = None
            try:
                with journal.recording(self.conn, text) as rec:
                    for node in script.statements:
                        yield from self._top(node)
            finally:
                if rec is not None and rec.changed:
                    self.last_change_set = rec.id
        except (DslSyntaxError, DslError) as exc:
            from .assist import hint_for   # late import: assist imports this module's deps
            exc.hint = hint_for(exc, self.conn)
            raise

    def _undo(self, node) -> Undone:
        """`undo` / `redo`: replays the journal, then forgets the local names
        of the objects that no longer exist."""
        action = type(node).__name__.lower()
        done = (journal.undo if action == "undo" else journal.redo)(self.conn)
        if done is None:
            return Undone(action, node.line)
        for name, code in list(self.names.items()):
            if resolve(self.conn, code) is None:
                del self.names[name]
        day, _, time = done.entered_at.partition("T")
        y, m, d = day.split("-")
        return Undone(action, node.line, done.change_set, f"{d}/{m}/{y} à {time[:5]}",
                      done.input, done.removed, done.restored, done.modified)

    # ------------------------------------------------------------------ helpers

    def _error(self, message: str, line: int):
        src = self._src_lines[line - 1] if 0 < line <= len(self._src_lines) else None
        raise DslError(message, line, src)

    @contextmanager
    def _tx(self, line: int):
        if self.conn.in_transaction:
            # inside the transaction of an enclosing statement (confirm):
            # it commits or rolls back the whole
            yield
            return
        self.conn.execute("BEGIN")
        try:
            yield
            self.conn.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            self.conn.execute("ROLLBACK")
            self._error(f"rejected by the database: {exc}", line)
        except BaseException:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            raise

    def _one(self, sql: str, args=()):
        return self.conn.execute(sql, args).fetchone()

    def _new_code(self, table: str, code: Optional[str], line: int) -> tuple:
        """Returns (code, generated). A code is unique in the whole base.

        Without a code, or with a local name (`@fred`), the application
        generates the code; the name is bound once the statement succeeded.
        """
        if code is None or code.startswith("@"):
            return next_code(self.conn, table), True
        found = resolve(self.conn, code)
        if found:
            self._error(f"code {code} is already used by a {CODED_TABLES[found[0]][1]}", line)
        return code, False

    def _code_of(self, ref: str, line: int) -> str:
        """The code behind a reference: a local name (`@fred`) or a code."""
        if not ref.startswith("@"):
            return ref
        code = self.names.get(ref)
        if code is None:
            known = ", ".join(sorted(self.names)) or "none yet"
            self._error(f"unknown name {ref} (names defined in this session: {known})", line)
        return code

    def _bind(self, node):
        """The node with every local name used as a reference replaced by its code."""
        if not dataclasses.is_dataclass(node) or isinstance(node, FromBlock):
            return node
        changes = {}
        for f in dataclasses.fields(node):
            if f.name not in _REF_FIELDS and not (f.name == "code" and isinstance(node, See)):
                continue
            value = getattr(node, f.name)
            if isinstance(value, str):
                changes[f.name] = self._code_of(value, node.line)
            elif isinstance(value, tuple):
                changes[f.name] = tuple(
                    dataclasses.replace(v, code=self._code_of(v.code, node.line),
                                        target=self._code_of(v.target, node.line))
                    if isinstance(v, RelationRef)
                    else dataclasses.replace(v, code=self._code_of(v.code, node.line))
                    if isinstance(v, (RoleRef, MentionAge)) else self._code_of(v, node.line)
                    for v in value)
        return dataclasses.replace(node, **changes) if changes else node

    def _ref(self, code: str, tables, line: int) -> str:
        """Code (primary key) of the object named by `code`, which must be of
        one of `tables`."""
        if isinstance(tables, str):
            tables = (tables,)
        found = resolve(self.conn, code)
        if found is None:
            self._error(f"unknown code {code}", line)
        table, ident = found
        if table not in tables:
            expected = " or ".join(CODED_TABLES[t][1] for t in tables)
            self._error(f"{code} is a {CODED_TABLES[table][1]}, expected a {expected}", line)
        return ident

    def _label_id(self, table: str, label: str, line: int) -> int:
        """Id of a reference label (fact type, role, attribute type), any case."""
        row = self._one(f"SELECT id_{table} FROM {table} WHERE label = ? COLLATE NOCASE", (label,))
        if row is None:
            known = ", ".join(r[0] for r in self.conn.execute(f"SELECT label FROM {table} ORDER BY 1"))
            what = table.replace("_", " ")
            self._error(f"unknown {what} '{label}'; known values: {known}", line)
        return row[0]

    def _role_id(self, fact_id: int, label: str, line: int) -> int:
        """Id of a role allowed for the fact type (table fact_type_role)."""
        role = self._label_id("role", label, line)
        if not self._one("SELECT 1 FROM fact_type_role WHERE id_fact_type = ? AND id_role = ?",
                         (fact_id, role)):
            fact_label = self._one("SELECT label FROM fact_type WHERE id_fact_type = ?",
                                   (fact_id,))[0]
            allowed = ", ".join(FACT_TYPE_ROLES.get(fact_label, ()))
            name = self._one("SELECT label FROM role WHERE id_role = ?", (role,))[0]
            self._error(f"role {name} is not allowed for {fact_label}; allowed roles: "
                        f"{allowed or 'none'}", line)
        return role

    def _insert_date(self, spec, bound: str, line: int, *, evidence=None, conclusion=None,
                     hypothesis=None, question=None):
        if spec is None:
            return
        try:
            d = to_stored(spec)
        except DateError as exc:
            self._error(f"invalid date: {exc}", line)
        cal = self._label_id("calendar", d.calendar_label, line)
        self.conn.execute(
            "INSERT INTO genealogical_date (id_calendar, id_evidence, id_conclusion,"
            " id_hypothesis, id_question, bound, year, month, day, qualifier, julian_day_min,"
            " julian_day_max, original_text) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cal, evidence, conclusion, hypothesis, question, bound, d.year, d.month, d.day,
             d.qualifier, d.jd_min, d.jd_max, d.original_text))

    def _insert_attributes(self, table: str, owner_id: int, attributes, line: int):
        for rank, attr in enumerate(attributes, start=1):
            label = attr.type_name if attr.kind == "custom" else ATTRIBUTE_LABELS[attr.kind]
            type_id = self._label_id("attribute_type", label, line)
            self.conn.execute(
                f"INSERT INTO {table}_attribute (id_{table}, rank, id_attribute_type, value)"
                " VALUES (?,?,?,?)", (owner_id, rank, type_id, attr.value))

    # ------------------------------------------------------------------ dispatch

    def _top(self, node) -> Iterator:
        if isinstance(node, FromBlock):
            yield from self._from_block(node, parent=None)
            return
        if isinstance(node, MentionBlock):
            yield from self._mention_block(node, owner=None)
            return
        result = self._statement(node, owner=None)
        # `person` creates the person and its default questions.
        yield from (result if isinstance(result, list) else [result])

    def _from_block(self, node: FromBlock, parent: Optional[tuple]) -> Iterator:
        if node.head is not None:
            # `source "T":` creates the owner of the block, then runs the block.
            created = self._statement(node.head, owner=parent)
            yield created
            table = type(node.head).__name__.lower()
            owner = (table, created.code, created.code)
        else:
            try:
                owner = self._block_owner(node, parent)
            except DslError as exc:
                exc.statement = "from"
                raise
        for item in node.items:
            if isinstance(item, FromBlock):
                yield from self._from_block(item, parent=owner)
            elif isinstance(item, MentionBlock):
                yield from self._mention_block(item, owner)
            else:
                yield from self._block_item(item, owner)

    def _block_item(self, item, owner: tuple) -> Iterator:
        if not isinstance(item, Mentions):
            yield self._statement(item, owner=owner)
            return
        # `mentions @jean as P1 proved, @paul`: one mention, so one statement, per name.
        if owner[0] != "citation":
            try:
                self._error(f"'mentions' is not allowed in 'from {owner[2]}:' "
                            f"(only in a citation block)", item.line)
            except DslError as exc:
                exc.statement = "mentions"
                raise
        identified = {i.mention: i for i in item.identified}
        for name in item.names:
            identify = identified.get(name)
            yield self._statement(Mention(identify.line if identify else item.line, name, identify),
                                  owner=owner)

    def _mention_block(self, node: MentionBlock, owner: Optional[tuple]) -> Iterator:
        """`@peter:`: its evidences belong to the citation of the mention, which
        must be the citation of the enclosing block, if any."""
        try:
            mention = self._ref(self._code_of(node.mention, node.line), "mention", node.line)
            citation = self._one("SELECT id_citation FROM mention WHERE code = ?", (mention,))[0]
            if owner is not None and owner[0] != "citation":
                self._error(f"a mention block ({node.mention}:) is not allowed in "
                            f"'from {owner[2]}:' (only in a citation block)", node.line)
            if owner is not None and owner[1] != citation:
                self._error(f"mention {node.mention} belongs to citation {citation}, "
                            f"not {owner[2]}", node.line)
        except DslError as exc:
            exc.statement = node.items[0].verb if node.items else None
            raise
        for item in node.items:
            result = self._statement(item, owner=("citation", citation, citation))
            # an evidence and the evidences of relationship written under it
            yield from (result if isinstance(result, list) else [result])

    def _block_owner(self, node: FromBlock, parent: Optional[tuple]) -> tuple:
        code = self._code_of(node.owner, node.line)
        found = resolve(self.conn, code)
        if found is None:
            self._error(f"unknown code {node.owner}", node.line)
        table, ident = found
        if parent is None:
            if table not in ("source", "citation", "question"):
                self._error(f"'from {node.owner}:' needs a source, citation or question, "
                            f"not a {CODED_TABLES[table][1]}", node.line)
        else:
            ptable, pid, pcode = parent
            if ptable != "source":
                self._error(f"a block cannot be nested in 'from {pcode}:' "
                            f"(a {CODED_TABLES[ptable][1]})", node.line)
            if table != "citation":
                self._error(f"inside 'from {pcode}:', a nested block must name a "
                            f"citation of {pcode}", node.line)
            src = self._one("SELECT id_source FROM citation WHERE code = ?", (ident,))[0]
            if src != pid:
                self._error(f"citation {node.owner} does not belong to source {pcode}", node.line)
        return (table, ident, code)

    _ALLOWED_IN = {
        "source": (Citation,),
        "citation": (Mention, Evidence),
        "question": (Conclude, Hypothesize, Search, Log),
    }

    def _statement(self, node, owner: Optional[tuple]):
        try:
            result = self._run_statement(self._bind(node), owner)
        except DslError as exc:
            exc.statement = statement_keyword(node)
            raise
        name = getattr(node, "code", None)
        results = result if isinstance(result, list) else [result]
        if isinstance(results[0], Created) and name and name.startswith("@"):
            self.names[name] = results[0].code
            results[0].name = name
        for extra in results[1:]:          # questions named after the person
            if extra.name:
                self.names[extra.name] = extra.code
        return result

    def _run_statement(self, node, owner: Optional[tuple]):
        if owner is not None and not isinstance(node, self._ALLOWED_IN[owner[0]]):
            allowed = {"source": "citations and nested 'from' blocks",
                       "citation": "mentions and mention blocks",
                       "question": "conclusions, hypotheses, searches and notes"}[owner[0]]
            kind = type(node).__name__.lower()
            self._error(f"'{kind}' is not allowed in 'from {owner[2]}:' "
                        f"(a {owner[0]} block takes {allowed})", node.line)
        method = getattr(self, "_" + type(node).__name__.lower())
        return method(node, owner)

    # ------------------------------------------------------------------ source layer

    def _repository(self, n: Repository, owner):
        name = " ".join(n.name.split())
        if not name:
            self._error("a repository needs a name", n.line)
        for known, other in self.conn.execute("SELECT code, name FROM repository"):
            if repository_key(other) == repository_key(name):
                self._error(f"repository {known} already has the name '{other}': "
                            f"use {known}", n.line)
        code, gen = self._new_code("repository", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute("INSERT INTO repository (code, name, address, url) VALUES (?,?,?,?)",
                              (code, name, n.address, n.url))
        return Created("repository", code, n.line, gen)

    def _source(self, n: Source, owner):
        repository = self._ref(n.repository, "repository", n.line)
        code, gen = self._new_code("source", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute(
                "INSERT INTO source (code, title, reference, source_type, classification, url, id_repository)"
                " VALUES (?,?,?,?,?,?,?)",
                (code, n.title, n.reference, n.source_type, n.classification, n.url, repository))
        return Created("source", code, n.line, gen)

    def _citation(self, n: Citation, owner):
        source_id = owner[1] if owner else self._ref(n.source, "source", n.line)
        code, gen = self._new_code("citation", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute(
                "INSERT INTO citation (code, id_source, locator, transcription) VALUES (?,?,?,?)",
                (code, source_id, n.locator, n.text))
        return Created("citation", code, n.line, gen)

    def _place(self, n: Place, owner):
        parent = self._ref(n.parent, "place", n.line) if n.parent else None
        lat = lon = None
        if n.coords:
            lat, lon = n.coords
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                self._error("coords out of range (latitude -90..90, longitude -180..180)", n.line)
        code, gen = self._new_code("place", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute(
                "INSERT INTO place (code, label, place_type, latitude, longitude, id_parent_place)"
                " VALUES (?,?,?,?,?,?)", (code, n.label, n.place_type, lat, lon, parent))
        return Created("place", code, n.line, gen)

    # ------------------------------------------------------------------ evidence layer

    def _mention(self, n: Mention, owner):
        code, gen = self._new_code("mention", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute("INSERT INTO mention (code, id_citation) VALUES (?,?)",
                              (code, owner[1]))
            if n.identify is None:
                return Created("mention", code, n.line, gen)
            # `@jean as P1 proved`: the mention and its identification stand
            # or fall together.
            found = self._bind(dataclasses.replace(n.identify, mention=code))
            self._identify(found, owner)
        person = self._ref(found.person, "person", n.line)
        return Created("mention", code, n.line, gen, identified={
            "person": person, "name": queries.person_label(self.conn, person),
            "status": found.status, "confidence": found.confidence})

    def _evidence_mention(self, ref: str, citation_code: str, line: int) -> str:
        """Code of a mention of an evidence: it must belong to its citation."""
        mid = self._ref(ref, "mention", line)
        row = self._one("SELECT id_citation FROM mention WHERE code = ?", (mid,))
        if row[0] != citation_code:
            self._error(f"mention {ref} belongs to citation {row[0]}, not {citation_code}", line)
        return mid

    def _relation_type(self, label: str, line: int) -> tuple:
        """(id, label, sex) of a link of the closed list (relations.py), any case."""
        row = self._one("SELECT id_relation_type, label, sex FROM relation_type"
                        " WHERE label = ? COLLATE NOCASE", (label,))
        if row is None:
            known = ", ".join(r[0] for r in self.conn.execute(
                "SELECT label FROM relation_type ORDER BY id_relation_type"))
            self._error(f"unknown link '{label}'; known links: {known}", line)
        return tuple(row)

    def _sex_source(self, mid: str, sex: str) -> str:
        """Where the stored sex of a mention comes from: 'E6: Daughter of M8'."""
        row = self._one(
            "SELECT i.id_evidence, r.label, NULL FROM involvement i JOIN role r USING (id_role)"
            " WHERE i.id_mention = ? AND r.sex = ?"
            " UNION ALL SELECT x.id_evidence, t.label, x.id_mention_to FROM mention_relation x"
            " JOIN relation_type t USING (id_relation_type) WHERE x.id_mention = ? AND t.sex = ?"
            " LIMIT 1", (mid, sex, mid, sex))
        if row is None:
            return "stored"
        return f"{row[0]}: {row[1]}" + (f" of {row[2]}" if row[2] else "")

    def _check_sexes(self, given: list, line: int) -> dict:
        """`given`: (mention, sex, what gives it). Returns mention -> sex to
        store. Two sexes for one mention are an error."""
        sexes: dict = {}
        word = {"M": "male", "F": "female"}
        for mid, sex, what in given:
            if mid not in sexes:
                stored = self._one("SELECT sex FROM mention WHERE code = ?", (mid,))[0]
                sexes[mid] = (stored, f"already {word.get(stored)} ({self._sex_source(mid, stored)})"
                              if stored else None)
            have, why = sexes[mid]
            if have is None:
                sexes[mid] = (sex, f"{word[sex]} ({what})")
            elif have != sex:
                self._error(f"mention {mid} is {why}; {what} would make it {word[sex]}", line)
        return {m: s for m, (s, _) in sexes.items()}

    def _evidence(self, n: Evidence, owner):
        """An evidence of a fact, with its roles; each link written under it
        (`@pierre as Father`, `@jean as Uncle of @joseph`) is an evidence of
        relationship of its own, of the quality of the fact unless written
        after the link. `father of @joseph` (fact type Relationship) is one."""
        citation_id, citation_code = owner[1], owner[2]
        fact = self._label_id("fact_type", n.fact_type, n.line)
        is_link = n.fact_type == RELATIONSHIP
        involvements, links, given, converted = [], [], [], []
        for ref in n.involvements:
            mid = self._evidence_mention(ref.code, citation_code, n.line)
            role = self._allowed_role(fact, ref.role)
            if role is None and n.subject and self._is_link_word(ref.role):
                # `@pierre as Father` under a verb: a link towards the subject
                converted.append(RelationRef(ref.code, ref.role, n.subject, ref.quality, ref.kind))
                continue
            if role is None and not self._one("SELECT 1 FROM role WHERE label = ? COLLATE NOCASE",
                                              (ref.role,)):
                allowed = ", ".join(FACT_TYPE_ROLES.get(n.fact_type, ()))
                self._error(f"unknown role or link '{ref.role}'; roles allowed for "
                            f"{n.fact_type}: {allowed or 'none'}; links: see 'help relations'",
                            n.line)
            role = self._role_id(fact, ref.role, n.line)
            if ref.quality or ref.kind:
                self._error(f"{ref.code} as {ref.role}: a quality is written after a link "
                            f"(each link is an evidence of its own), not after a role", n.line)
            involvements.append((mid, role))
            label, sex = self._one("SELECT label, sex FROM role WHERE id_role = ?", (role,))
            if sex:
                given.append((mid, sex, label))
        for ref in converted + list(n.relations):
            mid = self._evidence_mention(ref.code, citation_code, n.line)
            target = self._evidence_mention(ref.target, citation_code, n.line)
            rid, label, sex = self._relation_type(ref.relation, n.line)
            if mid == target:
                self._error(f"a mention cannot be linked to itself ({ref.code} as {label} "
                            f"of {ref.target})", n.line)
            if any((mid, rid, target) == x[:3] for x in links):
                self._error(f"duplicate link: {mid} as {label} of {target}", n.line)
            links.append((mid, rid, target, label, ref.quality, ref.kind))
            if sex:
                given.append((mid, sex, f"{label} of {target}"))
        sexes = self._check_sexes(given, n.line)
        ages = [(self._evidence_mention(a.code, citation_code, n.line), a) for a in n.ages]
        code, gen = self._new_code("evidence", n.code, n.line)
        rel_fact = relationships.fact_id(self.conn)
        created = []
        with self._tx(n.line):
            self.conn.execute(
                "INSERT INTO evidence (code, id_citation, id_fact_type, information_quality,"
                " evidence_kind, description, place_text) VALUES (?,?,?,?,?,?,?)",
                (code, citation_id, fact, n.quality or "undetermined",
                 n.kind or "undetermined", n.note, n.place_text))
            eid = code
            for mid, role in involvements:
                self.conn.execute(
                    "INSERT INTO involvement (id_evidence, id_mention, id_role, id_citation)"
                    " VALUES (?,?,?,?)", (eid, mid, role, citation_id))
            for mid, a in ages:
                self.conn.execute(
                    "INSERT INTO mention_age (id_evidence, id_mention, id_citation, years, months,"
                    " days) VALUES (?,?,?,?,?,?)", (eid, mid, citation_id, a.years, a.months, a.days))
            for mid, sex in sexes.items():
                self.conn.execute("UPDATE mention SET sex = ? WHERE code = ? AND sex IS NULL",
                                  (sex, mid))
            self._insert_attributes("evidence", eid, n.attributes, n.line)
            self._insert_date(n.start, "start", n.line, evidence=eid)
            self._insert_date(n.end, "end", n.line, evidence=eid)
            computed = []
            for mid, _ in involvements:
                person = self._retained_identification(mid)
                if person:
                    computed += self._conclude_evidences(mid, person[0], n.line, eid)
            for mid, _ in ages:
                person = self._retained_identification(mid)
                if person:
                    computed += self._births_from_ages(mid, person[0], eid)
            for i, (mid, rid, target, label, quality, kind) in enumerate(links):
                if is_link:
                    lcode = eid
                else:
                    lcode = next_code(self.conn, "evidence")
                    self.conn.execute(
                        "INSERT INTO evidence (code, id_citation, id_fact_type, information_quality,"
                        " evidence_kind) VALUES (?,?,?,?,?)",
                        (lcode, citation_id, rel_fact, quality or n.quality or "undetermined",
                         kind or n.kind or "undetermined"))
                self.conn.execute(
                    "INSERT INTO mention_relation (id_evidence, id_mention, id_relation_type,"
                    " id_mention_to, id_citation) VALUES (?,?,?,?,?)",
                    (lcode, mid, rid, target, citation_id))
                done = relationships.conclude_evidence(self.conn, lcode)
                words = f"{mid} {RELATIONS[label][2]} {target}"
                if is_link:
                    computed += done
                    created_label = words
                else:
                    created.append(Created("evidence", lcode, n.line, True, label=words,
                                           computed=done or None))
        first = Created("evidence", code, n.line, gen, computed=computed or None,
                        label=created_label if is_link else None)
        return [first, *created] if created else first

    def _allowed_role(self, fact_id: int, label: str):
        """Id of the role `label` when the fact type allows it, else None."""
        row = self._one("SELECT r.id_role FROM role r JOIN fact_type_role f USING (id_role)"
                        " WHERE f.id_fact_type = ? AND r.label = ? COLLATE NOCASE",
                        (fact_id, label))
        return row[0] if row else None

    def _is_link_word(self, label: str) -> bool:
        return self._one("SELECT 1 FROM relation_type WHERE label = ? COLLATE NOCASE",
                         (label,)) is not None

    # ------------------------------------------------------------------ conclusion layer

    def _retained_identification(self, mention_id: int, except_person=None):
        return self._one(
            "SELECT i.id_person FROM identification i"
            " WHERE i.id_mention = ? AND i.status = 'retained' AND i.id_person IS NOT ?",
            (mention_id, except_person))

    def _person(self, n: Person, owner):
        mention_id = None
        if n.mention:
            mention_id = self._ref(n.mention, "mention", n.line)
            other = self._retained_identification(mention_id)
            if other:
                self._error(f"mention {n.mention} is already identified as {other[0]} "
                            f"(retained); reject that identification first", n.line)
        types = self._question_types(n)
        code, gen = self._new_code("person", n.code, n.line)
        created = [Created("person", code, n.line, gen, )]
        with self._tx(n.line):
            self.conn.execute("INSERT INTO person (code) VALUES (?)", (code,))
            pid = code
            if mention_id is not None:
                self.conn.execute(
                    "INSERT INTO identification (id_mention, id_person, status, confidence,"
                    " justification) VALUES (?,?,'retained',?,?)",
                    (mention_id, pid, n.confidence, n.justification))
            # One question per fact type, about the new person, in the same
            # statement: the person never exists without them.
            who = queries.mention_name_of(self.conn, pid) or code
            # the console shows the new person as "P3 Jean Specht", in one pill
            if who != code:
                created[0].label = who
            prefix = n.code if n.code and n.code.startswith("@") else None
            for fact_id, fact in types:
                if fact == RELATIONSHIP:
                    # the father and the mother: one question each
                    for link in ("Father", "Mother"):
                        qcode, label = relationships.new_question(self.conn, (pid,), link)
                        qname = f"{prefix}_{link.lower()}" if prefix else None
                        created.append(Created("question", qcode, n.line, True, qname, label=label))
                    continue
                qcode = next_code(self.conn, "question")
                label = queries.question_label(fact, who)
                self.conn.execute(
                    "INSERT INTO question (code, id_fact_type, label) VALUES (?,?,?)",
                    (qcode, fact_id, label))
                self.conn.execute("INSERT INTO question_person VALUES (?,?)", (qcode, pid))
                qname = f"{prefix}_{re.sub(r'[^A-Za-z0-9]+', '_', fact).strip('_').lower()}" \
                    if prefix else None
                created.append(Created("question", qcode, n.line, True, qname, label=label))
            if mention_id is not None:
                # The conclusions already made from that mention's evidence, and
                # those of its relationship evidences (on the questions above).
                created[0].completions = (self._complete_conclusions(mention_id, pid)
                                          + self._conclude_evidences(mention_id, pid, n.line)
                                          ) or None
                # A birth computed from the ages of the mention (rule 4 quater),
                # once the Birth question exists.
                created[-1].computed = self._births_from_ages(mention_id, pid) or None
        return created if len(created) > 1 else created[0]

    def _complete_conclusions(self, mention: str, person: str) -> list:
        """A mention got its person (retained identification): the conclusions
        whose main evidence holds that mention, and whose participants were
        taken from it, receive the person with the role of the mention (rule
        5 ter). Returns the French lines of the message, {kind, text}:
        ok (completed), skip (not completed, why). A rejected conclusion is
        left untouched and unnamed: rejected conclusions show only in the
        Questions of see P (and in see Q)."""
        found = self.conn.execute(
            "SELECT k.code, k.status, k.participants_written, q.label, q.id_fact_type,"
            " e.code, e.id_fact_type, k.relations_written FROM conclusion k"
            " JOIN evidence e ON e.code = k.id_main_evidence"
            " JOIN question q ON q.code = k.id_question"
            " WHERE e.code IN (SELECT id_evidence FROM involvement WHERE id_mention = ?"
            "  UNION SELECT id_evidence FROM mention_relation"
            "  WHERE id_mention = ? OR id_mention_to = ?)"
            # not the births computed from an age: their person is set (rule 4 quater)
            " AND NOT EXISTS (SELECT 1 FROM genealogical_date d WHERE d.id_conclusion = k.code"
            "  AND d.original_text IS NOT NULL)"
            " ORDER BY k.code COLLATE code_order", (mention, mention, mention)).fetchall()
        rows = [(*k, role_id, label, kinship) for k in found
                for m, role_id, label, kinship in self._evidence_roles(k[5]) if m == mention]
        lines, seen = [], set()
        who = queries._person_name(self.conn, person) or queries.mention_name_of(self.conn, person)
        for (kid, status, written, qlabel, fact, evidence, ev_fact, _,
             role_id, role_label, kinship) in rows:
            if kid in seen:
                continue
            title = f"{kid} · {qlabel}" if qlabel else kid
            if status == "rejected":
                seen.add(kid)
                continue
            if written:
                seen.add(kid)
                lines.append({"kind": "skip", "text": f"{title} non complétée : "
                                                     "participants écrits dans la conclusion"})
                continue
            allowed = {r[0]: (r[1], r[2]) for r in self.conn.execute(
                "SELECT r.id_role, r.label, r.kinship FROM fact_type_role f"
                " JOIN role r USING (id_role) WHERE f.id_fact_type = ? ORDER BY r.id_role",
                (fact,))}
            target = self._target_role(role_id, role_label, kinship, ev_fact == fact, allowed)
            if target is None:
                continue        # no equivalent role: reported when concluding
            seen.add(kid)
            if self._one("SELECT 1 FROM participation WHERE id_conclusion = ? AND id_person = ?",
                         (kid, person)):
                continue
            target_label, target_kinship = self._one(
                "SELECT label, kinship FROM role WHERE id_role = ?", (target,))
            role_fr = fr(target_label).lower()
            if target_kinship:
                # A role with a kinship (father, mother, spouse...) is held once.
                holder = self._one("SELECT id_person FROM participation"
                                   " WHERE id_conclusion = ? AND id_role = ?", (kid, target))
                if holder:
                    lines.append({"kind": "skip", "text": f"{title} non complétée : le rôle "
                                                         f"{role_fr} est déjà tenu par {holder[0]}"})
                    continue
            self.conn.execute("INSERT INTO participation VALUES (?,?,?)", (kid, person, target))
            name = f"{who} ({person}, {role_fr})" if who else f"{person} ({role_fr})"
            lines.append({"kind": "ok", "text": f"complété {title} : {name}, d'après {evidence}"})
        # The links between persons (rule 5 quater), once the roles are in.
        for kid, status, _, qlabel, _, evidence, _, links_written in found:
            if status == "rejected" or not self._one(
                    "SELECT 1 FROM mention_relation WHERE id_evidence = ?"
                    " AND ? IN (id_mention, id_mention_to)", (evidence, mention)):
                continue
            title = f"{kid} · {qlabel}" if qlabel else kid
            if links_written:
                lines.append({"kind": "skip", "text": f"{title} : liens non complétés, "
                                                     "liens écrits dans la conclusion"})
                continue
            for a, label, b in conclusion_links.take(self.conn, kid, evidence)["taken"]:
                lines.append({"kind": "ok", "text": f"complété {title} : lien {self._who(a)} "
                                                   f"{RELATIONS[label][2]} {self._who(b)}, "
                                                   f"d'après {evidence}"})
        # The relationship evidences of the mention conclude their link.
        lines += relationships.conclude_mention(self.conn, mention)
        return lines

    def _conclude_evidences(self, mention: str, person: str, line: int,
                            evidence: Optional[str] = None) -> list:
        """The mention has its person (retained identification): each fact
        evidence where it holds the principal role (born, buried, worked as...)
        makes a proposed, possible conclusion on the question of the same fact
        type already linked to the person, taking from the evidence what
        conclude would take (rule 5 sexies). Nothing is done when the person
        has no such question, or when the evidence already supports or
        refutes a conclusion of that type where the person takes part.
        Returns the French lines of the message, {kind, text}."""
        where, args = "i.id_mention = ?", [mention]
        if evidence is not None:
            where += " AND i.id_evidence = ?"
            args.append(evidence)
        rows = self.conn.execute(
            "SELECT DISTINCT e.code, e.id_fact_type, f.label FROM involvement i"
            " JOIN evidence e ON e.code = i.id_evidence JOIN fact_type f USING (id_fact_type)"
            " JOIN role r ON r.id_role = i.id_role"
            f" WHERE {where} AND f.label <> ? AND r.label IN ({','.join('?' * len(OWN_ROLES))})"
            " ORDER BY e.code COLLATE code_order",
            (*args, RELATIONSHIP, *sorted(OWN_ROLES))).fetchall()
        lines = []
        for eid, fact, fact_label in rows:
            if self._one("SELECT 1 FROM conclusion k JOIN question q ON q.code = k.id_question"
                         " JOIN conclusion_evidence ce ON ce.id_conclusion = k.code"
                         " JOIN participation p ON p.id_conclusion = k.code"
                         " WHERE q.id_fact_type = ? AND ce.id_evidence = ? AND p.id_person = ?",
                         (fact, eid, person)):
                continue        # already concluded (or completed, rule 5 ter)
            question = self._person_question(person, fact, eid, fact_label, line)
            if question is None:
                continue
            qcode, qlabel, created = question
            if created:
                lines.append({"kind": "ok", "text": f"question {qcode} créée : « {qlabel} », "
                                                   f"d'après la date de {eid}"})
            fake = dataclasses.make_dataclass("Auto", ["start", "end", "attributes", "line"])(
                None, None, [], line)
            inherit = self._inherit(eid, fact, fake, [], None, strict=False)
            participants = inherit["participants"] or []
            if person not in {p for p, _ in participants}:
                continue        # the mention's role has no equivalent
            kid = next_code(self.conn, "conclusion")
            self.conn.execute(
                "INSERT INTO conclusion (code, id_question, status, confidence, id_place,"
                " id_main_evidence, participants_written, relations_written)"
                " VALUES (?,?,'proposed','possible',?,?,0,0)",
                (kid, qcode, inherit["place"], eid))
            self.conn.execute("INSERT INTO conclusion_evidence VALUES (?,?,'supports')", (kid, eid))
            for pid, role in dict.fromkeys(participants):
                self.conn.execute("INSERT INTO participation VALUES (?,?,?)", (kid, pid, role))
            if inherit["dates"]:
                self.conn.execute(
                    "INSERT INTO genealogical_date (id_calendar, id_conclusion, bound, year,"
                    " month, day, qualifier, julian_day_min, julian_day_max)"
                    " SELECT id_calendar, ?, bound, year, month, day, qualifier,"
                    " julian_day_min, julian_day_max FROM genealogical_date"
                    " WHERE id_evidence = ?", (kid, eid))
            if inherit["attributes"]:
                self.conn.execute(
                    "INSERT INTO conclusion_attribute (id_conclusion, rank, id_attribute_type,"
                    " value) SELECT ?, rank, id_attribute_type, value FROM evidence_attribute"
                    " WHERE id_evidence = ?", (kid, eid))
            title = f"{kid} · {qlabel}" if qlabel else kid
            taken = " ; ".join(inherit["taken"])
            lines.append({"kind": "ok", "text": f"conclu {title} d'après {eid}, proposée, "
                                               f"possible" + (f" : {taken}" if taken else "")})
            lines += [{"kind": "skip", "text": f"{kid} : {s.removesuffix(' : ajoutez at LIEU')}"}
                      for s in inherit["skipped"]]
        return lines

    def _person_question(self, person: str, fact: int, evidence: str,
                         fact_label: Optional[str] = None, line: int = 0):
        """(code, label, created) of the person's question of that fact type
        whose other persons are all persons of the evidence (a marriage with
        another spouse does not answer), the one with most of them first (a
        marriage of the two spouses), else the first by code; None when there
        is none. Among them, a question bounded in time takes the evidence
        when its bound holds the date of the evidence, the narrowest first;
        a question without a bound takes the others (grammar 0.37). A dated
        evidence of a periodic type (occupation, residence) that no bound
        holds creates the question of its year (« Profession de Jean Muller
        en 1785 »)."""
        persons = ("SELECT d.id_person FROM identification d JOIN involvement i"
                   " ON i.id_mention = d.id_mention WHERE d.status = 'retained'"
                   " AND i.id_evidence = ?")
        rows = self.conn.execute(
            "SELECT q.code, q.label FROM question q JOIN question_person qp ON qp.id_question = q.code"
            " WHERE qp.id_person = ? AND q.id_fact_type = ?"
            " AND NOT EXISTS (SELECT 1 FROM question_person o WHERE o.id_question = q.code"
            f"  AND o.id_person <> ? AND o.id_person NOT IN ({persons}))"
            " ORDER BY (SELECT COUNT(*) FROM question_person o WHERE o.id_question = q.code) DESC,"
            " q.code COLLATE code_order",
            (person, fact, person, evidence)).fetchall()
        labels = dict(rows)
        point = question_bounds.date_point(self.conn, "id_evidence", evidence)
        code, unmatched = question_bounds.choose(self.conn, [r[0] for r in rows], point)
        if unmatched and fact_label in question_bounds.PERIODIC_TYPES:
            year = jdn_to_calendar(int(point), "gregorian")[0]
            code = next_code(self.conn, "question")
            name = queries.mention_name_of(self.conn, person) or person
            label = f"{queries.question_label(fact_label, name)} en {year}"
            self.conn.execute("INSERT INTO question (code, id_fact_type, label) VALUES (?,?,?)",
                              (code, fact, label))
            self.conn.execute("INSERT INTO question_person VALUES (?,?)", (code, person))
            self._insert_date(DateSpec(IsoDate(year)), "start", line, question=code)
            return code, label, True
        return (code, labels[code], False) if code is not None else None

    def _births_from_ages(self, mention: str, person: str, evidence: Optional[str] = None) -> list:
        """The mention has its person (retained identification): each age
        given to it by an evidence (`age 60y`) makes a proposed, possible
        conclusion on the person's Birth question, even when the question
        already has conclusions (rule 4 quater). A birth already computed
        (same question, main evidence and interval) is not computed again. Returns
        the French lines of the message, {kind, text}."""
        where, args = "a.id_mention = ?", [mention]
        if evidence is not None:
            where += " AND a.id_evidence = ?"
            args.append(evidence)
        ages = self.conn.execute(
            "SELECT a.id_evidence, a.years, a.months, a.days, ft.label, ro.label"
            " FROM mention_age a JOIN evidence e ON e.code = a.id_evidence"
            " JOIN fact_type ft USING (id_fact_type)"
            " LEFT JOIN involvement i ON i.id_evidence = a.id_evidence AND i.id_mention = a.id_mention"
            " LEFT JOIN role ro ON ro.id_role = i.id_role"
            f" WHERE {where} GROUP BY a.id_evidence ORDER BY a.id_evidence COLLATE code_order",
            args).fetchall()
        lines = []
        if not ages:
            return lines
        birth = self._one("SELECT id_fact_type FROM fact_type WHERE label = 'Birth'")[0]
        child = self._one("SELECT id_role FROM role WHERE label = 'Child'")[0]
        gregorian = self._label_id("calendar", "Gregorian", 0)
        for eid, years, months, days, fact, role in ages:
            age = age_text(years, months, days)
            when = self._one(
                "SELECT julian_day_min, julian_day_max FROM genealogical_date"
                " WHERE id_evidence = ? AND bound = 'start'", (eid,))
            if when is None or when[0] is None or when[1] is None:
                lines.append({"kind": "skip", "text": f"naissance non calculée d'après {eid} "
                                                     f"({age}) : la preuve n'a pas de date précise"})
                continue
            computed = birth_interval(when[0], when[1], years, months, days)
            if computed is None:
                continue
            first, last, short = computed
            question = self._birth_question(person, birth)
            lo, hi = jdn_gregorian(first.year, first.month, first.day), \
                jdn_gregorian(last.year, last.month, last.day)
            if self._one("SELECT 1 FROM conclusion k JOIN genealogical_date d"
                         " ON d.id_conclusion = k.code AND d.bound = 'start'"
                         " WHERE k.id_question = ? AND k.id_main_evidence = ?"
                         " AND d.original_text IS NOT NULL AND d.julian_day_min = ?"
                         " AND d.julian_day_max = ?", (question[0], eid, lo, hi)):
                continue        # already computed
            between = f"entre le {dmy(first)} et le {dmy(last)}" if first != last \
                else f"le {dmy(last)}"
            on = queries._dates(self.conn, "id_evidence", eid, "fr")["start"]["text"]
            holder = f"{fr(role).lower()} à {age}" if role else age
            because = (f"calculée d'après {eid} ({fr(fact).lower()} : {on}, {holder}) : "
                       f"naissance {between}")
            kid = next_code(self.conn, "conclusion")
            self.conn.execute(
                "INSERT INTO conclusion (code, id_question, status, confidence, justification,"
                " id_main_evidence, participants_written, relations_written)"
                " VALUES (?,?,'proposed','possible',?,?,1,1)", (kid, question[0], because, eid))
            self.conn.execute("INSERT INTO conclusion_evidence VALUES (?,?,'supports')", (kid, eid))
            self.conn.execute("INSERT INTO participation VALUES (?,?,?)", (kid, person, child))
            self.conn.execute(
                "INSERT INTO genealogical_date (id_calendar, id_conclusion, bound, year, month,"
                " day, qualifier, julian_day_min, julian_day_max, original_text)"
                " VALUES (?,?,'start',?,?,?,?,?,?,?)",
                (gregorian, kid, first.year, first.month, first.day,
                 "exact" if lo == hi else "between", lo, hi, short))
            title = f"{kid} · {question[1]}" if question[1] else kid
            made = " (question créée)" if question[2] else ""
            lines.append({"kind": "ok", "text": f"conclu {title}{made} : {short}, proposée, "
                                               f"possible ; {because}"})
        return lines

    def _birth_question(self, person: str, birth: int) -> tuple:
        """(code, label, created) of the person's Birth question, created
        when the person has none."""
        row = self._one(
            "SELECT q.code, q.label FROM question q JOIN question_person qp ON qp.id_question = q.code"
            " WHERE qp.id_person = ? AND q.id_fact_type = ? ORDER BY q.code COLLATE code_order"
            " LIMIT 1", (person, birth))
        if row:
            return row[0], row[1], False
        code = next_code(self.conn, "question")
        label = queries.question_label("Birth", queries.mention_name_of(self.conn, person) or person)
        self.conn.execute("INSERT INTO question (code, id_fact_type, label) VALUES (?,?,?)",
                          (code, birth, label))
        self.conn.execute("INSERT INTO question_person VALUES (?,?)", (code, person))
        return code, label, True

    def _question_types(self, n: Person) -> list:
        """[(id, label)] of the default fact types (`set default questions`):
        every new person gets one question of each, in the order of the
        questions of a person."""
        rows = self.conn.execute(
            "SELECT id_fact_type, label FROM fact_type WHERE default_question = 1").fetchall()
        order = [t for t, _ in queries.question_fact_types(self.conn)]
        return sorted(rows, key=lambda r: order.index(r[1]))

    def _setdefaultquestions(self, n: SetDefaultQuestions, owner):
        ids = [self._label_id("fact_type", t, n.line) for t in n.fact_types]
        with self._tx(n.line):
            self.conn.execute("UPDATE fact_type SET default_question = 0")
            for i in ids:
                self.conn.execute(
                    "UPDATE fact_type SET default_question = 1 WHERE id_fact_type = ?", (i,))
        chosen = [t for t, d in queries.question_fact_types(self.conn) if d]
        return Changed("default questions: " + (", ".join(chosen) or "none"), n.line)

    def _identify(self, n: Identify, owner):
        mid = self._ref(n.mention, "mention", n.line)
        pid = self._ref(n.person, "person", n.line)
        status = n.status or "proposed"
        if status == "retained":
            other = self._retained_identification(mid, except_person=pid)
            if other:
                self._error(f"mention {n.mention} is already identified as {other[0]} "
                            f"(retained); first write: reject {n.mention} as {other[0]}", n.line)
        exists = self._one("SELECT 1 FROM identification WHERE id_mention = ? AND id_person = ?",
                           (mid, pid))
        with self._tx(n.line):
            if exists:
                self.conn.execute(
                    "UPDATE identification SET status = ?, confidence = ?,"
                    " justification = COALESCE(?, justification)"
                    " WHERE id_mention = ? AND id_person = ?",
                    (status, n.confidence, n.justification, mid, pid))
            else:
                self.conn.execute(
                    "INSERT INTO identification (id_mention, id_person, status, confidence,"
                    " justification) VALUES (?,?,?,?,?)",
                    (mid, pid, status, n.confidence, n.justification))
            completions = (self._complete_conclusions(mid, pid)
                           + self._conclude_evidences(mid, pid, n.line)
                           + self._births_from_ages(mid, pid)) if status == "retained" else []
        verb = "updated" if exists else "added"
        return Changed(f"identification {n.mention} as {n.person} {verb} "
                       f"[{status}, {n.confidence}]", n.line, completions=completions or None)

    def _question(self, n: Question, owner):
        fact = self._label_id("fact_type", n.fact_type, n.line)
        persons = [self._ref(c, "person", n.line) for c in n.about]
        persons = list(dict.fromkeys(persons))
        label = n.label
        if label is None:
            # Label omitted: generated like the default questions of a person
            # (« Naissance de Jean Muller »), the type alone without a person.
            stored = self._one("SELECT label FROM fact_type WHERE id_fact_type = ?", (fact,))[0]
            names = [queries.mention_name_of(self.conn, pid) or pid for pid in persons]
            label = queries.question_label(stored, queries.join_names(names)) if names \
                else fr(stored)
        code, gen = self._new_code("question", n.code, n.line)
        moved = []
        with self._tx(n.line):
            self.conn.execute(
                "INSERT INTO question (code, id_fact_type, label) VALUES (?,?,?)",
                (code, fact, label))
            for pid in persons:
                self.conn.execute("INSERT INTO question_person VALUES (?,?)", (code, pid))
            self._insert_date(n.start, "start", n.line, question=code)
            self._insert_date(n.end, "end", n.line, question=code)
            bound = question_bounds.bound_text(self.conn, code)
            if bound is not None:
                if n.label is None:
                    # « Profession de Jean Muller en 1785 »
                    label = f"{label} {bound}"
                    self.conn.execute("UPDATE question SET label = ? WHERE code = ?", (label, code))
                moved = self._move_automatic(code, fact, persons)
        return Created("question", code, n.line, gen,
                       label=label if n.label is None else None, completions=moved or None)

    def _move_automatic(self, question: str, fact: int, persons: list) -> list:
        """A question bounded in time takes, from the other questions of its
        group (same fact type, same persons), the automatic conclusions still
        as they were made (rule 5 sexies) whose date its bound holds, when
        their question has no bound or a wider one (grammar 0.37). Returns
        the French lines of the message."""
        rng = question_bounds.bound_range(self.conn, question)
        lines = []
        for other in question_bounds.person_group(self.conn, persons, fact, question):
            orng = question_bounds.bound_range(self.conn, other)
            if orng is not None and question_bounds.width(orng) <= question_bounds.width(rng):
                continue
            for kid, eid in self.conn.execute(
                    "SELECT code, id_main_evidence FROM conclusion WHERE id_question = ?"
                    " ORDER BY code COLLATE code_order", (other,)).fetchall():
                if self._automatic_conclusion(other, eid) != kid:
                    continue
                point = question_bounds.date_point(self.conn, "id_conclusion", kid)
                if point is None or not question_bounds.contains(rng, point):
                    continue
                self.conn.execute("UPDATE conclusion SET id_question = ? WHERE code = ?",
                                  (question, kid))
                self.conn.execute("UPDATE research_event SET id_question = ?"
                                  " WHERE subject = 'conclusion' AND code = ?", (question, kid))
                lines.append({"kind": "ok", "text": f"déplacé {kid} de {other} vers {question}, "
                                                   "d'après sa date"})
        return lines

    def _retained_conclusion(self, question_id: int, except_id=None):
        return self._one(
            "SELECT code FROM conclusion WHERE id_question = ? AND status = 'retained'"
            " AND code IS NOT ?", (question_id, except_id))

    def _conclude(self, n: Conclude, owner):
        if owner is not None:
            qid, qcode = owner[1], owner[2]
        else:
            qid, qcode = self._ref(n.question, "question", n.line), n.question
        status = n.status or "proposed"
        if status == "retained":
            other = self._retained_conclusion(qid)
            if other:
                self._error(f"question {qcode} already has a retained conclusion ({other[0]}); "
                            f"reject it first", n.line)
        supports = [self._ref(c, "evidence", n.line) for c in n.supported_by]
        refutes = [self._ref(c, "evidence", n.line) for c in n.refuted_by]
        both = set(n.supported_by) & set(n.refuted_by)
        if both:
            self._error(f"evidence {', '.join(sorted(both))} cannot both support and refute "
                        "the conclusion", n.line)
        place = self._ref(n.place, "place", n.line) if n.place else None
        fact = self._one("SELECT id_fact_type FROM question WHERE code = ?", (qid,))[0]
        participants = [(self._ref(r.code, "person", n.line),
                         self._role_id(fact, r.role, n.line)) for r in n.participations]
        written_links = self._written_links(n)
        if written_links and fact != relationships.fact_id(self.conn):
            self._error("a link between persons is concluded on a question of type "
                        "Relationship (question Relationship about P…), not in the "
                        "conclusion of a fact", n.line)
        # What is not written is taken from the main evidence (rule 5 bis).
        inherit = self._inherit(supports[0], fact, n, participants, place)
        if inherit["participants"] is not None:
            participants = inherit["participants"]
        if inherit["place"] is not None:
            place = inherit["place"]
        # The automatic conclusions of its supporting evidences, left as made
        # (rule 5 sexies), give way to the written one, which takes the code
        # of that of its main evidence.
        autos = [(eid, k) for eid in dict.fromkeys(supports)
                 for k in [self._automatic_conclusion(qid, eid)] if k]
        auto = autos[0][1] if autos and autos[0][0] == supports[0] and not n.code else None
        code, gen = (auto, True) if auto else self._new_code("conclusion", n.code, n.line)
        with self._tx(n.line):
            kid = code
            for _, k in autos:
                self.conn.execute("DELETE FROM conclusion WHERE code = ?", (k,))
            self.conn.execute(
                "INSERT INTO conclusion (code, id_question, status, confidence, justification,"
                " description, id_place, id_main_evidence, participants_written,"
                " relations_written) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (code, qid, status, n.confidence, n.because, n.note, place,
                 supports[0], 1 if n.participations else 0, 1 if n.relations else 0))
            for eid in dict.fromkeys(supports):
                self.conn.execute("INSERT INTO conclusion_evidence VALUES (?,?,'supports')",
                                  (kid, eid))
            for eid in dict.fromkeys(refutes):
                self.conn.execute("INSERT INTO conclusion_evidence VALUES (?,?,'refutes')",
                                  (kid, eid))
            for pid, role in dict.fromkeys(participants):
                self.conn.execute("INSERT INTO participation VALUES (?,?,?)", (kid, pid, role))
            links = self._conclusion_links(kid, supports[0], written_links, inherit)
            self._insert_attributes("conclusion", kid, n.attributes, n.line)
            self._insert_date(n.start, "start", n.line, conclusion=kid)
            self._insert_date(n.end, "end", n.line, conclusion=kid)
            if inherit["dates"]:
                self.conn.execute(
                    "INSERT INTO genealogical_date (id_calendar, id_conclusion, bound, year,"
                    " month, day, qualifier, julian_day_min, julian_day_max)"
                    " SELECT id_calendar, ?, bound, year, month, day, qualifier,"
                    " julian_day_min, julian_day_max FROM genealogical_date"
                    " WHERE id_evidence = ?", (kid, supports[0]))
            if inherit["attributes"]:
                self.conn.execute(
                    "INSERT INTO conclusion_attribute (id_conclusion, rank, id_attribute_type,"
                    " value) SELECT ?, rank, id_attribute_type, value FROM evidence_attribute"
                    " WHERE id_evidence = ?", (kid, supports[0]))
        if autos:
            inherit["skipped"].insert(0, "remplace " + ", ".join(
                f"la conclusion automatique {k} d'après {eid}" for eid, k in autos))
        return Created("conclusion", code, n.line, gen,
                       inherited=(f"repris de {supports[0]} : " + " ; ".join(inherit["taken"])
                                  if inherit["taken"] else None),
                       skipped=inherit["skipped"] or None, links=links or None)

    def _automatic_conclusion(self, question: str, evidence: str):
        """Code of the automatic conclusion (rule 5 sexies) of that question
        and main evidence, still as it was made: proposed, possible, no
        justification nor note, no other evidence, no link to another
        conclusion, not a computed birth. None when there is none."""
        row = self._one(
            "SELECT k.code FROM conclusion k WHERE k.id_question = ? AND k.id_main_evidence = ?"
            " AND k.status = 'proposed' AND k.confidence = 'possible'"
            " AND k.justification IS NULL AND k.description IS NULL"
            " AND k.participants_written = 0 AND k.relations_written = 0"
            " AND (SELECT COUNT(*) FROM conclusion_evidence ce WHERE ce.id_conclusion = k.code) = 1"
            " AND NOT EXISTS (SELECT 1 FROM conclusion_link l"
            "  WHERE k.code IN (l.id_conclusion_from, l.id_conclusion_to))"
            " AND NOT EXISTS (SELECT 1 FROM genealogical_date d WHERE d.id_conclusion = k.code"
            "  AND d.original_text IS NOT NULL)"
            " ORDER BY k.code COLLATE code_order LIMIT 1", (question, evidence))
        return row[0] if row else None

    def _who(self, person: str) -> str:
        """« Jean Muller (P1) », or the code alone without a name."""
        name = queries._person_name(self.conn, person) or queries.mention_name_of(self.conn, person)
        return f"{name} ({person})" if name else person

    def _mention_or_person(self, mention: str) -> str:
        """A mention of a link, by its person when it has one (retained)."""
        person = self._retained_identification(mention)
        return self._who(person[0]) if person else mention

    def _written_links(self, n: Conclude) -> list:
        """[(person, id_relation_type, label, person)] written in `conclude`
        (`P1 as Son of P2`, rule 5 quater)."""
        out = []
        for ref in n.relations:
            a = self._ref(ref.code, "person", n.line)
            b = self._ref(ref.target, "person", n.line)
            rid, label, _ = self._relation_type(ref.relation, n.line)
            if a == b:
                self._error(f"a person cannot be linked to itself ({ref.code} as {label} "
                            f"of {ref.target})", n.line)
            if any((a, rid, b) == (x, y, z) for x, y, _, z in out):
                self._error(f"duplicate link: {a} as {label} of {b}", n.line)
            out.append((a, rid, label, b))
        return out

    def _conclusion_links(self, kid: str, evidence: str, written: list, inherit: dict) -> list:
        """Writes the links between persons of a new conclusion: those written
        in `conclude`, else those of its main evidence (rule 5 quater).
        Returns the French lines of the message; what is not taken goes to
        the skipped lines of `inherit`."""
        if written:
            for a, rid, _, b in written:
                self.conn.execute("INSERT INTO conclusion_relation (id_conclusion, id_person,"
                                  " id_relation_type, id_person_to) VALUES (?,?,?,?)",
                                  (kid, a, rid, b))
            lines = [f"lien écrit : {self._who(a)} {RELATIONS[label][2]} {self._who(b)}"
                     for a, _, label, b in written]
            if self._one("SELECT 1 FROM mention_relation WHERE id_evidence = ?", (evidence,)):
                lines.append(f"liens de {evidence} non repris : liens écrits dans la conclusion")
            return lines
        got = conclusion_links.take(self.conn, kid, evidence)
        for frm, label, to, missing in got["waiting"]:
            inherit["skipped"].append(
                f"lien {self._mention_or_person(frm)} {RELATIONS[label][2]} "
                f"{self._mention_or_person(to)} non repris : aucune identification retenue "
                f"pour {', '.join(missing)} ; il sera complété avec elle")
        for frm, label, to, person in got["same"]:
            inherit["skipped"].append(f"lien {frm} {RELATIONS[label][2]} {to} non repris : "
                                      f"les deux mentions sont identifiées à {person}")
        return [f"lien repris de {evidence} : {self._who(a)} {RELATIONS[label][2]} {self._who(b)}"
                for a, label, b in got["taken"]]

    def _inherit(self, evidence: str, fact: int, n: Conclude, written_participants,
                 written_place, strict: bool = True) -> dict:
        """What a conclusion takes from its main evidence. Each category
        (participants, date, place, attributes) is taken whole, unless the
        statement writes at least one clause of it. Same fact type: everything;
        other fact type: the participants only, through the kinship of their
        roles. Values are copied (the conclusion does not follow later changes).
        `taken` and `skipped` are the French lines shown in the creation message."""
        ev_fact, place_text = self._one(
            "SELECT id_fact_type, place_text FROM evidence WHERE code = ?", (evidence,))
        same = ev_fact == fact
        out = {"participants": None, "place": None, "dates": False, "attributes": False,
               "taken": [], "skipped": []}
        if not written_participants:
            out["participants"] = self._inherit_participants(evidence, fact, same, n.line, out,
                                                             strict)
        if not same:
            return out
        if n.start is None and n.end is None:
            dates = queries._dates(self.conn, "id_evidence", evidence, "fr")
            if dates:
                out["dates"] = True
                text = dates["start"]["text"] if "start" in dates else ""
                if "end" in dates:
                    text += f"{' ' if text else ''}jusqu'à {dates['end']['text']}"
                out["taken"].append(text)
        if written_place is None and place_text:
            rows = self.conn.execute(
                "SELECT code, label FROM place WHERE label = ? COLLATE NOCASE ORDER BY code",
                (place_text.strip(),)).fetchall()
            if len(rows) == 1:
                out["place"] = rows[0][0]
                out["taken"].append(f"{rows[0][1]} ({rows[0][0]})")
            else:
                why = "aucun lieu de ce nom" if not rows else \
                    "plusieurs lieux de ce nom : " + ", ".join(r[0] for r in rows)
                out["skipped"].append(f"lieu « {place_text} » non repris ({why}) : "
                                      "ajoutez at LIEU")
        if not n.attributes:
            attrs = queries._attributes(self.conn, "evidence", evidence)
            if attrs:
                out["attributes"] = True
                out["taken"].append(", ".join(f"{ATTRIBUTE_FR.get(a['type'], a['type'])} « {a['value']} »"
                                              for a in attrs))
        return out

    @staticmethod
    def _target_role(role_id: int, label: str, kinship, same: bool, allowed: dict):
        """The role, in a conclusion, of a mention having `role_id` in its main
        evidence (rule 5 bis): the same role for the same fact type, else the
        role of the same kinship allowed for the question (None: no equivalent)."""
        if same:
            return role_id
        if role_id in allowed and (kinship or label in OWN_ROLES):
            return role_id
        return next((i for i, (_, k) in allowed.items() if kinship and k == kinship), None)

    def _evidence_roles(self, evidence: str) -> list:
        """[(mention, id_role, label, kinship)] of an evidence: its roles."""
        return [tuple(r) for r in self.conn.execute(
            "SELECT i.id_mention, r.id_role, r.label, r.kinship FROM involvement i"
            " JOIN role r USING (id_role) WHERE i.id_evidence = ?"
            " ORDER BY i.rowid", (evidence,))]

    def _inherit_participants(self, evidence: str, fact: int, same: bool, line: int,
                              out: dict, strict: bool = True) -> list:
        rows = self._evidence_roles(evidence)
        allowed = {r[0]: (r[1], r[2]) for r in self.conn.execute(
            "SELECT r.id_role, r.label, r.kinship FROM fact_type_role f JOIN role r USING (id_role)"
            " WHERE f.id_fact_type = ? ORDER BY r.id_role", (fact,))}
        participants, shown = [], []
        for mention, role_id, label, kinship in rows:
            target = self._target_role(role_id, label, kinship, same, allowed)
            if target is None:
                fact_label = self._one("SELECT label FROM fact_type WHERE id_fact_type = ?",
                                       (fact,))[0]
                out["skipped"].append(f"{mention} ({fr(label).lower()}) non repris : "
                                      f"pas de rôle équivalent pour {fr(fact_label)}")
                continue
            target_label = allowed[target][0] if target in allowed else label
            person = self._retained_identification(mention)
            if person is None:
                if strict and target_label in OWN_ROLES:
                    self._error(f"mention {mention} ({label}) of evidence {evidence} has no "
                                f"retained identification: first write 'identify {mention} as "
                                f"PERSON retained ...', or write the participants "
                                f"('PERSON as {target_label}')", line)
                out["skipped"].append(f"{mention} ({fr(label).lower()}) non repris : "
                                      f"aucune identification retenue (identify {mention} as …)")
                continue
            pid = person[0]
            participants.append((pid, target))
            who = queries._person_name(self.conn, pid) or queries.mention_name_of(self.conn, pid)
            role_fr = fr(target_label).lower()
            shown.append(f"{who} ({pid}, {role_fr})" if who else f"{pid} ({role_fr})")
        if shown:
            out["taken"].insert(0, ", ".join(shown))
        return participants

    # ------------------------------------------------------------------ hypotheses

    def _default_participants(self, qid: str, fact: int) -> list:
        """[(person, id_role)] of an hypothesis that writes none: the persons
        of the question take the principal role of its fact type (the child
        of a birth, the deceased, the holder); for a marriage, the husband
        or the wife after their known sex. None for a judgment, a link."""
        label = self._one("SELECT label FROM fact_type WHERE id_fact_type = ?", (fact,))[0]
        persons = [r[0] for r in self.conn.execute(
            "SELECT id_person FROM question_person WHERE id_question = ?"
            " ORDER BY id_person COLLATE code_order", (qid,))]
        allowed = FACT_TYPE_ROLES.get(label, ())
        out = []
        if label in ("Marriage", "Banns"):
            for pid in persons:
                sex = queries.person_sex(self.conn, pid)["value"]
                role = {"M": "Husband", "F": "Wife"}.get(sex)
                if role:
                    out.append((pid, self._label_id("role", role, 0)))
        elif allowed and allowed[0] in OWN_ROLES and len(persons) == 1:
            out.append((persons[0], self._label_id("role", allowed[0], 0)))
        return out

    def _hypothesize(self, n: Hypothesize, owner):
        if owner is not None:
            qid, qcode = owner[1], owner[2]
        else:
            qid, qcode = self._ref(n.question, "question", n.line), n.question
        fact = self._one("SELECT id_fact_type FROM question WHERE code = ?", (qid,))[0]
        place = self._ref(n.place, "place", n.line) if n.place else None
        participants = [(self._ref(r.code, "person", n.line),
                         self._role_id(fact, r.role, n.line)) for r in n.participations]
        links = self._written_links(n)
        if links and fact != relationships.fact_id(self.conn):
            self._error("a link between persons is an hypothesis on a question of type "
                        "Relationship, not on the question of a fact", n.line)
        if not n.participations:
            participants = self._default_participants(qid, fact)
        code, gen = self._new_code("hypothesis", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute(
                "INSERT INTO hypothesis (code, id_question, justification,"
                " description, id_place) VALUES (?,?,?,?,?)",
                (code, qid, n.because, n.note, place))
            for pid, role in dict.fromkeys(participants):
                self.conn.execute("INSERT INTO hypothesis_participant VALUES (?,?,?)",
                                  (code, pid, role))
            for a, rid, _, b in links:
                self.conn.execute("INSERT INTO hypothesis_relation (id_hypothesis, id_person,"
                                  " id_relation_type, id_person_to) VALUES (?,?,?,?)",
                                  (code, a, rid, b))
            self._insert_attributes("hypothesis", code, n.attributes, n.line)
            self._insert_date(n.start, "start", n.line, hypothesis=code)
            self._insert_date(n.end, "end", n.line, hypothesis=code)
        label = self._one("SELECT label FROM question WHERE code = ?", (qid,))[0]
        facts = queries.hypothesis_text(self.conn, code)
        return Created("hypothesis", code, n.line, gen,
                       inherited=f"hypothèse · {qcode} {label}"
                                 f"{' : ' + facts if facts else ''} — sans preuve")

    def _hypothesis(self, ref: str, line: int) -> tuple:
        """(code, status, question) of an hypothesis."""
        hid = self._ref(ref, "hypothesis", line)
        return tuple(self._one("SELECT code, status, id_question FROM hypothesis WHERE code = ?",
                               (hid,)))

    def _confirm(self, n: Confirm, owner):
        hid, status, qid = self._hypothesis(n.hypothesis, n.line)
        if status == "confirmed":
            k = self._one("SELECT id_conclusion FROM hypothesis WHERE code = ?", (hid,))[0]
            self._error(f"hypothesis {hid} is already confirmed"
                        f"{f' by {k}' if k else ''}", n.line)
        if status == "abandoned":
            self._error(f"hypothesis {hid} is abandoned; first write: reopen {hid}", n.line)
        with self._tx(n.line):
            created = self._conclude(n, ("question", qid, qid))
            self.conn.execute("UPDATE hypothesis SET status = 'confirmed', id_conclusion = ?"
                              " WHERE code = ?", (created.code, hid))
        before = queries.hypothesis_text(self.conn, hid)
        after = queries.conclusion_text(self.conn, created.code)
        lines = [f"confirme l'hypothèse {hid}"]
        if before != after and not after:
            lines.append(f"écart avec {hid} : l'hypothèse disait « {before} », la conclusion "
                         "ne dit rien de plus que ses participants (écrire on …, at … dans "
                         "confirm)")
        elif before != after:
            lines.append(f"écart avec {hid} : l'hypothèse disait « {before or 'rien'} », "
                         f"la conclusion dit « {after} »")
        created.links = lines + (created.links or [])
        return created

    def _hypothesischange(self, n: HypothesisChange, owner):
        self._ref(n.target, ("hypothesis", "question") if n.verb == "reopen"
                  else "hypothesis", n.line)
        found = resolve(self.conn, n.target)
        if n.verb == "reopen" and found is not None and found[0] == "question":
            return self._reopen_question(found[1], n.line)
        hid, status, _ = self._hypothesis(n.target, n.line)
        if n.verb == "reopen":
            if status == "confirmed":
                self._error(f"hypothesis {hid} is confirmed: act on its conclusion instead "
                            "(reject K…)", n.line)
            if status == "open":
                self._error(f"hypothesis {hid} is already open", n.line)
            with self._tx(n.line):
                self.conn.execute("UPDATE hypothesis SET status = 'open', abandon_reason = NULL"
                                  " WHERE code = ?", (hid,))
                self.conn.execute("DELETE FROM hypothesis_evidence WHERE id_hypothesis = ?",
                                  (hid,))
            return Changed(f"hypothesis {hid} is open again", n.line)
        if status != "open":
            self._error(f"hypothesis {hid} is already {status}", n.line)
        refutes, searches = [], []
        for c in n.refuted_by:
            ident = self._ref(c, ("evidence", "research"), n.line)
            if resolve(self.conn, ident)[0] == "evidence":
                refutes.append(ident)
                continue
            result = self._one("SELECT result FROM research WHERE code = ?", (ident,))[0]
            if result != "nothing":
                state = queries.SEARCH_RESULT.get(result, "à faire")
                self._error(f"search {ident} is « {state} »: only a search that found nothing "
                            "can refute an hypothesis", n.line)
            searches.append(ident)
        with self._tx(n.line):
            self.conn.execute("UPDATE hypothesis SET status = 'abandoned', abandon_reason = ?"
                              " WHERE code = ?", (n.because, hid))
            for eid in dict.fromkeys(refutes):
                self.conn.execute("INSERT INTO hypothesis_evidence VALUES (?,?)", (hid, eid))
            for rid in dict.fromkeys(searches):
                self.conn.execute("INSERT INTO hypothesis_research VALUES (?,?)", (hid, rid))
        codes = list(dict.fromkeys(refutes)) + list(dict.fromkeys(searches))
        by = f", refuted by {', '.join(codes)}" if codes else ""
        return Changed(f"hypothesis {hid} is now abandoned{by}", n.line)

    # ------------------------------------------------------------------ research log

    def _day(self, d, line: int) -> str:
        """ISO date of a `dated` clause (a full day), or today."""
        if d is None:
            return research_log.today()
        if d.month is None or d.day is None:
            self._error("'dated' needs a full date (DD/MM/YYYY): the day of the search "
                        "or of the note", line)
        try:
            return date(d.year, d.month, d.day).isoformat()
        except ValueError:
            self._error(f"invalid date {d.day:02d}/{d.month:02d}/{d.year}", line)

    def _search_targets(self, codes, line: int) -> tuple:
        """(questions, hypotheses) named by a `for` clause: an hypothesis
        brings its question."""
        questions, hypotheses = [], []
        for c in codes:
            ident = self._ref(c, ("question", "hypothesis"), line)
            if resolve(self.conn, ident)[0] == "hypothesis":
                hypotheses.append(ident)
                questions.append(self._one("SELECT id_question FROM hypothesis WHERE code = ?",
                                           (ident,))[0])
            else:
                questions.append(ident)
        return list(dict.fromkeys(questions)), list(dict.fromkeys(hypotheses))

    def _search(self, n: Search, owner):
        questions, hypotheses = self._search_targets(n.for_, n.line)
        if owner is not None:
            questions = list(dict.fromkeys([owner[1], *questions]))
        source = rid = None
        if n.complete:
            rid = self._ref(n.target, "research", n.line)
        elif n.target is not None:
            source = self._ref(n.target, "source", n.line)
        citations = [self._ref(c, "citation", n.line) for c in n.found]
        check_source = source or (self._one("SELECT id_source FROM research WHERE code = ?",
                                            (rid,))[0] if rid else None)
        for cid in citations:
            src = self._one("SELECT id_source FROM citation WHERE code = ?", (cid,))[0]
            if check_source and src != check_source:
                self._error(f"citation {cid} belongs to source {src}, not to {check_source}",
                            n.line)
        if rid is not None:
            return self._complete_search(n, rid, questions, hypotheses, citations)
        if not questions:
            self._error("a search is made for a question: write 'new search in … for Q…' "
                        "(or H…), or put it in a 'from Q…:' block", n.line)
        done_on = self._day(n.dated, n.line) if n.result else None
        code, gen = self._new_code("research", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute(
                "INSERT INTO research (code, id_source, label, locator, result, done_on,"
                " description, recorded_at) VALUES (?,?,?,?,?,?,?,?)",
                (code, source, n.label, n.locator, n.result, done_on, n.note,
                 research_log.now()))
            self._link_search(code, questions, hypotheses, citations)
        return Created("search", code, n.line, gen, inherited=queries.search_line(self.conn, code))

    def _link_search(self, rid: str, questions, hypotheses, citations) -> None:
        for qid in questions:
            self.conn.execute("INSERT OR IGNORE INTO research_question VALUES (?,?)", (rid, qid))
        for hid in hypotheses:
            self.conn.execute("INSERT OR IGNORE INTO research_hypothesis VALUES (?,?)", (rid, hid))
        for cid in citations:
            self.conn.execute("INSERT OR IGNORE INTO research_citation VALUES (?,?)", (rid, cid))

    def _complete_search(self, n: Search, rid: str, questions, hypotheses, citations):
        """`complete R5 <result>`: the result of a search to do or pending."""
        result, done_on = self._one("SELECT result, done_on FROM research WHERE code = ?", (rid,))
        if n.code is not None:
            self._error(f"search {rid} exists already: it cannot be given a code", n.line)
        if result not in (None, "pending"):
            self._error(f"search {rid} is already done ({queries.SEARCH_RESULT[result]}, "
                        f"{queries.dmy_iso(done_on)}): write a new search", n.line)
        if n.result is None:
            self._error(f"give the result of {rid}: found, nothing, pending or unavailable",
                        n.line)
        if n.result == "pending" and result == "pending":
            self._error(f"search {rid} is already pending", n.line)
        with self._tx(n.line):
            sets = ["result = ?", "done_on = ?", "recorded_at = ?"]
            args = [n.result, self._day(n.dated, n.line), research_log.now()]
            if n.locator is not None:
                sets.append("locator = ?")
                args.append(n.locator)
            if n.note is not None:
                sets.append("description = ?")
                args.append(n.note)
            self.conn.execute(f"UPDATE research SET {', '.join(sets)} WHERE code = ?",
                              (*args, rid))
            self._link_search(rid, questions, hypotheses, citations)
        word = {"found": "found", "nothing": "found nothing", "pending": "pending",
                "unavailable": "unavailable"}[n.result]
        return Changed(f"search {rid} is now {'done: ' if n.result != 'pending' else ''}{word}"
                       f" — {queries.search_line(self.conn, rid)}", n.line)

    def _log(self, n: Log, owner):
        if owner is not None:
            qid = owner[1]
        else:
            qid = self._ref(n.question, "question", n.line)
        code, gen = self._new_code("research_note", n.code, n.line)
        with self._tx(n.line):
            self.conn.execute("INSERT INTO research_note (code, id_question, text, dated,"
                              " recorded_at) VALUES (?,?,?,?,?)",
                              (code, qid, n.text, self._day(n.dated, n.line), research_log.now()))
        label = self._one("SELECT label FROM question WHERE code = ?", (qid,))[0]
        return Created("note", code, n.line, gen, inherited=f"note · {qid} {label}")

    def _questionstate(self, n: QuestionState, owner):
        qid = self._ref(n.target, "question", n.line)
        state = self._one("SELECT state FROM question WHERE code = ?", (qid,))[0]
        new = "closed" if n.verb == "close" else "suspended"
        if state == new:
            self._error(f"question {qid} is already {new}", n.line)
        if new == "closed" and not self._retained_conclusion(qid):
            self._error(f"question {qid} has no retained conclusion: retain one first "
                        f"(retain K…), or write 'suspend {qid} because \"…\"'", n.line)
        with self._tx(n.line):
            self.conn.execute("UPDATE question SET state = ?, state_reason = ?, state_on = ?"
                              " WHERE code = ?", (new, n.because, research_log.today(), qid))
        return Changed(f"question {qid} is now {new}", n.line)

    def _reopen_question(self, qid: str, line: int):
        if self._one("SELECT state FROM question WHERE code = ?", (qid,))[0] is None:
            self._error(f"question {qid} is not closed nor suspended", line)
        with self._tx(line):
            self.conn.execute("UPDATE question SET state = NULL, state_reason = NULL,"
                              " state_on = NULL WHERE code = ?", (qid,))
        return Changed(f"question {qid} is open again", line)

    # ------------------------------------------------------------------ revision

    def _statuschange(self, n: StatusChange, owner):
        status = {"retain": "retained", "reject": "rejected", "propose": "proposed"}[n.verb]
        self._ref(n.target, ("conclusion", "mention"), n.line)
        table = resolve(self.conn, n.target)
        if table is None:
            self._error(f"unknown code {n.target}", n.line)
        if table[0] == "conclusion":
            if n.person:
                self._error(f"'{n.verb} {n.target} as ...' is only for identifications "
                            "(a mention code)", n.line)
            kid = table[1]
            if status == "retained":
                qid = self._one("SELECT id_question FROM conclusion WHERE code = ?",
                                (kid,))[0]
                other = self._retained_conclusion(qid, except_id=kid)
                if other:
                    self._error(f"{other[0]} is already retained for the same question; "
                                f"first write: reject {other[0]}", n.line)
            with self._tx(n.line):
                self.conn.execute("UPDATE conclusion SET status = ? WHERE code = ?",
                                  (status, kid))
            return Changed(f"conclusion {n.target} is now {status}", n.line)
        if table[0] == "mention":
            if not n.person:
                self._error(f"for a mention, write '{n.verb} {n.target} as PERSON'", n.line)
            mid, pid = table[1], self._ref(n.person, "person", n.line)
            if not self._one("SELECT 1 FROM identification WHERE id_mention = ? AND id_person = ?",
                             (mid, pid)):
                self._error(f"no identification of {n.target} as {n.person}; "
                            "create it with 'identify'", n.line)
            if status == "retained":
                other = self._retained_identification(mid, except_person=pid)
                if other:
                    self._error(f"{n.target} is already identified as {other[0]} (retained); "
                                f"first write: reject {n.target} as {other[0]}", n.line)
            with self._tx(n.line):
                self.conn.execute(
                    "UPDATE identification SET status = ? WHERE id_mention = ? AND id_person = ?",
                    (status, mid, pid))
                completions = (self._complete_conclusions(mid, pid)
                               + self._conclude_evidences(mid, pid, n.line)
                               + self._births_from_ages(mid, pid)) if status == "retained" else []
            return Changed(f"identification {n.target} as {n.person} is now {status}", n.line,
                           completions=completions or None)
        self._error(f"{n.target} is a {CODED_TABLES[table[0]][1]}; '{n.verb}' takes a "
                    "conclusion, or a mention with 'as PERSON'", n.line)

    def _link(self, n: Link, owner):
        src = self._ref(n.source, "conclusion", n.line)
        dst = self._ref(n.target, "conclusion", n.line)
        if src == dst:
            self._error("a conclusion cannot be linked to itself", n.line)
        if n.kind == "replaces":
            q1 = self._one("SELECT id_question FROM conclusion WHERE code = ?", (src,))[0]
            q2 = self._one("SELECT id_question FROM conclusion WHERE code = ?", (dst,))[0]
            if q1 != q2:
                self._error(f"{n.source} and {n.target} answer different questions; "
                            "'replaces' needs the same question", n.line)
        with self._tx(n.line):
            self.conn.execute("INSERT INTO conclusion_link VALUES (?,?,?,?)",
                              (src, dst, n.kind, n.because))
        verb = "replaces" if n.kind == "replaces" else "derives from"
        return Changed(f"link added: {n.source} {verb} {n.target}", n.line)

    # ------------------------------------------------------------------ queries

    def _listquery(self, n: ListQuery, owner):
        if n.what in ("searches", "todo"):
            of = None
            if n.of:
                ident = self._ref(n.of, ("person", "question", "source"), n.line)
                of = (resolve(self.conn, ident)[0], ident)
            return queries.list_searches(self.conn, of, n.what == "todo", n.line)
        if n.what == "hypotheses":
            of_id = self._ref(n.of, "person", n.line) if n.of else None
            return queries.list_hypotheses(self.conn, of_id, n.of, n.line)
        if n.what == "evidences":
            if n.of is None:
                return queries.list_evidences(self.conn, None, None, None, n.line)
            tables = ("citation", "source", "person")
            of_id = self._ref(n.of, tables, n.line)
            return queries.list_evidences(self.conn, resolve(self.conn, of_id)[0],
                                          of_id, of_id, n.line)
        table = {"questions": "person", "sources": "repository"}.get(n.what, "source")
        of_id = self._ref(n.of, table, n.line) if n.of else None
        return queries.list_query(self.conn, n.what, of_id, of_id, n.line)

    def _see(self, n: See, owner):
        found = resolve(self.conn, n.code)
        if found is None:
            self._error(f"unknown code {n.code}", n.line)
        n = dataclasses.replace(n, code=found[1])
        if found[0] == "citation":
            return queries.citation_sheet(self.conn, found[1], n.code, n.line)
        if found[0] == "repository":
            return queries.repository_sheet(self.conn, found[1], n.code, n.line)
        if found[0] == "source":
            return queries.source_sheet(self.conn, found[1], n.code, n.line)
        if found[0] == "mention":
            names = tuple(k for k, v in self.names.items() if v == n.code)
            return queries.mention_sheet(self.conn, found[1], n.code, n.line, names)
        if found[0] == "evidence":
            return queries.evidence_sheet(self.conn, found[1], n.code, n.line)
        if found[0] == "question":
            return queries.question_sheet(self.conn, found[1], n.code, n.line)
        if found[0] == "hypothesis":
            # the path of its question, where it stands among the conclusions
            qid = self._one("SELECT id_question FROM hypothesis WHERE code = ?", (found[1],))[0]
            return queries.question_sheet(self.conn, qid, qid, n.line)
        if found[0] in ("research", "research_note"):
            # the journal of its (first) question
            sql = ("SELECT id_question FROM research_question WHERE id_research = ?"
                   " ORDER BY id_question COLLATE code_order" if found[0] == "research"
                   else "SELECT id_question FROM research_note WHERE code = ?")
            qid = self._one(sql, (found[1],))[0]
            return queries.question_sheet(self.conn, qid, qid, n.line)
        if found[0] != "person":
            self._error(f"see is not yet supported for a {CODED_TABLES[found[0]][1]} "
                        "(only persons, repositories, sources, citations, mentions, evidences, questions, "
                        "hypotheses, searches and notes)", n.line)
        return queries.person_dossier(self.conn, found[1], n.code, n.line)


__all__ = ["Executor", "DslError", "DslSyntaxError"]



def statement_keyword(node) -> str:
    """The DSL keyword of a statement node (for help and error hints)."""
    if isinstance(node, (StatusChange, HypothesisChange, QuestionState)):
        return node.verb
    if isinstance(node, ListQuery):
        return "ls"
    if isinstance(node, SetDefaultQuestions):
        return "set"
    if isinstance(node, Evidence):
        return node.verb or "evidence"
    if isinstance(node, Search) and node.complete:
        return "complete"
    return _NODE_KEYWORD.get(type(node).__name__.lower(), type(node).__name__.lower())


# Statement nodes whose keyword is not their class name (`new conclusion`).
_NODE_KEYWORD = {"conclude": "conclusion", "hypothesize": "hypothesis", "log": "note"}

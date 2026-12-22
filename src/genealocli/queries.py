"""Read-only queries: `ls ...` and `see ...` (grammar rules 13 to 15).

Their output (titles, columns, values) is in French; the DSL keywords stay
in English."""

from __future__ import annotations

import sqlite3
import unicodedata
from typing import Optional

from . import question_bounds
from .database import repository_key
from .dates import format_stored
from .fr import age_text, fr
from .results import (CitationSheet, Dossier, EvidenceSheet, MentionSheet, QuestionSheet,
                      RepositorySheet, SourceSheet, Table)
from .relations import FAMILY_KINDS, INVERSE, RELATIONS, kind_label
from .roles import OWN_ROLES, PARENT_KINSHIPS, SPOUSE_KINSHIPS


# Questions of a person (shared by `ls questions of P` and `see P`): the
# questions about the person, and those of which a conclusion gives the
# person a role that makes the fact their own (OWN_ROLES: the child of a
# birth, the spouses of a marriage, the holder of a name...). A question where
# the person is only a relative or a witness (father of the child, witness)
# is left out: the link stays visible in the Family. An hypothesis that gives
# the person such a role brings its question too. Takes the person id 3 times.
_OWN_ROLE_LABELS = ", ".join(f"'{r}'" for r in sorted(OWN_ROLES))
_PERSON_QUESTIONS = (
    "q.code IN (SELECT id_question FROM question_person WHERE id_person = ?)"
    " OR q.code IN (SELECT k.id_question FROM conclusion k"
    "                      JOIN participation p ON p.id_conclusion = k.code"
    "                      JOIN role ro ON ro.id_role = p.id_role"
    "                      WHERE p.id_person = ?"
    f"                      AND ro.label IN ({_OWN_ROLE_LABELS}))"
    " OR q.code IN (SELECT h.id_question FROM hypothesis h"
    "                      JOIN hypothesis_participant hp ON hp.id_hypothesis = h.code"
    "                      JOIN role ro ON ro.id_role = hp.id_role"
    "                      WHERE hp.id_person = ?"
    f"                      AND ro.label IN ({_OWN_ROLE_LABELS}))")


# Order of the questions of a person (see P, ls questions of P): by
# priority of their fact type, then in creation order. Other types come last.
QUESTION_PRIORITY = ("Name", "Birth", "Baptism", "Banns", "Marriage", "Death", "Burial", "Relationship")
_QUESTION_ORDER = (
    " ORDER BY CASE ft.label "
    + " ".join(f"WHEN '{t}' THEN {i}" for i, t in enumerate(QUESTION_PRIORITY, 1))
    + f" ELSE {len(QUESTION_PRIORITY) + 1} END, q.code COLLATE code_order")


def _list_questions(conn, person_id: Optional[str], person_code: Optional[str],
                    line: int) -> Table:
    sql = ("SELECT q.code, ft.label, q.label,"
           " (SELECT COUNT(*) FROM conclusion k WHERE k.id_question = q.code),"
           " (SELECT k.code FROM conclusion k WHERE k.id_question = q.code"
           "  AND k.status = 'retained')"
           " FROM question q JOIN fact_type ft USING (id_fact_type)")
    args: tuple = ()
    title = "Questions"
    if person_id is not None:
        sql += " WHERE " + _PERSON_QUESTIONS
        args = (person_id, person_id, person_id)
        title = f"Questions de {person_code}"
    order = _QUESTION_ORDER if person_id is not None else " ORDER BY q.code COLLATE code_order"
    rows = conn.execute(sql + order, args).fetchall()
    if person_id is not None:
        rows = group_order(conn, rows, lambda r: r[0], lambda r: r[1])
    bounds = [question_bounds.bound_text(conn, r[0]) for r in rows]
    if not any(bounds):
        return Table(title, ["code", "type", "libellé", "conclusions", "retenue"],
                     [(r[0], fr(r[1])) + tuple(r[2:]) for r in rows], line)
    # a « période » column when a question is bounded in time (grammar 0.37)
    return Table(title, ["code", "type", "période", "libellé", "conclusions", "retenue"],
                 [(r[0], fr(r[1]), b) + tuple(r[2:]) for r, b in zip(rows, bounds)], line)


def group_order(conn, items: list, code_of, type_of) -> list:
    """The questions of a person (already in the order of their fact types)
    with those of one fact type together, the principal one (without a
    bound) first, then by their bound in time (grammar 0.37)."""
    first: dict = {}
    for i, x in enumerate(items):
        first.setdefault(type_of(x), i)
    return [x for _, x in sorted(
        ((first[type_of(x)], question_bounds.bound_sort(conn, code_of(x)), i), x)
        for i, x in enumerate(items))]


def list_query(conn: sqlite3.Connection, what: str, of_id: Optional[str],
               of_code: Optional[str], line: int = 0) -> Table:
    """`of_id`/`of_code`: the source of `ls citations of`, the repository
    of `ls sources of`, or the person of `ls questions of`."""
    if what == "questions":
        return _list_questions(conn, of_id, of_code, line)
    if what == "repositories":
        rows = conn.execute(
            "SELECT d.code, d.name, d.address, d.url,"
            " (SELECT count(*) FROM source s WHERE s.id_repository = d.code)"
            " FROM repository d ORDER BY d.code COLLATE code_order").fetchall()
        return Table("Dépôts", ["code", "nom", "adresse", "url", "sources"],
                     [tuple(r) for r in rows], line)
    if what == "sources":
        rows = conn.execute(
            "SELECT s.code, s.title, s.source_type, s.classification, d.code, d.name"
            " FROM source s LEFT JOIN repository d ON d.code = s.id_repository"
            + (" WHERE s.id_repository = ?" if of_id is not None else "")
            + " ORDER BY s.code COLLATE code_order",
            (of_id,) if of_id is not None else ()).fetchall()
        title = "Sources" if of_id is None else f"Sources de {of_code}"
        return Table(title, ["code", "titre", "type", "classification", "dépôt"],
                     [tuple(r[:3]) + (fr(r[3]), f"{r[4]} {r[5]}" if r[4] else None)
                      for r in rows], line)
    if what == "places":
        rows = conn.execute(
            "SELECT p.code, p.label, p.place_type, parent.code FROM place p"
            " LEFT JOIN place parent ON parent.code = p.id_parent_place"
            " ORDER BY p.code COLLATE code_order").fetchall()
        return Table("Lieux", ["code", "libellé", "type", "dans"], [tuple(r) for r in rows], line)
    sql = ("SELECT c.code, s.code, c.locator, c.transcription FROM citation c"
           " JOIN source s ON s.code = c.id_source")
    args: tuple = ()
    title = "Citations"
    if of_id is not None:
        sql += " WHERE c.id_source = ?"
        args = (of_id,)
        title = f"Citations de {of_code}"
    rows = conn.execute(sql + " ORDER BY c.code COLLATE code_order", args).fetchall()
    return Table(title, ["code", "source", "référence", "texte"], [tuple(r) for r in rows], line)


# Evidences of a person: those in which a mention identified with the
# person (identification not rejected) is involved. Takes the person id.
def _person_evidences(conn, person: str, code: str, columns: list, line: int) -> Table:
    """`ls evidences of P`: the evidences of the mentions identified with
    the person (identification not rejected), with what the person is in each:
    a role (« baptisé »), or a link of an evidence of relationship (« père de
    M1 », « enfant de M2 » when the link is written towards the person)."""
    what: dict = {}
    for e, label in conn.execute(
            "SELECT i.id_evidence, ro.label FROM involvement i JOIN role ro USING (id_role)"
            " JOIN identification idf ON idf.id_mention = i.id_mention"
            " WHERE idf.id_person = ? AND idf.status <> 'rejected' ORDER BY i.rowid", (person,)):
        what.setdefault(e, []).append(fr(label))
    for e, a, label, kind, b, a_mine in conn.execute(
            "SELECT x.id_evidence, x.id_mention, t.label, t.kind, x.id_mention_to,"
            " idf.id_mention = x.id_mention FROM mention_relation x"
            " JOIN relation_type t USING (id_relation_type)"
            " JOIN identification idf ON idf.id_mention IN (x.id_mention, x.id_mention_to)"
            " WHERE idf.id_person = ? AND idf.status <> 'rejected' ORDER BY x.rowid", (person,)):
        if a_mine:
            text = f"{_relation_label(label)} {b}"
        else:
            sex = conn.execute("SELECT sex FROM mention WHERE code = ?", (b,)).fetchone()[0]
            text = f"{kind_label(INVERSE.get(kind, kind), sex)} {a}"
        what.setdefault(e, []).append(text)
    rows = []
    for e in sorted(what, key=_code_key):
        r = conn.execute(
            "SELECT e.code, e.code, ft.label, e.information_quality, e.evidence_kind,"
            " e.place_text, e.id_citation FROM evidence e JOIN fact_type ft USING (id_fact_type)"
            " WHERE e.code = ?", (e,)).fetchone()
        dates = _dates(conn, "id_evidence", e, "fr")
        date = dates.get("start", {}).get("text")
        if "end" in dates:
            date = f"{date or ''} jusqu'à {dates['end']['text']}".strip()
        rows.append((r[1], fr(r[2]), fr(r[3]), fr(r[4]), date, r[5], r[6],
                     ", ".join(dict.fromkeys(what[e]))))
    return Table(f"Preuves de {code}", columns, rows, line)


def list_evidences(conn: sqlite3.Connection, of_kind: Optional[str], of_id: Optional[str],
                   of_code: Optional[str], line: int = 0) -> Table:
    """`ls evidences [of CITATION | SOURCE | PERSON]`. For a person, the
    role of the person in the evidence is added."""
    columns = ["code", "type", "qualité", "nature", "date", "lieu", "citation"]
    role = ", group_concat(DISTINCT ro.label)" if of_kind == "person" else ""
    sql = ("SELECT e.code, e.code, ft.label, e.information_quality, e.evidence_kind,"
           f" e.place_text, c.code{role} FROM evidence e"
           " JOIN fact_type ft USING (id_fact_type)"
           " JOIN citation c ON c.code = e.id_citation")
    args: tuple = ()
    title = "Preuves"
    if of_kind == "citation":
        sql += " WHERE e.id_citation = ?"
    elif of_kind == "source":
        sql += " WHERE c.id_source = ?"
    elif of_kind == "person":
        return _person_evidences(conn, of_id, of_code, columns + ["rôle"], line)
    if of_kind is not None:
        args = (of_id,)
        title = f"Preuves de {of_code}"
    sql += " GROUP BY e.code ORDER BY e.code COLLATE code_order"
    rows = []
    for r in conn.execute(sql, args).fetchall():
        dates = _dates(conn, "id_evidence", r[0], "fr")
        date = dates.get("start", {}).get("text")
        if "end" in dates:
            date = f"{date or ''} jusqu'à {dates['end']['text']}".strip()
        roles = tuple(", ".join(fr(x) for x in (v or "").split(",") if x) for v in r[7:8])
        rows.append((r[1], fr(r[2]), fr(r[3]), fr(r[4]), date, r[5], r[6]) + roles)
    return Table(title, columns, rows, line)


# ---------------------------------------------------------------------------
# see PERSON
# ---------------------------------------------------------------------------

def _dates(conn, column: str, ident: str, lang: str = "en") -> dict:
    out = {}
    for r in conn.execute(
            "SELECT d.bound, d.year, d.month, d.day, d.qualifier, c.label AS calendar,"
            " d.julian_day_max, d.original_text FROM genealogical_date d"
            f" JOIN calendar c USING (id_calendar) WHERE d.{column} = ?", (ident,)):
        text = format_stored(r["year"], r["month"], r["day"], r["qualifier"], r["calendar"],
                             r["julian_day_max"], lang)
        if column == "id_conclusion" and r["original_text"]:
            # A birth computed from an age (rule 4 quater): its short form,
            # « vers 1926 », the interval being in the justification.
            out[r["bound"]] = {"text": r["original_text"], "written": None, "interval": text}
            continue
        out[r["bound"]] = {"text": text, "written": r["original_text"]}
    return out


def _attributes(conn, table: str, ident: str) -> list:
    return [{"type": r[0], "value": r[1]} for r in conn.execute(
        f"SELECT t.label, a.value FROM {table}_attribute a"
        " JOIN attribute_type t USING (id_attribute_type)"
        f" WHERE a.id_{table} = ? ORDER BY a.rank", (ident,))]


def _evidence_for(conn, conclusion_id: str) -> list:
    out = []
    for r in conn.execute(
            "SELECT e.code, ce.stance, ft.label AS fact_type,"
            " e.information_quality, e.evidence_kind, e.place_text,"
            " c.code AS citation, s.code AS source, s.title AS source_title"
            " FROM conclusion_evidence ce"
            " JOIN evidence e ON e.code = ce.id_evidence"
            " JOIN fact_type ft USING (id_fact_type)"
            " JOIN citation c ON c.code = e.id_citation"
            " JOIN source s ON s.code = c.id_source"
            " WHERE ce.id_conclusion = ? ORDER BY ce.stance DESC, e.code COLLATE code_order",
            (conclusion_id,)):
        dates = _dates(conn, "id_evidence", r["code"], "fr")
        out.append({
            "code": r["code"], "stance": r["stance"], "fact_type": r["fact_type"],
            "quality": r["information_quality"], "kind": r["evidence_kind"],
            "date": dates.get("start", {}).get("written") or dates.get("start", {}).get("text"),
            "place": r["place_text"], "citation": r["citation"], "source": r["source"],
            "source_title": r["source_title"],
        })
    return out


def _conclusions_for(conn, question_id: str) -> list:
    out = []
    for r in conn.execute(
            "SELECT k.code, k.status, k.confidence, k.justification,"
            " k.description, pl.code AS place_code, pl.label AS place_label"
            " FROM conclusion k LEFT JOIN place pl ON pl.code = k.id_place"
            " WHERE k.id_question = ? ORDER BY k.code COLLATE code_order", (question_id,)):
        kid = r["code"]
        dates = _dates(conn, "id_conclusion", kid, "fr")
        links = [{"type": l[0], "target": l[1], "reason": l[2]} for l in conn.execute(
            "SELECT cl.link_type, k2.code, cl.reason FROM conclusion_link cl"
            " JOIN conclusion k2 ON k2.code = cl.id_conclusion_to"
            " WHERE cl.id_conclusion_from = ?", (kid,))]
        participants = [{"person": p[0], "role": p[1], "own": p[1] in OWN_ROLES} for p in conn.execute(
            "SELECT pa.id_person, ro.label FROM participation pa"
            " JOIN role ro USING (id_role) WHERE pa.id_conclusion = ?"
            " ORDER BY pa.id_person COLLATE code_order",
            (kid,))]
        who = lambda p: _person_name(conn, p) or mention_name_of(conn, p)  # noqa: E731
        relations = [{"person": x[0], "name": who(x[0]),
                      "label": RELATIONS[x[1]][2] if x[1] in RELATIONS else x[1],
                      "to": x[2], "to_name": who(x[2])} for x in conn.execute(
            "SELECT x.id_person, t.label, x.id_person_to FROM conclusion_relation x"
            " JOIN relation_type t USING (id_relation_type) WHERE x.id_conclusion = ?"
            " ORDER BY x.rowid", (kid,))]
        out.append({
            "code": r["code"], "status": r["status"], "confidence": r["confidence"],
            "start": dates.get("start", {}).get("text"),
            "end": dates.get("end", {}).get("text"),
            "place": ({"code": r["place_code"], "label": r["place_label"]}
                      if r["place_code"] else None),
            "participants": participants,
            "relations": relations,
            "attributes": _attributes(conn, "conclusion", kid),
            "note": r["description"],
            "because": r["justification"],
            "links": links,
            "evidence": _evidence_for(conn, kid),
        })
    return out


def fold(text: str) -> str:
    """Text without case nor accents, to compare names: « Müller » -> « muller »."""
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).casefold()


def find_persons(conn: sqlite3.Connection, query: str) -> list:
    """Persons with a name that holds every word of the query, in any order,
    case and accents ignored, in code order: the persons of the live search
    of the console (`find jean mul`). The names are those concluded (conclusion of a
    Name question not rejected) and those written in the mentions identified
    with the person (identification not rejected), so that a person is found
    under every spelling. [{code, name, line, also}]: `line` the birth and
    death (see P), `also` the other spellings found."""
    words = fold(query).split()
    if not words:
        return []
    names: dict = {}
    for person, given, family in conn.execute(
            "SELECT id_person, given_name, family_name FROM v_person_name WHERE status <> 'rejected'"
            " UNION ALL SELECT i.id_person, n.given_name, n.family_name FROM identification i"
            " JOIN v_mention_name n USING (id_mention) WHERE i.status <> 'rejected'"):
        full = " ".join(x for x in (given, family) if x)
        if full and full not in names.setdefault(person, []):
            names[person].append(full)
    out = []
    for person in sorted(names, key=_code_key):
        found = [n for n in names[person] if all(w in fold(n) for w in words)]
        if found:
            shown = _person_name(conn, person) or mention_name_of(conn, person)
            out.append({"code": person, "name": shown, "line": _line(conn, person),
                        "also": [n for n in found if n != shown]})
    return out


def _matches(words: list, *fields) -> bool:
    text = fold(" ".join(f for f in fields if f))
    return all(w in text for w in words)


def _excerpt(text: Optional[str], words: list, width: int = 70) -> Optional[str]:
    """The part of a text around the first word found, on one line."""
    if not text:
        return None
    flat = " ".join(text.split())
    folded = fold(flat)
    at = min((folded.find(w) for w in words if folded.find(w) >= 0), default=0)
    start = max(0, at - width // 3)
    part = flat[start:start + width]
    return ("…" if start else "") + part + ("…" if start + width < len(flat) else "")


def find_all(conn: sqlite3.Connection, query: str) -> dict:
    """`find jean mul`: the persons (find_persons), mentions, repositories,
    sources and citations that hold every word of the query, case and accents ignored, in
    code order. A mention by its name as written; a repository by
    its name and address; a source by its title, reference and repository; a citation by its reference (locator) and its
    transcription."""
    return {"persons": find_persons(conn, query), "mentions": find_mentions(conn, query),
            "repositories": find_repositories(conn, query),
            "sources": find_sources(conn, query), "citations": find_citations(conn, query)}


def _mention_names(conn) -> dict:
    """{mention: [names as written]}."""
    names: dict = {}
    for mention, given, family in conn.execute(
            "SELECT id_mention, given_name, family_name FROM v_mention_name"):
        full = " ".join(x for x in (given, family) if x)
        if full and full not in names.setdefault(mention, []):
            names[mention].append(full)
    return names


def find_mentions(conn: sqlite3.Connection, query: str) -> list:
    """Mentions with a name as written that holds every word of the query."""
    words = fold(query).split()
    if not words:
        return []
    out = []
    names = _mention_names(conn)
    for mention in sorted(names, key=_code_key):
        found = [n for n in names[mention] if _matches(words, n)]
        if not found:
            continue
        r = conn.execute(
            "SELECT c.code, c.locator, s.title FROM mention m JOIN citation c ON c.code = m.id_citation"
            " JOIN source s ON s.code = c.id_source WHERE m.code = ?", (mention,)).fetchone()
        persons = [{"code": p, "name": _person_name(conn, p) or mention_name_of(conn, p)}
                   for (p,) in conn.execute(
                       "SELECT id_person FROM identification WHERE id_mention = ? AND status <> 'rejected'"
                       " ORDER BY id_person COLLATE code_order", (mention,))]
        out.append({"code": mention, "name": found[0], "citation": r[0],
                    "locator": r[1], "source": r[2], "persons": persons})
    return out


def find_repositories(conn: sqlite3.Connection, query: str) -> list:
    """Repositories whose name or address hold every word of the query.
    [{code, name, address, sources}]: `sources` their number."""
    words = fold(query).split()
    if not words:
        return []
    return [{"code": code, "name": name, "address": address, "sources": sources}
            for code, name, address, sources in conn.execute(
                "SELECT d.code, d.name, d.address,"
                " (SELECT count(*) FROM source s WHERE s.id_repository = d.code)"
                " FROM repository d ORDER BY d.code COLLATE code_order")
            if _matches(words, name, address)]


def find_sources(conn: sqlite3.Connection, query: str) -> list:
    """Sources whose title, reference or repository hold every word of the query."""
    words = fold(query).split()
    if not words:
        return []
    return [{"code": code, "title": title, "reference": reference, "repository": repository}
            for code, title, reference, repository in conn.execute(
                "SELECT s.code, s.title, s.reference, d.name FROM source s"
                " LEFT JOIN repository d ON d.code = s.id_repository"
                " ORDER BY s.code COLLATE code_order")
            if _matches(words, title, reference, repository)]


def find_citations(conn: sqlite3.Connection, query: str) -> list:
    """Citations whose reference (locator) or transcription hold every word."""
    words = fold(query).split()
    if not words:
        return []
    out = []
    for code, locator, text, source in conn.execute(
            "SELECT c.code, c.locator, c.transcription, s.title FROM citation c"
            " JOIN source s ON s.code = c.id_source ORDER BY c.code COLLATE code_order"):
        if _matches(words, locator, text):
            out.append({"code": code, "locator": locator, "source": source,
                        "text": None if _matches(words, locator) else _excerpt(text, words)})
    return out


def _fact(label: Optional[str]) -> str:
    """A fact type, searched in English and in French (Birth, Naissance)."""
    return f"{label} {fr(label)}" if label else ""


def find_questions(conn: sqlite3.Connection, query: str) -> list:
    """Questions whose label (« Naissance de Jean Muller ») or fact type hold
    every word of the query. [{code, label, state}]"""
    words = fold(query).split()
    if not words:
        return []
    return [{"code": code, "label": label, "state": state}
            for code, label, fact, state in conn.execute(
                "SELECT q.code, q.label, ft.label, q.state FROM question q"
                " JOIN fact_type ft USING (id_fact_type) ORDER BY q.code COLLATE code_order")
            if _matches(words, label, _fact(fact))]


def find_evidences(conn: sqlite3.Connection, query: str) -> list:
    """Evidences found by their fact type, the names written of their
    mentions, their place as written, values, note, the reference of their
    citation or the title of their source. [{code, fact, names, citation,
    locator, source, place}]"""
    words = fold(query).split()
    if not words:
        return []
    names = _mention_names(conn)
    out = []
    for code, fact, description, place, citation, locator, source in conn.execute(
            "SELECT e.code, ft.label, e.description, e.place_text, c.code, c.locator, s.title"
            " FROM evidence e JOIN fact_type ft USING (id_fact_type)"
            " JOIN citation c ON c.code = e.id_citation JOIN source s ON s.code = c.id_source"
            " ORDER BY e.code COLLATE code_order"):
        who = []
        for (m,) in conn.execute("SELECT DISTINCT id_mention FROM involvement WHERE id_evidence = ?"
                                 " ORDER BY id_mention COLLATE code_order", (code,)):
            who += [n for n in names.get(m, [])[:1] if n not in who]
        values = [v for (v,) in conn.execute(
            "SELECT value FROM evidence_attribute WHERE id_evidence = ?", (code,))]
        if _matches(words, _fact(fact), description, place, locator, source, *who, *values):
            out.append({"code": code, "fact": fact, "names": who, "citation": citation,
                        "locator": locator, "source": source, "place": place})
    return out


def find_conclusions(conn: sqlite3.Connection, query: str) -> list:
    """Conclusions found by their question, their place, values, note and
    justification. [{code, question, status, confidence, place}]"""
    words = fold(query).split()
    if not words:
        return []
    out = []
    for code, question, label, status, confidence, justification, description, place in conn.execute(
            "SELECT k.code, q.code, q.label, k.status, k.confidence, k.justification, k.description,"
            " l.label FROM conclusion k JOIN question q ON q.code = k.id_question"
            " LEFT JOIN place l ON l.code = k.id_place ORDER BY k.code COLLATE code_order"):
        values = [v for (v,) in conn.execute(
            "SELECT value FROM conclusion_attribute WHERE id_conclusion = ?", (code,))]
        if _matches(words, label, justification, description, place, *values):
            out.append({"code": code, "question": question, "label": label, "status": status,
                        "confidence": confidence, "place": place})
    return out


def find_hypotheses(conn: sqlite3.Connection, query: str) -> list:
    """Hypotheses found by their question, their reasoning and note."""
    words = fold(query).split()
    if not words:
        return []
    return [{"code": code, "question": question, "label": label, "status": status,
             "because": because}
            for code, question, label, status, because, description in conn.execute(
                "SELECT h.code, q.code, q.label, h.status, h.justification, h.description"
                " FROM hypothesis h JOIN question q ON q.code = h.id_question"
                " ORDER BY h.code COLLATE code_order")
            if _matches(words, label, because, description)]


def find_searches(conn: sqlite3.Connection, query: str) -> list:
    """Searches (R) found by their source, what is searched, the part
    examined and their note."""
    words = fold(query).split()
    if not words:
        return []
    return [{"code": code, "what": title or label, "locator": locator, "result": result}
            for code, title, label, locator, result, description in conn.execute(
                "SELECT r.code, s.title, r.label, r.locator, r.result, r.description FROM research r"
                " LEFT JOIN source s ON s.code = r.id_source ORDER BY r.code COLLATE code_order")
            if _matches(words, title, label, locator, description)]


def find_notes(conn: sqlite3.Connection, query: str) -> list:
    """Notes of the research log found by their text."""
    words = fold(query).split()
    if not words:
        return []
    return [{"code": code, "text": _excerpt(text, words), "question": question}
            for code, text, question in conn.execute(
                "SELECT code, text, id_question FROM research_note ORDER BY code COLLATE code_order")
            if _matches(words, text)]


def place_path(conn: sqlite3.Connection, code: str) -> list:
    """Labels of a place and of its parents, from the place up: [Barr, Bas-Rhin, France]."""
    out, seen = [], set()
    while code and code not in seen:
        seen.add(code)
        r = conn.execute("SELECT label, id_parent_place FROM place WHERE code = ?", (code,)).fetchone()
        if r is None:
            break
        out.append(r[0])
        code = r[1]
    return out


def find_places(conn: sqlite3.Connection, query: str) -> list:
    """Places whose label, with the labels of the places that hold it, holds
    every word of the query, in any order, case and accents ignored, in code
    order: the live search where a place code is expected (`at saint pi`).
    The words found in the place's own label come first.
    [{code, label, type, path}]: `path` the labels of its parents."""
    words = fold(query).split()
    if not words:
        return []
    own, others = [], []
    for code, label, place_type in conn.execute(
            "SELECT code, label, place_type FROM place ORDER BY code COLLATE code_order"):
        path = place_path(conn, code)
        if _matches(words, *path):
            hit = {"code": code, "label": label, "type": place_type, "path": path[1:]}
            (own if _matches(words, label) else others).append(hit)
    return own + others


def person_label(conn, person_id: str) -> Optional[str]:
    """The concluded name of a person, else its name in a mention."""
    return _person_name(conn, person_id) or mention_name_of(conn, person_id)


def _person_name(conn, person_id: str) -> Optional[str]:
    """Retained name of a person, or else the first concluded one; the
    name of a question without a bound in time first (grammar 0.37)."""
    r = conn.execute(
        "SELECT n.given_name, n.family_name FROM v_person_name n"
        " JOIN conclusion k ON k.code = n.id_conclusion"
        " WHERE n.id_person = ?"
        " ORDER BY n.status = 'retained' DESC,"
        " EXISTS (SELECT 1 FROM genealogical_date d WHERE d.id_question = k.id_question),"
        " n.id_conclusion COLLATE code_order LIMIT 1",
        (person_id,)).fetchone()
    return " ".join(x for x in (r[0], r[1]) if x) or None if r else None


def _other_names(conn, person_id: str, name: Optional[str]) -> list:
    """The retained names of the person's Name questions bounded in time
    (« Jean Muller après 1918 »), in the order of their bounds; a name equal
    to the main one is left out."""
    out = []
    for r in conn.execute(
            "SELECT n.given_name, n.family_name, k.id_question FROM v_person_name n"
            " JOIN conclusion k ON k.code = n.id_conclusion"
            " WHERE n.id_person = ? AND n.status = 'retained'"
            " AND EXISTS (SELECT 1 FROM genealogical_date d WHERE d.id_question = k.id_question)",
            (person_id,)).fetchall():
        text = " ".join(x for x in (r[0], r[1]) if x)
        if text and text != name:
            out.append({"name": text, "bound": question_bounds.bound_text(conn, r[2]),
                        "question": r[2], "_sort": question_bounds.bound_sort(conn, r[2])})
    out.sort(key=lambda x: x.pop("_sort"))
    return out


# Family of a person, derived from the conclusions that are not rejected,
# through the kinship of the roles (roles.py): a parent role (Father, Mother,
# HusbandFather...) gives a parent of the person of its child role (principal,
# husband, wife), in any fact type; Husband and Wife of a marriage, Deceased
# and Spouse of a death or a burial make a couple. The children are grouped by
# their other parent: one union per spouse.
_STATUS_RANK = {"retained": 0, "proposed": 1}
PARENT_SIDES = ("Father", "Mother", "Parent")


# A conclusion is a fact of a person when the person has the principal role
# in it, or when it has no principal at all and its question is about the
# person (a death concluded from evidences of other types, whose participants
# could not be inherited): see P lists it the same way.
_OWN_FACT = ("(EXISTS (SELECT 1 FROM participation pa JOIN role ro USING (id_role)"
             " WHERE pa.id_conclusion = k.code AND pa.id_person = :p AND ro.kinship = 'principal')"
             " OR (NOT EXISTS (SELECT 1 FROM participation pa JOIN role ro USING (id_role)"
             " WHERE pa.id_conclusion = k.code AND ro.kinship = 'principal')"
             " AND NOT EXISTS (SELECT 1 FROM participation pa WHERE pa.id_conclusion = k.code AND pa.id_person = :p)"
             " AND EXISTS (SELECT 1 FROM question_person qp WHERE qp.id_question = k.id_question AND qp.id_person = :p)))")


def _life(conn, person_id: str) -> dict:
    """Birth (or else baptism) and death (or else burial) of a person: the
    retained conclusion in which the person has the principal role, with its
    date and its place (None when unknown)."""
    def first(types):
        for t in types:
            r = conn.execute(
                "SELECT k.code, pl.label FROM conclusion k JOIN question q ON q.code = k.id_question"
                " JOIN fact_type ft USING (id_fact_type)"
                " LEFT JOIN place pl ON pl.code = k.id_place"
                f" WHERE ft.label = :t AND k.status = 'retained' AND {_OWN_FACT}"
                " ORDER BY k.code COLLATE code_order LIMIT 1", {"t": t, "p": person_id}).fetchone()
            if r:
                d = _dates(conn, "id_conclusion", r[0], "fr").get("start")
                if d:
                    return {"type": t, "date": d["text"], "place": r[1], "conclusion": r[0]}
        return None
    return {"birth": first(("Birth", "Baptism")), "death": first(("Death", "Burial"))}


def _line(conn, person_id: str) -> dict:
    """Ends of a person's life line in the Chronologie of see P: the birth,
    else the baptism, and the death, else the burial, taken from the best
    dated source: a retained conclusion (birth before baptism), then a
    proposed one, then an evidence where a mention identified with the person
    (identification not rejected) has the principal role. `status` is the
    conclusion's ("retained", "proposed") or "evidence"."""
    def from_conclusions(types, status):
        for t in types:
            for code, place in conn.execute(
                    "SELECT k.code, pl.label FROM conclusion k JOIN question q ON q.code = k.id_question"
                    " JOIN fact_type ft USING (id_fact_type)"
                    " LEFT JOIN place pl ON pl.code = k.id_place"
                    f" WHERE ft.label = :t AND k.status = :s AND {_OWN_FACT}"
                    " ORDER BY k.code COLLATE code_order", {"t": t, "s": status, "p": person_id}):
                d = _dates(conn, "id_conclusion", code, "fr").get("start")
                if d:
                    return {"type": t, "date": d["text"], "place": place, "status": status, "conclusion": code}
        return None

    def from_evidence(types):
        for t in types:
            for code, place in conn.execute(
                    "SELECT DISTINCT e.code, e.place_text FROM evidence e JOIN fact_type ft USING (id_fact_type)"
                    " JOIN involvement i ON i.id_evidence = e.code JOIN role ro USING (id_role)"
                    " JOIN identification idf ON idf.id_mention = i.id_mention"
                    " WHERE ft.label = ? AND ro.kinship = 'principal' AND idf.id_person = ?"
                    " AND idf.status <> 'rejected' ORDER BY e.code COLLATE code_order", (t, person_id)):
                d = _dates(conn, "id_evidence", code, "fr").get("start")
                if d:
                    return {"type": t, "date": d["text"], "place": place, "status": "evidence", "evidence": code}
        return None

    def best(types):
        return (from_conclusions(types, "retained") or from_conclusions(types, "proposed")
                or from_evidence(types))
    return {"birth": best(("Birth", "Baptism")), "death": best(("Death", "Burial"))}


def _day(conn, conclusion_id: Optional[str], column: str = "id_conclusion") -> float:
    r = conn.execute("SELECT julian_day_min FROM genealogical_date"
                     f" WHERE {column} = ? AND bound = 'start'", (conclusion_id,)).fetchone()
    return r[0] if r and r[0] is not None else float("inf")


def _is_mention(conn, code: str) -> bool:
    """A relative may be a mention that no person stands for yet (no
    identification that is not rejected). Codes are unique in the whole base."""
    return conn.execute("SELECT 1 FROM mention WHERE code = ?", (code,)).fetchone() is not None


def _relative(conn, person_id: str) -> dict:
    if _is_mention(conn, person_id):
        # `mention`: the link is read in an evidence, the relative has no person
        # yet; the console offers to create it (`new person from M…`).
        return {"code": person_id, "name": _mention_name(conn, person_id),
                "birth": None, "death": None, "mention": True}
    return {"code": person_id, "name": _person_name(conn, person_id), **_life(conn, person_id),
            "line": _line(conn, person_id)}


def _link(entry: dict, k: dict) -> None:
    """Adds a conclusion or an evidence to a derived link; the best status of
    its conclusions is kept (None: the link rests on evidence only)."""
    if k["from"] == "evidence":
        if k["code"] not in entry["evidence"]:
            entry["evidence"].append(k["code"])
        return
    entry["conclusions"].append(k["code"])
    if _STATUS_RANK.get(k["status"], 9) < _STATUS_RANK.get(entry.get("status"), 9):
        entry["status"], entry["confidence"] = k["status"], k["confidence"]


def _new_link(extra: dict) -> dict:
    return {**extra, "conclusions": [], "evidence": [], "status": None}


def _family_facts(conn, person_id: str) -> list:
    """The facts that can give family links to a person: the conclusions that
    are not rejected where the person takes part, then the evidences where a
    mention is identified with the person (identification not rejected), the
    mentions standing for the persons they are identified with, or for
    themselves when no person stands for them yet."""
    facts = {}
    for r in conn.execute(
            "SELECT k.code, k.status, k.confidence, ft.label AS fact_type,"
            " pa.id_person, ro.label AS role, ro.kinship, pl.label AS place"
            " FROM conclusion k JOIN question q ON q.code = k.id_question"
            " JOIN fact_type ft USING (id_fact_type)"
            " JOIN participation pa ON pa.id_conclusion = k.code JOIN role ro USING (id_role)"
            " LEFT JOIN place pl ON pl.code = k.id_place"
            " WHERE k.status <> 'rejected' AND ro.kinship IS NOT NULL"
            " AND k.code IN (SELECT id_conclusion FROM participation WHERE id_person = ?)"
            " ORDER BY pa.id_person COLLATE code_order",
            (person_id,)):
        k = facts.setdefault(r["code"], {"from": "conclusion", "code": r["code"],
                                         "status": r["status"], "confidence": r["confidence"],
                                         "type": r["fact_type"], "place": r["place"],
                                         "kin": {}, "role": {}})
        k["kin"].setdefault(r["kinship"], []).append(r["id_person"])
        k["role"][(r["kinship"], r["id_person"])] = r["role"]
    concluded = sorted(facts.values(), key=lambda x: (_STATUS_RANK.get(x["status"], 9),
                                                      _code_key(x["code"])))
    evidences = {}
    for r in conn.execute(
            "SELECT e.code, ft.label AS fact_type, e.place_text, ro.label AS role, ro.kinship,"
            " COALESCE(i.id_person, inv.id_mention) AS id_person"
            " FROM evidence e JOIN fact_type ft USING (id_fact_type)"
            " JOIN involvement inv ON inv.id_evidence = e.code JOIN role ro USING (id_role)"
            " LEFT JOIN identification i ON i.id_mention = inv.id_mention AND i.status <> 'rejected'"
            " WHERE ro.kinship IS NOT NULL AND e.code IN ("
            "   SELECT inv2.id_evidence FROM involvement inv2 JOIN identification i2"
            "   ON i2.id_mention = inv2.id_mention"
            "   WHERE i2.id_person = ? AND i2.status <> 'rejected')"
            " ORDER BY 6 COLLATE code_order", (person_id,)):
        k = evidences.setdefault(r["code"], {"from": "evidence", "code": r["code"], "status": None,
                                             "confidence": None, "type": r["fact_type"],
                                             "place": r["place_text"], "kin": {}, "role": {}})
        if r["id_person"] not in k["kin"].setdefault(r["kinship"], []):
            k["kin"][r["kinship"]].append(r["id_person"])
        k["role"][(r["kinship"], r["id_person"])] = r["role"]
    return concluded + sorted(evidences.values(), key=lambda x: _code_key(x["code"]))


def person_sex(conn, person_id: str) -> dict:
    """Sex of a person, from the mentions identified with them (identification
    not rejected): value M, F, None (unknown) or "conflict" when the
    documents disagree; `mentions`: (mention, sex) of those that give one."""
    if _is_mention(conn, person_id):     # a relative with no person yet
        r = conn.execute("SELECT sex FROM mention WHERE code = ?", (person_id,)).fetchone()
        return {"value": r[0], "mentions": [{"mention": person_id, "sex": r[0]}] if r[0] else []}
    rows = [tuple(r) for r in conn.execute(
        "SELECT m.code, m.sex FROM identification i JOIN mention m ON m.code = i.id_mention"
        " WHERE i.id_person = ? AND i.status <> 'rejected' AND m.sex IS NOT NULL"
        " ORDER BY m.code COLLATE code_order", (person_id,))]
    sexes = {x for _, x in rows}
    value = None if not sexes else sexes.pop() if len(sexes) == 1 else "conflict"
    return {"value": value, "mentions": [{"mention": m, "sex": x} for m, x in rows]}


def _person_relations(conn, person_id: str) -> list:
    """The links that concern a person, seen from the person: (fact, kind of
    the person towards the other, French label, other person). The fact is a
    conclusion that is not rejected (links between persons, rule 5 quater),
    or an evidence (links between mentions, read through the
    identifications that are not rejected; a mention with none stands for
    itself)."""
    out = []
    for r in conn.execute(
            "SELECT k.code, k.status, k.confidence, t.label, t.kind, x.id_person AS a,"
            " x.id_person_to AS b FROM conclusion_relation x"
            " JOIN conclusion k ON k.code = x.id_conclusion"
            " JOIN relation_type t USING (id_relation_type)"
            " WHERE k.status <> 'rejected' AND ? IN (x.id_person, x.id_person_to)"
            " ORDER BY k.code COLLATE code_order", (person_id,)):
        fact = {"from": "conclusion", "code": r["code"], "status": r["status"],
                "confidence": r["confidence"]}
        if r["a"] == person_id:
            label = RELATIONS[r["label"]][2] if r["label"] in RELATIONS else r["label"]
            out.append((fact, r["kind"], label, r["b"]))
        else:
            kind = INVERSE.get(r["kind"], r["kind"])
            out.append((fact, kind, kind_label(kind, person_sex(conn, person_id)["value"]), r["a"]))
    for r in conn.execute(
            "SELECT * FROM (SELECT x.id_evidence, t.label, t.kind,"
            " COALESCE(i1.id_person, x.id_mention) AS a, COALESCE(i2.id_person, x.id_mention_to) AS b"
            " FROM mention_relation x JOIN relation_type t USING (id_relation_type)"
            " LEFT JOIN identification i1 ON i1.id_mention = x.id_mention AND i1.status <> 'rejected'"
            " LEFT JOIN identification i2 ON i2.id_mention = x.id_mention_to AND i2.status <> 'rejected')"
            " WHERE (a = ? OR b = ?) AND a <> b"
            " ORDER BY id_evidence COLLATE code_order", (person_id, person_id)):
        fact = {"from": "evidence", "code": r["id_evidence"]}
        if r["a"] == person_id:
            label = RELATIONS[r["label"]][2] if r["label"] in RELATIONS else r["label"]
            out.append((fact, r["kind"], label, r["b"]))
        else:
            kind = INVERSE.get(r["kind"], r["kind"])
            out.append((fact, kind,
                        kind_label(kind, person_sex(conn, person_id)["value"]), r["a"]))
    return out


def _merge_link(entry: dict, other: dict) -> None:
    """Adds the conclusions and evidences of a link to another one."""
    for c in other["conclusions"]:
        if c not in entry["conclusions"]:
            entry["conclusions"].append(c)
    for e in other["evidence"]:
        if e not in entry["evidence"]:
            entry["evidence"].append(e)
    if _STATUS_RANK.get(other["status"], 9) < _STATUS_RANK.get(entry["status"], 9):
        entry["status"], entry["confidence"] = other["status"], other.get("confidence")


def person_family(conn: sqlite3.Connection, person_id: str, siblings: bool = True) -> dict:
    """Parents, unions (spouse, marriage, children), siblings and other links
    of a person. Each link lists the conclusions and the evidences that give
    it: roles of the facts, and links between mentions in the evidences."""
    parents, unions = {}, {}

    def union(spouse):
        if spouse not in unions:
            unions[spouse] = {"spouse": _relative(conn, spouse) if spouse else None,
                              "marriage": None, "banns": None, "children": {}}
        return unions[spouse]

    for k in _family_facts(conn, person_id):
        kin = k["kin"]
        for parent_kin, (child_kin, side) in PARENT_KINSHIPS.items():
            for child in kin.get(child_kin, []):
                for p in kin.get(parent_kin, []):
                    if p == child:
                        continue
                    if child == person_id:
                        entry = parents.get((side, p))
                        if entry is None:
                            entry = parents[(side, p)] = _new_link({**_relative(conn, p),
                                                                    "role": side})
                        _link(entry, k)
                    elif p == person_id:
                        others = [o for pk, (ck, _) in PARENT_KINSHIPS.items() if ck == child_kin
                                  for o in kin.get(pk, []) if o != person_id]
                        u = union(others[0] if others else None)
                        entry = u["children"].get(child)
                        if entry is None:
                            entry = u["children"][child] = _new_link(_relative(conn, child))
                        _link(entry, k)
        for a, b in SPOUSE_KINSHIPS:
            for mine, theirs in ((a, b), (b, a)):
                if person_id not in kin.get(mine, []):
                    continue
                for p in kin.get(theirs, []):
                    if p == person_id:
                        continue
                    u = union(p)
                    u["spouse"].setdefault("role", k["role"][(theirs, p)])
                    if k["type"] == "Banns":
                        _keep_banns(conn, u, k)
                        continue
                    m = u["marriage"]
                    if k["type"] != "Marriage" or (m and m["from"] == "conclusion"):
                        continue
                    if m is None or k["from"] == "conclusion":
                        column = "id_conclusion" if k["from"] == "conclusion" else "id_evidence"
                        u["marriage"] = {"code": k["code"], "from": k["from"],
                                         "status": k["status"], "confidence": k["confidence"],
                                         "place": k["place"],
                                         "date": (_dates(conn, column, k["code"], "fr")
                                                  .get("start", {}).get("text"))}

    # Links between persons of the conclusions (`P1 as Son of P2`), and
    # links written between mentions (`M1 as Daughter of M2`).
    brothers, others = {}, {}
    for k, kind, label, other in _person_relations(conn, person_id):
        if kind == "child":         # the other is a parent
            sex = person_sex(conn, other)["value"]
            side = {"M": "Father", "F": "Mother"}.get(sex, "Parent")
            entry = parents.get((side, other))
            if entry is None:
                entry = parents[(side, other)] = _new_link({**_relative(conn, other), "role": side})
            _link(entry, k)
        elif kind == "parent":      # the other is a child
            u = next((u for u in unions.values() if other in u["children"]), None)
            if u is None:
                # the children are grouped by their other parent
                mates = [o for _, kd, _, o in _person_relations(conn, other)
                         if kd == "child" and o != person_id]
                u = union(mates[0] if mates else None)
            entry = u["children"].get(other)
            if entry is None:
                entry = u["children"][other] = _new_link(_relative(conn, other))
            _link(entry, k)
        elif kind == "spouse":
            union(other)
        elif kind == "sibling":
            entry = brothers.get(other)
            if entry is None:
                entry = brothers[other] = _new_link(_relative(conn, other))
            _link(entry, k)
        else:
            entry = others.get((label, other))
            if entry is None:
                entry = others[(label, other)] = _new_link({**_relative(conn, other),
                                                            "label": label, "kind": kind})
            _link(entry, k)

    # The other children of the parents are siblings too.
    if siblings:
        for (_, p) in parents:
            if _is_mention(conn, p):
                continue
            for u in person_family(conn, p, siblings=False)["unions"]:
                for c in u["children"]:
                    if c["code"] == person_id:
                        continue
                    entry = brothers.get(c["code"])
                    if entry is None:
                        entry = brothers[c["code"]] = _new_link(
                            {k: v for k, v in c.items()
                             if k not in ("conclusions", "evidence", "status", "confidence")})
                    _merge_link(entry, c)
    for entry in brothers.values():
        entry["sex"] = person_sex(conn, entry["code"])["value"]

    def born(c):
        return _day(conn, c["birth"]["conclusion"]) if c.get("birth") else float("inf")

    out_unions = []
    for u in unions.values():
        children = sorted(u["children"].values(), key=lambda c: (born(c), _code_key(c["code"])))
        first = min([born(c) for c in children], default=float("inf"))
        m = u["marriage"]
        b = u["banns"]
        when = (_day(conn, m["code"], "id_" + m["from"]) if m
                else _day(conn, b["code"], "id_conclusion") if b else first)
        out_unions.append(({**u, "children": children}, (u["spouse"] is None, when)))
    out_unions.sort(key=lambda x: x[1])
    order = {r: i for i, r in enumerate(PARENT_SIDES)}
    return {"parents": [v for _, v in sorted(parents.items(), key=lambda x: (order[x[0][0]], _code_key(x[0][1])))],
            "unions": [u for u, _ in out_unions],
            "siblings": sorted(brothers.values(), key=lambda c: (born(c), _code_key(c["code"]))),
            "others": sorted(others.values(), key=lambda c: _code_key(c["code"])),
            "line": _line(conn, person_id)}


def _keep_banns(conn, u: dict, k: dict) -> None:
    """The publication of the banns of a union (fact type Banns): its best
    dated conclusion, the retained one before the proposed ones, the first
    created at equal status. The timeline shows its date when the union has
    no dated marriage conclusion."""
    if k["from"] != "conclusion":
        return
    date = _dates(conn, "id_conclusion", k["code"], "fr").get("start", {}).get("text")
    if not date:
        return
    b = u["banns"]
    if b is None or _STATUS_RANK.get(k["status"], 9) < _STATUS_RANK.get(b["status"], 9):
        u["banns"] = {"code": k["code"], "from": "conclusion", "status": k["status"],
                      "confidence": k["confidence"], "place": k["place"], "date": date}


def _code_key(code: str):
    """Creation order of a code (prefix, number), as the code_order collation."""
    head = code.rstrip("0123456789")
    tail = code[len(head):]
    return (head, int(tail) if tail else -1, code)


def person_dossier(conn: sqlite3.Connection, person_id: str, code: str, line: int = 0) -> Dossier:
    dossier = Dossier(code, line=line)

    # The names themselves are listed under the Name questions; only the
    # retained one (or else the first) labels the dossier.
    dossier.name = _person_name(conn, person_id)
    dossier.other_names = _other_names(conn, person_id, dossier.name)

    for r in conn.execute(
            "SELECT m.code AS mention, c.code AS citation, c.locator, s.code AS source,"
            " s.title, i.status, i.confidence, i.justification"
            " FROM identification i JOIN mention m ON m.code = i.id_mention"
            " JOIN citation c ON c.code = m.id_citation"
            " JOIN source s ON s.code = c.id_source"
            " WHERE i.id_person = ? ORDER BY m.code COLLATE code_order", (person_id,)):
        dossier.identifications.append({**dict(r), "mention_name": _mention_name(conn, r["mention"]),
                                         "roles": _mention_roles(conn, r["mention"])})

    rows = conn.execute(
            "SELECT q.code, q.label, ft.label AS fact_type"
            " FROM question q JOIN fact_type ft USING (id_fact_type)"
            " WHERE " + _PERSON_QUESTIONS
            + _QUESTION_ORDER, (person_id, person_id, person_id)).fetchall()
    for r in group_order(conn, rows, lambda x: x["code"], lambda x: x["fact_type"]):
        dossier.questions.append({
            "code": r["code"], "label": r["label"], "fact_type": r["fact_type"],
            "bound": question_bounds.bound_text(conn, r["code"]),
            "asks": _question_asks(conn, r["code"]),
            "about": _question_about(conn, r["code"]),
            "conclusions": _conclusions_for(conn, r["code"]),
            "hypotheses": hypotheses_for(conn, r["code"]),
            "journal": question_journal(conn, r["code"]),
        })
    dossier.family = person_family(conn, person_id)
    dossier.sex = person_sex(conn, person_id)
    return dossier


# ---------------------------------------------------------------------------
# see CITATION
# ---------------------------------------------------------------------------

def citation_sheet(conn: sqlite3.Connection, citation_id: str, code: str,
                   line: int = 0) -> CitationSheet:
    r = conn.execute(
        "SELECT c.locator, c.transcription, s.code, s.title, s.url FROM citation c"
        " JOIN source s ON s.code = c.id_source WHERE c.code = ?", (citation_id,)).fetchone()
    sheet = CitationSheet(code, {"code": r[2], "title": r[3], "url": r[4]}, r[0], r[1], line=line)

    for m in conn.execute("SELECT code, code FROM mention WHERE id_citation = ?"
                          " ORDER BY code COLLATE code_order", (citation_id,)).fetchall():
        sheet.mentions.append({
            "code": m[1],
            "name": _mention_name(conn, m[0]),
            "identifications": [dict(i) for i in conn.execute(
                "SELECT i.id_person AS person, i.status, i.confidence FROM identification i"
                " WHERE i.id_mention = ?"
                " ORDER BY i.status = 'retained' DESC, i.id_person COLLATE code_order", (m[0],))],
        })

    sheet.evidences = _evidences(conn, "e.id_citation = ?", citation_id)
    sheet.chain = _chain(conn, r[2])
    return sheet


def _relation_label(label: str) -> str:
    return RELATIONS[label][2] if label in RELATIONS else label


_EVIDENCE_SQL = ("SELECT e.code, ft.label AS fact_type, e.information_quality,"
                 " e.evidence_kind, e.place_text, e.description, e.id_citation FROM evidence e"
                 " JOIN fact_type ft USING (id_fact_type) WHERE {} ORDER BY e.code COLLATE code_order")


def _ages(conn, evidence_id: str) -> dict:
    """Ages given by an evidence: mention -> « 60 ans »."""
    return {r[0]: age_text(r[1], r[2], r[3]) for r in conn.execute(
        "SELECT id_mention, years, months, days FROM mention_age WHERE id_evidence = ?",
        (evidence_id,))}


def _evidences(conn, where: str, value: str) -> list:
    """Evidences (fact, dates, place, roles of the mentions, conclusions)."""
    out = []
    for e in conn.execute(_EVIDENCE_SQL.format(where), (value,)).fetchall():
        eid = e["code"]
        dates = _dates(conn, "id_evidence", eid, "fr")
        start, end = dates.get("start", {}), dates.get("end", {})
        out.append({
            "code": e["code"], "fact_type": e["fact_type"],
            "quality": e["information_quality"], "kind": e["evidence_kind"],
            "date": start.get("text"), "written": start.get("written"),
            "end": end.get("text"),
            "place": e["place_text"], "note": e["description"], "citation": e["id_citation"],
            "attributes": _attributes(conn, "evidence", eid),
            "roles": [{"mention": x[0], "role": x[1]} for x in conn.execute(
                "SELECT i.id_mention, ro.label FROM involvement i"
                " JOIN role ro USING (id_role) WHERE i.id_evidence = ?"
                " ORDER BY i.id_mention COLLATE code_order",
                (eid,))],
            "ages": _ages(conn, eid),
            "relations": [{"mention": x[0], "relation": x[1], "label": _relation_label(x[1]),
                           "target": x[2], "target_name": _mention_name(conn, x[2])} for x in conn.execute(
                "SELECT x.id_mention, t.label, x.id_mention_to FROM mention_relation x"
                " JOIN relation_type t USING (id_relation_type) WHERE x.id_evidence = ?"
                " ORDER BY x.id_mention COLLATE code_order, x.rowid", (eid,))],
            "conclusions": [dict(k) for k in conn.execute(
                "SELECT k.code, ce.stance, q.code AS question, ft.label AS fact_type,"
                " k.status, k.confidence FROM conclusion_evidence ce"
                " JOIN conclusion k ON k.code = ce.id_conclusion"
                " JOIN question q ON q.code = k.id_question"
                " JOIN fact_type ft ON ft.id_fact_type = q.id_fact_type"
                " WHERE ce.id_evidence = ? ORDER BY ce.stance DESC, k.code COLLATE code_order",
                (eid,))],
        })
    return out


# ---------------------------------------------------------------------------
# see EVIDENCE
# ---------------------------------------------------------------------------

def evidence_sheet(conn: sqlite3.Connection, evidence_id: str, code: str,
                   line: int = 0) -> EvidenceSheet:
    (entry,) = _evidences(conn, "e.code = ?", evidence_id)
    r = conn.execute(
        "SELECT c.code, c.locator, c.transcription, s.code, s.title, s.url FROM citation c"
        " JOIN source s ON s.code = c.id_source WHERE c.code = ?", (entry["citation"],)).fetchone()
    sheet = EvidenceSheet(code, **{k: v for k, v in entry.items() if k not in ("code", "citation")},
                          citation={"code": r[0], "locator": r[1], "text": r[2]},
                          source={"code": r[3], "title": r[4], "url": r[5]}, line=line)
    sheet.chain = _chain(conn, r[3])
    # The other evidences of the citation, folded in the tree.
    for c in sheet.chain["citations"]:
        if c["code"] == r[0]:
            c["evidences"] = [{k: e[k] for k in ("code", "fact_type", "date", "end", "written",
                                                 "place", "attributes")}
                              for e in _evidences(conn, "e.id_citation = ?", r[0])]
    return sheet


# ---------------------------------------------------------------------------
# see MENTION
# ---------------------------------------------------------------------------

def _mention_name(conn, mention_id: str) -> Optional[str]:
    """Name written in the citation for a mention (its first Name evidence)."""
    r = conn.execute(
        "SELECT given_name, family_name FROM v_mention_name WHERE id_mention = ?"
        " ORDER BY id_evidence COLLATE code_order LIMIT 1", (mention_id,)).fetchone()
    return " ".join(x for x in (r or ()) if x) or None


def mention_sheet(conn: sqlite3.Connection, mention_id: str, code: str,
                  line: int = 0, local_names: tuple = ()) -> MentionSheet:
    r = conn.execute(
        "SELECT c.code, c.locator, s.code, s.title FROM mention m"
        " JOIN citation c ON c.code = m.id_citation"
        " JOIN source s ON s.code = c.id_source WHERE m.code = ?", (mention_id,)).fetchone()
    sheet = MentionSheet(code, {"code": r[0], "locator": r[1]}, {"code": r[2], "title": r[3]},
                         _mention_name(conn, mention_id), sorted(local_names), line=line)

    # One entry per evidence; a mention may hold several roles in it.
    evidences: dict = {}
    for e in conn.execute(
            "SELECT e.code, ft.label AS fact_type, e.information_quality, e.evidence_kind,"
            " e.place_text, ro.label AS role FROM involvement i"
            " JOIN evidence e ON e.code = i.id_evidence"
            " JOIN fact_type ft ON ft.id_fact_type = e.id_fact_type"
            " JOIN role ro ON ro.id_role = i.id_role"
            " WHERE i.id_mention = ?"
            " ORDER BY e.code COLLATE code_order, ro.label", (mention_id,)):
        entry = evidences.get(e["code"])
        if entry is None:
            dates = _dates(conn, "id_evidence", e["code"], "fr")
            start, end = dates.get("start", {}), dates.get("end", {})
            entry = evidences[e["code"]] = {
                "code": e["code"], "fact_type": e["fact_type"],
                "quality": e["information_quality"], "kind": e["evidence_kind"],
                "date": start.get("text"), "written": start.get("written"),
                "end": end.get("text"), "place": e["place_text"],
                "attributes": _attributes(conn, "evidence", e["code"]), "roles": []}
        entry["roles"].append(e["role"])
    # Evidences where the mention is only in a link.
    for (e,) in conn.execute(
            "SELECT DISTINCT id_evidence FROM mention_relation WHERE ? IN (id_mention, id_mention_to)",
            (mention_id,)).fetchall():
        if e not in evidences:
            (entry,) = _evidences(conn, "e.code = ?", e)
            evidences[e] = {k: entry[k] for k in ("code", "fact_type", "quality", "kind", "date",
                                                  "written", "end", "place", "attributes")}
            evidences[e]["roles"] = []
    for e, entry in evidences.items():
        entry["age"] = _ages(conn, e).get(mention_id)
    sheet.evidences = sorted(evidences.values(), key=lambda x: _code_key(x["code"]))
    sheet.sex = _mention_sex(conn, mention_id)
    sheet.relations = _mention_relations(conn, mention_id)

    for i in conn.execute(
            "SELECT i.id_person AS person, i.status, i.confidence, i.justification"
            " FROM identification i WHERE i.id_mention = ?"
            " ORDER BY i.status = 'retained' DESC, i.id_person COLLATE code_order", (mention_id,)):
        sheet.identifications.append({**dict(i), "name": _person_name(conn, i["person"])})
    sheet.chain = _chain(conn, r[2])
    return sheet



def _mention_roles(conn, mention_id: str) -> list:
    """What a mention is in its evidences, in evidence order: its roles and
    the links written from it (`M as Daughter of M`). The Holder role of the
    Name evidences is left out when the mention has another role or link."""
    out = [{"evidence": r[0], "role": r[1]} for r in conn.execute(
        "SELECT i.id_evidence, ro.label FROM involvement i JOIN role ro USING (id_role)"
        " WHERE i.id_mention = ? ORDER BY i.id_evidence COLLATE code_order, ro.label", (mention_id,))]
    out += [{"evidence": x["evidence"], "link": x["label"], "mention": x["mention"], "name": x["name"]}
            for x in _mention_relations(conn, mention_id) if x["direct"]]
    if any(x.get("role") != "Holder" for x in out):
        out = [x for x in out if x.get("role") != "Holder"]
    out.sort(key=lambda x: _code_key(x["evidence"]))
    return out


def _mention_sex(conn, mention_id: str) -> dict:
    """Sex of a mention and what gives it: roles and links of the evidences."""
    sex = conn.execute("SELECT sex FROM mention WHERE code = ?", (mention_id,)).fetchone()[0]
    sources = []
    if sex:
        for r in conn.execute(
                "SELECT i.id_evidence, r.label, NULL FROM involvement i JOIN role r USING (id_role)"
                " WHERE i.id_mention = ? AND r.sex = ?"
                " UNION ALL SELECT x.id_evidence, t.label, x.id_mention_to FROM mention_relation x"
                " JOIN relation_type t USING (id_relation_type)"
                " WHERE x.id_mention = ? AND t.sex = ?", (mention_id, sex, mention_id, sex)):
            sources.append({"evidence": r[0], "label": fr(r[1]) if r[2] is None
                            else _relation_label(r[1]), "target": r[2],
                            "target_name": _mention_name(conn, r[2]) if r[2] else None})
        sources.sort(key=lambda x: _code_key(x["evidence"]))
    return {"value": sex, "sources": sources}


def _mention_relations(conn, mention_id: str) -> list:
    """Links of a mention, both ways: as written (`direct`) and the inverse
    of the links written from another mention (`inverse`)."""
    sex = conn.execute("SELECT sex FROM mention WHERE code = ?", (mention_id,)).fetchone()[0]
    out = []
    for r in conn.execute(
            "SELECT x.id_evidence, t.label, t.kind, x.id_mention, x.id_mention_to"
            " FROM mention_relation x JOIN relation_type t USING (id_relation_type)"
            " WHERE ? IN (x.id_mention, x.id_mention_to)"
            " ORDER BY x.id_evidence COLLATE code_order, x.rowid", (mention_id,)):
        if r["id_mention"] == mention_id:
            other, label, direct = r["id_mention_to"], _relation_label(r["label"]), True
        else:
            kind = INVERSE.get(r["kind"], r["kind"])
            other, label, direct = r["id_mention"], kind_label(kind, sex), False
        out.append({"evidence": r["id_evidence"], "label": label, "mention": other,
                    "name": _mention_name(conn, other), "direct": direct,
                    "written": None if direct else
                    f"{r['id_mention']} {_relation_label(r['label'])} {r['id_mention_to']}"})
    return out


def _chain(conn, source_code: str) -> dict:
    """Chain of a source for the web tree: its citations, their mentions and
    the persons each mention is identified with (retained first)."""
    title = conn.execute("SELECT title FROM source WHERE code = ?", (source_code,)).fetchone()[0]
    cits = []
    for c in conn.execute("SELECT code, locator FROM citation WHERE id_source = ?"
                          " ORDER BY code COLLATE code_order", (source_code,)).fetchall():
        ms = []
        for (m,) in conn.execute("SELECT code FROM mention WHERE id_citation = ?"
                                 " ORDER BY code COLLATE code_order", (c[0],)).fetchall():
            ps = [{"code": i[0], "name": _person_name(conn, i[0]), "status": i[1], "confidence": i[2]}
                  for i in conn.execute("SELECT id_person, status, confidence FROM identification"
                                        " WHERE id_mention = ? ORDER BY status = 'retained' DESC", (m,))]
            sex = conn.execute("SELECT sex FROM mention WHERE code = ?", (m,)).fetchone()[0]
            ms.append({"code": m, "name": _mention_name(conn, m), "sex": sex, "persons": ps})
        cits.append({"code": c[0], "locator": c[1], "mentions": ms})
    return {"source": {"code": source_code, "title": title}, "citations": cits}

# ---------------------------------------------------------------------------
# see QUESTION
# ---------------------------------------------------------------------------

_STATUS_ORDER = {"retained": 0, "proposed": 1, "rejected": 2}


def _persons_of_mention(conn, mention_id: str) -> list:
    return [{"code": i[0], "name": _person_name(conn, i[0]), "status": i[1], "confidence": i[2]}
            for i in conn.execute(
                "SELECT id_person, status, confidence FROM identification WHERE id_mention = ?"
                " ORDER BY status = 'retained' DESC, status = 'proposed' DESC,"
                " id_person COLLATE code_order", (mention_id,))]


def _conclusion_summary(conn, conclusion_id: str) -> dict:
    r = conn.execute(
        "SELECT k.code, k.status, k.confidence, q.code AS question, ft.label AS fact_type,"
        " pl.label AS place FROM conclusion k JOIN question q ON q.code = k.id_question"
        " JOIN fact_type ft ON ft.id_fact_type = q.id_fact_type"
        " LEFT JOIN place pl ON pl.code = k.id_place WHERE k.code = ?", (conclusion_id,)).fetchone()
    dates = _dates(conn, "id_conclusion", conclusion_id, "fr")
    return {**dict(r), "start": dates.get("start", {}).get("text"),
            "end": dates.get("end", {}).get("text")}


def _question_asks(conn: sqlite3.Connection, question_id: str) -> Optional[str]:
    """The link a question of kinship asks for, as its heading: « Père »,
    « Mère » (a question of type Relationship about one person, created for
    a link: `Father`, `Mother`…). None for any other question, also for a
    link between two given persons (« Jean Specht, oncle de Joseph »)."""
    r = conn.execute(
        "SELECT t.label, (SELECT COUNT(*) FROM question_person qp WHERE qp.id_question = q.code)"
        " FROM question q JOIN relation_type t USING (id_relation_type) WHERE q.code = ?",
        (question_id,)).fetchone()
    if not r or r[1] != 1 or r[0] not in RELATIONS:
        return None
    words = RELATIONS[r[0]][2]
    words = words[:-3] if words.endswith(" de") else words
    return words[:1].upper() + words[1:]


def _question_about(conn: sqlite3.Connection, question_id: str) -> list:
    return [p[0] for p in conn.execute(
        "SELECT id_person FROM question_person WHERE id_question = ?"
        " ORDER BY id_person COLLATE code_order", (question_id,))]


def _question_group(conn, question_id: str) -> list:
    """(code, label) of the other questions of its group (same fact type,
    same persons), principal first then by bound; empty when the question
    is alone, or about nobody."""
    fact = conn.execute("SELECT id_fact_type FROM question WHERE code = ?",
                        (question_id,)).fetchone()[0]
    persons = [r[0] for r in conn.execute(
        "SELECT id_person FROM question_person WHERE id_question = ?", (question_id,))]
    codes = question_bounds.person_group(conn, persons, fact, question_id)
    codes.sort(key=lambda c: (question_bounds.bound_sort(conn, c), _code_key(c)))
    return [(c, conn.execute("SELECT label FROM question WHERE code = ?", (c,)).fetchone()[0])
            for c in codes]


def question_sheet(conn: sqlite3.Connection, question_id: str, code: str,
                   line: int = 0) -> QuestionSheet:
    """The path of a research: the question, its competing conclusions (the
    retained one first), the evidences that support or refute them, their
    citations and sources, the mentions of each evidence and their persons,
    and the links between conclusions (also those of other questions)."""
    r = conn.execute("SELECT q.label, ft.label FROM question q JOIN fact_type ft USING (id_fact_type)"
                     " WHERE q.code = ?", (question_id,)).fetchone()
    sheet = QuestionSheet(code, r[0], r[1], line=line)
    sheet.asks = _question_asks(conn, question_id)
    sheet.bound = question_bounds.bound_text(conn, question_id)
    group = _question_group(conn, question_id)
    if group:
        sheet.group = [{"code": c, "label": l, "bound": question_bounds.bound_text(conn, c)}
                       for c, l in group]
    sheet.persons = [{"code": p[0], "name": _person_name(conn, p[0])} for p in conn.execute(
        "SELECT id_person FROM question_person WHERE id_question = ?"
        " ORDER BY id_person COLLATE code_order", (question_id,))]

    conclusions = _conclusions_for(conn, question_id)
    conclusions.sort(key=lambda k: _STATUS_ORDER.get(k["status"], 3))  # stable: code order kept
    own = {k["code"] for k in conclusions}
    others = []
    for k in conclusions:
        main = conn.execute("SELECT id_main_evidence FROM conclusion WHERE code = ?",
                            (k["code"],)).fetchone()[0]
        for e in k["evidence"]:
            e["main"] = e["code"] == main
        # the main evidence first, then the other supporting ones, then the refuting ones
        k["evidence"].sort(key=lambda e: (not e["main"], e["stance"] != "supports"))
        k["linked_by"] = [{"type": l[0], "source": l[1], "reason": l[2]} for l in conn.execute(
            "SELECT link_type, id_conclusion_from, reason FROM conclusion_link"
            " WHERE id_conclusion_to = ? ORDER BY id_conclusion_from COLLATE code_order",
            (k["code"],))]
        for c in [l["target"] for l in k["links"]] + [l["source"] for l in k["linked_by"]]:
            if c not in own and c not in others:
                others.append(c)
    sheet.conclusions = conclusions
    sheet.linked = [_conclusion_summary(conn, c) for c in others]
    sheet.hypotheses = hypotheses_for(conn, question_id)
    sheet.journal = question_journal(conn, question_id)

    seen = []
    for k in conclusions:
        for e in k["evidence"]:
            if e["code"] not in seen:
                seen.append(e["code"])
    for h in sheet.hypotheses:          # the evidences that refute an hypothesis
        for e in h["refuted_by"]:
            if e["code"] not in seen and not e.get("search"):
                seen.append(e["code"])
    for eid in seen:
        (e,) = _evidences(conn, "e.code = ?", eid)
        c = conn.execute("SELECT c.locator, s.code, s.title FROM citation c"
                         " JOIN source s ON s.code = c.id_source WHERE c.code = ?",
                         (e["citation"],)).fetchone()
        e["citation"] = {"code": e["citation"], "locator": c[0]}
        e["source"] = {"code": c[1], "title": c[2]}
        sheet.evidences.append(e)
        for m in [x["mention"] for x in e["roles"]] + [x["mention"] for x in e["relations"]]:
            if m not in sheet.mentions:
                sex = conn.execute("SELECT sex FROM mention WHERE code = ?", (m,)).fetchone()[0]
                sheet.mentions[m] = {"name": _mention_name(conn, m), "sex": sex,
                                     "persons": _persons_of_mention(conn, m)}
    return sheet


# ---------------------------------------------------------------------------
# Hypotheses (grammar 0.30): answers that no evidence supports. Only the
# Questions of see P, see Q and `ls hypotheses` read them.
# ---------------------------------------------------------------------------

_HYPOTHESIS_ORDER = {"open": 0, "confirmed": 1, "abandoned": 2}


def hypotheses_for(conn, question_id: str) -> list:
    """The hypotheses of a question: open first, then confirmed, then
    abandoned, in creation order within a status."""
    out = []
    for r in conn.execute(
            "SELECT h.code, h.status, h.justification, h.description,"
            " h.abandon_reason, h.id_conclusion, k.status AS k_status,"
            " pl.code AS place_code, pl.label AS place_label"
            " FROM hypothesis h LEFT JOIN place pl ON pl.code = h.id_place"
            " LEFT JOIN conclusion k ON k.code = h.id_conclusion"
            " WHERE h.id_question = ? ORDER BY h.code COLLATE code_order", (question_id,)):
        hid = r["code"]
        dates = _dates(conn, "id_hypothesis", hid, "fr")
        who = lambda p: _person_name(conn, p) or mention_name_of(conn, p)  # noqa: E731
        out.append({
            "code": hid, "status": r["status"],
            "start": dates.get("start", {}).get("text"),
            "end": dates.get("end", {}).get("text"),
            "place": ({"code": r["place_code"], "label": r["place_label"]}
                      if r["place_code"] else None),
            "participants": [{"person": p[0], "name": who(p[0]), "role": p[1],
                              "own": p[1] in OWN_ROLES} for p in conn.execute(
                "SELECT hp.id_person, ro.label FROM hypothesis_participant hp"
                " JOIN role ro USING (id_role) WHERE hp.id_hypothesis = ?"
                " ORDER BY hp.id_person COLLATE code_order", (hid,))],
            "relations": [{"person": x[0], "name": who(x[0]),
                           "label": RELATIONS[x[1]][2] if x[1] in RELATIONS else x[1],
                           "to": x[2], "to_name": who(x[2])} for x in conn.execute(
                "SELECT x.id_person, t.label, x.id_person_to FROM hypothesis_relation x"
                " JOIN relation_type t USING (id_relation_type) WHERE x.id_hypothesis = ?"
                " ORDER BY x.rowid", (hid,))],
            "attributes": _attributes(conn, "hypothesis", hid),
            "note": r["description"], "because": r["justification"],
            "abandon_reason": r["abandon_reason"],
            # the searches meant to check it that are still to do or pending
            "searches": [{"code": x[0], "result": x[1], "what": search_what(_search_row(conn, x[0]))}
                         for x in conn.execute(
                "SELECT r.code, r.result FROM research_hypothesis rh JOIN research r"
                " ON r.code = rh.id_research WHERE rh.id_hypothesis = ?"
                " AND (r.result IS NULL OR r.result = 'pending')"
                " ORDER BY r.code COLLATE code_order", (hid,))],
            "conclusion": r["id_conclusion"], "conclusion_status": r["k_status"],
            "refuted_by": [{"code": e[0], "date": (lambda d: d.get("start", {}).get("written")
                                                   or d.get("start", {}).get("text"))(
                               _dates(conn, "id_evidence", e[0], "fr"))}
                           for e in conn.execute(
                               "SELECT id_evidence FROM hypothesis_evidence"
                               " WHERE id_hypothesis = ? ORDER BY id_evidence COLLATE code_order",
                               (hid,))]
                          + [{"code": x[0], "date": dmy_iso(x[1]), "search": True}
                             for x in conn.execute(
                                 "SELECT r.code, r.done_on FROM hypothesis_research hr"
                                 " JOIN research r ON r.code = hr.id_research"
                                 " WHERE hr.id_hypothesis = ? ORDER BY r.code COLLATE code_order",
                                 (hid,))],
        })
    out.sort(key=lambda h: _HYPOTHESIS_ORDER.get(h["status"], 3))   # stable
    return out


def _facts_text(conn, column: str, table: str, ident: str) -> str:
    """« entre 1796 et 1811, Ittenheim » : the date, the place, the attributes
    and the links of a conclusion or an hypothesis, in French."""
    dates = _dates(conn, column, ident, "fr")
    parts = []
    if "start" in dates:
        parts.append(dates["start"]["text"] + (f" jusqu'à {dates['end']['text']}"
                                               if "end" in dates else ""))
    elif "end" in dates:
        parts.append(f"jusqu'à {dates['end']['text']}")
    place = conn.execute(f"SELECT pl.label FROM {table} x JOIN place pl ON pl.code = x.id_place"
                         " WHERE x.code = ?", (ident,)).fetchone()
    if place:
        parts.append(place[0])
    attrs = _attributes(conn, table, ident)
    if attrs:
        parts.append(" ".join(a["value"] for a in attrs))
    who = lambda p: _person_name(conn, p) or mention_name_of(conn, p) or p  # noqa: E731
    for a, label, b in conn.execute(
            f"SELECT x.id_person, t.label, x.id_person_to FROM {table}_relation x"
            f" JOIN relation_type t USING (id_relation_type) WHERE x.{column} = ?"
            " ORDER BY x.rowid", (ident,)):
        words = RELATIONS[label][2] if label in RELATIONS else label
        parts.append(f"{who(a)} ({a}) {words} {who(b)} ({b})")
    return ", ".join(parts)


def hypothesis_text(conn, hypothesis_id: str) -> str:
    return _facts_text(conn, "id_hypothesis", "hypothesis", hypothesis_id)


def conclusion_text(conn, conclusion_id: str) -> str:
    return _facts_text(conn, "id_conclusion", "conclusion", conclusion_id)


_HYPOTHESIS_STATUS = {"open": "ouverte", "confirmed": "confirmée", "abandoned": "abandonnée"}


def list_hypotheses(conn: sqlite3.Connection, person_id: Optional[str],
                    person_code: Optional[str], line: int = 0) -> Table:
    """`ls hypotheses [of P]`: the research to do, open first, with where
    to look; those of the questions of a person (as in see P)."""
    sql = ("SELECT h.code FROM hypothesis h JOIN question q ON q.code = h.id_question"
           " JOIN fact_type ft USING (id_fact_type)")
    args: tuple = ()
    title = "Hypothèses"
    if person_id is not None:
        sql += " WHERE " + _PERSON_QUESTIONS
        args = (person_id, person_id, person_id)
        title = f"Hypothèses de {person_code}"
    codes = [r[0] for r in conn.execute(
        sql + " ORDER BY CASE h.status WHEN 'open' THEN 0 WHEN 'confirmed' THEN 1 ELSE 2 END,"
        " h.code COLLATE code_order", args)]
    rows = []
    for hid in codes:
        r = conn.execute("SELECT h.status, q.code, q.label, h.id_conclusion"
                         " FROM hypothesis h JOIN question q ON q.code = h.id_question"
                         " WHERE h.code = ?", (hid,)).fetchone()
        state = _HYPOTHESIS_STATUS[r[0]] + (f" ({r[3]})" if r[0] == "confirmed" and r[3] else "")
        todo = ", ".join(x[0] for x in conn.execute(
            "SELECT r.code FROM research_hypothesis rh JOIN research r ON r.code = rh.id_research"
            " WHERE rh.id_hypothesis = ? AND (r.result IS NULL OR r.result = 'pending')"
            " ORDER BY r.code COLLATE code_order", (hid,)))
        rows.append((hid, r[1], r[2], hypothesis_text(conn, hid), state, todo or None))
    return Table(title, ["code", "question", "libellé", "hypothèse", "état", "à faire"],
                 rows, line)


# ---------------------------------------------------------------------------
# see REPOSITORY, see SOURCE
# ---------------------------------------------------------------------------

def repository_sheet(conn: sqlite3.Connection, repository_id: str, code: str,
                     line: int = 0) -> RepositorySheet:
    r = conn.execute("SELECT name, address, url FROM repository WHERE code = ?",
                     (repository_id,)).fetchone()
    return RepositorySheet(code, r[0], r[1], r[2], [
        {"code": s[0], "title": s[1], "source_type": s[2], "reference": s[3], "citations": s[4]}
        for s in conn.execute(
            "SELECT s.code, s.title, s.source_type, s.reference,"
            " (SELECT count(*) FROM citation c WHERE c.id_source = s.code)"
            " FROM source s WHERE s.id_repository = ? ORDER BY s.code COLLATE code_order",
            (repository_id,))], line)


def _repository(code: Optional[str], name: Optional[str]) -> Optional[dict]:
    return {"code": code, "name": name} if code else None


def source_sheet(conn: sqlite3.Connection, source_id: str, code: str,
                 line: int = 0) -> SourceSheet:
    r = conn.execute("SELECT s.title, s.source_type, s.classification, s.reference, s.url,"
                     " d.code, d.name FROM source s LEFT JOIN repository d ON d.code = s.id_repository"
                     " WHERE s.code = ?", (source_id,)).fetchone()
    sheet = SourceSheet(code, r[0], r[1], r[2], r[3], r[4],
                        repository=_repository(r[5], r[6]), line=line)
    for c in conn.execute(
            "SELECT c.code, c.locator, c.transcription,"
            " (SELECT count(*) FROM mention m WHERE m.id_citation = c.code),"
            " (SELECT count(*) FROM evidence e WHERE e.id_citation = c.code)"
            " FROM citation c WHERE c.id_source = ? ORDER BY c.code COLLATE code_order", (source_id,)):
        sheet.citations.append({"code": c[0], "locator": c[1], "text": c[2],
                                "mentions": c[3], "evidences": c[4]})
    sheet.chain = _chain(conn, code)
    sheet.searches = source_searches(conn, source_id)
    return sheet


# ---------------------------------------------------------------------------
# Questions created with a person (default questions)
# ---------------------------------------------------------------------------

def question_fact_types(conn: sqlite3.Connection) -> list:
    """[(label, is_default)] of every fact type, in the order of the questions
    of a person: Name, Birth, Baptism, Banns, Marriage, Death, Burial, then the others."""
    rows = conn.execute(
        "SELECT label, default_question FROM fact_type ft"
        " ORDER BY CASE ft.label "
        + " ".join(f"WHEN '{t}' THEN {i}" for i, t in enumerate(QUESTION_PRIORITY, 1))
        + f" ELSE {len(QUESTION_PRIORITY) + 1} END, ft.id_fact_type").fetchall()
    return [(r[0], bool(r[1])) for r in rows]


def mention_name_of(conn: sqlite3.Connection, person_id: str) -> Optional[str]:
    """Name as written in the mentions identified to the person (retained
    first), or None."""
    r = conn.execute(
        "SELECT n.given_name, n.family_name FROM identification i"
        " JOIN v_mention_name n USING (id_mention)"
        " WHERE i.id_person = ? AND i.status <> 'rejected'"
        " ORDER BY i.status = 'retained' DESC, n.id_evidence COLLATE code_order LIMIT 1",
        (person_id,)).fetchone()
    if not r:
        return None
    return " ".join(x for x in (r[0], r[1]) if x) or None


def join_names(names: list) -> str:
    """« Jean », « Jean et Marie », « Jean, Marie et Anne »."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} et {names[-1]}"


def question_label(fact_type: str, who: str) -> str:
    """Generated label: « Naissance de Jean Muller », « Nom d'Anne Roth »."""
    elided = who[:1].lower() in "aeiouyhàâéèêëîïôöûü" and not who[:1].isdigit()
    return f"{fr(fact_type)} {'d' + chr(39) if elided else 'de '}{who}"


def linked_mentions(conn: sqlite3.Connection, person_id: str) -> list:
    """The relatives of a person that are still mentions (no person stands for
    them): what the web console offers to create under a new person. Each:
    mention code, written name, link seen from the person (« père »), and the
    evidences that give it."""
    f = person_family(conn, person_id)
    found: dict = {}

    def add(entry, kind):
        if not entry or not entry.get("mention"):
            return
        label = kind_label(kind, person_sex(conn, entry["code"])["value"])
        label = label[:-3] if label.endswith(" de") else label
        item = found.setdefault(entry["code"], {"mention": entry["code"], "name": entry["name"],
                                                "links": [], "evidence": []})
        if label not in item["links"]:
            item["links"].append(label)
        for e in entry.get("evidence", []):
            if e not in item["evidence"]:
                item["evidence"].append(e)

    for p in f["parents"]:
        add(p, "parent")
    for u in f["unions"]:
        m = u["marriage"]
        if u["spouse"]:
            add({**u["spouse"], "evidence": [m["code"]] if m and m["from"] == "evidence" else []},
                "spouse")
        for c in u["children"]:
            add(c, "child")
    for s in f["siblings"]:
        add(s, "sibling")
    for o in f["others"]:       # the kind of the person towards the other
        add(o, INVERSE.get(o["kind"], o["kind"]))
    return sorted(found.values(), key=lambda x: _code_key(x["mention"]))


# ---------------------------------------------------------------------------
# Research log (grammar 0.31): searches (R), notes (N), events, state of a
# question. Read by the Questions of see P (the Journal of each question),
# see Q, see S, `ls searches` and `ls todo`.
# ---------------------------------------------------------------------------

SEARCH_RESULT = {"found": "trouvé", "nothing": "néant", "pending": "en attente",
                 "unavailable": "lacune", None: "à faire"}


def dmy_iso(iso: Optional[str]) -> Optional[str]:
    """'2026-12-05' -> '05/12/2026'."""
    if not iso:
        return iso
    y, m, d = iso[:10].split("-")
    return f"{d}/{m}/{y}"


def _search_row(conn, rid: str) -> dict:
    r = conn.execute(
        "SELECT r.code, r.id_source, s.title, d.name, s.reference, r.label, r.locator,"
        " r.result, r.done_on, r.description, r.recorded_at, r.rowid, d.code FROM research r"
        " LEFT JOIN source s ON s.code = r.id_source"
        " LEFT JOIN repository d ON d.code = s.id_repository WHERE r.code = ?", (rid,)).fetchone()
    return {
        "code": r[0],
        "source": ({"code": r[1], "title": r[2], "repository": _repository(r[12], r[3]),
                    "reference": r[4]}
                   if r[1] else None),
        "label": r[5], "locator": r[6], "result": r[7], "date": dmy_iso(r[8]),
        "iso": r[8], "note": r[9], "recorded_at": r[10], "seq": r[11],
        "questions": [x[0] for x in conn.execute(
            "SELECT id_question FROM research_question WHERE id_research = ?"
            " ORDER BY id_question COLLATE code_order", (rid,))],
        "hypotheses": [x[0] for x in conn.execute(
            "SELECT id_hypothesis FROM research_hypothesis WHERE id_research = ?"
            " ORDER BY id_hypothesis COLLATE code_order", (rid,))],
        "citations": [x[0] for x in conn.execute(
            "SELECT id_citation FROM research_citation WHERE id_research = ?"
            " ORDER BY id_citation COLLATE code_order", (rid,))],
        "refutes": [x[0] for x in conn.execute(
            "SELECT id_hypothesis FROM hypothesis_research WHERE id_research = ?"
            " ORDER BY id_hypothesis COLLATE code_order", (rid,))],
    }


def search_what(s: dict) -> str:
    """« S15 Sépultures d'Ittenheim (1796-1811) » or the free label."""
    what = f"{s['source']['code']} {s['source']['title']}" if s["source"] else s["label"]
    if s["source"] and s["label"]:
        what += f" : {s['label']}"
    return what + (f" ({s['locator']})" if s["locator"] else "")


def search_line(conn, rid: str) -> str:
    """The creation message of a search, in French."""
    s = _search_row(conn, rid)
    head = SEARCH_RESULT[s["result"]] + (f" le {s['date']}" if s["date"] else "")
    parts = [head, search_what(s)]
    if s["citations"]:
        parts.append("→ " + ", ".join(s["citations"]))
    fors = []
    for q in s["questions"]:
        label = conn.execute("SELECT label FROM question WHERE code = ?", (q,)).fetchone()[0]
        fors.append(f"{q} {label}")
    parts.append("pour " + ", ".join(fors + s["hypotheses"]))
    return " · ".join(parts)


def _question_searches(conn, question_id: str) -> list:
    return [_search_row(conn, r[0]) for r in conn.execute(
        "SELECT id_research FROM research_question WHERE id_question = ?"
        " ORDER BY id_research COLLATE code_order", (question_id,))]


def question_state(conn, question_id: str, searches: Optional[list] = None) -> dict:
    """État de la recherche : en cours, résolue (automatiquement : une
    conclusion retenue et plus rien d'ouvert ; ou `close`), en sommeil."""
    state, reason, on = conn.execute(
        "SELECT state, state_reason, state_on FROM question WHERE code = ?",
        (question_id,)).fetchone()
    if searches is None:
        searches = _question_searches(conn, question_id)
    todo = sum(1 for s in searches if s["result"] is None)
    pending = sum(1 for s in searches if s["result"] == "pending")
    if state is None:
        retained = conn.execute("SELECT 1 FROM conclusion WHERE id_question = ?"
                                " AND status = 'retained'", (question_id,)).fetchone()
        open_h = conn.execute("SELECT 1 FROM hypothesis WHERE id_question = ?"
                              " AND status = 'open'", (question_id,)).fetchone()
        state = "resolved" if retained and not open_h and not todo and not pending else "open"
    label = {"open": "en cours", "resolved": "résolue", "closed": "résolue",
             "suspended": "en sommeil"}[state]
    return {"state": state, "label": label, "reason": reason, "date": dmy_iso(on),
            "todo": todo, "pending": pending}


_EVENT_LABELS = {
    ("question", "created"): "question créée", ("question", "closed"): "résolue",
    ("question", "suspended"): "mise en sommeil", ("question", "reopened"): "rouverte",
    ("conclusion", "retained"): "retenue", ("conclusion", "proposed"): "proposée",
    ("conclusion", "rejected"): "écartée",
    ("hypothesis", "open"): "hypothèse ouverte", ("hypothesis", "confirmed"): "hypothèse confirmée",
    ("hypothesis", "abandoned"): "hypothèse abandonnée",
    ("hypothesis", "reopened"): "hypothèse rouverte",
}


def question_journal(conn, question_id: str) -> dict:
    """Le journal d'une question : les démarches à faire, puis les entrées
    datées, de la plus récente à la plus ancienne (démarches faites ou en
    attente, notes, événements des conclusions, hypothèses et de la question)."""
    searches = _question_searches(conn, question_id)
    todo = [s for s in searches if s["result"] is None]
    entries = []
    for s in searches:
        if s["result"] is not None:
            entries.append({"type": "search", "sort": (s["iso"], s["recorded_at"], 1, s["seq"]),
                            "date": s["date"], **s})
    for code, text, dated, at, seq in conn.execute(
            "SELECT code, text, dated, recorded_at, rowid FROM research_note WHERE id_question = ?",
            (question_id,)):
        entries.append({"type": "note", "sort": (dated, at, 1, seq), "date": dmy_iso(dated),
                        "code": code, "text": text})
    for on, at, subject, kind, code, detail, seq in conn.execute(
            "SELECT happened_on, recorded_at, subject, kind, code, detail, id_event"
            " FROM research_event WHERE id_question = ?", (question_id,)):
        entry = {"type": "event", "sort": (on, at, 0, seq), "date": dmy_iso(on), "subject": subject,
                 "kind": kind, "label": _EVENT_LABELS.get((subject, kind), kind),
                 "code": code, "detail": detail, "text": None}
        if subject == "conclusion" and code and conn.execute(
                "SELECT 1 FROM conclusion WHERE code = ?", (code,)).fetchone():
            entry["text"] = conclusion_text(conn, code) or None
            if kind == "rejected":
                entry["detail"] = conn.execute("SELECT justification FROM conclusion WHERE code = ?",
                                               (code,)).fetchone()[0]
        elif subject == "hypothesis" and code and conn.execute(
                "SELECT 1 FROM hypothesis WHERE code = ?", (code,)).fetchone():
            entry["text"] = hypothesis_text(conn, code) or None
            if kind == "abandoned":
                entry["refuted_by"] = [x[0] for x in conn.execute(
                    "SELECT id_evidence FROM hypothesis_evidence WHERE id_hypothesis = ?"
                    " UNION ALL SELECT id_research FROM hypothesis_research WHERE id_hypothesis = ?",
                    (code, code))]
            if kind == "confirmed":
                entry["conclusion"] = conn.execute(
                    "SELECT id_conclusion FROM hypothesis WHERE code = ?", (code,)).fetchone()[0]
        entries.append(entry)
    # newest first; on the same day, the last recorded first (stable sort)
    entries.sort(key=lambda e: e["sort"], reverse=True)
    for e in entries:
        del e["sort"]
    return {"todo": todo, "entries": entries,
            "state": question_state(conn, question_id, searches)}


def list_searches(conn: sqlite3.Connection, of: Optional[tuple], todo_only: bool,
                  line: int = 0) -> Table:
    """`ls searches [of P|Q|S]`: the searches, newest first; `ls todo`:
    those to do or pending, grouped by repository (to prepare a visit)."""
    sql = "SELECT r.code FROM research r"
    args: tuple = ()
    title = "À faire" if todo_only else "Démarches"
    where = []
    if of is not None:
        kind, ident = of
        if kind == "source":
            where.append("r.id_source = ?")
            args = (ident,)
        elif kind == "question":
            where.append("r.code IN (SELECT id_research FROM research_question WHERE id_question = ?)")
            args = (ident,)
        else:
            where.append("r.code IN (SELECT rq.id_research FROM research_question rq"
                         " JOIN question q ON q.code = rq.id_question WHERE "
                         + _PERSON_QUESTIONS + ")")
            args = (ident, ident, ident)
        title += f" de {ident}"
    if todo_only:
        where.append("(r.result IS NULL OR r.result = 'pending')")
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = [_search_row(conn, r[0]) for r in conn.execute(sql, args)]
    if todo_only:
        def kept(s):
            return (s["source"] or {}).get("repository")
        rows.sort(key=lambda s: (kept(s) is None, repository_key(kept(s)["name"]) if kept(s) else "",
                                 s["result"] is not None, _code_key(s["code"])))
        return Table(title, ["dépôt", "code", "état", "recherche", "questions", "pour"],
                     [("{code} {name}".format(**kept(s)) if kept(s) else "(sans dépôt)", s["code"],
                       SEARCH_RESULT[s["result"]] + (f" depuis le {s['date']}" if s["date"] else ""),
                       search_what(s), ", ".join(s["questions"]), ", ".join(s["hypotheses"]))
                      for s in rows], line)
    rows.sort(key=lambda s: (s["result"] is not None, s["iso"] or "", s["recorded_at"]),
              reverse=True)
    rows.sort(key=lambda s: s["result"] is not None)          # to do first, then newest first
    return Table(title, ["code", "date", "résultat", "recherche", "questions", "citations", "note"],
                 [(s["code"], s["date"], SEARCH_RESULT[s["result"]], search_what(s),
                   ", ".join(s["questions"]), ", ".join(s["citations"]), s["note"])
                  for s in rows], line)


def source_searches(conn, source_id: str) -> list:
    """The searches made in a source (see S), with their questions."""
    out = []
    for (rid,) in conn.execute("SELECT code FROM research WHERE id_source = ?", (source_id,)):
        s = _search_row(conn, rid)
        s["question_labels"] = [{"code": q, "label": conn.execute(
            "SELECT label FROM question WHERE code = ?", (q,)).fetchone()[0]} for q in s["questions"]]
        out.append(s)
    out.sort(key=lambda s: (s["result"] is not None, s["iso"] or "", s["recorded_at"]), reverse=True)
    out.sort(key=lambda s: s["result"] is not None)
    return out

"""Evidences and conclusions of relationship (grammar 0.27, schema 9).

A link between two persons is an evidence of its own, of fact type
`Relationship`: « Pierre est le père de Joseph » has its code, its quality
(primary/secondary, direct/indirect) and its conclusions. Its link is the one
row of `mention_relation` that carries its code (`M2 as Father of M1`, closed
list of relations.py).

A relationship is concluded on a question of type `Relationship` about one
person, which asks for one link towards that person: « Père de Joseph
Specht » (Father). The question is found from the link by `question_key`:
a parent link asks for the parent of its target, a child link for the parent
it names (Father or Mother when the sex of that parent is known), any other
link for the link itself, towards its target (« Parrain de Joseph »).

When both mentions of a relationship evidence have their person (retained
identification), the evidence makes a proposed, probable conclusion on that
question, or supports the conclusion that already says the same link
(`conclude_evidence`). This module also migrates a base of schema 8, where
the family links were roles of the facts and links inside their evidences.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from .relations import INVERSE, RELATIONS
from .roles import RELATIONSHIP, RETIRED_ROLES, ROLES

AUTO_STATUS, AUTO_CONFIDENCE = "proposed", "probable"


def _one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()


def fact_id(conn: sqlite3.Connection) -> int:
    return _one(conn, "SELECT id_fact_type FROM fact_type WHERE label = ?", (RELATIONSHIP,))[0]


def is_relationship(conn: sqlite3.Connection, evidence: str) -> bool:
    return _one(conn, "SELECT 1 FROM evidence e JOIN fact_type f USING (id_fact_type)"
                      " WHERE e.code = ? AND f.label = ?", (evidence, RELATIONSHIP)) is not None


def person_sex(conn: sqlite3.Connection, person: str) -> Optional[str]:
    """M or F when the mentions of the person agree, else None."""
    sexes = {r[0] for r in conn.execute(
        "SELECT m.sex FROM identification i JOIN mention m ON m.code = i.id_mention"
        " WHERE i.id_person = ? AND i.status <> 'rejected' AND m.sex IS NOT NULL", (person,))}
    return sexes.pop() if len(sexes) == 1 else None


def question_key(conn: sqlite3.Connection, a: str, label: str, b: str) -> tuple:
    """(persons the question is about, link it asks for) for « a is label of b ».

    The father and the mother of a person are one answer each: their question
    is about the child alone (« Père de Joseph »), whichever way the link is
    written (`Daughter of` a man asks for the father). Any other link may have
    several answers (brothers, spouses, godparents): its question is about the
    two persons (« Jean Specht, oncle de Joseph Specht »)."""
    kind = RELATIONS[label][0]
    if kind == "child":         # a is the child of b: b is the parent of a
        parent = {"M": "Father", "F": "Mother"}.get(person_sex(conn, b))
        if parent:
            return (a,), parent
    if label in ("Father", "Mother"):
        return (b,), label
    return (b, a), label


def _kinds(kind: str) -> tuple:
    return tuple({kind, INVERSE.get(kind, kind)})


def name_of(conn: sqlite3.Connection, person: str) -> str:
    from . import queries      # late import: queries is heavy and imports much
    return (queries._person_name(conn, person) or queries.mention_name_of(conn, person)
            or person)


def _of(words: str, who: str) -> str:
    """« père de » + « Anne » -> « père d'Anne »."""
    if words.endswith(" de") and who[:1].lower() in "aeiouyhàâéèêëîïôöûü":
        return words[:-3] + " d'" + who
    return f"{words} {who}"


def question_label(conn: sqlite3.Connection, label: str, persons: tuple) -> str:
    """« Père de Jean Muller », « Jean Specht, oncle de Joseph Specht »."""
    text = _of(RELATIONS[label][2], name_of(conn, persons[0]))
    if len(persons) == 1:
        return text[:1].upper() + text[1:]
    return f"{name_of(conn, persons[1])}, {text}"


def new_question(conn: sqlite3.Connection, persons: tuple, label: str) -> tuple:
    """Creates the question of the link `label` about `persons`. Returns (code, label)."""
    from .database import next_code
    code = next_code(conn, "question")
    text = question_label(conn, label, persons)
    rid = _one(conn, "SELECT id_relation_type FROM relation_type WHERE label = ?", (label,))[0]
    conn.execute("INSERT INTO question (code, id_fact_type, label, id_relation_type)"
                 " VALUES (?,?,?,?)", (code, fact_id(conn), text, rid))
    for person in persons:
        conn.execute("INSERT INTO question_person VALUES (?,?)", (code, person))
    return code, text


def find_question(conn: sqlite3.Connection, persons: tuple, label: str) -> tuple:
    """(code, label, created) of the question of the link `label` about
    `persons`, created when there is none. A question about two persons is
    found for any link of the same kind or of its inverse (`Uncle` and
    `Nephew` ask the same)."""
    if len(persons) == 1:
        row = _one(conn,
                   "SELECT q.code, q.label FROM question q JOIN question_person qp"
                   " ON qp.id_question = q.code JOIN relation_type t"
                   " ON t.id_relation_type = q.id_relation_type"
                   " WHERE qp.id_person = ? AND t.label = ?"
                   " AND (SELECT COUNT(*) FROM question_person x WHERE x.id_question = q.code) = 1"
                   " ORDER BY q.code COLLATE code_order LIMIT 1", (persons[0], label))
    else:
        kinds = _kinds(RELATIONS[label][0])
        row = _one(conn,
                   "SELECT q.code, q.label FROM question q JOIN relation_type t"
                   " ON t.id_relation_type = q.id_relation_type"
                   " WHERE t.kind IN (%s) AND q.code IN (SELECT id_question FROM question_person"
                   " WHERE id_person = ?) AND q.code IN (SELECT id_question FROM question_person"
                   " WHERE id_person = ?) ORDER BY q.code COLLATE code_order LIMIT 1"
                   % ",".join("?" * len(kinds)), (*kinds, persons[0], persons[1]))
    if row:
        return row[0], row[1], False
    return (*new_question(conn, persons, label), True)


def conclude_link(conn: sqlite3.Connection, a: str, label: str, b: str, evidence: str, *,
                  status: str = AUTO_STATUS, confidence: str = AUTO_CONFIDENCE,
                  justification: Optional[str] = None) -> Optional[dict]:
    """Concludes « a is label of b » from `evidence`: on the question of the
    link, a conclusion that is not rejected and links the same two persons
    receives the evidence as a support, otherwise a new conclusion is made.
    Returns {conclusion, question, label, created_question, new} or None when
    nothing changed."""
    from .database import next_code
    persons, asked = question_key(conn, a, label, b)
    question, qlabel, created = find_question(conn, persons, asked)
    rid = _one(conn, "SELECT id_relation_type FROM relation_type WHERE label = ?", (label,))[0]
    same = _one(conn,
                "SELECT k.code FROM conclusion k JOIN conclusion_relation x ON x.id_conclusion = k.code"
                " WHERE k.id_question = ? AND k.status <> 'rejected'"
                " AND ((x.id_person = ? AND x.id_person_to = ?) OR (x.id_person = ? AND x.id_person_to = ?))"
                " ORDER BY k.code COLLATE code_order LIMIT 1", (question, a, b, b, a))
    taken = _one(conn, "SELECT 1 FROM conclusion WHERE id_question = ? AND status = 'retained'",
                 (question,))
    if same:
        changed = False
        if not _one(conn, "SELECT 1 FROM conclusion_evidence WHERE id_conclusion = ?"
                          " AND id_evidence = ?", (same[0], evidence)):
            conn.execute("INSERT INTO conclusion_evidence VALUES (?,?,'supports')",
                         (same[0], evidence))
            changed = True
        if status == "retained" and not taken:
            # the migration: a retained conclusion of the same link
            conn.execute("UPDATE conclusion SET status = 'retained', confidence = ?"
                         " WHERE code = ?", (confidence, same[0]))
            changed = True
        if not changed:
            return None
        return {"conclusion": same[0], "question": question, "label": qlabel,
                "created_question": created, "new": False}
    if status == "retained" and taken:
        status = "proposed"      # one retained conclusion per question
    kid = next_code(conn, "conclusion")
    conn.execute("INSERT INTO conclusion (code, id_question, status, confidence, justification,"
                 " id_main_evidence, participants_written, relations_written)"
                 " VALUES (?,?,?,?,?,?,1,1)", (kid, question, status, confidence, justification,
                                               evidence))
    conn.execute("INSERT INTO conclusion_evidence VALUES (?,?,'supports')", (kid, evidence))
    conn.execute("INSERT INTO conclusion_relation (id_conclusion, id_person, id_relation_type,"
                 " id_person_to) VALUES (?,?,?,?)", (kid, a, rid, b))
    return {"conclusion": kid, "question": question, "label": qlabel,
            "created_question": created, "new": True}


def _retained(conn, mention: str) -> Optional[str]:
    row = _one(conn, "SELECT id_person FROM identification WHERE id_mention = ?"
                     " AND status = 'retained'", (mention,))
    return row[0] if row else None


def conclude_evidence(conn: sqlite3.Connection, evidence: str) -> list:
    """A relationship evidence whose two mentions have their person concludes
    its link (proposed, probable). Returns the French lines of the message,
    {kind, text}."""
    row = _one(conn, "SELECT x.id_mention, t.label, x.id_mention_to FROM mention_relation x"
                     " JOIN relation_type t USING (id_relation_type) WHERE x.id_evidence = ?",
               (evidence,))
    if row is None or not is_relationship(conn, evidence):
        return []
    a, b = _retained(conn, row[0]), _retained(conn, row[2])
    if a is None or b is None or a == b:
        return []
    done = conclude_link(conn, a, row[1], b, evidence)
    if done is None:
        return []
    words = RELATIONS[row[1]][2]
    link = f"{name_of(conn, a)} ({a}) {words} {name_of(conn, b)} ({b})"
    title = f"{done['conclusion']} · {done['label']}"
    if not done["new"]:
        return [{"kind": "ok", "text": f"{evidence} ajoutée aux preuves de {title} : {link}"}]
    made = " (question créée)" if done["created_question"] else ""
    return [{"kind": "ok", "text": f"conclu {title}{made} : {link}, proposée, probable, "
                                   f"d'après {evidence}"}]


def conclude_mention(conn: sqlite3.Connection, mention: str) -> list:
    """The mention got its person: the relationship evidences that hold it
    conclude their link when the other mention has its person too."""
    lines = []
    for (evidence,) in conn.execute(
            "SELECT DISTINCT x.id_evidence FROM mention_relation x JOIN evidence e"
            " ON e.code = x.id_evidence JOIN fact_type f USING (id_fact_type)"
            " WHERE f.label = ? AND ? IN (x.id_mention, x.id_mention_to)"
            " ORDER BY x.id_evidence COLLATE code_order", (RELATIONSHIP, mention)).fetchall():
        lines += conclude_evidence(conn, evidence)
    return lines


# ---------------------------------------------------------------- migration

def migrate(conn: sqlite3.Connection) -> None:
    """Schema 8 -> 9, inside the caller's transaction. Each family role of a
    fact (Father, Mother, Spouse, HusbandFather..., Godfather, Godmother) and
    each link written in a fact evidence becomes a relationship evidence of
    the same citation and quality; each such role or link of a conclusion
    becomes a conclusion of relationship, of the same status and confidence,
    on the question of its link. The retired roles leave the facts."""
    from .database import next_code
    rel_fact = fact_id(conn)
    retired = {r[0]: r[1] for r in conn.execute(
        "SELECT id_role, label FROM role WHERE label IN (%s)"
        % ",".join("?" * len(RETIRED_ROLES)), tuple(RETIRED_ROLES))}
    rid = {r[1]: r[0] for r in conn.execute("SELECT id_relation_type, label FROM relation_type")}
    made: dict = {}          # (fact evidence, mention, link, mention) -> relationship evidence

    def kin_of(rows):
        """kinship -> holders, for the roles that stay."""
        out: dict = {}
        for holder, label in rows:
            k = ROLES.get(label)
            if k:
                out.setdefault(k, []).append(holder)
        return out

    for (e, citation, quality, kind) in conn.execute(
            "SELECT e.code, e.id_citation, e.information_quality, e.evidence_kind FROM evidence e"
            " WHERE e.id_fact_type <> ? AND (EXISTS (SELECT 1 FROM mention_relation x"
            " WHERE x.id_evidence = e.code) OR EXISTS (SELECT 1 FROM involvement i"
            " WHERE i.id_evidence = e.code AND i.id_role IN (%s)))"
            " ORDER BY e.code COLLATE code_order" % ",".join("?" * len(retired)),
            (rel_fact, *retired)).fetchall():
        involved = conn.execute("SELECT i.id_mention, r.label, i.id_role FROM involvement i"
                                " JOIN role r USING (id_role) WHERE i.id_evidence = ?"
                                " ORDER BY i.rowid", (e,)).fetchall()
        kin = kin_of((m, label) for m, label, _ in involved)
        links = []
        for m, label, role in involved:
            if role not in retired:
                continue
            link, target = RETIRED_ROLES[label]
            if link == "Spouse":
                sex = _one(conn, "SELECT sex FROM mention WHERE code = ?", (m,))[0]
                link = {"M": "Husband", "F": "Wife"}.get(sex, link)
            for t in kin.get(target, [])[:1]:
                if t != m:
                    links.append((m, link, t))
        for m, label, t in conn.execute(
                "SELECT x.id_mention, t.label, x.id_mention_to FROM mention_relation x"
                " JOIN relation_type t USING (id_relation_type) WHERE x.id_evidence = ?"
                " ORDER BY x.rowid", (e,)).fetchall():
            links.append((m, label, t))
        conn.execute("DELETE FROM mention_relation WHERE id_evidence = ?", (e,))
        conn.execute("DELETE FROM involvement WHERE id_evidence = ? AND id_role IN (%s)"
                     % ",".join("?" * len(retired)), (e, *retired))
        for m, link, t in dict.fromkeys(links):
            code = next_code(conn, "evidence")
            conn.execute("INSERT INTO evidence (code, id_citation, id_fact_type, information_quality,"
                         " evidence_kind) VALUES (?,?,?,?,?)", (code, citation, rel_fact, quality, kind))
            conn.execute("INSERT INTO mention_relation (id_evidence, id_mention, id_relation_type,"
                         " id_mention_to, id_citation) VALUES (?,?,?,?,?)",
                         (code, m, rid[link], t, citation))
            conn.execute("UPDATE mention SET sex = (SELECT sex FROM relation_type WHERE label = ?)"
                         " WHERE code = ? AND sex IS NULL", (link, m))
            made[(e, m, link, t)] = code

    def persons_of(mention):
        return {r[0] for r in conn.execute("SELECT id_person FROM identification"
                                           " WHERE id_mention = ? AND status <> 'rejected'",
                                           (mention,))}

    def evidence_for(main, a, link, b):
        """The relationship evidence made from the main evidence of a
        conclusion for that link, else the main evidence itself."""
        mine = [(k, v) for k, v in made.items() if k[0] == main and k[2] == link]
        for (_, m, _, t), code in mine:
            if a in persons_of(m) and b in persons_of(t):
                return code
        return mine[0][1] if mine else main

    for (k, status, confidence, justification, main) in conn.execute(
            "SELECT k.code, k.status, k.confidence, k.justification, k.id_main_evidence"
            " FROM conclusion k JOIN question q ON q.code = k.id_question"
            " WHERE q.id_fact_type <> ? AND (EXISTS (SELECT 1 FROM conclusion_relation x"
            " WHERE x.id_conclusion = k.code) OR EXISTS (SELECT 1 FROM participation p"
            " WHERE p.id_conclusion = k.code AND p.id_role IN (%s)))"
            " ORDER BY k.code COLLATE code_order" % ",".join("?" * len(retired)),
            (rel_fact, *retired)).fetchall():
        involved = conn.execute("SELECT p.id_person, r.label, p.id_role FROM participation p"
                                " JOIN role r USING (id_role) WHERE p.id_conclusion = ?"
                                " ORDER BY p.rowid", (k,)).fetchall()
        kin = kin_of((p, label) for p, label, _ in involved)
        links = []
        for p, label, role in involved:
            if role not in retired:
                continue
            link, target = RETIRED_ROLES[label]
            if link == "Spouse":
                link = {"M": "Husband", "F": "Wife"}.get(person_sex(conn, p), link)
            for t in kin.get(target, [])[:1]:
                if t != p:
                    links.append((p, link, t))
        for a, label, b in conn.execute(
                "SELECT x.id_person, t.label, x.id_person_to FROM conclusion_relation x"
                " JOIN relation_type t USING (id_relation_type) WHERE x.id_conclusion = ?"
                " ORDER BY x.rowid", (k,)).fetchall():
            links.append((a, label, b))
        conn.execute("DELETE FROM conclusion_relation WHERE id_conclusion = ?", (k,))
        conn.execute("DELETE FROM participation WHERE id_conclusion = ? AND id_role IN (%s)"
                     % ",".join("?" * len(retired)), (k, *retired))
        for a, link, b in dict.fromkeys(links):
            conclude_link(conn, a, link, b, evidence_for(main, a, link, b), status=status,
                          confidence=confidence, justification=justification)
    conn.execute("UPDATE fact_type SET default_question = 1 WHERE id_fact_type = ?", (rel_fact,))

"""Links between persons carried by a conclusion (rule 5 quater).

A conclusion holds the persons of its fact with a role (table
`participation`) and, since schema 7, the links between persons that it
concludes (table `conclusion_relation`): `P1 as Son of P2`, written in
`conclude` or taken from the links between mentions of its main evidence.

A link of the main evidence is taken when both of its mentions have a
retained identification, with two persons that differ. It is left out when
the roles of the conclusion already say it (`@nico as Father of @jean` taken
as the role Father, rule 5 bis), and taken later, when a mention gets its
person (rule 5 ter), if the links of the conclusion were not written.
"""

from __future__ import annotations

import sqlite3

# (kinship of the first person, kinship of the second) that make the first
# person a parent of the second, or the two persons a couple.
_PARENT_OF = {("father", "principal"), ("mother", "principal"),
              ("husband_father", "husband"), ("husband_mother", "husband"),
              ("wife_father", "wife"), ("wife_mother", "wife")}
_COUPLE = {("husband", "wife"), ("wife", "husband"), ("principal", "spouse"),
           ("spouse", "principal")}


def _kinships(conn: sqlite3.Connection, conclusion: str) -> dict:
    """person -> set of the kinships of their roles in the conclusion."""
    out: dict = {}
    for person, kinship in conn.execute(
            "SELECT pa.id_person, r.kinship FROM participation pa JOIN role r USING (id_role)"
            " WHERE pa.id_conclusion = ? AND r.kinship IS NOT NULL", (conclusion,)):
        out.setdefault(person, set()).add(kinship)
    return out


def said_by_roles(kind: str, a: str, b: str, kinships: dict) -> bool:
    """Do the roles of the conclusion already say that `a` is `kind` of `b`?"""
    pairs = {(x, y) for x in kinships.get(a, ()) for y in kinships.get(b, ())}
    if kind == "parent":
        return bool(pairs & _PARENT_OF)
    if kind == "child":
        return bool({(y, x) for x, y in pairs} & _PARENT_OF)
    if kind == "spouse":
        return bool(pairs & _COUPLE)
    return False


def _retained(conn: sqlite3.Connection, mention: str):
    row = conn.execute("SELECT id_person FROM identification"
                       " WHERE id_mention = ? AND status = 'retained'", (mention,)).fetchone()
    return row[0] if row else None


def take(conn: sqlite3.Connection, conclusion: str, evidence: str) -> dict:
    """Writes into `conclusion` the links of `evidence` it can take (none is
    written twice). Returns {taken: [(person, relation label, person)],
    waiting: [(mention, label, mention, [mentions without person])],
    same: [(mention, label, mention, person)]}."""
    kinships = _kinships(conn, conclusion)
    have = {tuple(r) for r in conn.execute(
        "SELECT id_person, id_relation_type, id_person_to FROM conclusion_relation"
        " WHERE id_conclusion = ?", (conclusion,))}
    out = {"taken": [], "waiting": [], "same": []}
    for frm, rid, label, kind, to in conn.execute(
            "SELECT x.id_mention, x.id_relation_type, t.label, t.kind, x.id_mention_to"
            " FROM mention_relation x JOIN relation_type t USING (id_relation_type)"
            " WHERE x.id_evidence = ? ORDER BY x.rowid", (evidence,)).fetchall():
        a, b = _retained(conn, frm), _retained(conn, to)
        if a is None or b is None:
            out["waiting"].append((frm, label, to, [m for m, p in ((frm, a), (to, b)) if p is None]))
            continue
        if a == b:
            out["same"].append((frm, label, to, a))
            continue
        if (a, rid, b) in have or said_by_roles(kind, a, b, kinships):
            continue
        conn.execute("INSERT INTO conclusion_relation (id_conclusion, id_person,"
                     " id_relation_type, id_person_to) VALUES (?,?,?,?)",
                     (conclusion, a, rid, b))
        have.add((a, rid, b))
        out["taken"].append((a, label, b))
    return out


def backfill(conn: sqlite3.Connection) -> None:
    """Schema 7: the conclusions made before take the links of their main
    evidence (those not rejected)."""
    for kid, evidence in conn.execute(
            "SELECT code, id_main_evidence FROM conclusion WHERE status <> 'rejected'"
            " AND relations_written = 0").fetchall():
        take(conn, kid, evidence)

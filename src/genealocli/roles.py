"""Reference list of the roles, by fact type, and their meaning for the family.

The list is closed: the DSL cannot create a role. A role is accepted in an
evidence (`MENTION as ROLE`) or a conclusion (`PERSON as ROLE`) only for the
fact types listed here. The kinship of a role tells how the family of a
person is derived from the conclusions (see queries.person_family):

- principal: the person the fact is about (the child at a birth or a baptism,
  the deceased);
- husband, wife: the spouses of a marriage, who make a couple;
- None: no family link (holder, witness, declarant, officiant, the parties
  and the judge of a judgment).

Since grammar 0.27 the family links themselves (father, mother, spouse,
godparents, uncle...) are no roles: each is an evidence of its own, of type
`Relationship` (relations.py), and is concluded on a question of that type.
`RETIRED_ROLES` gives, for the roles of earlier versions, the link that
replaces them, written towards the mention of a kinship of the same evidence
(the migration to schema 9 uses it).

This module is the only source of the list: `sync` writes it into the
reference tables `role` and `fact_type_role` each time a base is opened.
"""

from __future__ import annotations

import sqlite3

# role -> kinship
ROLES = {
    "Child": "principal",
    "Baptized": "principal",
    "Deceased": "principal",
    "Husband": "husband",
    "Wife": "wife",
    "Holder": None,
    "Witness": None,
    "Declarant": None,
    "Officiant": None,
    "Plaintiff": None,
    "Defendant": None,
    "Judge": None,
}

# Roles that give the sex of the mention (or person) holding them.
ROLE_SEX = {"Husband": "M", "Wife": "F"}
# ... and those of the roles of schema 8 and before (migration of an old base).
RETIRED_ROLE_SEX = {"Father": "M", "Mother": "F", "HusbandFather": "M", "HusbandMother": "F",
                    "WifeFather": "M", "WifeMother": "F", "Godfather": "M", "Godmother": "F"}

# The fact type of the evidences and questions of a link between two persons.
RELATIONSHIP = "Relationship"

# fact type -> roles allowed, the principal role first
FACT_TYPE_ROLES = {
    "Birth": ("Child", "Witness", "Declarant", "Officiant"),
    "Baptism": ("Baptized", "Witness", "Officiant"),
    "Banns": ("Husband", "Wife", "Witness", "Officiant"),
    "Marriage": ("Husband", "Wife", "Witness", "Officiant"),
    "Death": ("Deceased", "Witness", "Declarant", "Officiant"),
    "Burial": ("Deceased", "Witness", "Declarant", "Officiant"),
    "Name": ("Holder",),
    "Occupation": ("Holder",),
    "Residence": ("Holder",),
    "Judgment": ("Plaintiff", "Defendant", "Witness", "Judge"),
    RELATIONSHIP: (),
}

# Roles of schema 8 and before -> (link, kinship of the mention it points to).
RETIRED_ROLES = {
    "Father": ("Father", "principal"), "Mother": ("Mother", "principal"),
    "Spouse": ("Spouse", "principal"),
    "Godfather": ("Godfather", "principal"), "Godmother": ("Godmother", "principal"),
    "HusbandFather": ("Father", "husband"), "HusbandMother": ("Mother", "husband"),
    "WifeFather": ("Father", "wife"), "WifeMother": ("Mother", "wife"),
}

# No role gives a parent any more: parents come from the links (kept for the
# family code, which reads both).
PARENT_KINSHIPS: dict = {}
# Pairs of kinships that make a couple.
SPOUSE_KINSHIPS = (("husband", "wife"),)

# Roles that make the fact the person's own (a birth where the person is only
# a witness is not their birth).
OWN_ROLES = frozenset({"Child", "Baptized", "Deceased", "Husband", "Wife", "Holder"})

# Labels of earlier versions, renamed in the bases (no other effect: the old
# word is not accepted by the DSL).
_RENAMED = {"Baptized person": "Baptized"}


def sync(conn: sqlite3.Connection) -> None:
    """Writes the reference list into the base (idempotent)."""
    for old, new in _RENAMED.items():
        if not conn.execute("SELECT 1 FROM role WHERE label = ?", (new,)).fetchone():
            conn.execute("UPDATE role SET label = ? WHERE label = ?", (new, old))
    # fact types added after the creation of a base (Judgment, grammar 0.25;
    # Banns, grammar 0.36)
    for label in FACT_TYPE_ROLES:
        if not conn.execute("SELECT 1 FROM fact_type WHERE label = ?", (label,)).fetchone():
            conn.execute("INSERT INTO fact_type (label) VALUES (?)", (label,))
    for label, kinship in ROLES.items():
        conn.execute("INSERT OR IGNORE INTO role (label) VALUES (?)", (label,))
        conn.execute("UPDATE role SET kinship = ? WHERE label = ? AND kinship IS NOT ?",
                     (kinship, label, kinship))
        sex = ROLE_SEX.get(label)
        conn.execute("UPDATE role SET sex = ? WHERE label = ? AND sex IS NOT ?", (sex, label, sex))
    wanted = {(t, r) for t, roles in FACT_TYPE_ROLES.items() for r in roles}
    have = {(t, r) for t, r in conn.execute(
        "SELECT ft.label, ro.label FROM fact_type_role x"
        " JOIN fact_type ft USING (id_fact_type) JOIN role ro USING (id_role)")}
    for t, r in wanted - have:
        conn.execute("INSERT INTO fact_type_role (id_fact_type, id_role)"
                     " SELECT ft.id_fact_type, ro.id_role FROM fact_type ft, role ro"
                     " WHERE ft.label = ? AND ro.label = ?", (t, r))
    for t, r in have - wanted:
        conn.execute("DELETE FROM fact_type_role WHERE id_fact_type ="
                     " (SELECT id_fact_type FROM fact_type WHERE label = ?) AND id_role ="
                     " (SELECT id_role FROM role WHERE label = ?)", (t, r))
    # roles of earlier versions, once no evidence or conclusion uses them
    for label in RETIRED_ROLES:
        conn.execute("DELETE FROM role WHERE label = ? AND NOT EXISTS (SELECT 1 FROM involvement i"
                     " WHERE i.id_role = role.id_role) AND NOT EXISTS (SELECT 1 FROM participation p"
                     " WHERE p.id_role = role.id_role)", (label,))

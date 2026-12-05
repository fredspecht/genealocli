"""Reference list of the roles, by fact type, and their meaning for the family.

The list is closed: the DSL cannot create a role. A role is accepted in an
evidence (`MENTION as ROLE`) or a conclusion (`PERSON as ROLE`) only for the
fact types listed here. The kinship of a role in a fact type tells how the
family of a person is derived from the conclusions and the evidences (see
queries.person_family):

- principal: the person the fact is about (the child at a birth or a baptism,
  the deceased); `father` and `mother` are their parents;
- child: a child of the principal (the child of the deceased at a death or a
  burial: `Child` is the principal at a birth, a child at a death);
- husband, wife: the spouses of a marriage; `husband_father`,
  `husband_mother`, `wife_father`, `wife_mother` are their parents;
- spouse: the spouse of the deceased (death, burial);
- None: no family link (holder, witness, godparents, declarant, officiant).

This module is the only source of the list: `sync` writes it into the
reference tables `role` and `fact_type_role` (with the kinship of each role
in each fact type) each time a base is opened.
"""

from __future__ import annotations

import sqlite3

# role -> kinship (its kinship in most fact types; see KINSHIP_BY_FACT_TYPE)
ROLES = {
    "Child": "principal",
    "Baptized": "principal",
    "Deceased": "principal",
    "Father": "father",
    "Mother": "mother",
    "Husband": "husband",
    "Wife": "wife",
    "HusbandFather": "husband_father",
    "HusbandMother": "husband_mother",
    "WifeFather": "wife_father",
    "WifeMother": "wife_mother",
    "Spouse": "spouse",
    "Holder": None,
    "Witness": None,
    "Godfather": None,
    "Godmother": None,
    "Declarant": None,
    "Officiant": None,
}

# fact type -> roles allowed, the principal role first
FACT_TYPE_ROLES = {
    "Birth": ("Child", "Father", "Mother", "Witness", "Declarant", "Officiant"),
    "Baptism": ("Baptized", "Father", "Mother", "Godfather", "Godmother", "Witness",
                "Officiant"),
    "Marriage": ("Husband", "Wife", "HusbandFather", "HusbandMother", "WifeFather",
                 "WifeMother", "Witness", "Officiant"),
    "Death": ("Deceased", "Spouse", "Father", "Mother", "Child", "Witness", "Declarant",
              "Officiant"),
    "Burial": ("Deceased", "Spouse", "Father", "Mother", "Child", "Witness", "Declarant",
               "Officiant"),
    "Name": ("Holder",),
    "Occupation": ("Holder",),
    "Residence": ("Holder",),
}

# (fact type, role) -> kinship, where it differs from ROLES.
KINSHIP_BY_FACT_TYPE = {
    ("Death", "Child"): "child",
    ("Burial", "Child"): "child",
}


def kinship(fact_type: str, role: str):
    """Kinship of a role in a fact type (None: no family link)."""
    return KINSHIP_BY_FACT_TYPE.get((fact_type, role), ROLES.get(role))


def is_own(fact_type: str, role: str) -> bool:
    """True when the fact is the person's own (their birth, their death...),
    not a fact where they are a parent, a child, a witness..."""
    return role in OWN_ROLES and kinship(fact_type, role) != "child"


# The parent kinships, with the kinship of their child and the side shown
# (father, mother, or parent when the role does not tell: the deceased of a
# death, parent of the children named in it).
PARENT_KINSHIPS = {
    "father": ("principal", "Father"), "mother": ("principal", "Mother"),
    "principal": ("child", "Parent"),
    "husband_father": ("husband", "Father"), "husband_mother": ("husband", "Mother"),
    "wife_father": ("wife", "Father"), "wife_mother": ("wife", "Mother"),
}
# Pairs of kinships that make a couple.
SPOUSE_KINSHIPS = (("husband", "wife"), ("principal", "spouse"))

# Roles that make the fact the person's own (a birth where the person is only
# the father is not their birth; a death where they are only a child is not
# their death: see is_own).
OWN_ROLES = frozenset({"Child", "Baptized", "Deceased", "Husband", "Wife", "Holder"})

# Labels of earlier versions, renamed in the bases (no other effect: the old
# word is not accepted by the DSL).
_RENAMED = {"Baptized person": "Baptized"}


def sync(conn: sqlite3.Connection) -> None:
    """Writes the reference list into the base (idempotent)."""
    for old, new in _RENAMED.items():
        if not conn.execute("SELECT 1 FROM role WHERE label = ?", (new,)).fetchone():
            conn.execute("UPDATE role SET label = ? WHERE label = ?", (new, old))
    for label in ROLES:
        conn.execute("INSERT OR IGNORE INTO role (label) VALUES (?)", (label,))
    wanted = {(t, r) for t, roles in FACT_TYPE_ROLES.items() for r in roles}
    have = {(t, r) for t, r in conn.execute(
        "SELECT ft.label, ro.label FROM fact_type_role x"
        " JOIN fact_type ft USING (id_fact_type) JOIN role ro USING (id_role)")}
    for t, r in wanted - have:
        conn.execute("INSERT INTO fact_type_role (id_fact_type, id_role)"
                     " SELECT ft.id_fact_type, ro.id_role FROM fact_type ft, role ro"
                     " WHERE ft.label = ? AND ro.label = ?", (t, r))
    for t, r in wanted:
        k = kinship(t, r)
        conn.execute("UPDATE fact_type_role SET kinship = ? WHERE kinship IS NOT ?"
                     " AND id_fact_type = (SELECT id_fact_type FROM fact_type WHERE label = ?)"
                     " AND id_role = (SELECT id_role FROM role WHERE label = ?)", (k, k, t, r))
    for t, r in have - wanted:
        conn.execute("DELETE FROM fact_type_role WHERE id_fact_type ="
                     " (SELECT id_fact_type FROM fact_type WHERE label = ?) AND id_role ="
                     " (SELECT id_role FROM role WHERE label = ?)", (t, r))

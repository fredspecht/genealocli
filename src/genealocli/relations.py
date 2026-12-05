"""Reference list of the links between two mentions of an evidence.

`M1 as Daughter of M2`, in an evidence, says what the document writes: the
mention M1 is the daughter of the mention M2. The list is closed, like the
roles (roles.py): the DSL cannot create a link. A link is stored as written;
its inverse (M2 is the father or the mother of M1) is computed when it is
read, from the kind of the link.

Each link has a kind and, when the word gives it, a sex (M or F) for the
mention it describes. Only the kinds parent, child, spouse and sibling make
the family tree of `show P`; the others are listed apart ("autres liens").

This module is the only source of the list: `sync` writes it into the
reference table `relation_type` each time a base is opened.
"""

from __future__ import annotations

import sqlite3

# link -> (kind, sex of the mention it describes, French label)
RELATIONS = {
    "Father": ("parent", "M", "père de"),
    "Mother": ("parent", "F", "mère de"),
    "Parent": ("parent", None, "parent de"),
    "Son": ("child", "M", "fils de"),
    "Daughter": ("child", "F", "fille de"),
    "Child": ("child", None, "enfant de"),
    "Husband": ("spouse", "M", "époux de"),
    "Wife": ("spouse", "F", "épouse de"),
    "Spouse": ("spouse", None, "conjoint de"),
    "Widower": ("spouse", "M", "veuf de"),
    "Widow": ("spouse", "F", "veuve de"),
    "Brother": ("sibling", "M", "frère de"),
    "Sister": ("sibling", "F", "sœur de"),
    "Sibling": ("sibling", None, "frère ou sœur de"),
    "HalfBrother": ("half_sibling", "M", "demi-frère de"),
    "HalfSister": ("half_sibling", "F", "demi-sœur de"),
    "Grandfather": ("grandparent", "M", "grand-père de"),
    "Grandmother": ("grandparent", "F", "grand-mère de"),
    "Grandparent": ("grandparent", None, "grand-parent de"),
    "Grandson": ("grandchild", "M", "petit-fils de"),
    "Granddaughter": ("grandchild", "F", "petite-fille de"),
    "Grandchild": ("grandchild", None, "petit-enfant de"),
    "Uncle": ("uncle_aunt", "M", "oncle de"),
    "Aunt": ("uncle_aunt", "F", "tante de"),
    "Nephew": ("nephew_niece", "M", "neveu de"),
    "Niece": ("nephew_niece", "F", "nièce de"),
    "Cousin": ("cousin", None, "cousin de"),
    "FatherInLaw": ("parent_in_law", "M", "beau-père de"),
    "MotherInLaw": ("parent_in_law", "F", "belle-mère de"),
    "SonInLaw": ("child_in_law", "M", "gendre de"),
    "DaughterInLaw": ("child_in_law", "F", "belle-fille de"),
    "BrotherInLaw": ("sibling_in_law", "M", "beau-frère de"),
    "SisterInLaw": ("sibling_in_law", "F", "belle-sœur de"),
    "Stepfather": ("step_parent", "M", "parâtre de"),
    "Stepmother": ("step_parent", "F", "marâtre de"),
    "Stepson": ("step_child", "M", "fils du conjoint de"),
    "Stepdaughter": ("step_child", "F", "fille du conjoint de"),
    "Godfather": ("godparent", "M", "parrain de"),
    "Godmother": ("godparent", "F", "marraine de"),
    "Godchild": ("godchild", None, "filleul de"),
    "Guardian": ("guardian", None, "tuteur de"),
    "Ward": ("ward", None, "pupille de"),
}

# kind -> inverse kind
INVERSE = {
    "parent": "child", "child": "parent", "spouse": "spouse", "sibling": "sibling",
    "half_sibling": "half_sibling", "grandparent": "grandchild", "grandchild": "grandparent",
    "uncle_aunt": "nephew_niece", "nephew_niece": "uncle_aunt", "cousin": "cousin",
    "parent_in_law": "child_in_law", "child_in_law": "parent_in_law",
    "sibling_in_law": "sibling_in_law", "step_parent": "step_child", "step_child": "step_parent",
    "godparent": "godchild", "godchild": "godparent", "guardian": "ward", "ward": "guardian",
}

# kind -> French label (sex unknown, male, female), for the inverse of a link
KIND_LABELS = {
    "parent": ("père ou mère de", "père de", "mère de"),
    "child": ("enfant de", "fils de", "fille de"),
    "spouse": ("conjoint de", "époux de", "épouse de"),
    "sibling": ("frère ou sœur de", "frère de", "sœur de"),
    "half_sibling": ("demi-frère ou demi-sœur de", "demi-frère de", "demi-sœur de"),
    "grandparent": ("grand-père ou grand-mère de", "grand-père de", "grand-mère de"),
    "grandchild": ("petit-enfant de", "petit-fils de", "petite-fille de"),
    "uncle_aunt": ("oncle ou tante de", "oncle de", "tante de"),
    "nephew_niece": ("neveu ou nièce de", "neveu de", "nièce de"),
    "cousin": ("cousin ou cousine de", "cousin de", "cousine de"),
    "parent_in_law": ("beau-père ou belle-mère de", "beau-père de", "belle-mère de"),
    "child_in_law": ("gendre ou belle-fille de", "gendre de", "belle-fille de"),
    "sibling_in_law": ("beau-frère ou belle-sœur de", "beau-frère de", "belle-sœur de"),
    "step_parent": ("parâtre ou marâtre de", "parâtre de", "marâtre de"),
    "step_child": ("enfant du conjoint de", "fils du conjoint de", "fille du conjoint de"),
    "godparent": ("parrain ou marraine de", "parrain de", "marraine de"),
    "godchild": ("filleul ou filleule de", "filleul de", "filleule de"),
    "guardian": ("tuteur ou tutrice de", "tuteur de", "tutrice de"),
    "ward": ("pupille de", "pupille de", "pupille de"),
}

# Kinds that make the family tree of `show P`.
FAMILY_KINDS = frozenset({"parent", "child", "spouse", "sibling"})

SEX_LABELS = {"M": "masculin", "F": "féminin"}


def kind_label(kind: str, sex) -> str:
    """French label of a kind for a mention or a person of that sex."""
    neutral, male, female = KIND_LABELS[kind]
    return male if sex == "M" else female if sex == "F" else neutral


def sync(conn: sqlite3.Connection) -> None:
    """Writes the reference list into the base (idempotent)."""
    for label, (kind, sex, _) in RELATIONS.items():
        conn.execute("INSERT OR IGNORE INTO relation_type (label, kind, sex) VALUES (?,?,?)",
                     (label, kind, sex))
        conn.execute("UPDATE relation_type SET kind = ?, sex = ? WHERE label = ?"
                     " AND (kind IS NOT ? OR sex IS NOT ?)", (kind, sex, label, kind, sex))

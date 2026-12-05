"""French labels for the output of `show`.

The DSL keywords stay in English; `show` displays the values that are also
DSL keywords (statuses, confidence levels, quality, kind...) and the fact
types and roles of the reference tables in French. A value without a
translation (a fact type or a role added by the user) is shown as stored.
"""

from __future__ import annotations

from typing import Optional

LABELS = {
    # statuses (of a conclusion or an identification, both feminine)
    "retained": "retenue", "proposed": "proposée", "rejected": "écartée",
    # confidence levels
    "proved": "prouvée", "probable": "probable", "possible": "possible",
    "improbable": "improbable",
    # information quality and evidence kind
    "primary": "primaire", "secondary": "secondaire", "undetermined": "indéterminée",
    "direct": "directe", "indirect": "indirecte",
    # source classification
    "original": "originale", "derivative": "dérivée", "authored": "rédigée",
    # fact types
    "Birth": "Naissance", "Baptism": "Baptême", "Marriage": "Mariage", "Death": "Décès",
    "Burial": "Inhumation", "Name": "Nom", "Occupation": "Profession",
    "Residence": "Résidence",
    # roles
    "Child": "enfant", "Father": "père", "Mother": "mère", "Husband": "époux",
    "Wife": "épouse", "Deceased": "défunt", "Witness": "témoin", "Godfather": "parrain",
    "Godmother": "marraine", "Holder": "titulaire", "Baptized": "baptisé",
    "HusbandFather": "père de l'époux", "HusbandMother": "mère de l'époux",
    "WifeFather": "père de l'épouse", "WifeMother": "mère de l'épouse",
    "Spouse": "conjoint", "Declarant": "déclarant", "Officiant": "officiant",
}


def fr(value: Optional[str]) -> Optional[str]:
    """French label of a value, or the value itself when there is none."""
    if value is None:
        return None
    return LABELS.get(value, value)

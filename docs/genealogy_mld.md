# Modèle logique de données (MLD) : généalogie centrée sur la preuve

Dérivé du MCD en deux parties (preuves / conclusions). Script correspondant : `genealogy_evidence_sqlite.sql`.

Notation : les attributs avant la barre `|` forment la clé primaire ; `#` désigne une clé étrangère.

## Référentiels

```
fact_type(id_fact_type | label, default_question)
attribute_type(id_attribute_type | label)
calendar(id_calendar | label)
role(id_role | label)
confidence_level(code | label, rank)
place(id_place | code, label, place_type, latitude, longitude, #id_parent_place)
```

## Couche source

```
source(id_source | code, title, reference, source_type, classification, url, repository)
citation(id_citation | code, #id_source, locator, transcription)
```

## Couche preuve

```
mention(id_mention | code, #id_citation)
evidence(id_evidence | code, #id_citation, #id_fact_type, information_quality,
                       evidence_kind, description, place_text)
evidence_attribute(#id_evidence, rank | #id_attribute_type, value)
involvement(#id_evidence, #id_mention, #id_role | #id_citation)
```

## Couche conclusion

```
person(id_person | code)
question(id_question | code, #id_fact_type, label)
question_person(#id_question, #id_person |)
conclusion(id_conclusion | code, #id_question, status, #confidence, justification,
                           description, #id_place,
                           #(id_conclusion, id_main_evidence, main_stance))
conclusion_attribute(#id_conclusion, rank | #id_attribute_type, value)
participation(#id_conclusion, #id_person, #id_role |)
conclusion_evidence(#id_conclusion, #id_evidence | stance)
conclusion_link(#id_conclusion_from, #id_conclusion_to, link_type | reason)
identification(#id_mention, #id_person | status, #confidence, justification)
```

## Dates

```
genealogical_date(id_date | #id_calendar, #id_evidence, #id_conclusion, bound,
                            year, month, day, qualifier,
                            julian_day_min, julian_day_max, original_text)
```

## Choix de dérivation

- **Codes lisibles.** Les huit tables que le DSL nomme (`place`, `source`, `citation`, `mention`, `evidence`, `person`, `question`, `conclusion`) ont une colonne `code`, non nulle, unique dans la table, de forme lettre puis lettres, chiffres, `_` ou `-`. L'unicité entre tables et l'interdiction des mots réservés sont vérifiées par le DSL.
- **Dates non partagées.** Chaque ligne de date appartient à un seul objet, une preuve ou une conclusion. Côté date, les deux associations « dated » ont une cardinalité (0,1), avec une contrainte d'exclusion entre elles. La date porte donc deux clés étrangères facultatives, avec la règle « exactement une des deux » (`bound` suit l'association). Chaque objet a au plus une date de début et une de fin.
- **`involvement.id_citation`** est une colonne technique. Les deux clés étrangères composites imposent que la preuve et la mention viennent de la même citation.
- **Au moins une preuve qui soutient chaque conclusion.** `conclusion.id_main_evidence` et `main_stance` (figé à `supports`) forment une clé étrangère composite différée vers `conclusion_evidence`. Elle est vérifiée au `COMMIT`.
- **Le type d'une conclusion** est celui de sa question (pas de colonne de type dans `conclusion`).

## Règles garanties par le schéma

- Au moins une preuve qui soutient chaque conclusion (vérifié au `COMMIT`, donc transaction obligatoire).
- Au plus une conclusion retenue par question (index unique partiel).
- Au plus une identification retenue par mention (index unique partiel).
- Une date n'appartient qu'à un objet, avec au plus un début et une fin par objet.
- Une preuve et ses mentions viennent de la même citation.
- Un code par objet, unique dans sa table et de forme valide.
- Échelle de confiance fermée (`confidence_level`) ; statuts et types de liens contrôlés.

## Règles laissées à l'application (Python)

- Unicité des codes entre tables, et codes différents des mots réservés du DSL.
- Chaque preuve implique au moins une mention.
- Une conclusion a des participants quand son type l'exige.
- Un lien `replaces` relie deux conclusions de la même question.
- Cohérence entre le type d'une preuve et la question de la conclusion qu'elle soutient.

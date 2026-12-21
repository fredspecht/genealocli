# Modèle logique de données (MLD) : généalogie centrée sur la preuve

Dérivé du MCD en deux parties (preuves / conclusions). Script correspondant : `genealogy_evidence_sqlite.sql`.

Notation : les attributs avant la barre `|` forment la clé primaire ; `#` désigne une clé étrangère.

Schéma version 14 (`PRAGMA user_version = 14`) : le dépôt devient une table (`repository`), à laquelle les sources se rattachent par `source.id_repository` (grammaire 0.38). Dans une base plus ancienne, le dépôt était un texte répété dans chaque source : à l'ouverture, après une copie `base.db.v13.bak` (le numéro est celui de la version d'origine), chaque texte distinct (majuscules et espaces ignorés) donne un dépôt `D1`, `D2`…, les sources y sont rattachées et la table `source` est reconstruite sans la colonne texte. `id_repository` est obligatoire : les sources qui n'avaient pas de dépôt sont rattachées à un dépôt « Dépôt à préciser ». Deux orthographes différentes donnent deux dépôts. Version 13 : une date peut borner une question dans le temps (`genealogical_date.id_question`, grammaire 0.37) ; une base plus ancienne reçoit la colonne à l'ouverture (la table des dates est reconstruite, ses lignes et son index gardés). Version 12 : journal de recherches (voir « Journal de recherches » ci-dessous) ; une base plus ancienne reçoit les tables et les colonnes de `question` à l'ouverture, et chaque `hypothesis.next_step` devient une démarche à faire avant que la colonne soit retirée. Version 11 : hypothèses de recherche (voir « Hypothèses » ci-dessous) ; une date peut appartenir à une hypothèse (`genealogical_date.id_hypothesis`) ; une base plus ancienne reçoit les tables et la colonne à l'ouverture (la table des dates est reconstruite, ses lignes gardées). Version 10 : journal des modifications pour `undo` et `redo` (voir « Journal » ci-dessous) ; une base plus ancienne reçoit les deux tables à l'ouverture, journal vide. Version 9 : preuves et conclusions de relation. Le type de fait `Relationship` porte les liens de famille : une preuve de ce type a exactement une ligne de `mention_relation` (son lien), une conclusion de ce type une ligne de `conclusion_relation` ; `question.id_relation_type` donne le lien demandé par une question de relation créée par l'application (« Père de … » : `Father`). Les rôles de parenté (`Father`, `Mother`, `Spouse`, parents des époux, `Godfather`, `Godmother`) sont retirés de `role` ; `role.kinship` ne vaut plus que `principal`, `husband`, `wife` ou vide. Une base de version 8 est migrée à l'ouverture, après une copie `base.db.v8.bak` (voir la règle 5 quater de la grammaire). Version 8 : table `mention_age`. Version 7 : table `conclusion_relation`, liens entre personnes d'une conclusion (`P1 as Son of P2`), écrits dans `conclude` ou repris des liens entre mentions de la preuve principale, et colonne `conclusion.relations_written` (1 quand `conclude` a écrit ses liens) ; à l'ouverture, une base plus ancienne reçoit la table et chaque conclusion non écartée reprend les liens de sa preuve principale. Version 6 : `conclusion.participants_written` vaut 1 quand `conclude` a écrit ses participants, 0 quand ils ont été repris de la preuve principale (et sont complétés quand une mention reçoit sa personne) ; une base plus ancienne reçoit la colonne à l'ouverture (1 quand un participant n'est la personne d'aucune mention de la preuve principale). Version 5 : liens entre mentions et sexe. Version 4 : les rôles ont un sens de parenté (`role.kinship`) et chaque type de fait ses rôles permis (`fact_type_role`), deux référentiels écrits par l'application à chaque ouverture depuis `roles.py`. Depuis la version 3 : le `code` (`S1`, `P12`…) est la clé primaire des huit tables que le DSL nomme. Les clés étrangères vers ces tables gardent leur nom (`id_source`, `id_citation`…) mais contiennent le code de l'objet (texte).

## Référentiels

```
fact_type(id_fact_type | label, default_question)
attribute_type(id_attribute_type | label)
calendar(id_calendar | label)
role(id_role | label, kinship)
fact_type_role(#id_fact_type, #id_role |)
confidence_level(code | label, rank)
place(code | label, place_type, latitude, longitude, #id_parent_place)
```

## Couche source

```
repository(code | name, address, url)
source(code | title, reference, source_type, classification, url, #id_repository)
citation(code | #id_source, locator, transcription)
```

## Couche preuve

```
mention(code | #id_citation, sex)
evidence(code | #id_citation, #id_fact_type, information_quality,
               evidence_kind, description, place_text)
evidence_attribute(#id_evidence, rank | #id_attribute_type, value)
involvement(#id_evidence, #id_mention, #id_role | #id_citation)
mention_relation(#id_evidence, #id_mention, #id_relation_type, #id_mention_to | #id_citation)
mention_age(#id_evidence, #id_mention | #id_citation, years, months, days)
```

`mention_relation` : le lien d'une preuve de relation entre deux mentions de sa citation (`M10 as Daughter of M8`), gardé tel qu'écrit, une ligne par preuve de type `Relationship` (version 9 ; avant, les liens s'ajoutaient aux preuves de fait) ; l'inverse est calculé à la lecture. `relation_type(id_relation_type | label, kind, sex)` est une table de référence remplie par `relations.py` ; `role` reçoit aussi une colonne `sex`. `mention.sex` (M ou F) est le sexe donné par les rôles et les liens de la mention (schéma version 5). `mention_age` : l'âge d'une mention donné par une preuve (`age 57y10m5d`), en années, mois et jours tels qu'écrits, chacun vide s'il n'est pas donné (schéma version 8).

## Couche conclusion

```
person(code |)
question(code | #id_fact_type, label, #id_relation_type, state, state_reason, state_on)
question_person(#id_question, #id_person |)
conclusion(code | #id_question, status, #confidence, justification,
                 description, #id_place, participants_written, relations_written,
                 #(code, id_main_evidence, main_stance))
conclusion_attribute(#id_conclusion, rank | #id_attribute_type, value)
participation(#id_conclusion, #id_person, #id_role |)
conclusion_relation(#id_conclusion, #id_person, #id_relation_type, #id_person_to |)
conclusion_evidence(#id_conclusion, #id_evidence | stance)
conclusion_link(#id_conclusion_from, #id_conclusion_to, link_type | reason)
identification(#id_mention, #id_person | status, #confidence, justification)
```

## Hypothèses

```
hypothesis(code | #id_question, status, justification, description,
                  #id_place, #id_conclusion, abandon_reason)
hypothesis_participant(#id_hypothesis, #id_person, #id_role |)
hypothesis_relation(#id_hypothesis, #id_person, #id_relation_type, #id_person_to |)
hypothesis_attribute(#id_hypothesis, rank | #id_attribute_type, value)
hypothesis_evidence(#id_hypothesis, #id_evidence |)
```

Une hypothèse (code `H…`) répond à une question sans aucune preuve : elle n'est pas une conclusion, et rien de ce qui lit les conclusions (titre, chronologie, famille, conclusions automatiques) ne la lit. Pas de confiance ni de statut retenue/proposée/écartée : `status` vaut `open`, `confirmed` ou `abandoned`. `justification` (`because`) est obligatoire ; où chercher est une démarche à faire (`research_hypothesis`). `id_conclusion` est la conclusion créée par `confirm` ; `hypothesis_evidence` ne contient que les preuves qui la réfutent (`abandon … refuted by`).

## Journal de recherches

```
research(code | #id_source, label, locator, result, done_on, description, recorded_at)
research_question(#id_research, #id_question |)
research_hypothesis(#id_research, #id_hypothesis |)
research_citation(#id_research, #id_citation |)
hypothesis_research(#id_hypothesis, #id_research |)
research_note(code | #id_question, text, dated, recorded_at)
research_event(id_event | #id_question, happened_on, recorded_at, subject, kind, code, detail)
```

Une démarche (code `R…`) : une source consultée ou à consulter (`id_source`, ou un texte `label`), la partie examinée (`locator`), son résultat `result` (`found`, `nothing`, `pending`, `unavailable` ; vide : à faire) et son jour `done_on` (vide exactement quand le résultat l'est). Elle sert une ou plusieurs questions (`research_question`) et peut viser des hypothèses (`research_hypothesis`) ; `research_citation` garde les citations trouvées, `hypothesis_research` les démarches sans résultat qui réfutent une hypothèse. Une note (code `N…`) est une réflexion datée sur une question. `research_event` date ce qui arrive aux questions (`subject` `question` : `created`, `closed`, `suspended`, `reopened`), aux conclusions (`retained`, `proposed`, `rejected`) et aux hypothèses (`open`, `confirmed`, `abandoned`, `reopened`) ; `detail` garde la synthèse, la raison de la mise en sommeil ou de l'abandon. Ses lignes sont écrites par des triggers TEMP créés à chaque ouverture (`research_log.py`), muets pendant `undo` et `redo`. `question.state` vaut `closed` (`close`), `suspended` (`suspend`) ou vide (état calculé : en cours, ou résolue quand une conclusion est retenue et que rien ne reste ouvert).

## Dates

```
genealogical_date(id_date | #id_calendar, #id_evidence, #id_conclusion, #id_hypothesis, #id_question, bound,
                            year, month, day, qualifier,
                            julian_day_min, julian_day_max, original_text)
```

## Journal

```
change_set(id_change_set | entered_at, input, state)
change_log(id_change_log | #id_change_set, table_name, operation, row_id,
                           old_values, new_values)
```

Un `change_set` par saisie de la console qui a modifié la base (date et heure locales, texte saisi, état `done` ou `undone`) ; un `change_log` par ligne insérée, modifiée ou supprimée dans une table de données, repérée par son `rowid`, avec ses valeurs avant et après en JSON. Les lignes sont écrites par des triggers TEMP, créés à chaque ouverture depuis `PRAGMA table_info` et jamais enregistrés dans le fichier : ils n'écrivent que pendant une saisie, si bien que les référentiels écrits à l'ouverture et un autre outil SQLite ne laissent rien dans le journal. `undo` rejoue le dernier lot à l'envers, `redo` le dernier lot annulé à l'endroit, chacun en une transaction (clés étrangères différées) ; chaque rejeu garde les `rowid`. Le journal est vidé quand la version du schéma monte.

## Choix de dérivation

- **Le code comme clé primaire.** Les tables que le DSL nomme (`repository`, `place`, `source`, `citation`, `mention`, `evidence`, `person`, `question`, `conclusion`) ont pour clé primaire leur `code`, texte non nul, de forme lettre puis lettres, chiffres, `_` ou `-`, sensible à la casse. Il n'y a plus d'identifiant entier. Les clés étrangères vers ces tables contiennent le code (une clé étrangère `id_xxx` est de type texte). Les tables de référence sans code (`fact_type`, `attribute_type`, `calendar`, `role`) et `genealogical_date` gardent leur identifiant entier ; `confidence_level` avait déjà un code pour clé. L'unicité entre tables et l'interdiction des mots réservés sont vérifiées par le DSL.
- **Codes immuables.** Un code attribué ne change jamais : aucune instruction ne le modifie, et les clés étrangères n'ont pas de `ON UPDATE CASCADE`.
- **Ordre de création.** Le tri par code se fait avec la collation `code_order`, déclarée par l'application à l'ouverture : préfixe puis numéro (`P2` avant `P10`), ce qui donne l'ordre de création des codes attribués ; les codes saisis à la main (`fred = person`) viennent après, par ordre alphabétique. Cette collation n'existe pas hors de l'application (outil SQLite externe) : y trier par `code` donne l'ordre du texte.
- **Migration.** Une base en version 2 (identifiant entier `id_xxx` et colonne `code`) est migrée à l'ouverture : copie du fichier à côté (`base.db.v2.bak`), puis reconstruction de toutes les tables dans une seule transaction (SQLite ne sait pas changer une clé primaire), en remplaçant chaque identifiant par le code de l'objet. En cas d'échec, la base reste inchangée.
- **Dates non partagées.** Chaque ligne de date appartient à un seul objet, une preuve ou une conclusion. Côté date, les deux associations « dated » ont une cardinalité (0,1), avec une contrainte d'exclusion entre elles. La date porte donc deux clés étrangères facultatives, avec la règle « exactement une des deux » (`bound` suit l'association). Chaque objet a au plus une date de début et une de fin.
- **`involvement.id_citation`** est une colonne technique. Les deux clés étrangères composites imposent que la preuve et la mention viennent de la même citation.
- **Au moins une preuve qui soutient chaque conclusion.** `conclusion.id_main_evidence` et `main_stance` (figé à `supports`) forment une clé étrangère composite différée vers `conclusion_evidence`. Elle est vérifiée au `COMMIT`.
- **Le type d'une conclusion** est celui de sa question (pas de colonne de type dans `conclusion`).
- **Rôles par type de fait.** `fact_type_role` liste les rôles permis pour chaque type de fait ; la règle est vérifiée par le DSL (dans `involvement` et `participation`), pas par la base. `role.kinship` (`principal`, `husband`, `wife`, ou vide depuis la version 9 ; la contrainte CHECK garde les anciennes valeurs) dit le sujet d'un fait et le couple d'un mariage ; la famille se déduit des relations. Une base en version 3 reçoit la colonne et la table à l'ouverture, et le rôle `Baptized person` y est renommé `Baptized`.

## Règles garanties par le schéma

- Au moins une preuve qui soutient chaque conclusion (vérifié au `COMMIT`, donc transaction obligatoire).
- Au plus une conclusion retenue par question (index unique partiel).
- Au plus une identification retenue par mention (index unique partiel).
- Une date n'appartient qu'à un objet, avec au plus un début et une fin par objet.
- Une preuve et ses mentions viennent de la même citation.
- Une source a exactement un dépôt (`id_repository NOT NULL`) ; un dépôt garde zéro, une ou plusieurs sources, et ne peut être supprimé tant qu'il en a. Deux dépôts n'ont pas le même nom.
- Un code par objet, clé primaire de sa table et de forme valide.
- Échelle de confiance fermée (`confidence_level`) ; statuts et types de liens contrôlés.

## Règles laissées à l'application (Python)

- Unicité des codes entre tables, et codes différents des mots réservés du DSL.
- Chaque preuve implique au moins une mention.
- Une conclusion a des participants quand son type l'exige.
- Un lien `replaces` relie deux conclusions de la même question.
- Cohérence entre le type d'une preuve et la question de la conclusion qu'elle soutient.

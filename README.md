# genealocli

Console interactive (REPL) pour tester le DSL de saisie et d'interrogation d'une base généalogique **centrée sur la preuve** : SQLite, Python, mots-clés du DSL en anglais, coloration syntaxique de la saisie.

La grammaire (version 0.6) est décrite dans [`docs/genealogy_dsl_grammar.md`](docs/genealogy_dsl_grammar.md) et le modèle de données dans [`docs/genealogy_mld.md`](docs/genealogy_mld.md).

## Installation

Python 3.9 ou plus récent.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -e '.[test]'
```

Dépendances : `prompt_toolkit` (saisie, historique, complétion) et `pygments` (coloration).

## Utilisation

```bash
genealocli                                   # console sur ./genealogy.db (créée si absente)
genealocli --db :memory:                     # base jetable
genealocli --db test.db repl --load examples/a_frederic_specht.gen
genealocli --db test.db run examples/d_queries.gen
genealocli check examples/a_frederic_specht.gen   # syntaxe seule, sans base
genealocli highlight examples/a_frederic_specht.gen
genealocli --json --db test.db run examples/d_queries.gen   # résultats en JSON
```

`python -m genealocli` fonctionne aussi.

### Dans la console

| Touche | Effet |
|---|---|
| Entrée | exécute une instruction d'une ligne |
| `from S1:` puis Entrée | ouvre un bloc, indenté automatiquement ; une ligne vide l'exécute |
| Alt+Entrée (ou Échap puis Entrée) | nouvelle ligne dans une instruction (ligne de continuation) |
| Tab | complète les mots-clés et les codes existants |
| Haut / Bas | historique (`~/.genealocli_history`) |

Commandes : `.help`, `.load FICHIER`, `.json` (bascule la sortie JSON), `.quit` (ou Ctrl-D).

Exemple de session :

```
gen> list sources
gen> list places
gen> list citations of S1
gen> show P1
```

## Ce qui est implémenté

- **Toute la grammaire 0.6** : sources, citations, lieux, mentions, preuves, personnes, identifications, questions, conclusions, `retain` / `reject` / `propose`, `link`, blocs `from` imbriqués.
- **Requêtes de lecture** : `list sources`, `list places`, `list citations [of S]`, `show P` (dossier complet d'une personne : noms, identifications, questions, conclusions et preuves avec citation et source).
- **Règles sémantiques** de la grammaire : code unique dans toute la base, codes générés (`S`, `C`, `M`, `E`, `P`, `Q`, `K`, `L` + numéro libre suivant), type de l'objet désigné, éléments permis selon le propriétaire du bloc, mentions de la même citation, une seule conclusion retenue par question, une seule identification retenue par mention, `replaces` entre conclusions d'une même question.
- **Exécution** : chaque instruction est atomique et écrite immédiatement ; un script s'arrête à la première erreur, avec son numéro de ligne.
- **Dates** : grégorien, julien et républicain (mois 13 = jours complémentaires), fourchette en jours juliens. `about` élargit l'intervalle de 5 ans de chaque côté (choix à valider).
- **Coloration** par classes de jetons : mot-clé, statut, confiance, code, chaîne, date, libellé, ponctuation.

Les libellés de référence (types de faits, rôles, types d'attributs) doivent exister dans la base : un libellé inconnu est refusé avec la liste des valeurs connues.

## Pas encore fait

Mise à jour et suppression (`update`, `delete`), autres requêtes (`show` pour les autres types, filtres), IHM graphique de restitution (les résultats sont déjà disponibles en JSON pour elle).

## Structure

```
src/genealocli/
  dsl/syntax.py   analyseur syntaxique (dsl_syntax.py, inchangé)
  executor.py     couche sémantique : vérifie et exécute les instructions
  queries.py      list / show
  dates.py        calendriers et jours juliens
  database.py     ouverture de la base, résolution des codes
  schema.sql      schéma SQLite (sans les données d'exemple)
  highlight.py    lexer Pygments et couleurs
  render.py       affichage texte des résultats
  repl.py         console interactive
  cli.py          point d'entrée
examples/         exemples A, B et D de la grammaire
tests/            pytest
```

## Tests

```bash
pytest
```

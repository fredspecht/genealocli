# genealocli

Console interactive (REPL) pour tester le DSL de saisie et d'interrogation d'une base généalogique **centrée sur la preuve** : SQLite, Python, mots-clés du DSL en anglais, coloration syntaxique de la saisie.

La grammaire (version 0.12) est décrite dans [`docs/genealogy_dsl_grammar.md`](docs/genealogy_dsl_grammar.md) et le modèle de données dans [`docs/genealogy_mld.md`](docs/genealogy_mld.md).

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

### Console web

```bash
genealocli web                               # ouvre http://localhost:8765/ sur ./genealogy.db
genealocli --db test.db web --load examples/a_frederic_specht.gen
genealocli --db test.db web --port 9000 --no-browser
```

Même principe que la console du terminal (on tape des instructions du DSL en bas de page), mais dans le navigateur et présenté comme une conversation : chaque commande s'affiche à droite dans une bulle grise, son résultat dessous à gauche. Police Calibri (Carlito, de mêmes dimensions, si Calibri est absente).

- coloration syntaxique pendant la saisie (le même lexer que le terminal) ;
- complétion par Tab des mots-clés et des codes existants (menu quand il y a plusieurs choix, avec le type de chaque code) ;
- historique partagé avec la console du terminal (`~/.genealocli_history`) ;
- résultats dessinés, en français : tableaux pour `list`, fiches pour `show P1` (identifications, questions, conclusions avec statut et confiance, preuves pour et contre), `show S1`, `show C1` et `show M1` (enchaînement source → citations → mentions → personnes dessiné en arbre, l'élément affiché surligné, les branches hors de son chemin repliées) ;
- choix des questions d'une nouvelle personne : sous `created person P3` (sans clause `with questions`), une carte propose les types de faits à cocher (types par défaut cochés, libellés modifiables) et envoie les instructions `question … about P3` correspondantes ;
- codes cliquables : une personne, une source ou une citation lance `show`, les autres codes s'insèrent dans la saisie ;
- glisser-déposer d'un fichier `.gen` pour l'exécuter, `.load FICHIER`, `.json` (vue JSON brute), `.clear` ou Ctrl+L ;
- `pin` épingle dans le panneau de droite une copie figée du résultat de la dernière commande ; les épingles s'empilent (la plus récente en haut), × en retire une, `unpin` retire la dernière épinglée et `unpin all` les retire toutes. Dans la console du terminal, `pin` indique qu'il n'est disponible que dans la console web.

Le serveur n'utilise que la bibliothèque standard de Python. Il écoute sur 127.0.0.1 (ce seul ordinateur) et refuse les requêtes venant d'autres sites.

### Aide (en français)

| Saisie | Effet |
|---|---|
| `help` (ou `aide`, `?`, `.help`) | sommaire de l'aide, par couche du modèle |
| `help citation`, `help person`, `aide créer une personne` | syntaxe, explication et exemples prêts à copier |
| `help example` | scénario complet : sources, citations, preuves, personne, conclusions |
| `help dates`, `help values`, `help console` | formes de dates, listes de valeurs, touches |

- **Syntaxe de l'instruction en cours** : la barre du bas (terminal) ou la ligne sous la saisie (web) rappelle la forme de l'instruction que l'on tape, avec un lien vers son aide.
- **Complétion selon la position** : Tab ne propose que ce que la grammaire accepte à cet endroit (après `conclude Q1 retained`, les niveaux de confiance ; après `supported by`, les codes de preuves ; après `evidence`, les types de faits ; après `as`, les rôles), avec le sens de chaque mot-clé.
- **Erreurs avec suggestion** : « Vouliez-vous dire « citation » ? », la syntaxe attendue et le sujet d'aide à consulter. Fonctionne pour les mots-clés mal orthographiés, les codes inconnus (`show P9`) et les valeurs de la base (`evidence Brith`).
- **Console web** : sujets et liens « voir aussi » cliquables, exemples cliquables pour les insérer dans la saisie (ou les copier).
- `genealocli help [SUJET]` affiche la même aide hors de la console.

### Dans la console

| Touche | Effet |
|---|---|
| Entrée | exécute une instruction d'une ligne |
| `source "…":` ou `from S1:` puis Entrée | ouvre un bloc, indenté automatiquement ; une ligne vide l'exécute |
| Alt+Entrée (ou Échap puis Entrée) | nouvelle ligne dans une instruction (ligne de continuation) |
| Tab | complète selon la position : mots-clés valides, codes et noms `@` du bon type, types de faits, rôles |
| Haut / Bas | historique (`~/.genealocli_history`) |

Commandes : `help [SUJET]`, `.load FICHIER`, `.json` (bascule la sortie JSON), `.quit` (ou Ctrl-D).

Exemple de session : aucun code n'est saisi, l'application les attribue et les affiche.

```
gen> source "Acte de naissance" classification original:
...      citation locator "acte n° 1234":
...          mentions @fred
...          evidence Birth primary direct @fred as Child, on 1986-05-31
...
created source S1
created citation C1
created mention M1 (@fred)
created evidence E1
gen> person from @fred proved
created person P1
gen> list sources
gen> list places
gen> list citations of S1
gen> list questions of P1
gen> list evidences of C1
gen> show P1
```

## Ce qui est implémenté

- **Toute la grammaire 0.10** : sources, citations, lieux, mentions (`mentions @jean, @marie`, seule forme de création), preuves, personnes (avec leurs questions : `with questions Name, Birth` ou `default`, réglage `set default questions`), identifications, questions, conclusions, `retain` / `reject` / `propose`, `link`, blocs `from` imbriqués.
- **Codes attribués automatiquement** : on crée un objet sans code, l'application attribue le suivant (`S`, `C`, `M`, `E`, `P`, `Q`, `K`, `L` + numéro libre) et l'affiche dans le message de création. Une création de source, de citation ou de question terminée par `:` ouvre son bloc ; `@nom = …` donne un nom local, utilisable à la place d'un code pendant le script ou la session.
- **Requêtes de lecture** : `list sources`, `list places`, `list citations [of S]`, `list questions [of P]`, `list evidences [of C|S|P]`, `show P|S|C|M` (dossier complet d'une personne : identifications, questions, conclusions et preuves avec citation et source ; fiche d'une source, d'une citation ou d'une mention). Le résultat des requêtes est en français, les mots-clés restent en anglais.
- **Règles sémantiques** de la grammaire : code unique dans toute la base, type de l'objet désigné, éléments permis selon le propriétaire du bloc, mentions de la même citation, une seule conclusion retenue par question, une seule identification retenue par mention, `replaces` entre conclusions d'une même question.
- **Exécution** : chaque instruction est atomique et écrite immédiatement ; un script s'arrête à la première erreur, avec son numéro de ligne.
- **Dates** : grégorien, julien et républicain (mois 13 = jours complémentaires), fourchette en jours juliens. `about` élargit l'intervalle de 5 ans de chaque côté (choix à valider).
- **Coloration** par classes de jetons : mot-clé, statut, confiance, code et nom `@`, chaîne, date, libellé, ponctuation.

Les libellés de référence (types de faits, rôles, types d'attributs) doivent exister dans la base : un libellé inconnu est refusé avec la liste des valeurs connues.

## Pas encore fait

Mise à jour et suppression (`update`, `delete`), autres requêtes (`show` pour les autres types, filtres).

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
  web/server.py   console web : serveur HTTP et API JSON
  web/static/     page de la console web (HTML, CSS, JavaScript)
  cli.py          point d'entrée
examples/         exemples A, B et D de la grammaire
tests/            pytest
```

## Tests

```bash
pytest
```

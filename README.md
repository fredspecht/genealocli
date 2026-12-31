# genealocli

Console web pour saisir et interroger une base généalogique **centrée sur la preuve** avec un DSL : SQLite, Python, mots-clés du DSL en anglais, coloration syntaxique de la saisie.

La grammaire (version 0.25) est décrite dans [`docs/genealogy_dsl_grammar.md`](docs/genealogy_dsl_grammar.md) et le modèle de données dans [`docs/genealogy_mld.md`](docs/genealogy_mld.md).

## Installation

Python 3.9 ou plus récent.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -e '.[test]'
```

Dépendance : `pygments` (coloration). Le serveur web n'utilise que la bibliothèque standard.

## Utilisation

```bash
genealocli                                   # ouvre http://localhost:8765/ sur la dernière base utilisée (la première fois : ./genealogy.db, créée si absente)
genealocli --db :memory:                     # base jetable
genealocli --db test.db --load examples/a_frederic_specht.gen   # exécute un script avant de démarrer
genealocli --db test.db --port 9000 --no-browser
```

`genealocli web` (forme d'avant) et `python -m genealocli` fonctionnent aussi. Ctrl-C arrête le serveur ; après une mise à jour du code, il faut le relancer.

On tape des instructions du DSL en bas de page ; chaque résultat s'affiche comme une carte (rappel de la commande, puis le résultat). Police Calibri (Carlito, de mêmes dimensions, si Calibri est absente).

- coloration syntaxique pendant la saisie ;
- complétion par Tab des mots-clés et des codes existants (menu quand il y a plusieurs choix, avec le type de chaque code) ;
- historique propre à chaque base, gardé dans `~/.genealocli/history/` (la première base ouverte garde l'ancien fichier commun `~/.genealocli_history`) ;
- résultats dessinés, en français : tableaux pour `ls`, fiches pour `see P1` (naissance et décès sur la ligne du nom, chronologie de la famille en lignes de vie aux noms cliquables, la ligne de la personne colorée selon son lieu de vie, mentions en tableau, questions en tableau question, conclusion, évaluation (icône statut et confiance), preuves, toutes les conclusions de chaque question une ligne chacune, retenue puis proposées puis écartées), `see S1`, `see C1` et `see M1` (enchaînement source → citations → mentions → personnes dessiné en arbre, l'élément affiché mis en valeur par une pilule (code et libellé), les branches hors de son chemin repliées), `see Q1` (cheminement d'une question en colonnes : conclusions concurrentes, preuves pour et contre, citations et sources, mentions et personnes, liens entre conclusions) ;
- questions d'une nouvelle personne : toute création de personne crée aussitôt les questions des types par défaut (réglés par `set default questions`), affichées sous `created person P3` ;
- codes cliquables : une personne, une source, une citation, une mention, une preuve ou une question lance `see`, les autres codes s'insèrent dans la saisie ;
- glisser-déposer d'un fichier `.gen` pour l'exécuter, `.load FICHIER`, `.json` (vue JSON brute), `.clear` ou Ctrl+L ;
- `pin` épingle dans le panneau de droite une copie figée du résultat de la dernière commande ; les épingles s'empilent (la plus récente en haut), × en retire une, `unpin` retire la dernière épinglée et `unpin all` les retire toutes.

Le serveur écoute sur 127.0.0.1 (ce seul ordinateur) et refuse les requêtes venant d'autres sites.

### Plusieurs bases

Une base est un fichier `.db`. Le nom de la base, en haut de l'écran, ouvre le menu des bases du dossier : un clic change de base, Ctrl + clic l'ouvre dans un autre onglet, « Nouvelle base… » en crée une. Au clavier :

| Saisie | Effet |
|---|---|
| `ls bases` | bases du dossier de la base ouverte au démarrage, avec leur nombre de personnes et leur date de modification |
| `use muller-roth` | ouvre une autre base (noms proposés pendant la saisie) |
| `new base essais` | crée `essais.db` dans ce dossier et l'ouvre |

Chaque base garde sa conversation, ses épingles, son historique et son `undo` ; chaque onglet du navigateur reste sur sa base (`?base=…` dans l'adresse). Ces commandes sont hors de la grammaire : elles s'écrivent seules et un script `.gen` les refuse. La dernière base utilisée est retenue dans `~/.genealocli/state.json`. Renommer ou supprimer une base se fait sur son fichier, serveur arrêté.

### Aide (en français)

| Saisie | Effet |
|---|---|
| `help` (ou `aide`, `?`, `.help`) | sommaire de l'aide, par couche du modèle |
| `help citation`, `help person`, `aide créer une personne` | syntaxe, explication et exemples prêts à copier |
| `help example` | scénario complet : sources, citations, preuves, personne, conclusions |
| `help dates`, `help values`, `help console` | formes de dates, listes de valeurs, touches |

- **Syntaxe de l'instruction en cours** : la ligne sous la saisie rappelle la forme de l'instruction que l'on tape, avec un lien vers son aide.
- **Complétion selon la position** : Tab ne propose que ce que la grammaire accepte à cet endroit (après `conclude Q1 retained`, les niveaux de confiance ; après `supported by`, les codes de preuves ; après `evidence`, les types de faits ; après `as`, les rôles, et dans une preuve les liens `Daughter`, `Brother`… à faire suivre de `of MENTION`), avec le sens de chaque mot-clé.
- **Erreurs avec suggestion** : « Vouliez-vous dire « citation » ? », la syntaxe attendue et le sujet d'aide à consulter. Fonctionne pour les mots-clés mal orthographiés, les codes inconnus (`see P9`) et les valeurs de la base (`bron` pour `born`).
- Sujets et liens « voir aussi » cliquables, exemples cliquables pour les insérer dans la saisie (ou les copier).

### Dans la console

| Touche | Effet |
|---|---|
| Entrée | exécute une instruction d'une ligne |
| `source "…":` ou `from S1:` puis Entrée | ouvre un bloc, indenté automatiquement ; une ligne vide l'exécute |
| Maj+Entrée | nouvelle ligne dans une instruction (ligne de continuation) |
| Tab | complète selon la position : mots-clés valides, codes et noms `@` du bon type, types de faits, rôles |
| `find jean mul` | recherche en direct dans les personnes, mentions, dépôts, sources et citations ; résultats groupés par type dans le menu de complétion, Entrée ou un clic ouvre la fiche choisie |
| Haut / Bas | historique |

Exemple : aucun code n'est saisi, l'application les attribue et les affiche.

```
@mairie = new repository "Mairie de Strasbourg"
new source "Acte de naissance" repo @mairie classification original:
    new citation locator "acte n° 1234":
        mentions @fred
        @fred:
            born on 31/05/1986 at "Strasbourg" primary direct

→ created repository D1, created source S1, created citation C1, created mention M1 (@fred), created evidence E1

new person from @fred proved
→ created person P1

ls sources
ls citations of S1
see P1
```

## Ce qui est implémenté

- **Toute la grammaire 0.10** : sources, citations, lieux, mentions (`mentions @jean, @marie`, seule forme de création), preuves, personnes (avec leurs questions par défaut, réglage `set default questions`), identifications, questions, conclusions, `retain` / `reject` / `propose`, `link`, blocs `from` imbriqués.
- **Codes attribués automatiquement** : on crée un objet sans code, l'application attribue le suivant (`S`, `C`, `M`, `E`, `P`, `Q`, `K`, `L` + numéro libre) et l'affiche dans le message de création. Une création de source, de citation ou de question terminée par `:` ouvre son bloc ; `@nom = …` donne un nom local, utilisable à la place d'un code pendant le script ou la session.
- **Grammaire 0.32 : verbe + objet + compléments** : toute création commence par `new TYPE` (`new source`, `new person from M1`, `new conclusion for Q1`…), les autres verbes nomment le type de leur objet (`see person P1`, `retain conclusion K4`, `identify mention M2 as P1`).
- **Grammaire 0.33 : `see` remplace `show`** : `see person P1`, `see source S1`… ; `show` n'est plus un mot-clé (simple erreur de syntaxe).
- **Grammaire 0.35 : plus de type devant les codes** : le code dit le type de l'objet, les verbes prennent le code seul (`see P1`, `identify M1 as P1`, `retain K4`, `reopen Q2`) ; l'ancienne forme (`see person P1`) est une simple erreur de syntaxe.
- **Grammaire 0.36 : publication des bans** : type de fait `Banns` et verbe `announced` dans un bloc de mention (`@jean: announced @anne on 02/06/1955 primary direct`), avec les rôles d'un mariage (futurs époux `Husband` / `Wife`, `Witness`, `Officiant`).
- **Grammaire 0.37 : questions bornées dans le temps** : une seule conclusion retenue par question (GPS) ; une profession, une résidence ou un nom qui changent se cherchent sur plusieurs questions bornées (`new question Occupation about P1 on 1785`, `new question Name about P1 on after 1918`), regroupées par type dans `see P` sous un titre pliable qui résume les réponses retenues ; une preuve datée de profession ou de résidence crée la question de son année.
- **Grammaire 0.38 : dépôts** : un lieu de conservation est créé une fois (`@ad67 = new repository "Archives départementales du Bas-Rhin"`) et partagé par ses sources, chacune en ayant obligatoirement un (`new source "…" repo @ad67`) ; `list repositories`, `list sources of D1`, `see D1`. Une base existante est migrée à l'ouverture (copie `base.db.v13.bak`) : un dépôt par texte distinct, « Dépôt à préciser » pour les sources qui n'en avaient pas.
- **Grammaire 0.39 : `ls` remplace `list`** : `ls sources`, `ls citations of S1`… ; `list` n'est plus un mot-clé (simple erreur de syntaxe).
- **Grammaire 0.40 : mentions identifiées dès leur déclaration** : `mentions @jean as P1 proved, @anne as P2 probable "Même âge", @paul` rattache les mentions à des personnes existantes ; l'identification est retenue, sauf statut contraire (`as P1 proposed possible`).
- **Grammaire 0.41 : `first` et `last` remplacent `given` et `family`** : `named first "Frédéric" last "Specht"`, dans un ordre libre, l'un des deux pouvant manquer ; `named "Frédéric" "Specht"` (prénom puis nom, toujours les deux) est la forme courte dans une preuve ; `given` et `family` ne sont plus des mots-clés (simple erreur de syntaxe).
- **Grammaire 0.34 : chaînes sur plusieurs lignes** : entre triples guillemets `"""…"""`, une transcription (ou toute autre chaîne) garde ses retours à la ligne, sans échappement ; dans la console, Entrée passe à la ligne tant que les guillemets ne sont pas refermés.
- **Requêtes de lecture** : `ls repositories`, `ls sources [of D]`, `ls places`, `ls citations [of S]`, `ls questions [of P]`, `ls evidences [of C|S|P]`, `see CODE` (P, D, S, C, M, E, Q, H, R, N) (dossier complet d'une personne : identifications, questions, conclusions et preuves avec citation et source ; fiche d'une source, d'une citation, d'une mention, d'une preuve ; cheminement d'une question). Le résultat des requêtes est en français, les mots-clés restent en anglais.
- **Règles sémantiques** de la grammaire : code unique dans toute la base, type de l'objet désigné, éléments permis selon le propriétaire du bloc, mentions de la même citation, une seule conclusion retenue par question, une seule identification retenue par mention, `replaces` entre conclusions d'une même question.
- **Exécution** : chaque instruction est atomique et écrite immédiatement ; un script s'arrête à la première erreur, avec son numéro de ligne.
- **Dates** : grégorien, julien et républicain (mois 13 = jours complémentaires), fourchette en jours juliens. `about` élargit l'intervalle de 5 ans de chaque côté (choix à valider).
- **Coloration** (dans la console web) par classes de jetons : mot-clé, statut, confiance, code et nom `@`, chaîne, date, libellé, ponctuation.

Les libellés de référence (types de faits, rôles, types d'attributs) doivent exister dans la base : un libellé inconnu est refusé avec la liste des valeurs connues.

## Pas encore fait

Mise à jour et suppression (`update`, `delete`), autres requêtes (`see` pour les autres types, filtres).

## Structure

```
src/genealocli/
  dsl/syntax.py   analyseur syntaxique (dsl_syntax.py, inchangé)
  executor.py     couche sémantique : vérifie et exécute les instructions
  queries.py      ls / see
  dates.py        calendriers et jours juliens
  database.py     ouverture de la base, résolution des codes
  schema.sql      schéma SQLite (sans les données d'exemple)
  highlight.py    lexer Pygments (classes de coloration)
  assist.py       complétion, syntaxe en cours, suggestions d'erreur
  help.py         aide en français
  web/server.py   console web : serveur HTTP et API JSON
  web/static/     page de la console web (HTML, CSS, JavaScript)
  cli.py          point d'entrée : lance le serveur web
examples/         exemples A, B et D de la grammaire ; e_famille.gen : une famille (parents, deux unions, enfants) ; f_liens.gen : liens entre mentions (fille, frère, oncle) et sexe
tests/            pytest
```

## Tests

```bash
pytest
```

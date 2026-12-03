# DSL de saisie et d'interrogation : grammaire (version 0.6, à valider)

Langage de saisie des données, à mi-chemin entre langage naturel et SQL. Il alimente la base décrite dans `genealogy_mld.md` (SQLite, Python). Rien n'est encore implémenté : ce document sert à valider la syntaxe avant l'analyseur.

Changements de la version 0.6 : analyseur Python écrit à la main (`dsl_syntax.py`, sans dépendance), type de lieu accepté sans guillemets (`type municipality`), section « Analyseur syntaxique ». Version 0.5 : plus de commentaires dans le DSL ; plus de gestion de transaction, chaque instruction validée est écrite immédiatement dans la base. Version 0.4 : requêtes de lecture (`list`, `show`). Version 0.3 : un bloc `from Q1:` regroupe les conclusions d'une question. Version 0.2 : les blocs `from` s'appliquent aussi aux sources (`from S1:`), avec des blocs imbriqués ; un code est unique dans toute la base.

## Principes

- Mots-clés en anglais, valeurs libres dans n'importe quelle langue.
- Dates saisies uniquement au format ISO.
- Pas de gestion de transaction : chaque instruction validée est écrite immédiatement dans la base. Une instruction est atomique (écrite en entier ou pas du tout), et un script s'arrête à la première erreur : les instructions précédentes restent appliquées.
- Pas de commentaires dans le DSL.
- Le mode interactif est prévu mais reporté.
- Première version : insertion, changements de statut (`retain`, `reject`, `propose`), liens entre conclusions et requêtes de lecture. La mise à jour et la suppression de données sont requises par le projet et restent à concevoir (voir « Points ouverts »).

## Lexique

- Les mots-clés sont insensibles à la casse et réservés.
- `CODE` : identifiant lisible (`S1`, `E12`, `K3`) : une lettre, puis lettres, chiffres, `_` ou `-`. Les codes sont sensibles à la casse.
- `NAME` : un identifiant ou une chaîne (`Child`, `"Baptized person"`). Sert aux types de faits, aux rôles et aux types d'attributs, qui sont des libellés des tables de référence.
- `STRING` : texte entre guillemets doubles, avec `\"` et `\\` comme échappements.
- Les virgules entre clauses sont facultatives.
- **Indentation.** Une instruction de premier niveau commence en colonne 0. Une ligne plus indentée continue l'instruction précédente, sauf si celle-ci se termine par `:` : les lignes plus indentées sont alors les éléments d'un bloc. Dans un bloc, tous les éléments ont la même indentation.

## Grammaire

```
script        = { top } ;
top           = coded | from_block | action | query ;

coded         = [ CODE "=" ] ( source | citation | place | person
                             | question | conclude ) ;
action        = identify | status_change | link ;

(* source layer *)
source        = "source" STRING { "type" STRING | "origin" ORIGIN
                                | "reference" STRING | "url" STRING } ;
citation      = "citation" "of" CODE { "locator" STRING | "text" STRING } ;
place         = "place" STRING { "type" NAME | "in" CODE
                               | "coords" NUMBER NUMBER } ;

(* blocks: indented, attached to one object, items depend on its kind *)
from_block    = "from" CODE ":" { block_item } ;
block_item    = [ CODE "=" ] ( block_citation | mention | evidence | block_conclude )
              | from_block ;
block_citation = "citation" { "locator" STRING | "text" STRING } ;
block_conclude = "conclude" [ STATUS ] CONFIDENCE { co_clause } ;

(* evidence layer *)
mention       = "mention" ;
evidence      = "evidence" NAME { QUALITY | KIND | ev_clause } ;
ev_clause     = CODE "as" NAME                     (* a mention and its role *)
              | "on" date | "until" date
              | "at" STRING                        (* place as written *)
              | attribute | "note" STRING ;

(* conclusion layer *)
person        = "person" [ "from" CODE CONFIDENCE [ STRING ] ] ;
identify      = "identify" CODE "as" CODE [ STATUS ] CONFIDENCE [ STRING ] ;
question      = "question" NAME STRING [ "about" CODE { "," CODE } ] ;
conclude      = "conclude" CODE [ STATUS ] CONFIDENCE { co_clause } ;
co_clause     = CODE "as" NAME                     (* a person and their role *)
              | "on" date | "until" date
              | "at" CODE                          (* normalized place *)
              | attribute | "note" STRING
              | "supported" "by" CODE { "," CODE }
              | "refuted" "by" CODE { "," CODE }
              | "because" STRING ;

(* revision *)
status_change = ( "retain" | "reject" | "propose" ) CODE [ "as" CODE ] ;
link          = "link" CODE ( "replaces" | "derives" "from" ) CODE
                [ "because" STRING ] ;

(* queries: read-only *)
query         = list | show ;
list          = "list" ( "sources" | "places" | "citations" [ "of" CODE ] ) ;
show          = "show" CODE ;

(* shared *)
attribute     = ( "given" | "family" | "nickname" | "occupation" ) STRING
              | "attribute" NAME STRING ;
date          = ( [ "about" | "before" | "after" ] iso
                | "between" iso "and" iso )
                [ "(" CALENDAR ")" ] [ "written" STRING ] ;
iso           = YEAR [ "-" MONTH [ "-" DAY ] ] ;

ORIGIN     = "original" | "derivative" | "authored" ;
QUALITY    = "primary" | "secondary" ;
KIND       = "direct" | "indirect" ;
STATUS     = "retained" | "proposed" | "rejected" ;
CONFIDENCE = "proved" | "probable" | "possible" | "improbable" ;
CALENDAR   = "gregorian" | "julian" | "republican" ;
```

## Règles sémantiques

1. **Codes.** `CODE = ...` donne un code à l'objet créé. Sans code, l'application en génère un : préfixe puis numéro libre suivant (`S` source, `C` citation, `M` mention, `E` preuve, `P` personne, `Q` question, `K` conclusion, `L` lieu). Les codes créés sont affichés dès l'exécution de l'instruction. Pour référencer un objet plus loin dans le même script, il faut lui donner un code explicite. Un code est unique dans toute la base, tous types confondus : le DSL le vérifie à la création et refuse un code déjà pris. C'est ce qui permet à `from S1:` de reconnaître le type de l'objet par son seul code.
2. **Ordre.** Pas de référence en avant : un code doit être défini plus haut ou exister déjà en base.
3. **Blocs.** `from X:` rattache ses éléments à l'objet X, et les éléments permis dépendent du type de X :
   - source : des citations (`citation` sans `of`) et des blocs `from` imbriqués ;
   - citation : des mentions et des preuves ;
   - question : des conclusions (`conclude` sans code de question).

   Un bloc `from C:` imbriqué dans un bloc `from S:` doit viser une citation de la source S. Un bloc de citation peut aussi s'écrire seul, au premier niveau. La forme `citation of S1` reste valable pour ajouter une citation à une source existante, hors bloc. De même, `conclude Q1 ...` reste valable hors bloc, avec le code de la question en premier argument. Un bloc de question ne contient que des conclusions : c'est le moyen de grouper les conclusions concurrentes d'une même question.
4. **Preuve.** Au moins une clause `CODE as NAME` est obligatoire (règle appliquée par le DSL, pas par la base), et chaque mention citée doit appartenir à la citation du bloc. La qualité et le type de preuve valent `undetermined` s'ils sont omis.
5. **Conclusion.** `supported by` est obligatoire et la première preuve listée devient la preuve principale. La confiance est obligatoire, le statut vaut `proposed` s'il est omis.
6. **`at`.** Dans une preuve, `at "texte"` est le lieu tel qu'écrit. Dans une conclusion, `at CODE` désigne un lieu normalisé défini par `place`.
7. **Dates.** `on` donne le début et `until` la fin, chacun au plus une fois. `written` n'est permis que dans une preuve : il stocke la date telle qu'écrite dans le document. L'analyse calcule la fourchette en jours juliens. Pour `about`, `before`, `after` et `between`, les champs année, mois et jour gardent la première date saisie et la fourchette porte l'intervalle. Calendrier républicain : `0002-01-12 (republican)` pour le 12 vendémiaire an II ; le mois 13 désigne les jours complémentaires.
8. **`person ... from M`** crée la personne et une identification retenue pour la mention. `identify` ajoute ou modifie une identification, avec le statut `proposed` par défaut.
9. **Changements de statut.** `retain K4` échoue si une autre conclusion de la même question est déjà retenue : il faut d'abord `reject` l'ancienne. `retain M2 as P1` agit sur une identification.
10. **Liens.** `link K4 replaces K1` : la conclusion K4 remplace K1, et les deux doivent répondre à la même question. `derives from` n'a pas cette contrainte.
11. **Attributs.** Leur rang est celui de l'ordre d'apparition dans l'instruction. `given`, `family`, `nickname` et `occupation` sont des raccourcis vers les types d'attributs de même nom ; `attribute NAME STRING` couvre les types ajoutés plus tard.
12. **Exécution et erreurs.** Il n'y a ni transaction visible, ni retour en arrière à la demande. Chaque instruction est validée (syntaxe, codes, règles de gestion) puis écrite immédiatement dans la base. Une instruction est atomique : en interne, elle s'exécute dans une transaction courte, ce qui permet de vérifier la règle « au moins une preuve soutient chaque conclusion », puisque `conclude` écrit la conclusion et ses liens `supported by` ensemble. Un bloc `from` n'écrit rien en lui-même : chacun de ses éléments est une instruction. À la première erreur, signalée avec son numéro de ligne, le script s'arrête : les instructions déjà appliquées restent en place et l'instruction fautive n'écrit rien.
13. **Requêtes.** Elles sont en lecture seule et peuvent figurer dans un script : elles voient l'état courant de la base, donc toutes les instructions déjà exécutées. Le résultat est structuré (lignes, ou arbre pour `show`) : la CLI l'affiche en texte, et l'IHM pourra le recevoir en JSON. Les lignes sont dans l'ordre de création.
14. **`list`.** `list sources` et `list places` donnent tous les objets du type. `list citations` donne toutes les citations, et `list citations of S1` celles d'une source : le code doit être celui d'une source. Colonnes : sources : `code`, `title`, `type`, `origin` ; lieux : `code`, `label`, `type`, lieu parent ; citations : `code`, source, `locator`, `text`.
15. **`show P1`.** Dossier complet d'une personne. Dans cette première version, `show` n'accepte que le code d'une personne ; les autres types répondent par une erreur « not yet supported ». Le dossier contient, dans cet ordre :
    - les noms conclus (conclusions des questions de type `Name`), avec statut et confiance ;
    - les identifications : les mentions rattachées à la personne, avec leur citation, leur source, le statut, la confiance et la justification ;
    - les questions qui concernent la personne ou dont une conclusion la fait participer, chacune avec toutes ses conclusions (statut, confiance, dates, lieu, justification, liens `replaces` et `derives from`) ;
    - pour chaque conclusion, les preuves qui la soutiennent ou la réfutent (type, qualité, type de preuve, date et lieu tels qu'écrits), avec leur citation et leur source.

## Analyseur syntaxique (Python)

Module `dsl_syntax.py` : analyseur récursif descendant écrit à la main, sans bibliothèque externe. `parse(texte)` renvoie un arbre de dataclasses figées (`Script`, `Source`, `Evidence`, `Conclude`, `FromBlock`…) ou lève `DslSyntaxError` (ligne, colonne, message, `pretty()` avec la ligne fautive). Tests : `test_dsl_syntax.py` (exemples A à D de ce document et cas d'erreur).

**Découpage en lignes logiques.** Les lignes vides sont ignorées. Une ligne plus indentée que la précédente la prolonge, sauf si la précédente se termine par `:` (elle ouvre alors un bloc). Les éléments d'un bloc ont la même indentation ; l'indentation se fait avec des espaces, les tabulations sont refusées. Seul `from CODE:` peut se terminer par `:`.

**Jetons.** Mot (`[A-Za-z][A-Za-z0-9_-]*`, mots-clés insensibles à la casse, codes sensibles à la casse), chaîne (`\"` et `\\` comme seuls échappements), nombre/date (`-?[0-9][0-9.-]*`, forme vérifiée ensuite), ponctuation `= : , ( )`.

**Virgules.** Elles sont facultatives entre clauses. Dans une liste de codes (`supported by E1, E3`, `about P1, P2`), une virgule continue la liste seulement si elle est suivie d'un code qui n'est pas lui-même le début d'une clause `CODE as NAME`. `supported by E1, E3, P1 as Child` est donc lu comme deux clauses.

**Contrôlé par l'analyseur** : syntaxe, indentation, forme des dates, clauses répétées, au moins une clause `CODE as NAME` dans une preuve, `supported by` obligatoire dans une conclusion, `written` réservé aux preuves, `conclude` avec code de question hors bloc et sans code dans un bloc. **Laissé à la couche suivante (base de données)** : existence et unicité des codes, type de l'objet désigné par un code, valeurs des dates (mois 1-12, jour 1-31, mois 13 républicain), éléments permis selon le propriétaire du bloc (`from Q1:` n'accepte que des conclusions).

## Schéma

Les colonnes `code` sont en place dans `genealogy_evidence_sqlite.sql` (tables `source`, `citation`, `mention`, `evidence`, `person`, `question`, `conclusion` et `place`). La base garantit l'unicité par table et la forme ; l'unicité entre tables est vérifiée par le DSL. Les autres clauses du DSL correspondent aux colonnes existantes.

## Coloration syntaxique (IHM)

Le lexique est prévu pour une coloration par classes de jetons :

| Classe | Jetons |
|---|---|
| mot-clé | `source`, `citation`, `from`, `evidence`, `conclude`, `supported by`, `on`, `at`, `as`… |
| statut | `retained`, `proposed`, `rejected` |
| confiance | `proved`, `probable`, `possible`, `improbable` |
| code | les `CODE` avant `=` et dans les références |
| chaîne | `STRING` |
| date | dates ISO, qualificatifs (`about`, `between`…) et calendrier entre parenthèses |
| ponctuation | `=`, `:`, `,` |

## Exemple A : Frédéric Specht, deux sources

```
L1 = place "Strasbourg" type municipality
L2 = place "Ittenheim" type municipality

S1 = source "Civil birth record (example)" type "civil registration" origin original
from S1:
    C1 = citation locator "birth record (example)"
        text "Frédéric Specht, born 31 May 1986 in Strasbourg"
    from C1:
        M1 = mention
        E1 = evidence Birth primary direct
            M1 as Child, on 1986-05-31 written "31 May 1986", at "Strasbourg"
        E2 = evidence Name primary direct
            M1 as Holder, given "Frédéric", family "Specht"

S2 = source "Baptism record (example)" type "parish register" origin original
from S2:
    C2 = citation locator "baptism record (example)"
        text "Frédéric Specht, born 31 May 1986 in Strasbourg, baptized 20 October 1986 in Ittenheim"
    from C2:
        M2 = mention
        E3 = evidence Birth secondary direct
            M2 as Child, on 1986-05-31, at "Strasbourg"
        E4 = evidence Name primary direct
            M2 as Holder, given "Frédéric", family "Specht"
        E5 = evidence Baptism primary direct
            M2 as "Baptized person", on 1986-10-20, at "Ittenheim"

P1 = person from M1 proved "Person created from this mention."
identify M2 as P1 retained probable
    "Same name, birth date and place as M1; no document links the two records; a homonym is not excluded."

Q1 = question Birth "Birth of Frédéric Specht" about P1
from Q1:
    K1 = conclude retained proved
        P1 as Child, on 1986-05-31, at L1
        supported by E1, E3
        because "The civil record states the birth explicitly; the baptism record confirms it."

Q2 = question Name "Name of Frédéric Specht" about P1
from Q2:
    K2 = conclude retained proved
        P1 as Holder, given "Frédéric", family "Specht"
        supported by E2, E4
        because "Both records give the same name."

Q3 = question Baptism "Baptism of Frédéric Specht" about P1
from Q3:
    K3 = conclude retained probable
        P1 as "Baptized person", on 1986-10-20, at L2
        supported by E5
        because "Single record; relies on the probable identification of M2."
```

## Exemple B : une troisième source donne une autre date, puis révision

```
S3 = source "Family bible (example)" origin derivative
from S3:
    C3 = citation
    from C3:
        M3 = mention
        E6 = evidence Birth primary direct
            M3 as Child, on 1986-05-30 written "30 mai 1986"

identify M3 as P1 proposed possible "Same name; the date differs by one day."

from Q1:
    K4 = conclude proposed possible
        P1 as Child, on 1986-05-30
        supported by E6
        because "Derivative source; contradicts K1."
```

Plus tard, après examen des registres, dans un autre script :

```
reject K1
retain K4
link K4 replaces K1 because "Re-examination of the registers."
```

## Exemple C : formes de dates

| Saisie | Sens |
|---|---|
| `on 1986-05-31` | jour exact |
| `on 1850` | année seule |
| `on 1850-03` | année et mois |
| `on about 1850` | vers 1850 |
| `on before 1900-03` | avant mars 1900 |
| `on after 1850` | après 1850 |
| `on between 1850 and 1860` | entre 1850 et 1860 |
| `on 1700-02-11 (julian)` | 11 février 1700, calendrier julien |
| `on 0002-01-12 (republican) written "12 vendémiaire an II"` | 12 vendémiaire an II, avec le texte tel qu'écrit |

## Exemple D : requêtes

```
list sources
list places
list citations of S1
show P1
```

Aperçu de ce que `show P1` afficherait dans la CLI (format indicatif) :

```
Person P1
  Names
    K2  Frédéric Specht  [retained, proved]
  Identifications
    M1  civil record (C1, S1)    retained, proved
    M2  baptism record (C2, S2)  retained, probable
  Questions
    Q1  Birth of Frédéric Specht
      K1  [retained, proved]  1986-05-31, Strasbourg (L1)
          supported by E1 (primary, C1/S1), E3 (secondary, C2/S2)
    Q2  Name of Frédéric Specht
      K2  [retained, proved]
          supported by E2 (primary, C1/S1), E4 (primary, C2/S2)
    Q3  Baptism of Frédéric Specht
      K3  [retained, probable]  1986-10-20, Ittenheim (L2)
          supported by E5 (primary, C2/S2)
```

## Points ouverts

- **Mise à jour et suppression.** Requises par le projet, pas encore conçues. Pistes : `update CODE` avec les mêmes clauses qu'à la création ; `delete CODE` refusé tant que d'autres objets en dépendent, avec la liste de ces objets.
- **Autres requêtes.** Par exemple les preuves d'une citation, les conclusions d'une question, `show` pour les autres types d'objets, des filtres `where`.

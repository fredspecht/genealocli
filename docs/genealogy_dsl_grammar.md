# DSL de saisie et d'interrogation : grammaire (version 0.26)

Langage de saisie des données, à mi-chemin entre langage naturel et SQL. Il alimente la base décrite dans `genealogy_mld.md` (SQLite, Python). Rien n'est encore implémenté : ce document sert à valider la syntaxe avant l'analyseur.

Modèle de données (sans changement de syntaxe) : le code devient la clé primaire des objets nommés par le DSL (schéma version 3, voir `genealogy_mld.md`) ; un code attribué ne change jamais ; les listes triées par code suivent l'ordre de création (`P2` avant `P10`) ; une base existante est migrée automatiquement à l'ouverture, après une copie `base.db.v2.bak`. Version 0.26 : le mot-clé `evidence` est retiré (simple erreur de syntaxe). Une preuve s'écrit dans un **bloc de mention** (`@peter:` dans le bloc de sa citation, ou `M7:` seul) : chaque ligne du bloc est une preuve et commence par un **verbe** qui donne le type de fait et le rôle de la mention du bloc, le sujet (`buried on 01/02/1665 at "Heiligenstein" primary direct` : Burial, `Deceased`). Verbes : `born`, `baptized`, `married MENTION`, `died`, `buried`, `named`, `worked as "…"`, `lived at "…"`, `testified`, `sued MENTION`, `judged` (règle 4). Les autres personnes de l'acte et les liens gardent leurs clauses `MENTION as ROLE` et `MENTION as LIEN of MENTION`. `age` juste après le verbe vaut pour le sujet. Schéma inchangé. Nouveaux mots réservés : les onze verbes ; `evidence` n'est plus réservé. Version 0.25 : nouveau type de fait `Judgment` (jugement, procès-verbal d'audience), avec les rôles `Plaintiff` (demandeur), `Defendant` (défendeur), `Witness` (témoin) et `Judge` (juge), sans parenté (règle 4 bis) : `evidence Judgment primary direct @jean as Witness age 50y, on 12/03/1950` date un témoignage et en déduit la naissance de @jean (règle 4 quater). Une base existante reçoit le type et les rôles à l'ouverture. Aucun nouveau mot réservé. Version 0.24 : dans une preuve, `age ÂGE` donne l'âge que le document attribue à la mention de la dernière clause `MENTION as …` écrite avant lui (`@jean as Deceased on 31/05/1986 at "Barr" age 60y`) : années `y`, mois `m`, jours `d`, seuls ou combinés dans cet ordre (`57y10m5d`, `3m`, `15d`) ; règle 4 quater. `show E`, `show M` et `show C` l'affichent en français (« 60 ans », « 57 ans 10 mois 5 jours »). Quand la mention a sa personne, chaque âge crée une conclusion proposée, possible, sur sa question Naissance (« vers 1926 »), même si la question a déjà des conclusions. Schéma version 8 : table `mention_age`. Nouveau mot réservé : `age`. Ajout à la version 0.23 (sans changement de syntaxe) : `list questions of P` et la section Questions de `show P` ne retiennent, parmi les questions où une conclusion fait participer la personne, que celles où elle tient le rôle principal (règle 14). Version 0.23 : une conclusion porte des liens entre personnes (règle 5 quater) : `conclude Q8 retained proved P1 as Son of P2 supported by E4` les écrit ; sinon elle reprend les liens entre mentions de sa preuve principale quand les deux mentions ont une identification retenue, et les complète quand une mention reçoit sa personne. La section Famille de `show P` affiche alors le code de la conclusion au lieu de « preuve seule ». Schéma version 7 : table `conclusion_relation`, colonne `conclusion.relations_written`. Aucun nouveau mot réservé. Version 0.22 : un lien père, mère ou conjoint vers la mention principale d'une preuve (`@nico as Father of @jean`, `@jean as Son of @nico` si le sexe de @nico est connu) compte comme le rôle correspondant (`Father`, `Mother`, `Spouse`, parents des époux) quand une conclusion reprend ses participants (règles 5 bis et 5 ter). Aucun nouveau mot réservé. Version 0.21 : toute création de personne (`person`, `person from M`, carte « Personnes liées » de la console web) crée aussitôt les questions des types par défaut (`set default questions`), liées à la personne (règle 8). La clause `with questions` (types, `default`, `none`) est retirée : c'est désormais une erreur de syntaxe, et `with` n'est plus un mot réservé. La carte à cocher des questions sous `created person` est retirée. Version 0.20 : une personne créée depuis une mention (`person from M2`), ou une identification retenue, complète les conclusions déjà faites dont la preuve principale cite cette mention (règle 5 ter). Schéma version 6 : colonne `conclusion.participants_written`. Aucun nouveau mot réservé. Version 0.19 : le libellé d'une question est facultatif : `question Birth about P1` génère « Naissance de Jean Muller » comme `with questions` (règle 8) ; sans personne, le libellé est le type de fait en français (« Naissance »). Aucun nouveau mot réservé. Ajout à la version 0.18 : `show` accepte une question (`show Q1`, cheminement de la recherche) ; aucun nouveau mot réservé. Changements de la version 0.18 : une conclusion reprend de sa preuve principale tout ce qu'elle n'écrit pas (règle 5 bis) : participants (mentions remplacées par les personnes de leur identification retenue), date, lieu normalisé de même libellé que le lieu écrit, attributs. `conclude retained proved supported by E1` suffit quand la preuve a le même type de fait que la question. Une clause écrite remplace toute sa catégorie. La syntaxe ne change pas : les clauses restent permises et aucun mot n'est réservé. Version 0.17 : les dates se saisissent aussi jour en premier, comme elles s'affichent : `31/05/1986` (JJ/MM/AAAA) et `05/1850` (MM/AAAA), en plus de la forme ISO (`1986-05-31`, `1850-05`, `1850`) qui reste acceptée ; jour et mois sur un ou deux chiffres (`5/3/1850`), année toujours sur quatre chiffres (`12/03/50` est refusé). Les deux formes valent partout où une date est permise (`on`, `until`, `between … and …`, avec qualificatif et calendrier : `on about 12/03/1850 (julian)`, `on 12/01/0002 (republican)`). `written` reste une chaîne libre. Aucun nouveau mot réservé. Version 0.16 : dans une preuve, `MENTION as LIEN of MENTION` dit qu'une mention est le père, la fille, l'époux… d'une autre mention de la même citation (règle 4 ter, `help relations`), en plus des rôles ; une preuve peut n'avoir que des liens. Liste fermée de 42 liens ; un lien répété dans une preuve est refusé. Les liens et certains rôles donnent le sexe de la mention ; deux sexes contraires pour une même mention sont refusés. `show E`, `show M` et `show P` affichent les liens, le sexe, la fratrie et les autres liens. Les liens ne sont pas encore permis dans les conclusions. Aucun nouveau mot réservé (`of` l'était déjà). Schéma version 5 : tables `relation_type` et `mention_relation`, colonnes `mention.sex` et `role.sex` ; une base existante est migrée automatiquement (le sexe des mentions est déduit de leurs rôles). Changements de la version 0.15 : les rôles forment une liste fermée par type de fait (règle 4 bis, `help roles`) ; un rôle non permis pour le type de fait d'une preuve ou de la question d'une conclusion est une erreur. Le rôle `"Baptized person"` est renommé `Baptized` (l'ancien libellé est un rôle inconnu) ; nouveaux rôles `Spouse`, `Declarant`, `Officiant`, `HusbandFather`, `HusbandMother`, `WifeFather`, `WifeMother`. Schéma version 4 : colonne `role.kinship` et table `fact_type_role`, remplies à chaque ouverture ; une base existante est migrée automatiquement. Version 0.14 : l'abréviation de `classification` devient `classif` (`classif derivative`) ; `class` n'est plus un mot-clé : saisi dans une source, c'est une erreur de syntaxe. Nouveau mot réservé : `classif`. Version 0.13 : le mot-clé `origin` d'une source est renommé `classification`, avec l'abréviation `class` (`classification original`, `class derivative`) ; la colonne `origin` de la table `source` devient `classification`, et une base existante est migrée automatiquement à l'ouverture. `origin` n'est plus un mot-clé : saisi dans une source, c'est une erreur de syntaxe. Nouveaux mots réservés : `classification`, `class`. Version 0.12 : `ref "…"` est l'abréviation de `reference "…"` dans une source. Nouveau mot réservé : `ref`. Version 0.11 : une source peut indiquer son dépôt, le lieu physique où elle est conservée, avec `repository "Archives départementales du Bas-Rhin"` ou son abréviation `repo "…"`. Nouveaux mots réservés : `repository`, `repo`. Version 0.10 : `person ... with questions Name, Birth, Death` crée la personne et une question par type de fait, liée à elle (`about`), en une seule instruction ; `with questions default` crée les questions par défaut, `with questions none` aucune ; `set default questions ...` règle la liste par défaut, gardée en base. Nouveaux mots réservés : `with`, `set`, `default`, `none`. Version 0.9 : `mentions` devient la seule façon de créer des mentions ; l'instruction `mention` (`@x = mention`, `M1 = mention`, mention sans nom) est retirée. Version 0.8 : `mentions @jean, @marie` crée plusieurs mentions en une ligne dans un bloc de citation. Ajouts à la version 0.7 : `list questions [of PERSONNE]` liste les questions, toutes ou celles liées à une personne ; `list evidences [of CITATION | SOURCE | PERSONNE]` liste les preuves. Version 0.7 : plus besoin d'inventer un code. L'application attribue le code de chaque objet créé et l'affiche dans le message de création ; une création de source, de citation ou de question terminée par `:` ouvre directement son bloc ; un nom local `@nom = ...` permet de désigner l'objet plus loin dans le script ou la session. Version 0.6 : analyseur Python écrit à la main (`dsl_syntax.py`, sans dépendance), type de lieu accepté sans guillemets (`type municipality`), section « Analyseur syntaxique ». Version 0.5 : plus de commentaires dans le DSL ; plus de gestion de transaction, chaque instruction validée est écrite immédiatement dans la base. Version 0.4 : requêtes de lecture (`list`, `show`). Version 0.3 : un bloc `from Q1:` regroupe les conclusions d'une question. Version 0.2 : les blocs `from` s'appliquent aussi aux sources (`from S1:`), avec des blocs imbriqués ; un code est unique dans toute la base.

## Principes

- Mots-clés en anglais, valeurs libres dans n'importe quelle langue.
- Dates saisies jour en premier (JJ/MM/AAAA, MM/AAAA) ou au format ISO (AAAA-MM-JJ, AAAA-MM), l'année seule (AAAA) valant pour les deux ; année toujours sur quatre chiffres.
- Sortie de `show` en français (titres, libellés, statuts, confiance, qualité, types de fait et rôles de base ; un type de fait ou un rôle ajouté par l'utilisateur reste tel que saisi). Dates jour en premier (JJ/MM/AAAA, MM/AAAA ou AAAA), qualificatif en français devant (`vers 1850`, `avant 03/1900`, `entre 05/1850 et 08/1850`), `(julien)` après une date julienne, année républicaine en chiffres romains (`12/01/an II`). Une preuve garde sa date telle qu'écrite (`written`) quand elle en a une. Les commandes `list` suivent les mêmes choix.
- Pas de gestion de transaction : chaque instruction validée est écrite immédiatement dans la base. Une instruction est atomique (écrite en entier ou pas du tout), et un script s'arrête à la première erreur : les instructions précédentes restent appliquées.
- Pas de commentaires dans le DSL.
- Le mode interactif est prévu mais reporté.
- Première version : insertion, changements de statut (`retain`, `reject`, `propose`), liens entre conclusions et requêtes de lecture. La mise à jour et la suppression de données sont requises par le projet et restent à concevoir (voir « Points ouverts »).

## Lexique

- Les mots-clés sont insensibles à la casse et réservés.
- `CODE` : identifiant lisible attribué par l'application (`S1`, `E12`, `K3`) : une lettre, puis lettres, chiffres, `_` ou `-`. Les codes sont sensibles à la casse.
- `@nom` : nom local (`@fred`, `@acte_naissance`) donné à un objet au moment de sa création. Partout où la grammaire attend un `CODE` en référence, on peut écrire un nom local à la place.
- `NAME` : un identifiant ou une chaîne (`Child`, `"Given name"`). Sert aux types de faits, aux rôles et aux types d'attributs, qui sont des libellés des tables de référence.
- `STRING` : texte entre guillemets doubles, avec `\"` et `\\` comme échappements.
- `AGE` : un âge, en années (`60y`), mois (`10m`) et jours (`5d`), seuls ou combinés dans cet ordre, sans espace (`57y10m5d`, `1y6m`). Les lettres sont insensibles à la casse.
- Les virgules entre clauses sont facultatives.
- **Indentation.** Une instruction de premier niveau commence en colonne 0. Une ligne plus indentée continue l'instruction précédente, sauf si celle-ci se termine par `:` : les lignes plus indentées sont alors les éléments d'un bloc. Dans un bloc, tous les éléments ont la même indentation.

## Grammaire

```
script        = { top } ;
top           = coded | from_block | mention_block | action | query ;

coded         = [ target "=" ] ( source | citation | place | person
                               | question | conclude )
              | [ target "=" ] ( source | citation | question ) ":" { block_item } ;
                                                   (* creation that opens its block *)
target        = LOCAL_NAME | CODE ;                (* @fred, or an explicit code *)
action        = identify | status_change | link | set_default ;

(* source layer *)
source        = "source" STRING { "type" STRING | ( "classification" | "classif" ) CLASSIFICATION
                                | ( "reference" | "ref" ) STRING | "url" STRING
                                | ( "repository" | "repo" ) STRING } ;
citation      = "citation" "of" CODE { "locator" STRING | "text" STRING } ;
place         = "place" STRING { "type" NAME | "in" CODE
                               | "coords" NUMBER NUMBER } ;

(* blocks: indented, attached to one object, items depend on its kind *)
from_block    = "from" CODE ":" { block_item } ;
block_item    = [ target "=" ] ( block_citation | block_conclude )
              | mentions
              | mention_block
              | [ target "=" ] block_citation ":" { block_item }
              | from_block ;
block_citation = "citation" { "locator" STRING | "text" STRING } ;
block_conclude = "conclude" [ STATUS ] CONFIDENCE { co_clause } ;

(* evidence layer *)
mentions      = "mentions" LOCAL_NAME { [ "," ] LOCAL_NAME } ;  (* one mention per name *)
mention_block = MENTION ":" evidence { evidence } ;  (* MENTION: CODE or LOCAL_NAME *)
evidence      = [ target "=" ] verb { QUALITY | KIND | ev_clause } ;
verb          = "born" | "baptized" | "died" | "buried" | "named"
              | "testified" | "judged"
              | "married" CODE [ "as" ( "Husband" | "Wife" ) ]
              | "sued" CODE
              | "worked" "as" STRING                (* occupation *)
              | "lived" "at" STRING ;               (* residence: place as written *)
ev_clause     = CODE "as" NAME                     (* a mention and its role *)
              | CODE "as" NAME "of" CODE           (* a link between two mentions *)
              | "on" date | "until" date
              | "at" STRING                        (* place as written *)
              | "age" AGE                          (* age of the last mention named:
                                                      subject, object of the verb, or
                                                      mention of the last CODE as … *)
              | attribute | "note" STRING ;

(* conclusion layer *)
person        = "person" [ "from" CODE CONFIDENCE [ STRING ] ] ;
fact_types    = NAME { [ "," ] NAME } ;            (* fact types, no repeats *)
set_default   = "set" "default" "questions" ( fact_types | "none" ) ;
identify      = "identify" CODE "as" CODE [ STATUS ] CONFIDENCE [ STRING ] ;
question      = "question" NAME [ STRING ] [ "about" CODE { "," CODE } ] ;
conclude      = "conclude" CODE [ STATUS ] CONFIDENCE { co_clause } ;
co_clause     = CODE "as" NAME                     (* a person and their role *)
              | CODE "as" NAME "of" CODE           (* a link between two persons *)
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
list          = "list" ( "sources" | "places" | "citations" [ "of" CODE ]
                       | "questions" [ "of" CODE ] | "evidences" [ "of" CODE ] ) ;
show          = "show" CODE ;

(* shared *)
attribute     = ( "given" | "family" | "nickname" | "occupation" ) STRING
              | "attribute" NAME STRING ;
date          = ( [ "about" | "before" | "after" ] day
                | "between" day "and" day )
                [ "(" CALENDAR ")" ] [ "written" STRING ] ;
day           = iso | dmy ;
iso           = YEAR [ "-" MONTH [ "-" DAY ] ] ;          (* MONTH, DAY : 2 chiffres *)
dmy           = [ DAY "/" ] MONTH "/" YEAR ;              (* DAY, MONTH : 1 ou 2 chiffres *)
                                                          (* YEAR : toujours 4 chiffres *)

CLASSIFICATION = "original" | "derivative" | "authored" ;
QUALITY    = "primary" | "secondary" ;
KIND       = "direct" | "indirect" ;
STATUS     = "retained" | "proposed" | "rejected" ;
CONFIDENCE = "proved" | "probable" | "possible" | "improbable" ;
CALENDAR   = "gregorian" | "julian" | "republican" ;
```

Dans la grammaire, chaque `CODE` en position de référence (après `of`, `from`, `as`, `about`, `at`, `by`, `in`, `show`…) accepte aussi un `LOCAL_NAME` (`@nom`).

## Règles sémantiques

1. **Codes.** L'application attribue le code de chaque objet créé : préfixe puis numéro libre suivant (`S` source, `C` citation, `M` mention, `E` preuve, `P` personne, `Q` question, `K` conclusion, `L` lieu). Le code est affiché dans le message de création (`created mention M7 (@fred)`). On n'écrit donc pas de code à la création. Un code est unique dans toute la base, tous types confondus, ce qui permet à `from S1:` de reconnaître le type de l'objet par son seul code. La forme `CODE = ...` reste acceptée (import de données, par exemple) : le DSL refuse alors un code déjà pris.
2. **Désigner un objet qui vient d'être créé.** Deux moyens, sans connaître son code :
   - **Bloc ouvert à la création.** Une source, une citation ou une question dont la création se termine par `:` ouvre directement son bloc : `source "Acte":` équivaut à créer la source puis écrire `from S4:` avec son code. Un bloc de citation peut s'ouvrir ainsi dans un bloc de source.
   - **Nom local.** `@fred = person` donne le nom `@fred` à la personne créée, `mentions @fred` à la mention créée. Le nom désigne l'objet partout où un code est attendu (`@fred as Child`, `person from @fred`, `from @acte:`, `show @p`). Il vit le temps du script ou de la session de la console, il n'est pas stocké en base : dans une autre session, on désigne l'objet par son code. Réutiliser un nom le fait désigner le nouvel objet. Un nom n'est lié que si l'instruction réussit.
   
   Pas de référence en avant : un code ou un nom doit être défini plus haut ou exister déjà.
3. **Blocs.** `from X:` rattache ses éléments à l'objet X, et les éléments permis dépendent du type de X :
   - source : des citations (`citation` sans `of`) et des blocs `from` imbriqués ;
   - citation : des mentions et des blocs de mention (`@jean:`), qui contiennent les preuves (règle 4). `mentions @jean, @marie, @pierre` crée une mention par nom local, dans l'ordre, chacune étant une instruction (virgules facultatives, un nom ne peut pas être répété) ; chaque code attribué est affiché. C'est la seule façon de créer une mention, même seule (`mentions @jean`) : une mention a toujours un nom local, et les formes `@x = mention`, `M1 = mention` et `mention` sans nom sont refusées avec un message qui oriente vers `mentions` ;
   - question : des conclusions (`conclude` sans code de question).

   La création terminée par `:` (règle 2) ouvre un bloc de même nature. Un bloc `from C:` imbriqué dans un bloc `from S:` doit viser une citation de la source S. Un bloc de citation peut aussi s'écrire seul, au premier niveau. La forme `citation of S1` reste valable pour ajouter une citation à une source existante, hors bloc. De même, `conclude Q1 ...` reste valable hors bloc, avec le code de la question en premier argument. Un bloc de question ne contient que des conclusions : c'est le moyen de grouper les conclusions concurrentes d'une même question.
4. **Preuve.** Une preuve s'écrit dans le bloc d'une mention, son **sujet** : `@peter:` dans le bloc de la citation de la mention (après `mentions`), ou `M7:` (ou `@peter:`) au premier niveau, la citation étant celle de la mention. Chaque ligne du bloc est une preuve et commence par un verbe, éventuellement précédé de `@nom =` ou `CODE =`. Le verbe donne le type de fait et le rôle du sujet :

   | verbe | type de fait | rôle du sujet |
   |---|---|---|
   | `born` | Birth | Child |
   | `baptized` | Baptism | Baptized |
   | `married MENTION` | Marriage | Husband, et MENTION Wife ; `married MENTION as Husband` : MENTION Husband, sujet Wife |
   | `died` | Death | Deceased |
   | `buried` | Burial | Deceased |
   | `named` | Name | Holder |
   | `worked as "…"` | Occupation | Holder, et l'attribut `occupation` |
   | `lived at "…"` | Residence | Holder, et le lieu tel qu'écrit |
   | `testified` | Judgment | Witness |
   | `sued MENTION` | Judgment | Plaintiff, et MENTION Defendant |
   | `judged` | Judgment | Judge |

   Les autres mentions de l'acte s'écrivent `MENTION as ROLE` et `MENTION as LIEN of MENTION`, sur la ligne du verbe ou sur des lignes de continuation. Le sujet (et la mention de `married`, `sued`) ne prend pas d'autre rôle dans la même preuve ; répéter son rôle (`@jean as Husband age 25y`) est permis et sert à lui donner un âge. Chaque mention citée doit appartenir à la citation du bloc, et les mentions sont créées avec `mentions` : un bloc de mention ne crée pas sa mention. Un acte dont la personne principale n'est pas nommée (« un fils né à Hans ») reçoit quand même une mention pour elle, qui sert de sujet. Le mot `evidence` n'est plus un mot-clé ; un verbe hors d'un bloc de mention est refusé. La qualité et le type de preuve valent `undetermined` s'ils sont omis.
4 bis. **Rôles.** La liste des rôles est fermée (pas d'instruction pour en créer) et chaque type de fait a ses rôles permis, vérifiés dans les preuves (type de la preuve) et dans les conclusions (type de la question). Un rôle a aussi un sens de parenté, qui sert à déduire la famille d'une personne (règle 15) :

   | Type de fait | Rôles permis | Parenté |
   |---|---|---|
   | `Birth` | `Child`, `Father`, `Mother`, `Witness`, `Declarant`, `Officiant` | `Child` principal ; `Father`, `Mother` ses parents |
   | `Baptism` | `Baptized`, `Father`, `Mother`, `Godfather`, `Godmother`, `Witness`, `Officiant` | `Baptized` principal ; `Father`, `Mother` ses parents |
   | `Marriage` | `Husband`, `Wife`, `HusbandFather`, `HusbandMother`, `WifeFather`, `WifeMother`, `Witness`, `Officiant` | `Husband` et `Wife` forment un couple ; les quatre autres sont les parents des époux |
   | `Death`, `Burial` | `Deceased`, `Spouse`, `Father`, `Mother`, `Witness`, `Declarant`, `Officiant` | `Deceased` principal ; `Spouse` son conjoint ; `Father`, `Mother` ses parents |
   | `Name`, `Occupation`, `Residence` | `Holder` | aucune |
   | `Judgment` | `Plaintiff`, `Defendant`, `Witness`, `Judge` | aucune |

   `Witness`, `Godfather`, `Godmother`, `Declarant`, `Officiant` et `Holder` ne créent aucun lien familial. La liste est définie dans `roles.py` et écrite dans les tables `role` (colonne `kinship`) et `fact_type_role` à chaque ouverture de la base. `Father`, `Mother`, `Husband`, `Wife`, `HusbandFather`, `HusbandMother`, `WifeFather`, `WifeMother`, `Godfather` et `Godmother` donnent aussi le sexe de la mention (colonne `role.sex`).

4 ter. **Liens entre mentions.** Dans une preuve, `@marie as Daughter of @pierre` recopie un lien écrit dans le document : la mention `@marie` est la fille de la mention `@pierre`. Les deux mentions appartiennent à la citation de la preuve et sont différentes ; une mention peut avoir un lien sans avoir de rôle dans la preuve. Les liens sont permis dans tous les types de fait. La liste est fermée (`relations.py`, table `relation_type`, `help relations`) :

   | Nature | Liens |
   |---|---|
   | parents, enfants | `Father`, `Mother`, `Parent`, `Son`, `Daughter`, `Child` |
   | conjoints | `Husband`, `Wife`, `Spouse`, `Widower`, `Widow` |
   | fratrie | `Brother`, `Sister`, `Sibling`, `HalfBrother`, `HalfSister` |
   | grands-parents | `Grandfather`, `Grandmother`, `Grandparent`, `Grandson`, `Granddaughter`, `Grandchild` |
   | oncles, neveux, cousins | `Uncle`, `Aunt`, `Nephew`, `Niece`, `Cousin` |
   | alliance | `FatherInLaw`, `MotherInLaw`, `SonInLaw`, `DaughterInLaw`, `BrotherInLaw`, `SisterInLaw` |
   | famille recomposée | `Stepfather`, `Stepmother`, `Stepson`, `Stepdaughter` (parâtre, marâtre, enfant du conjoint) |
   | parrainage, tutelle | `Godfather`, `Godmother`, `Godchild`, `Guardian`, `Ward` |

   Le lien est enregistré tel qu'écrit (table `mention_relation`) ; son inverse est calculé à l'affichage d'après sa nature (`parent` ↔ `child`, `spouse` ↔ `spouse`…), avec un libellé neutre quand le sexe de la mention n'est pas connu (« père ou mère de »). Le même lien deux fois dans une preuve est refusé ; répété dans une autre preuve, il est accepté. Un lien masculin (`Son`, `Brother`, `Uncle`…) ou féminin (`Daughter`, `Widow`, `Aunt`…) donne le sexe de la mention (colonne `mention.sex`), comme les rôles de la règle 4 bis ; une instruction qui donnerait à une mention un sexe contraire à celui déjà enregistré est refusée, avec la preuve qui l'a donné. Une conclusion reprend ou écrit des liens entre personnes (règle 5 quater).
4 quater. **Âge d'une mention.** `age ÂGE` dans une preuve donne l'âge que le document attribue à une mention, au moment du fait : il vaut pour la dernière mention nommée, c'est-à-dire le sujet juste après le verbe (ou la mention de `married` et `sued`), puis la mention de la dernière clause `MENTION as ROLE` ou `MENTION as LIEN of MENTION` écrite avant lui (`@jean: died age 60y` puis `@marie as Spouse age 55y`). Un deuxième âge pour la même mention dans la preuve est refusé. L'âge est gardé tel qu'écrit (table `mention_age` : années, mois, jours, chacun vide s'il n'est pas donné) et affiché en français (« 60 ans », « 57 ans 10 mois 5 jours ») à côté de la mention dans `show E`, `show M` et `show C`. **Naissance calculée.** Quand la mention a sa personne (identification retenue : `person from M`, `identify … retained`, `retain M as P`, ou une preuve écrite après l'identification), chaque âge de la mention crée une conclusion sur la question Naissance de la personne (la première liée à la personne ; créée si elle n'en a pas), **même si la question a déjà des conclusions** (décision de Frédéric) : statut `proposed`, confiance `possible`, preuve principale la preuve de l'âge, la personne comme `Child`. La date est l'intervalle exact déduit de la date de la preuve moins l'âge, compté en unités entières : 60 ans le 31/05/1986 donne `between 01/06/1925 and 31/05/1926` ; `57y10m5d` donne un jour exact (26/07/1928) ; une preuve datée de l'année seule donne un intervalle plus large. La date s'affiche sous une forme courte, « vers 1926 » (année, MM/AAAA ou JJ/MM/AAAA selon la dernière unité de l'âge), gardée dans `genealogical_date.original_text` de la conclusion ; l'intervalle est dans la justification (« calculée d'après E2 (décès : 31/05/1986, défunt à 60 ans) : naissance entre le 01/06/1925 et le 31/05/1926 »). Une naissance déjà calculée (même question, même preuve principale, même intervalle) ne l'est pas deux fois. Une preuve sans date précise ne donne rien (⚠ dans le message). Les participants de ces conclusions ne sont pas complétés (règle 5 ter). Chaque conclusion créée est signalée sous l'instruction (« conclu K1 · Naissance de Jean Muller : vers 1926, proposée, possible ; … »).
5. **Conclusion.** `supported by` est obligatoire et la première preuve listée devient la preuve principale. La confiance est obligatoire, le statut vaut `proposed` s'il est omis.
5 bis. **Reprise depuis la preuve principale.** Ce que la conclusion n'écrit pas est repris de sa preuve principale à la création, par catégorie :

   | Catégorie | Clauses qui la remplacent | Reprise (même type de fait que la question) |
   |---|---|---|
   | participants | `PERSONNE as ROLE` | chaque mention à rôle devient la personne de son identification retenue, avec le même rôle ; un lien parent ou conjoint vers la mention principale (ou vers un époux) vaut le rôle de même parenté s'il est permis pour le type de fait : `M2 as Father of M1` avec M1 baptisé vaut `M2 as Father` ; un lien sans sexe (`Parent`, ou `Son of M2` dont M2 n'a pas de sexe connu) n'est pas repris |
   | date | `on`, `until` | `on` et `until` de la preuve, qualificatif et calendrier compris ; `written` n'est pas repris |
   | lieu | `at LIEU` | le lieu normalisé dont le libellé est celui du lieu écrit (`at "Ittenheim"`), casse ignorée, s'il y en a un seul |
   | attributs | `given`, `family`, `nickname`, `occupation`, `attribute` | les attributs de la preuve, dans le même ordre |

   - **Par catégorie.** Une seule clause d'une catégorie suffit à ne rien reprendre de cette catégorie : `conclude proposed probable on about 11/1778 supported by E2` reprend les participants et le lieu, pas la date. `note`, `because` et `refuted by` ne sont jamais repris.
   - **Copie.** Les valeurs sont copiées dans la conclusion, comme si elles avaient été écrites ; une modification ultérieure de la preuve ou d'une identification ne change pas la conclusion.
   - **Type de fait différent** (naissance conclue d'un baptême, décès d'une inhumation) : seuls les participants sont repris. Un rôle permis pour le type de la question garde son nom s'il a une parenté ou s'il est principal (`Father`, `Mother`, `Spouse`, `Deceased`, `Holder`), sinon il devient le rôle de même parenté (`Baptized` → `Child`) ; un rôle sans parenté ni équivalent (parrain, témoin, officiant, déclarant) est laissé de côté. Date, lieu et attributs ne sont pas repris : on les écrit.
   - **Pas de devinette.** Une mention principale (`Child`, `Baptized`, `Deceased`, `Husband`, `Wife`, `Holder`) sans identification retenue refuse l'instruction. Une autre mention sans identification retenue, ou un lieu écrit sans lieu normalisé unique de même libellé, est laissé de côté.
   - **Message.** Le message de création dit ce qui a été repris (`repris de E1 : Jean Specht (P1, baptisé), Michel Specht (P2, père) ; 12/03/1755 ; Ittenheim (L1)`) et, sur une ligne par élément, ce qui ne l'a pas été et pourquoi.
5 ter. **Complément des conclusions déjà faites.** Une mention laissée de côté faute d'identification retenue (règle 5 bis) rejoint la conclusion dès qu'elle reçoit sa personne : `person … from M2`, `identify M2 as P2 retained …` ou `retain M2 as P2` ajoutent P2 aux conclusions dont la preuve principale cite M2, avec le rôle que la reprise lui aurait donné (même rôle, ou rôle de même parenté pour un autre type de fait). Rien n'est ajouté :
   - à une conclusion écartée (`rejected`), laissée telle quelle ;
   - à une conclusion dont les participants ont été écrits dans `conclude` (colonne `conclusion.participants_written`) : la clause écrite remplace la catégorie ;
   - quand le rôle, s'il a une parenté (père, mère, conjoint…), est déjà tenu par une autre personne ; les rôles sans parenté (témoin, parrain…) peuvent être tenus par plusieurs ;
   - quand la personne participe déjà à la conclusion.

   Le message de création (ou d'identification) dit, sur une ligne par conclusion, ce qui a été complété (`complété K1 · Baptême de Jean Muller : Nicolas Muller (P2, père), d'après E3`) et ce qui ne l'a pas été, et pourquoi.
5 quater. **Liens entre personnes d'une conclusion.** Une conclusion porte, en plus de ses participants, des liens entre personnes (table `conclusion_relation`), de la liste fermée des liens entre mentions (règle 4 ter, `help relations`) :
   - **Écrits** : `PERSONNE as LIEN of PERSONNE` dans `conclude` (`conclude Q8 retained proved P1 as Son of P2 supported by E4`). Les liens forment une catégorie à part : en écrire un remplace tous les liens de la preuve, mais n'empêche pas la reprise des participants, et inversement. Une personne liée à elle-même, un lien inconnu ou répété sont refusés. Les liens écrits ne sont jamais complétés (colonne `conclusion.relations_written`).
   - **Repris** : sinon, chaque lien entre mentions de la preuve principale devient un lien entre les personnes de leurs identifications retenues, quel que soit le type de fait de la question. Il n'est pas repris quand les rôles de la conclusion le disent déjà (`@nico as Father of @jean` repris comme rôle `Father`, règle 5 bis), ni quand les deux mentions sont identifiées à la même personne (signalé). Quand une mention n'a pas d'identification retenue, le lien est signalé et complété plus tard, comme les participants (règle 5 ter) : `complété K4 · Inhumation de Judith Roth : lien Jean Muller (P1) fils de Judith Roth (P2), d'après E4`.
   - **Affichage** : la section Famille de `show P` prend les liens des conclusions non écartées comme ceux des rôles : le lien affiche le code de la conclusion au lieu de « preuve seule ». La conclusion retenue montre ses liens dans la section Questions de `show P` et dans `show Q` (ligne « lien : »).
   - **Migration** : à l'ouverture d'une base de schéma 6, chaque conclusion non écartée reprend les liens de sa preuve principale.
6. **`at`.** Dans une preuve, `at "texte"` est le lieu tel qu'écrit. Dans une conclusion, `at CODE` désigne un lieu normalisé défini par `place`.
7. **Dates.** `on` donne le début et `until` la fin, chacun au plus une fois. `written` n'est permis que dans une preuve : il stocke la date telle qu'écrite dans le document. L'analyse calcule la fourchette en jours juliens. Pour `about`, `before`, `after` et `between`, les champs année, mois et jour gardent la première date saisie et la fourchette porte l'intervalle. Une date s'écrit jour en premier (`31/05/1986`, `05/1850`) ou en ISO (`1986-05-31`, `1850-05`) ; l'année seule (`1850`) vaut pour les deux, et l'année a toujours quatre chiffres. Calendrier républicain : `12/01/0002 (republican)` ou `0002-01-12 (republican)` pour le 12 vendémiaire an II ; le mois 13 désigne les jours complémentaires.
8. **`person ... from M`** crée la personne et une identification retenue pour la mention. `identify` ajoute ou modifie une identification, avec le statut `proposed` par défaut.

   **Questions par défaut.** Toute création de personne (`person`, `person from M`, carte « Personnes liées » de la console) crée en plus, dans la même instruction atomique, une question liée à la personne (`about`) pour chaque type de fait par défaut (réglés par `set default questions`). Les questions sont créées dans l'ordre de tri des questions d'une personne (`Name`, `Birth`, `Baptism`, `Marriage`, `Death`, `Burial`, puis les autres). Libellé généré : type de fait en français, puis le nom tel qu'écrit dans la mention identifiée (preuve `Name`, rôle `Holder`), à défaut le code de la personne : « Naissance de Jean Muller », « Nom d'Anne Roth », « Décès de P3 ». Si la personne reçoit un nom local, chaque question reçoit ce nom suivi de `_` et du type en minuscules (`@jean_name`, `@jean_birth`), utilisable aussitôt (`from @jean_birth:`). Le message de création affiche chaque code, avec son nom et son libellé. Il n'y a plus de clause pour choisir les questions à la création (grammaire 0.21 : `with questions` est retiré, c'est une erreur de syntaxe) : une autre question s'ajoute ensuite avec `question TYPE about P3`. Avec `set default questions none`, aucune question n'est créée.

   **`question TYPE ["libellé"] [about P…]`** : le libellé est facultatif. Omis, il est généré comme pour les questions par défaut d'une personne : type de fait en français, puis le nom de chaque personne de `about` (nom écrit dans sa mention identifiée, à défaut son code), reliés par « , » et « et » : « Naissance de Jean Muller », « Mariage de Jean Muller et Anne Roth ». Sans `about`, le libellé est le type de fait seul (« Naissance »). Le libellé généré est stocké (il ne suit pas un changement de nom ultérieur) et affiché dans le message de création.

   **`set default questions Name, Birth, Death`** remplace la liste des types par défaut ; `set default questions none` la vide. Le réglage est gardé dans la base (colonne `fact_type.default_question`), donc commun à toutes les sessions. Valeur initiale : `Name`, `Birth`, `Death`.
9. **Changements de statut.** `retain K4` échoue si une autre conclusion de la même question est déjà retenue : il faut d'abord `reject` l'ancienne. `retain M2 as P1` agit sur une identification.
10. **Liens.** `link K4 replaces K1` : la conclusion K4 remplace K1, et les deux doivent répondre à la même question. `derives from` n'a pas cette contrainte.
11. **Attributs.** Leur rang est celui de l'ordre d'apparition dans l'instruction. `given`, `family`, `nickname` et `occupation` sont des raccourcis vers les types d'attributs de même nom ; `attribute NAME STRING` couvre les types ajoutés plus tard.
12. **Exécution et erreurs.** Il n'y a ni transaction visible, ni retour en arrière à la demande. Chaque instruction est validée (syntaxe, codes, règles de gestion) puis écrite immédiatement dans la base. Une instruction est atomique : en interne, elle s'exécute dans une transaction courte, ce qui permet de vérifier la règle « au moins une preuve soutient chaque conclusion », puisque `conclude` écrit la conclusion et ses liens `supported by` ensemble. Un bloc `from` n'écrit rien en lui-même : chacun de ses éléments est une instruction. À la première erreur, signalée avec son numéro de ligne, le script s'arrête : les instructions déjà appliquées restent en place et l'instruction fautive n'écrit rien.
13. **Requêtes.** Elles sont en lecture seule et peuvent figurer dans un script : elles voient l'état courant de la base, donc toutes les instructions déjà exécutées. Le résultat est structuré (lignes, ou arbre pour `show`) : la console web le reçoit en JSON et le dessine. Les lignes sont dans l'ordre de création.
14. **`list`.** `list sources` et `list places` donnent tous les objets du type. `list citations` donne toutes les citations, et `list citations of S1` celles d'une source : le code doit être celui d'une source. Le résultat est en français, comme celui de `show` : titres (`Sources`, `Lieux`, `Citations de S1`, `Questions de P1`, `Preuves de C1`…), colonnes et valeurs (types de fait, rôles, qualité, nature, classification, qualificatifs de date) ; les textes libres restent tels que saisis. Colonnes : sources : `code`, `titre`, `type`, `classification`, `dépôt` ; lieux : `code`, `libellé`, `type`, `dans` (lieu parent) ; citations : `code`, `source`, `référence`, `texte`. `list questions` donne toutes les questions, et `list questions of P1` celles liées à une personne (le code doit être celui d'une personne) : les questions qui la concernent (`about`) et celles dont une conclusion lui donne un rôle qui fait du fait le sien (`Child`, `Baptized`, `Deceased`, `Husband`, `Wife`, `Holder`) ; une question où elle n'est que proche ou témoin (`Father`, `Mother`, `Spouse`, `Witness`, parrain, lien porté par la conclusion) n'y figure pas, le lien restant visible dans la section Famille ; soit la même définition et le même ordre que la section Questions de `show` (par type de fait : `Name`, `Birth`, `Baptism`, `Marriage`, `Death`, `Burial`, puis les autres ; à type égal, ordre de création). `list questions` sans `of` garde l'ordre de création. Colonnes des questions : `code`, `type` (type de fait), `libellé`, `conclusions` (nombre), `retenue` (conclusion retenue, vide sinon). `list evidences` donne toutes les preuves ; `list evidences of C1`, `of S1` ou `of P1` les limite à une citation, à une source ou à une personne (le code doit être l'un de ces trois). Les preuves d'une personne sont celles où figure une mention identifiée à cette personne, sauf identification écartée (`rejected`) ; une colonne `rôle` donne alors son rôle. Colonnes des preuves : `code`, `type` (type de fait), `qualité`, `nature` (type de preuve), `date` (JJ/MM/AAAA, « jusqu'à » pour la date de fin), `lieu` (tel qu'écrit), `citation`.
15. **`show`.** Fiche d'un objet. `show` accepte le code d'une personne, d'une source, d'une citation, d'une mention, d'une preuve ou d'une question (fiche d'une question : cheminement de la recherche en colonnes, question → conclusions concurrentes, la retenue d'abord → preuves qui les soutiennent ou les réfutent → citations et sources → mentions et personnes identifiées, avec les liens `replaces` et `derives from` entre conclusions, y compris vers une autre question ; fiche d'une mention : nom écrit, nom local, citation et source, preuves avec son rôle, identifications ; fiche d'une preuve : type de fait, date, lieu, qualité, nature, valeurs, source et citation, mentions avec leur rôle et leurs personnes, transcription, conclusions soutenues ou réfutées) ; les autres types répondent par une erreur « not yet supported ». La fiche est en français, avec les correspondances suivantes pour les valeurs saisies en anglais : statuts `retained`/`proposed`/`rejected` → retenue, proposée, écartée ; confiance `proved`/`probable`/`possible`/`improbable` → prouvée, probable, possible, improbable ; qualité `primary`/`secondary`/`undetermined` → primaire, secondaire, indéterminée ; type de preuve `direct`/`indirect` → directe, indirecte ; classification `original`/`derivative`/`authored` → originale, dérivée, rédigée ; liens `replaces`/`derives from` → remplace, découle de ; types de fait et rôles de base traduits (Birth → Naissance, Child → enfant…). Les dates sont affichées jour en premier, avec les qualificatifs en français (vers, avant, après, entre … et …).

    **`show P1`** : dossier complet d'une personne. Le dossier a pour titre le code de la personne suivi de son nom retenu (à défaut, le premier nom conclu). Il n'a pas de section propre aux noms : les noms apparaissent avec les autres questions, sous les questions de type `Name`. Le titre porte une icône du sexe (♂ bleu, ♀ rose, « ♂?♀ » si les mentions se contredisent, rien s'il est inconnu). Il est suivi d'une frise de quatre jalons, chacun une pastille au libellé complet (naissance, baptême, décès, inhumation) : date et lieu sur une ligne, sans codes. Le jalon montre la conclusion retenue de ce type où la personne n'est pas seulement un proche (père, mère, époux, épouse, témoin, parrain ou marraine) ; à défaut la proposée la plus sûre, puis l'écartée la plus sûre, avec son statut écrit. La couleur de la pastille dit la confiance (vert foncé prouvée, vert clair probable, ocre possible, rouge improbable), sa forme le statut (pleine retenue, contour proposée, pointillé et barrée écartée, grise en pointillé sans conclusion, avec « — ») ; la légende est dans l'infobulle. Le temps écoulé entre deux jalons retenus voisins est écrit sur la ligne (« 1 jour », « 56 ans »). Il contient, dans cet ordre :
    - la famille, en arbre : les parents, la personne, puis chacune de ses unions (date du mariage, conjoint) avec ses enfants, triés par date de naissance. Les liens sont déduits des conclusions non écartées, d'après la parenté des rôles (règle 4 bis) : `Father` et `Mother` donnent les parents du principal d'une naissance, d'un baptême, d'un décès ou d'une inhumation, `HusbandFather`, `HusbandMother`, `WifeFather`, `WifeMother` ceux des époux ; `Husband` et `Wife` d'un mariage, `Deceased` et `Spouse` d'un décès ou d'une inhumation donnent un conjoint (sans date de mariage pour ces derniers). Les preuves donnent aussi des liens, par les mêmes rôles, en remplaçant chaque mention par les personnes auxquelles elle est identifiée (identification non écartée) : dans une preuve `Baptism`, la mention `Father` est le père de la mention `Baptized`. Un lien qui ne repose sur aucune conclusion est grisé, marqué « preuve seule », avec les codes des preuves ; un lien conclu n'affiche pas les codes de ses conclusions. Un mariage lu seulement dans une preuve donne la date de la preuve. Les liens entre mentions (règle 4 ter) de nature parent, enfant et conjoint s'ajoutent de la même façon (un parent dont le sexe n'est pas connu est un « parent » sans côté ; un enfant sans autre parent connu va sous « autre parent inconnu ») ; la fratrie (liens `Brother`, `Sister`, `Sibling` et autres enfants des parents de la personne) est placée sous les parents, à côté de la personne ; les autres liens (oncle, parrain, beau-père…) sont listés sur la ligne « autres liens », vus depuis la personne. Chaque personne de l'arbre (et chaque mention sans personne) est une pilule unique, code et nom, cliquable en entier : un clic ouvre sa fiche (`show`) ; une mention sans personne a une pilule en pointillé. Le dossier donne aussi le sexe de la personne, d'après ses mentions identifiées (identification non écartée) : masculin, féminin, « — » ou « contradictoire » avec les mentions de chaque sexe. Les enfants sont regroupés par leur autre parent ; un couple sans mariage conclu apparaît « sans mariage connu », un enfant sans autre parent sous « autre parent inconnu ». Les codes des conclusions qui fondent un lien ne sont pas affichés ; un lien seulement proposé est grisé, avec son statut et sa confiance. Sous chaque proche : naissance (`°`, à défaut baptême `bapt.`) et décès (`†`, à défaut inhumation `inh.`), d'après ses conclusions retenues ;
    - les mentions rattachées à la personne (section « Mentions »), en tableau, une ligne par mention : mention, rôle dans ses preuves (un rôle répété dans plusieurs preuves n'est écrit qu'une fois : « défunt E20, E21 »), preuves, référence (`locator`) de la citation, ou son code si elle n'en a pas, évaluation de l'identification (icône statut et confiance) et justification ;
    - les questions où la personne est l'acteur principal, triées par type de fait (`Name`, `Birth`, `Baptism`, `Marriage`, `Death`, `Burial`, puis les autres types), et à type égal dans l'ordre de création ; en tableau, une ligne par question, en quatre colonnes : question, conclusion, évaluation (icône statut et confiance), preuves. Toutes les conclusions sont montrées, une ligne chacune, la retenue d'abord, puis les proposées, puis les écartées (grisées), dans l'ordre de création à statut égal ; la question n'est écrite qu'une fois, sur la première ligne. Sous chaque conclusion, ses liens entre personnes et sa justification. La colonne preuves donne les preuves de la conclusion (code et date), regroupées par position, une ligne chacune : « soutenue par », puis « réfutée par » (en rouge). Le cheminement de la question s'ouvre par son code (`show Q`).

    **`show S1`** : fiche d'une source. Elle a pour titre le code de la source suivi de son titre, puis une ligne avec son type, sa classification, son dépôt, sa référence et son url (ceux qui sont renseignés). Elle contient, dans cet ordre :
    - les citations de la source : code, référence (`locator`), nombre de mentions et de preuves, et le début du texte ;
    - les personnes identifiées par les mentions de ses citations, avec leur nom retenu et, pour chaque mention, la citation, le statut et la confiance de l'identification (y compris les identifications proposées ou écartées).

    **`show C1`** : fiche d'une citation. Elle a pour titre le code de la citation suivi de sa référence (`locator`), et contient, dans cet ordre :
    - la source (code et titre) et le texte de la citation (le texte forme une section « Transcription », et un bouton « consulter ↗ » ouvre l'url de la source) ;
    - les mentions de la citation, avec le nom tel qu'écrit (preuve `Name` dont la mention est `Holder`) et les personnes auxquelles elles sont identifiées (statut, confiance), ou « not identified » ;
    - les preuves extraites de la citation : type, date (jour en premier, suivie de la forme `written` entre guillemets), lieu tel qu'écrit, attributs, qualité et type de preuve, rôles des mentions, note, puis les conclusions qu'elles soutiennent (`supports`) ou réfutent (`refutes`), avec leur question, leur statut et leur confiance.

## Analyseur syntaxique (Python)

Module `dsl_syntax.py` : analyseur récursif descendant écrit à la main, sans bibliothèque externe. `parse(texte)` renvoie un arbre de dataclasses figées (`Script`, `Source`, `Evidence`, `Conclude`, `FromBlock`…) ou lève `DslSyntaxError` (ligne, colonne, message, `pretty()` avec la ligne fautive). Tests : `test_dsl_syntax.py` (exemples A à D de ce document et cas d'erreur).

**Découpage en lignes logiques.** Les lignes vides sont ignorées. Une ligne plus indentée que la précédente la prolonge, sauf si la précédente se termine par `:` (elle ouvre alors un bloc). Les éléments d'un bloc ont la même indentation ; l'indentation se fait avec des espaces, les tabulations sont refusées. Seuls `from CODE:` et la création d'une source, d'une citation ou d'une question peuvent se terminer par `:`.

**Jetons.** Mot (`@?[A-Za-z][A-Za-z0-9_-]*` ; avec `@`, c'est un nom local ; mots-clés insensibles à la casse, codes sensibles à la casse), chaîne (`\"` et `\\` comme seuls échappements), âge (`60y`, `57y10m5d` : chiffres suivis de `y`, `m`, `d` dans cet ordre), nombre/date (`-?[0-9][0-9.-]*`, forme vérifiée ensuite), ponctuation `= : , ( )`.

**Virgules.** Elles sont facultatives entre clauses. Dans une liste de codes (`supported by E1, E3`, `about P1, P2`), une virgule continue la liste seulement si elle est suivie d'un code qui n'est pas lui-même le début d'une clause `CODE as NAME`. `supported by E1, E3, P1 as Child` est donc lu comme deux clauses.

**Contrôlé par l'analyseur** : syntaxe, indentation, forme des dates, clauses répétées, au moins une clause `CODE as NAME` dans une preuve, `supported by` obligatoire dans une conclusion, `written` réservé aux preuves, `conclude` avec code de question hors bloc et sans code dans un bloc. **Laissé à la couche suivante (base de données)** : existence et unicité des codes, type de l'objet désigné par un code, valeurs des dates (mois 1-12, jour 1-31, mois 13 républicain), éléments permis selon le propriétaire du bloc (`from Q1:` n'accepte que des conclusions).

## Schéma

Les colonnes `code` sont en place dans `genealogy_evidence_sqlite.sql` (tables `source`, `citation`, `mention`, `evidence`, `person`, `question`, `conclusion` et `place`). La base garantit l'unicité par table et la forme ; l'unicité entre tables est vérifiée par le DSL. Les autres clauses du DSL correspondent aux colonnes existantes.

## Coloration syntaxique (IHM)

Le lexique est prévu pour une coloration par classes de jetons :

| Classe | Jetons |
|---|---|
| mot-clé | `source`, `citation`, `from`, `born`, `buried`…, `conclude`, `supported by`, `on`, `at`, `as`… |
| statut | `retained`, `proposed`, `rejected` |
| confiance | `proved`, `probable`, `possible`, `improbable` |
| code | les `CODE` et les noms locaux `@nom` |
| chaîne | `STRING` |
| date | dates (JJ/MM/AAAA, MM/AAAA, AAAA, ISO), qualificatifs (`about`, `between`…) et calendrier entre parenthèses |
| nombre | nombres et âges (`60y`, `57y10m5d`) |
| ponctuation | `=`, `:`, `,` |

## Exemple A : Frédéric Specht, deux sources

Aucun code n'est saisi : l'application attribue `L1`, `L2`, `S1`, `C1`, `M1`, `E1`… dans l'ordre de création et les affiche. Les noms `@…` servent à relier les objets dans le script.

```
@strasbourg = place "Strasbourg" type municipality
@ittenheim = place "Ittenheim" type municipality

source "Civil birth record (example)" type "civil registration" classification original:
    citation locator "birth record (example)"
            text "Frédéric Specht, born 31 May 1986 in Strasbourg":
        mentions @m_birth
        @m_birth:
            @e_birth = born on 1986-05-31 written "31 May 1986", at "Strasbourg" primary direct
            @e_name = named given "Frédéric", family "Specht" primary direct

source "Baptism record (example)" type "parish register" classification original:
    citation locator "baptism record (example)"
            text "Frédéric Specht, born 31 May 1986 in Strasbourg, baptized 20 October 1986 in Ittenheim":
        mentions @m_baptism
        @m_baptism:
            @e_birth2 = born on 1986-05-31, at "Strasbourg" secondary direct
            @e_name2 = named given "Frédéric", family "Specht" primary direct
            @e_baptism = baptized on 1986-10-20, at "Ittenheim" primary direct

@fred = person from @m_birth proved "Person created from this mention."
identify @m_baptism as @fred retained probable
    "Same name, birth date and place as the birth record; no document links the two records; a homonym is not excluded."

question Birth "Birth of Frédéric Specht" about @fred:
    conclude retained proved
        supported by @e_birth, @e_birth2
        because "The civil record states the birth explicitly; the baptism record confirms it."

question Name "Name of Frédéric Specht" about @fred:
    conclude retained proved
        supported by @e_name, @e_name2
        because "Both records give the same name."

question Baptism "Baptism of Frédéric Specht" about @fred:
    conclude retained probable
        supported by @e_baptism
        because "Single record; relies on the probable identification of the baptism mention."
```

Chaque conclusion reprend de sa preuve principale (la première de `supported by`) la personne et son rôle, la date, le lieu normalisé (`Strasbourg`, `Ittenheim`) et les attributs du nom (règle 5 bis).

## Exemple B : une troisième source donne une autre date, puis révision

Dans une autre session : les objets de l'exemple A sont désignés par les codes affichés à leur création (`P1`, `Q1`, `K1`).

```
source "Family bible (example)" classification derivative:
    citation:
        mentions @m_bible
        @m_bible:
            @e_bible = born on 1986-05-30 written "30 mai 1986" primary direct

identify @m_bible as P1 proposed possible "Same name; the date differs by one day."

from Q1:
    conclude proposed possible
        P1 as Child, on 1986-05-30
        supported by @e_bible
        because "Derivative source; contradicts K1."
```

Ici l'identification de `@m_bible` n'est que proposée : la conclusion écrit donc sa personne (`P1 as Child`) et sa date, qui ne sont pas reprises de la preuve.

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
list questions of P1
list evidences of P1
show P1
show S1
show C1
```

Les fiches `show` sont dessinées par la console web (voir les captures du projet). Dans les fiches, le statut et la confiance forment une seule icône, le mot en infobulle : des barres de signal pour la confiance (4 barres allumées prouvée, 3 probable, 2 possible, 1 improbable), avec dans le coin haut gauche le symbole du statut, sans rond (retenue : ✓, proposée : points de suspension, écartée : ✕) ; l'icône est en noir et blanc, de la couleur du texte.

## Points ouverts

- **Mise à jour et suppression.** Requises par le projet, pas encore conçues. Pistes : `update CODE` avec les mêmes clauses qu'à la création ; `delete CODE` refusé tant que d'autres objets en dépendent, avec la liste de ces objets.
- **Autres requêtes.** Par exemple les preuves d'une citation, les conclusions d'une question, `show` pour les autres types d'objets (lieux, questions, conclusions), des filtres `where`.

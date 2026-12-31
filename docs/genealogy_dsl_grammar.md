# DSL de saisie et d'interrogation : grammaire (version 0.41)

Langage de saisie des données, à mi-chemin entre langage naturel et SQL. Il alimente la base décrite dans `genealogy_mld.md` (SQLite, Python). Rien n'est encore implémenté : ce document sert à valider la syntaxe avant l'analyseur.

Modèle de données (sans changement de syntaxe) : le code devient la clé primaire des objets nommés par le DSL (schéma version 3, voir `genealogy_mld.md`) ; un code attribué ne change jamais ; les listes triées par code suivent l'ordre de création (`P2` avant `P10`) ; une base existante est migrée automatiquement à l'ouverture, après une copie `base.db.v2.bak`. Version 0.41 : **`first` et `last` remplacent `given` et `family`** (demande de Frédéric, 2026-12-31) : le prénom et le nom s'écrivent `named first "Frédéric" last "Specht"`, dans une preuve, une conclusion ou une hypothèse ; l'ordre reste libre et l'un des deux peut manquer. Après le verbe `named`, le prénom puis le nom peuvent aussi s'écrire sans mot-clé, toujours les deux : `named "Frédéric" "Specht"` ; un seul texte est refusé, car il ne dit pas s'il s'agit du prénom ou du nom (règle 11). Aucune rétrocompatibilité : `given` et `family` ne sont plus des mots-clés, ce sont de simples erreurs de syntaxe. Schéma inchangé. Nouveaux mots réservés : `first`, `last` ; `given` et `family` ne sont plus réservés. Version 0.40 : **mentions identifiées dès leur déclaration** (demande de Frédéric, 2026-12-22) : `mentions @jean as P1 proved, @anne as P2 probable "Même âge", @paul` crée les mentions et rattache Jean et Anne à des personnes existantes (règle 8). Le statut omis vaut `retained` (et non `proposed` comme dans `identify`). Schéma inchangé, aucun nouveau mot réservé. Version 0.39 : **`ls` remplace `list`** (demande de Frédéric, 2026-12-21) : `ls sources`, `ls citations of S1`… Aucune rétrocompatibilité : `list` n'est plus un mot-clé, c'est une simple erreur de syntaxe. Syntaxe autrement inchangée, schéma inchangé. Nouveau mot réservé : `ls` ; `list` n'est plus réservé. Version 0.38 : **dépôts** (demande de Frédéric, 2026-12-21) : le dépôt est un objet (`new repository "nom"`, code `D…`, schéma version 14), partagé par ses sources ; `repository` (ou `repo`) d'une source prend désormais son code et non plus un texte, et devient obligatoire : une source a un dépôt et un seul ; `list repositories`, `list sources of D1`, `see D1`. Nouveaux mots réservés : `repositories`, `address`. Version 0.37 : **questions bornées dans le temps** (décision de Frédéric, 2026-12-18, d'après le GPS : une question précise n'a qu'une réponse, une seule conclusion retenue par question). Une personne qui change de profession, de résidence ou de nom a plusieurs questions de même type, chacune bornée par `on DATE` et/ou `until DATE` : `new question Occupation about P1 on 1785` (« Profession de Jean Muller en 1785 »), `new question Name about P1 on after 1918` (« Nom de Jean Muller après 1918 »), `new question Name about P1 on 1918 until 1945` (« … de 1918 à 1945 ») ; le libellé généré se termine par la borne. Les questions d'une même personne et d'un même type forment un groupe, calculé ; celle sans borne est la question principale (pour le nom, celle du titre de `see P`). Règle 8 bis. Conclusions automatiques (règle 5 sexies) : une preuve datée va sur la question dont la borne contient sa date ; pour la profession et la résidence, sans question qui convienne, l'application crée la question de l'année de la preuve. Une question bornée reprend les conclusions automatiques de son groupe dont la date tombe dans sa borne. `see P` regroupe les questions d'un même type sous un titre pliable « Profession (3) » qui résume les réponses retenues (« cultivateur 1785–1790 · aubergiste 1802 ») ; le titre donne les autres noms retenus (« puis Jean Müller après 1800 ») ; `see Q` donne la période et les autres questions du groupe ; `list questions of P` a une colonne « période » quand une question est bornée. Schéma version 13 : colonne `genealogical_date.id_question`. Aucun nouveau mot réservé. Version 0.36 : **publication des bans** (demande de Frédéric, 2026-12-18). Nouveau type de fait `Banns` (« Publication des bans »), avec les rôles d'un mariage : `Husband`, `Wife` (les futurs époux, qui forment un couple), `Witness`, `Officiant`. Nouveau verbe `announced MENTION` dans un bloc de mention, comme `married` : `@jean: announced @anne on 02/06/1955 primary direct` fait de Jean le futur époux et d'Anne la future épouse ; `announced @jean as Husband` part de l'épouse. Les questions de type `Banns` se trient entre `Baptism` et `Marriage`. Une base existante reçoit le type et ses rôles à l'ouverture. Schéma inchangé. Nouveau mot réservé : `announced`. Version 0.35 : **plus de type devant les codes** (demande de Frédéric, 2026-12-18). Le code dit déjà le type de l'objet (préfixe `P`, `M`, `K`…, ou nom local `@nom` dont l'objet est connu) : les verbes qui agissent sur un objet existant prennent le code seul. `see P1`, `identify M1 as P1 …`, `retain|reject|propose K4`, `retain|reject|propose M2 as P1`, `link K4 replaces K1`, `confirm|abandon H1`, `reopen H1|Q1`, `close|suspend Q1`, `complete R5`. Le type de l'objet désigné est toujours vérifié à l'exécution (`P1 is a person, expected a mention`). Aucune rétrocompatibilité : la forme avec le type (`see person P1`) est une simple erreur de syntaxe. Schéma inchangé, aucun nouveau mot réservé. Version 0.34 : **chaînes sur plusieurs lignes** (demande de Frédéric, 2026-12-18). Une chaîne entre triples guillemets `"""…"""` peut courir sur plusieurs lignes et garde ses retours à la ligne : c'est la forme des transcriptions (`text """` puis le texte, puis `"""`), valable partout où une `STRING` est attendue. Aucun échappement à l'intérieur (les guillemets simples y sont permis) ; une ligne vide juste après les guillemets ouvrants et une ligne vide juste avant les fermants sont ignorées, ainsi que l'indentation commune aux lignes du texte et les espaces de fin de ligne ; les lignes du texte échappent aux règles d'indentation. Les chaînes ordinaires restent sur une ligne. Dans la console web, Entrée passe à la ligne tant que les guillemets ne sont pas refermés. Syntaxe autrement inchangée, schéma inchangé, aucun nouveau mot réservé. Version 0.33 : **`see` remplace `show`** (décision de Frédéric, 2026-12-16). Les fiches s'ouvrent avec `see TYPE CODE` (`see person P1`, `see source S1`, `see question Q1`…). Aucune rétrocompatibilité : `show` n'est plus un mot-clé, c'est une simple erreur de syntaxe. Syntaxe autrement inchangée, schéma inchangé. Nouveau mot réservé : `see` ; `show` n'est plus réservé. Version 0.32 : **verbe + objet + compléments** (décision de Frédéric, 2026-12-14). Chaque instruction commence par un verbe d'action, suivi du type de son objet, puis de ses compléments. Toute création s'écrit `new TYPE` : `new source`, `new citation`, `new place`, `new person [from M…]`, `new question`, `new conclusion for Q…` (au lieu de `conclude Q…`), `new hypothesis for Q…` (au lieu de `hypothesize Q…`), `new search in S…|"…"` (au lieu de `search S…`), `new note for Q… "…"` (au lieu de `log Q…`) ; dans un bloc, `for` est omis. Les verbes qui agissent sur un objet existant nomment son type, qui doit être celui du code : `show person|source|citation|mention|evidence|question|hypothesis|search|note CODE`, `identify mention M… as P…`, `retain|reject|propose conclusion K…`, `retain|reject|propose mention M… as P…`, `link conclusion K…`, `confirm|abandon hypothesis H…`, `reopen hypothesis H…|question Q…`, `close|suspend question Q…`, `complete search R…` (résultat d'une démarche à faire, au lieu de `search R…`). La ligne de relation d'un bloc de mention s'écrit `is father of @joseph`. Inchangés : `mentions @a, @b`, les blocs `from CODE:` et `@mention:` (le code dit le type), les verbes de preuve, `list`, `set default questions`, `undo`, `redo`. Les compléments gardent le code seul. Aucune rétrocompatibilité : les anciennes formes sont de simples erreurs de syntaxe. Schéma inchangé. Nouveaux mots réservés : `new`, `conclusion`, `evidence`, `hypothesis`, `complete`, `is` ; `conclude`, `hypothesize` et `log` ne sont plus réservés. Version 0.31 : **journal de recherches** (règle 5 octies). `search` note une démarche (code `R…`) : une source consultée ou à consulter pour une ou plusieurs questions ou hypothèses (`for`), avec la partie examinée (`locator`), son jour (`dated`, par défaut aujourd'hui) et son résultat : `found [C…]` (trouvé), `nothing` (néant, la recherche négative), `pending` (en attente), `unavailable` (lacune) ; sans résultat, la démarche est à faire, et `search R5 nothing` lui donne plus tard son résultat. `log` ajoute à une question une note datée (code `N…`). `close Q [because "synthèse"]` dit une question résolue, `suspend Q because "…"` la met en sommeil, `reopen Q` la remet en cours ; sans cela, une question est résolue d'elle-même quand une conclusion est retenue et que rien ne reste ouvert. `abandon H… refuted by R…` : une démarche sans résultat peut réfuter une hypothèse. `list todo [of CODE]` (à faire et en attente, par dépôt), `list searches [of CODE]`. Ce qui arrive aux questions, conclusions et hypothèses est daté automatiquement. La clause `check "…"` des hypothèses est retirée (erreur de syntaxe) : une base existante transforme chaque piste en démarche à faire. Schéma version 12 : tables `research`, `research_question`, `research_hypothesis`, `research_citation`, `hypothesis_research`, `research_note`, `research_event`, colonnes `question.state`, `state_reason`, `state_on` ; colonne `hypothesis.next_step` retirée. Nouveaux mots réservés : `search`, `for`, `dated`, `found`, `nothing`, `pending`, `unavailable`, `log`, `close`, `suspend`, `searches`, `todo` ; `check` n'est plus réservé. Version 0.30 : **hypothèses de recherche** (règle 5 septies). `hypothesize` pose sur une question une réponse qu'aucune preuve ne soutient (code `H…`), avec les clauses de `conclude` sauf statut, confiance, `supported by` et `refuted by` ; `because` y est obligatoire et `check "…"` dit où chercher. `confirm H1 [STATUT] CONFIANCE … supported by E…` crée une conclusion comme `conclude` (la preuve fait foi) et confirme l'hypothèse ; `abandon H1 [refuted by E…] [because "…"]` l'abandonne, `reopen H1` la rouvre. `list hypotheses [of P]` donne la liste de recherche ; `show H1` montre le cheminement de sa question. Les hypothèses ne s'affichent que dans la section Questions de `show P`, dans `show Q` et dans `list hypotheses`. Schéma version 11 : tables `hypothesis`, `hypothesis_participant`, `hypothesis_relation`, `hypothesis_attribute`, `hypothesis_evidence`, colonne `genealogical_date.id_hypothesis`. Nouveaux mots réservés : `hypothesize`, `confirm`, `abandon`, `reopen`, `check`, `hypotheses`. Version 0.29 : une mention qui reçoit sa personne (`person from M`, `identify M as P retained`, `retain M as P`, ou une preuve écrite après l'identification) conclut chaque preuve où elle est le sujet (`born`, `buried`, `worked as`…) sur la question de même type que la personne a déjà : conclusion proposée, possible (règle 5 sexies). Un `conclude` qui cite la preuve d'une conclusion automatique restée telle quelle la remplace. Syntaxe et schéma inchangés. Version 0.28 : `undo` annule la dernière saisie qui a modifié la base, `redo` refait la dernière saisie annulée (règle 12 bis). Une saisie est tout ce qui est envoyé en une fois à la console : une ligne, un bloc entier ou un fichier `.load`, avec ce que l'application crée en même temps (questions par défaut, conclusions complétées, naissance calculée, preuves de relation) ; une saisie arrêtée par une erreur s'annule pour la partie enregistrée. Les requêtes ne comptent pas. `undo` et `redo` s'écrivent seuls dans leur saisie. Schéma version 10 : tables `change_set` et `change_log` (journal des modifications) ; le journal est vidé à chaque changement de schéma. Nouveaux mots réservés : `undo`, `redo`. Version 0.27 : les liens de famille deviennent des **preuves de relation** (règles 4 ter et 5 quater). Un lien écrit dans un document (père, mère, conjoint, parrain, oncle…) est une preuve à part entière, de type de fait `Relationship`, avec son code E et sa qualité. Il s'écrit dans le bloc de sa mention (`@pierre:` puis `father of @joseph secondary direct`), ou sous un verbe de fait : `@pierre as Father` (lien vers le sujet du verbe) ou `@jean as Uncle of @joseph` créent chacun une preuve de relation, de la qualité du fait sauf si une qualité suit le lien (`@anne as Wife secondary`). Les rôles de parenté `Father`, `Mother`, `Spouse`, `HusbandFather`, `HusbandMother`, `WifeFather`, `WifeMother`, `Godfather` et `Godmother` sont retirés des faits : ce sont des liens. Une relation se conclut sur une question de type `Relationship` (« Père de Joseph Specht », « Jean Specht, oncle de Joseph Specht ») ; dès que les deux mentions d'une preuve de relation ont leur personne, une conclusion proposée, probable, est créée (ou la preuve s'ajoute à celle qui dit déjà ce lien). Les questions par défaut comprennent `Relationship` : « Père de … » et « Mère de … ». Un lien n'est plus permis dans la conclusion d'un fait. Schéma version 9 : type de fait `Relationship`, colonne `question.id_relation_type` ; une base existante est migrée à l'ouverture, après une copie `base.db.v8.bak` (chaque rôle de parenté et chaque lien d'une preuve devient une preuve de relation, chaque rôle de parenté et chaque lien d'une conclusion une conclusion de relation de même statut et confiance). Aucun nouveau mot réservé. Version 0.26 : le mot-clé `evidence` est retiré (simple erreur de syntaxe). Une preuve s'écrit dans un **bloc de mention** (`@peter:` dans le bloc de sa citation, ou `M7:` seul) : chaque ligne du bloc est une preuve et commence par un **verbe** qui donne le type de fait et le rôle de la mention du bloc, le sujet (`buried on 01/02/1665 at "Heiligenstein" primary direct` : Burial, `Deceased`). Verbes : `born`, `baptized`, `married MENTION`, `died`, `buried`, `named`, `worked as "…"`, `lived at "…"`, `testified`, `sued MENTION`, `judged` (règle 4). Les autres personnes de l'acte et les liens gardent leurs clauses `MENTION as ROLE` et `MENTION as LIEN of MENTION`. `age` juste après le verbe vaut pour le sujet. Schéma inchangé. Nouveaux mots réservés : les onze verbes ; `evidence` n'est plus réservé. Version 0.25 : nouveau type de fait `Judgment` (jugement, procès-verbal d'audience), avec les rôles `Plaintiff` (demandeur), `Defendant` (défendeur), `Witness` (témoin) et `Judge` (juge), sans parenté (règle 4 bis) : `evidence Judgment primary direct @jean as Witness age 50y, on 12/03/1950` date un témoignage et en déduit la naissance de @jean (règle 4 quater). Une base existante reçoit le type et les rôles à l'ouverture. Aucun nouveau mot réservé. Version 0.24 : dans une preuve, `age ÂGE` donne l'âge que le document attribue à la mention de la dernière clause `MENTION as …` écrite avant lui (`@jean as Deceased on 31/05/1986 at "Barr" age 60y`) : années `y`, mois `m`, jours `d`, seuls ou combinés dans cet ordre (`57y10m5d`, `3m`, `15d`) ; règle 4 quater. `show E`, `show M` et `show C` l'affichent en français (« 60 ans », « 57 ans 10 mois 5 jours »). Quand la mention a sa personne, chaque âge crée une conclusion proposée, possible, sur sa question Naissance (« vers 1926 »), même si la question a déjà des conclusions. Schéma version 8 : table `mention_age`. Nouveau mot réservé : `age`. Ajout à la version 0.23 (sans changement de syntaxe) : `list questions of P` et la section Questions de `show P` ne retiennent, parmi les questions où une conclusion fait participer la personne, que celles où elle tient le rôle principal (règle 14). Version 0.23 : une conclusion porte des liens entre personnes (règle 5 quater) : `conclude Q8 retained proved P1 as Son of P2 supported by E4` les écrit ; sinon elle reprend les liens entre mentions de sa preuve principale quand les deux mentions ont une identification retenue, et les complète quand une mention reçoit sa personne. La section Famille de `show P` affiche alors le code de la conclusion au lieu de « preuve seule ». Schéma version 7 : table `conclusion_relation`, colonne `conclusion.relations_written`. Aucun nouveau mot réservé. Version 0.22 : un lien père, mère ou conjoint vers la mention principale d'une preuve (`@nico as Father of @jean`, `@jean as Son of @nico` si le sexe de @nico est connu) compte comme le rôle correspondant (`Father`, `Mother`, `Spouse`, parents des époux) quand une conclusion reprend ses participants (règles 5 bis et 5 ter). Aucun nouveau mot réservé. Version 0.21 : toute création de personne (`person`, `person from M`, carte « Personnes liées » de la console web) crée aussitôt les questions des types par défaut (`set default questions`), liées à la personne (règle 8). La clause `with questions` (types, `default`, `none`) est retirée : c'est désormais une erreur de syntaxe, et `with` n'est plus un mot réservé. La carte à cocher des questions sous `created person` est retirée. Version 0.20 : une personne créée depuis une mention (`person from M2`), ou une identification retenue, complète les conclusions déjà faites dont la preuve principale cite cette mention (règle 5 ter). Schéma version 6 : colonne `conclusion.participants_written`. Aucun nouveau mot réservé. Version 0.19 : le libellé d'une question est facultatif : `question Birth about P1` génère « Naissance de Jean Muller » comme `with questions` (règle 8) ; sans personne, le libellé est le type de fait en français (« Naissance »). Aucun nouveau mot réservé. Ajout à la version 0.18 : `show` accepte une question (`show Q1`, cheminement de la recherche) ; aucun nouveau mot réservé. Changements de la version 0.18 : une conclusion reprend de sa preuve principale tout ce qu'elle n'écrit pas (règle 5 bis) : participants (mentions remplacées par les personnes de leur identification retenue), date, lieu normalisé de même libellé que le lieu écrit, attributs. `conclude retained proved supported by E1` suffit quand la preuve a le même type de fait que la question. Une clause écrite remplace toute sa catégorie. La syntaxe ne change pas : les clauses restent permises et aucun mot n'est réservé. Version 0.17 : les dates se saisissent aussi jour en premier, comme elles s'affichent : `31/05/1986` (JJ/MM/AAAA) et `05/1850` (MM/AAAA), en plus de la forme ISO (`1986-05-31`, `1850-05`, `1850`) qui reste acceptée ; jour et mois sur un ou deux chiffres (`5/3/1850`), année toujours sur quatre chiffres (`12/03/50` est refusé). Les deux formes valent partout où une date est permise (`on`, `until`, `between … and …`, avec qualificatif et calendrier : `on about 12/03/1850 (julian)`, `on 12/01/0002 (republican)`). `written` reste une chaîne libre. Aucun nouveau mot réservé. Version 0.16 : dans une preuve, `MENTION as LIEN of MENTION` dit qu'une mention est le père, la fille, l'époux… d'une autre mention de la même citation (règle 4 ter, `help relations`), en plus des rôles ; une preuve peut n'avoir que des liens. Liste fermée de 42 liens ; un lien répété dans une preuve est refusé. Les liens et certains rôles donnent le sexe de la mention ; deux sexes contraires pour une même mention sont refusés. `show E`, `show M` et `show P` affichent les liens, le sexe, la fratrie et les autres liens. Les liens ne sont pas encore permis dans les conclusions. Aucun nouveau mot réservé (`of` l'était déjà). Schéma version 5 : tables `relation_type` et `mention_relation`, colonnes `mention.sex` et `role.sex` ; une base existante est migrée automatiquement (le sexe des mentions est déduit de leurs rôles). Changements de la version 0.15 : les rôles forment une liste fermée par type de fait (règle 4 bis, `help roles`) ; un rôle non permis pour le type de fait d'une preuve ou de la question d'une conclusion est une erreur. Le rôle `"Baptized person"` est renommé `Baptized` (l'ancien libellé est un rôle inconnu) ; nouveaux rôles `Spouse`, `Declarant`, `Officiant`, `HusbandFather`, `HusbandMother`, `WifeFather`, `WifeMother`. Schéma version 4 : colonne `role.kinship` et table `fact_type_role`, remplies à chaque ouverture ; une base existante est migrée automatiquement. Version 0.14 : l'abréviation de `classification` devient `classif` (`classif derivative`) ; `class` n'est plus un mot-clé : saisi dans une source, c'est une erreur de syntaxe. Nouveau mot réservé : `classif`. Version 0.13 : le mot-clé `origin` d'une source est renommé `classification`, avec l'abréviation `class` (`classification original`, `class derivative`) ; la colonne `origin` de la table `source` devient `classification`, et une base existante est migrée automatiquement à l'ouverture. `origin` n'est plus un mot-clé : saisi dans une source, c'est une erreur de syntaxe. Nouveaux mots réservés : `classification`, `class`. Version 0.12 : `ref "…"` est l'abréviation de `reference "…"` dans une source. Nouveau mot réservé : `ref`. Version 0.11 : une source peut indiquer son dépôt, le lieu physique où elle est conservée, avec `repository "Archives départementales du Bas-Rhin"` ou son abréviation `repo "…"`. Nouveaux mots réservés : `repository`, `repo`. Version 0.10 : `person ... with questions Name, Birth, Death` crée la personne et une question par type de fait, liée à elle (`about`), en une seule instruction ; `with questions default` crée les questions par défaut, `with questions none` aucune ; `set default questions ...` règle la liste par défaut, gardée en base. Nouveaux mots réservés : `with`, `set`, `default`, `none`. Version 0.9 : `mentions` devient la seule façon de créer des mentions ; l'instruction `mention` (`@x = mention`, `M1 = mention`, mention sans nom) est retirée. Version 0.8 : `mentions @jean, @marie` crée plusieurs mentions en une ligne dans un bloc de citation. Ajouts à la version 0.7 : `list questions [of PERSONNE]` liste les questions, toutes ou celles liées à une personne ; `list evidences [of CITATION | SOURCE | PERSONNE]` liste les preuves. Version 0.7 : plus besoin d'inventer un code. L'application attribue le code de chaque objet créé et l'affiche dans le message de création ; une création de source, de citation ou de question terminée par `:` ouvre directement son bloc ; un nom local `@nom = ...` permet de désigner l'objet plus loin dans le script ou la session. Version 0.6 : analyseur Python écrit à la main (`dsl_syntax.py`, sans dépendance), type de lieu accepté sans guillemets (`type municipality`), section « Analyseur syntaxique ». Version 0.5 : plus de commentaires dans le DSL ; plus de gestion de transaction, chaque instruction validée est écrite immédiatement dans la base. Version 0.4 : requêtes de lecture (`list`, `show`). Version 0.3 : un bloc `from Q1:` regroupe les conclusions d'une question. Version 0.2 : les blocs `from` s'appliquent aussi aux sources (`from S1:`), avec des blocs imbriqués ; un code est unique dans toute la base.

## Principes

- Mots-clés en anglais, valeurs libres dans n'importe quelle langue.
- Dates saisies jour en premier (JJ/MM/AAAA, MM/AAAA) ou au format ISO (AAAA-MM-JJ, AAAA-MM), l'année seule (AAAA) valant pour les deux ; année toujours sur quatre chiffres.
- Sortie de `see` en français (titres, libellés, statuts, confiance, qualité, types de fait et rôles de base ; un type de fait ou un rôle ajouté par l'utilisateur reste tel que saisi). Dates jour en premier (JJ/MM/AAAA, MM/AAAA ou AAAA), qualificatif en français devant (`vers 1850`, `avant 03/1900`, `entre 05/1850 et 08/1850`), `(julien)` après une date julienne, année républicaine en chiffres romains (`12/01/an II`). Une preuve garde sa date telle qu'écrite (`written`) quand elle en a une. Les commandes `ls` suivent les mêmes choix.
- Pas de gestion de transaction : chaque instruction validée est écrite immédiatement dans la base. Une instruction est atomique (écrite en entier ou pas du tout), et un script s'arrête à la première erreur : les instructions précédentes restent appliquées. `undo` annule la dernière saisie entière (règle 12 bis).
- Dans l'affichage, une adresse web écrite dans un texte libre (justification `because`, `note`, transcription `text`, piste `check`, justification d'une identification, cellule d'une liste) devient un lien qui s'ouvre dans un nouvel onglet : `https://…`, `http://…` ou `www.…` ; la ponctuation qui termine la phrase reste hors du lien. Le texte est gardé tel quel dans la base.
- Pas de commentaires dans le DSL.
- Le mode interactif est prévu mais reporté.
- Première version : insertion, changements de statut (`retain`, `reject`, `propose`), liens entre conclusions et requêtes de lecture. La mise à jour et la suppression de données sont requises par le projet et restent à concevoir (voir « Points ouverts »).

## Lexique

- Les mots-clés sont insensibles à la casse et réservés.
- `CODE` : identifiant lisible attribué par l'application (`S1`, `E12`, `K3`) : une lettre, puis lettres, chiffres, `_` ou `-`. Les codes sont sensibles à la casse.
- `@nom` : nom local (`@fred`, `@acte_naissance`) donné à un objet au moment de sa création. Partout où la grammaire attend un `CODE` en référence, on peut écrire un nom local à la place.
- `NAME` : un identifiant ou une chaîne (`Child`, `"Given name"`). Sert aux types de faits, aux rôles et aux types d'attributs, qui sont des libellés des tables de référence.
- `STRING` : texte entre guillemets doubles, avec `\"` et `\\` comme échappements, sur une seule ligne ; ou texte entre triples guillemets `"""…"""`, sur une ou plusieurs lignes, sans échappement, qui garde ses retours à la ligne (transcriptions).
- `AGE` : un âge, en années (`60y`), mois (`10m`) et jours (`5d`), seuls ou combinés dans cet ordre, sans espace (`57y10m5d`, `1y6m`). Les lettres sont insensibles à la casse.
- Les virgules entre clauses sont facultatives.
- **Indentation.** Une instruction de premier niveau commence en colonne 0. Une ligne plus indentée continue l'instruction précédente, sauf si celle-ci se termine par `:` : les lignes plus indentées sont alors les éléments d'un bloc. Dans un bloc, tous les éléments ont la même indentation.

## Grammaire

```
script        = { top } ;
top           = coded | from_block | mention_block | action | query ;

(* grammar 0.32: VERB TYPE [CODE] [complements]; `new TYPE` creates *)
coded         = [ target "=" ] "new" ( repository | source | citation | place | person
                                     | question | conclusion | hypothesis
                                     | search | note )
              | [ target "=" ] confirm
              | [ target "=" ] "new" ( source | citation | question ) ":" { block_item } ;
                                                   (* creation that opens its block *)
target        = LOCAL_NAME | CODE ;                (* @fred, or an explicit code *)
action        = identify | status_change | link | set_default | undo
              | hypothesis_change | question_state | complete ;

(* source layer; the repository clause of a source is mandatory *)
repository    = ( "repository" | "repo" ) STRING { "address" STRING | "url" STRING } ;
source        = "source" STRING { "type" STRING | ( "classification" | "classif" ) CLASSIFICATION
                                | ( "reference" | "ref" ) STRING | "url" STRING
                                | ( "repository" | "repo" ) CODE } ;
citation      = "citation" "of" CODE { "locator" STRING | "text" STRING } ;
place         = "place" STRING { "type" NAME | "in" CODE
                               | "coords" NUMBER NUMBER } ;

(* blocks: indented, attached to one object, items depend on its kind *)
from_block    = "from" CODE ":" { block_item } ;
block_item    = [ target "=" ] "new" ( block_citation | block_conclusion | block_hypothesis
                                     | search | block_note )
              | mentions
              | mention_block
              | [ target "=" ] "new" block_citation ":" { block_item }
              | from_block ;                       (* from CODE: the code gives the type *)
block_citation = "citation" { "locator" STRING | "text" STRING } ;
block_conclusion = "conclusion" [ STATUS ] CONFIDENCE { co_clause } ;
block_hypothesis = "hypothesis" { hy_clause } ;
block_note    = "note" STRING [ "dated" day ] ;

(* evidence layer *)
mentions      = "mentions" declared { [ "," ] declared } ;  (* one mention per name *)
declared      = LOCAL_NAME [ "as" CODE [ STATUS ] CONFIDENCE [ STRING ] ] ;
                                     (* identified with an existing person; default: retained *)
mention_block = MENTION ":" evidence { evidence } ;  (* MENTION: CODE or LOCAL_NAME *)
evidence      = [ target "=" ] verb { QUALITY | KIND | ev_clause }
              | [ target "=" ] "is" NAME "of" CODE { QUALITY | KIND | "age" AGE | "note" STRING } ;
                                                   (* relationship: is father of @joseph *)
verb          = "born" | "baptized" | "died" | "buried"
              | "named" [ STRING STRING ]            (* first name then last name, both *)
              | "testified" | "judged"
              | "married" CODE [ "as" ( "Husband" | "Wife" ) ]
              | "announced" CODE [ "as" ( "Husband" | "Wife" ) ]  (* banns *)
              | "sued" CODE
              | "worked" "as" STRING                (* occupation *)
              | "lived" "at" STRING ;               (* residence: place as written *)
ev_clause     = CODE "as" NAME [ QUALITY ] [ KIND ] (* a role, or a link to the subject *)
              | CODE "as" NAME "of" CODE [ QUALITY ] [ KIND ]  (* a link between two mentions *)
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
undo          = "undo" | "redo" ;                  (* alone in its input *)
identify      = "identify" CODE "as" CODE [ STATUS ] CONFIDENCE [ STRING ] ;
question      = "question" NAME [ STRING ] { "about" CODE { "," CODE } | "on" date | "until" date } ;
conclusion    = "conclusion" "for" CODE [ STATUS ] CONFIDENCE { co_clause } ;
co_clause     = CODE "as" NAME                     (* a person and their role *)
              | CODE "as" NAME "of" CODE           (* a link between two persons *)
              | "on" date | "until" date
              | "at" CODE                          (* normalized place *)
              | attribute | "note" STRING
              | "supported" "by" CODE { "," CODE }
              | "refuted" "by" CODE { "," CODE }
              | "because" STRING ;

(* hypotheses: answers that no evidence supports *)
hypothesis    = "hypothesis" "for" CODE { hy_clause } ;  (* "because" mandatory *)
hy_clause     = CODE "as" NAME | CODE "as" NAME "of" CODE
              | "on" date | "until" date | "at" CODE
              | attribute | "note" STRING
              | "because" STRING ;
confirm       = "confirm" CODE [ STATUS ] CONFIDENCE { co_clause } ;
hypothesis_change = "abandon" CODE [ "refuted" "by" CODE { "," CODE } ]
                    [ "because" STRING ]
              | "reopen" CODE ;                     (* an hypothesis or a question *)

(* research log *)
search        = "search" "in" ( CODE | STRING ) { se_clause } ;  (* CODE: a source *)
complete      = "complete" CODE { se_clause } ;    (* result of a search to do *)
se_clause     = "for" CODE { "," CODE }            (* questions and hypotheses *)
              | "locator" STRING | "dated" day | "note" STRING
              | "found" [ CODE { "," CODE } ]      (* citations; one result at most *)
              | "nothing" | "pending" | "unavailable" ;
note          = "note" "for" CODE STRING [ "dated" day ] ;
question_state = "close" CODE [ "because" STRING ]
              | "suspend" CODE "because" STRING ;

(* revision *)
status_change = ( "retain" | "reject" | "propose" )
                CODE [ "as" CODE ] ;   (* a conclusion, or a mention "as" a person *)
link          = "link" CODE ( "replaces" | "derives" "from" ) CODE
                [ "because" STRING ] ;

(* queries: read-only *)
query         = ls | see ;
ls            = "ls" ( "repositories" | "sources" [ "of" CODE ] | "places" | "citations" [ "of" CODE ]
                       | "questions" [ "of" CODE ] | "evidences" [ "of" CODE ]
                       | "hypotheses" [ "of" CODE ]
                       | "searches" [ "of" CODE ] | "todo" [ "of" CODE ] ) ;
see           = "see" CODE ;   (* person, repository, source, citation, mention, evidence,
                                  question, hypothesis, search or note *)

(* shared *)
attribute     = ( "first" | "last" | "nickname" | "occupation" ) STRING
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

Dans la grammaire, chaque `CODE` en position de référence (après `of`, `from`, `as`, `about`, `at`, `by`, `in`, `see`…) accepte aussi un `LOCAL_NAME` (`@nom`).

## Règles sémantiques

1. **Codes.** L'application attribue le code de chaque objet créé : préfixe puis numéro libre suivant (`S` source, `C` citation, `M` mention, `E` preuve, `P` personne, `Q` question, `K` conclusion, `L` lieu, `H` hypothèse). Le code est affiché dans le message de création (`created mention M7 (@fred)`). On n'écrit donc pas de code à la création. Un code est unique dans toute la base, tous types confondus, ce qui permet à `from S1:` de reconnaître le type de l'objet par son seul code. La forme `CODE = ...` reste acceptée (import de données, par exemple) : le DSL refuse alors un code déjà pris.
2. **Désigner un objet qui vient d'être créé.** Deux moyens, sans connaître son code :
   - **Bloc ouvert à la création.** Une source, une citation ou une question dont la création se termine par `:` ouvre directement son bloc : `new source "Acte":` équivaut à créer la source puis écrire `from S4:` avec son code. Un bloc de citation peut s'ouvrir ainsi dans un bloc de source.
   - **Nom local.** `@fred = new person` donne le nom `@fred` à la personne créée, `mentions @fred` à la mention créée. Le nom désigne l'objet partout où un code est attendu (`@fred as Child`, `new person from @fred`, `from @acte:`, `see @p`). Il vit le temps du script ou de la session de la console, il n'est pas stocké en base : dans une autre session, on désigne l'objet par son code. Réutiliser un nom le fait désigner le nouvel objet. Un nom n'est lié que si l'instruction réussit.
   
   Pas de référence en avant : un code ou un nom doit être défini plus haut ou exister déjà.
3. **Blocs.** `from X:` rattache ses éléments à l'objet X, et les éléments permis dépendent du type de X :
   - source : des citations (`new citation` sans `of`) et des blocs `from` imbriqués ;
   - citation : des mentions et des blocs de mention (`@jean:`), qui contiennent les preuves (règle 4). `mentions @jean, @marie, @pierre` crée une mention par nom local, dans l'ordre, chacune étant une instruction (virgules facultatives, un nom ne peut pas être répété) ; chaque code attribué est affiché. C'est la seule façon de créer une mention, même seule (`mentions @jean`) : une mention a toujours un nom local, et les formes `@x = mention`, `M1 = mention` et `mention` sans nom sont refusées avec un message qui oriente vers `mentions` ;
   - question : des conclusions (`new conclusion` sans code de question) et des hypothèses (`new hypothesis`, règle 5 septies).

   La création terminée par `:` (règle 2) ouvre un bloc de même nature. Un bloc `from C:` imbriqué dans un bloc `from S:` doit viser une citation de la source S. Un bloc de citation peut aussi s'écrire seul, au premier niveau. La forme `new citation of S1` reste valable pour ajouter une citation à une source existante, hors bloc. De même, `new conclusion for Q1 ...` reste valable hors bloc, avec le code de la question en premier argument. Un bloc de question ne contient que des conclusions : c'est le moyen de grouper les conclusions concurrentes d'une même question.
4. **Preuve.** Une preuve s'écrit dans le bloc d'une mention, son **sujet** : `@peter:` dans le bloc de la citation de la mention (après `mentions`), ou `M7:` (ou `@peter:`) au premier niveau, la citation étant celle de la mention. Chaque ligne du bloc est une preuve et commence par un verbe, éventuellement précédé de `@nom =` ou `CODE =`. Le verbe donne le type de fait et le rôle du sujet :

   | verbe | type de fait | rôle du sujet |
   |---|---|---|
   | `born` | Birth | Child |
   | `baptized` | Baptism | Baptized |
   | `announced MENTION` | Banns | Husband, et MENTION Wife (futurs époux) ; `announced MENTION as Husband` : MENTION Husband, sujet Wife |
   | `married MENTION` | Marriage | Husband, et MENTION Wife ; `married MENTION as Husband` : MENTION Husband, sujet Wife |
   | `died` | Death | Deceased |
   | `buried` | Burial | Deceased |
   | `named`, `named "prénom" "nom"` | Name | Holder |
   | `worked as "…"` | Occupation | Holder, et l'attribut `occupation` |
   | `lived at "…"` | Residence | Holder, et le lieu tel qu'écrit |
   | `testified` | Judgment | Witness |
   | `sued MENTION` | Judgment | Plaintiff, et MENTION Defendant |
   | `judged` | Judgment | Judge |

   Les autres mentions du fait s'écrivent `MENTION as ROLE` (témoin, déclarant, officiant…), sur la ligne du verbe ou sur des lignes de continuation. Les liens de famille (`MENTION as LIEN`, vers le sujet, et `MENTION as LIEN of MENTION`) s'écrivent au même endroit mais créent chacun une preuve de relation (règle 4 ter). Une ligne `LIEN of MENTION` du bloc (`is father of @joseph`) est elle-même une preuve de relation dont le sujet est la mention du bloc. Le sujet (et la mention de `married`, `announced`, `sued`) ne prend pas d'autre rôle dans la même preuve ; répéter son rôle (`@jean as Husband age 25y`) est permis et sert à lui donner un âge. Chaque mention citée doit appartenir à la citation du bloc, et les mentions sont créées avec `mentions` : un bloc de mention ne crée pas sa mention. Un acte dont la personne principale n'est pas nommée (« un fils né à Hans ») reçoit quand même une mention pour elle, qui sert de sujet. Le mot `evidence` n'est plus un mot-clé ; un verbe hors d'un bloc de mention est refusé. La qualité et le type de preuve valent `undetermined` s'ils sont omis.
4 bis. **Rôles.** La liste des rôles est fermée (pas d'instruction pour en créer) et chaque type de fait a ses rôles permis, vérifiés dans les preuves (type de la preuve) et dans les conclusions (type de la question). Un rôle a aussi un sens, qui sert à la famille d'une personne (règle 15) :

   | Type de fait | Rôles permis | Sens |
   |---|---|---|
   | `Birth` | `Child`, `Witness`, `Declarant`, `Officiant` | `Child` principal |
   | `Baptism` | `Baptized`, `Witness`, `Officiant` | `Baptized` principal |
   | `Banns`, `Marriage` | `Husband`, `Wife`, `Witness`, `Officiant` | `Husband` et `Wife` forment un couple |
   | `Death`, `Burial` | `Deceased`, `Witness`, `Declarant`, `Officiant` | `Deceased` principal |
   | `Name`, `Occupation`, `Residence` | `Holder` | aucun |
   | `Judgment` | `Plaintiff`, `Defendant`, `Witness`, `Judge` | aucun |
   | `Relationship` | aucun : le lien est la preuve (règle 4 ter) | |

   `Witness`, `Declarant`, `Officiant` et `Holder` ne créent aucun lien familial. La liste est définie dans `roles.py` et écrite dans les tables `role` (colonne `kinship`) et `fact_type_role` à chaque ouverture de la base. `Husband` et `Wife` donnent aussi le sexe de la mention (colonne `role.sex`). Les rôles de parenté des versions précédentes (`Father`, `Mother`, `Spouse`, `HusbandFather`, `HusbandMother`, `WifeFather`, `WifeMother`, `Godfather`, `Godmother`) sont des liens depuis la version 0.27 ; sous un verbe, `@pierre as Father` est un lien vers le sujet, non un rôle.

4 ter. **Preuves de relation.** Un lien de famille écrit dans un document (« Pierre, père de Joseph ») est une preuve à part entière, de type de fait `Relationship` : son code E, sa qualité (`primary`/`secondary`) et sa nature (`direct`/`indirect`), ses conclusions. Son lien est la seule ligne de la table `mention_relation` qui porte son code : « la mention A est LIEN de la mention B ». Trois écritures :
   - dans le bloc de la mention A, une ligne `LIEN of MENTION` : `@pierre:` puis `@fj = is father of @joseph secondary direct` (avec `age` et `note` permis) ;
   - sous un verbe de fait, `MENTION as LIEN` : un lien vers le sujet du verbe (`@pierre as Father` sous `baptized` du bloc de Joseph ; `@anne as Widow` sous `died`) ;
   - sous un verbe de fait, `MENTION as LIEN of MENTION`, vers une autre mention (`@jean as Uncle of @joseph`).

   Sous un verbe, chaque lien crée sa propre preuve de relation, dans la même instruction que la preuve du fait ; elle prend la qualité et la nature de la preuve du fait, sauf si une qualité ou une nature suit le lien (`@anne as Wife secondary`). Un mot qui est un rôle permis pour le fait reste un rôle (`@jean as Husband` dans un mariage) ; sinon, s'il est un lien, c'est un lien. Une qualité après un rôle est refusée. Le message de création donne le code de chaque preuve de relation (« evidence E5 (M2 père de M1) »). Les deux mentions appartiennent à la citation et sont différentes. La liste des liens est fermée (`relations.py`, table `relation_type`, `help relations`) :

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

   Le lien est enregistré tel qu'écrit ; son inverse est calculé à l'affichage d'après sa nature (`parent` ↔ `child`, `spouse` ↔ `spouse`…), avec un libellé neutre quand le sexe n'est pas connu (« père ou mère de »). Le même lien deux fois sous un verbe est refusé ; répété dans une autre instruction, il est accepté. Un lien masculin (`Father`, `Son`, `Uncle`…) ou féminin (`Mother`, `Daughter`, `Widow`…) donne le sexe de la mention (colonne `mention.sex`), comme `Husband` et `Wife` ; une instruction qui donnerait à une mention un sexe contraire à celui déjà enregistré est refusée, avec la preuve qui l'a donné. Une preuve de relation se conclut sur une question de relation (règle 5 quater).
4 quater. **Âge d'une mention.** `age ÂGE` dans une preuve donne l'âge que le document attribue à une mention, au moment du fait : il vaut pour la dernière mention nommée, c'est-à-dire le sujet juste après le verbe (ou la mention de `married` et `sued`), puis la mention de la dernière clause `MENTION as ROLE` ou `MENTION as LIEN of MENTION` écrite avant lui (`@jean: died age 60y` puis `@marie as Widow age 55y`). Un deuxième âge pour la même mention dans la preuve est refusé. L'âge est gardé tel qu'écrit (table `mention_age` : années, mois, jours, chacun vide s'il n'est pas donné) et affiché en français (« 60 ans », « 57 ans 10 mois 5 jours ») à côté de la mention dans `see E`, `see M` et `see C`. **Naissance calculée.** Quand la mention a sa personne (identification retenue : `new person from M`, `identify … retained`, `retain M as P`, ou une preuve écrite après l'identification), chaque âge de la mention crée une conclusion sur la question Naissance de la personne (la première liée à la personne ; créée si elle n'en a pas), **même si la question a déjà des conclusions** (décision de Frédéric) : statut `proposed`, confiance `possible`, preuve principale la preuve de l'âge, la personne comme `Child`. La date est l'intervalle exact déduit de la date de la preuve moins l'âge, compté en unités entières : 60 ans le 31/05/1986 donne `between 01/06/1925 and 31/05/1926` ; `57y10m5d` donne un jour exact (26/07/1928) ; une preuve datée de l'année seule donne un intervalle plus large. La date s'affiche sous une forme courte, « vers 1926 » (année, MM/AAAA ou JJ/MM/AAAA selon la dernière unité de l'âge), gardée dans `genealogical_date.original_text` de la conclusion ; l'intervalle est dans la justification (« calculée d'après E2 (décès : 31/05/1986, défunt à 60 ans) : naissance entre le 01/06/1925 et le 31/05/1926 »). Une naissance déjà calculée (même question, même preuve principale, même intervalle) ne l'est pas deux fois. Une preuve sans date précise ne donne rien (⚠ dans le message). Les participants de ces conclusions ne sont pas complétés (règle 5 ter). Chaque conclusion créée est signalée sous l'instruction (« conclu K1 · Naissance de Jean Muller : vers 1926, proposée, possible ; … »).
5. **Conclusion.** `supported by` est obligatoire et la première preuve listée devient la preuve principale. La confiance est obligatoire, le statut vaut `proposed` s'il est omis.
5 bis. **Reprise depuis la preuve principale.** Ce que la conclusion n'écrit pas est repris de sa preuve principale à la création, par catégorie :

   | Catégorie | Clauses qui la remplacent | Reprise (même type de fait que la question) |
   |---|---|---|
   | participants | `PERSONNE as ROLE` | chaque mention à rôle devient la personne de son identification retenue, avec le même rôle |
   | date | `on`, `until` | `on` et `until` de la preuve, qualificatif et calendrier compris ; `written` n'est pas repris |
   | lieu | `at LIEU` | le lieu normalisé dont le libellé est celui du lieu écrit (`at "Ittenheim"`), casse ignorée, s'il y en a un seul |
   | attributs | `first`, `last`, `nickname`, `occupation`, `attribute` | les attributs de la preuve, dans le même ordre |

   - **Par catégorie.** Une seule clause d'une catégorie suffit à ne rien reprendre de cette catégorie : `new conclusion proposed probable on about 11/1778 supported by E2` reprend les participants et le lieu, pas la date. `note`, `because` et `refuted by` ne sont jamais repris.
   - **Copie.** Les valeurs sont copiées dans la conclusion, comme si elles avaient été écrites ; une modification ultérieure de la preuve ou d'une identification ne change pas la conclusion.
   - **Type de fait différent** (naissance conclue d'un baptême, décès d'une inhumation) : seuls les participants sont repris. Un rôle permis pour le type de la question garde son nom s'il est principal (`Deceased`, `Holder`), sinon il devient le rôle de même sens (`Baptized` → `Child`) ; un rôle sans équivalent (témoin, officiant, déclarant) est laissé de côté. Date, lieu et attributs ne sont pas repris : on les écrit.
   - **Pas de devinette.** Une mention principale (`Child`, `Baptized`, `Deceased`, `Husband`, `Wife`, `Holder`) sans identification retenue refuse l'instruction. Une autre mention sans identification retenue, ou un lieu écrit sans lieu normalisé unique de même libellé, est laissé de côté.
   - **Message.** Le message de création dit ce qui a été repris (`repris de E1 : Jean Specht (P1, baptisé), Michel Specht (P2, père) ; 12/03/1755 ; Ittenheim (L1)`) et, sur une ligne par élément, ce qui ne l'a pas été et pourquoi.
5 ter. **Complément des conclusions déjà faites.** Une mention laissée de côté faute d'identification retenue (règle 5 bis) rejoint la conclusion dès qu'elle reçoit sa personne : `new person … from M2`, `identify M2 as P2 retained …` ou `retain M2 as P2` ajoutent P2 aux conclusions dont la preuve principale cite M2, avec le rôle que la reprise lui aurait donné (même rôle, ou rôle de même sens pour un autre type de fait), et concluent les preuves de relation de M2 (règle 5 quater). Rien n'est ajouté :
   - à une conclusion écartée (`rejected`), laissée telle quelle et non citée dans le message ;
   - à une conclusion dont les participants ont été écrits dans `new conclusion` (colonne `conclusion.participants_written`) : la clause écrite remplace la catégorie ;
   - quand le rôle, s'il a un sens familial (principal, époux, épouse), est déjà tenu par une autre personne ; les autres rôles (témoin…) peuvent être tenus par plusieurs ;
   - quand la personne participe déjà à la conclusion.

   Le message de création (ou d'identification) dit, sur une ligne par conclusion, ce qui a été complété (`complété K1 · Baptême de Jean Muller : Nicolas Muller (P2, père), d'après E3`) et ce qui ne l'a pas été, et pourquoi.
5 quater. **Conclusions de relation.** Un lien entre personnes se conclut sur une question de type `Relationship`, et seulement là : `PERSONNE as LIEN of PERSONNE` dans la conclusion d'un fait est refusé. La conclusion porte le lien dans la table `conclusion_relation` (« P1 est LIEN de P3 »).
   - **Questions.** Le père et la mère d'une personne ont une réponse chacun : leur question porte sur l'enfant seul (« Père de Joseph Specht », colonne `question.id_relation_type` = `Father`), quelle que soit l'écriture du lien (`Daughter of` un homme demande le père). Tout autre lien peut avoir plusieurs réponses (frères, conjoints, parrains) : sa question porte sur les deux personnes (« Jean Specht, oncle de Joseph Specht »), et un lien de même nature ou de nature inverse (`Uncle`, `Nephew`) y répond. Une question de relation peut aussi s'écrire : `new question Relationship "Père de Joseph" about P3`.
   - **Écrits** : `new conclusion for Q12 retained proved P1 as Father of P3 supported by E4, E9`. Une personne liée à elle-même, un lien inconnu ou répété sont refusés ; les liens écrits ne sont jamais complétés (colonne `conclusion.relations_written`).
   - **Repris** : sans lien écrit, la conclusion reprend le lien de sa preuve de relation principale entre les personnes de leurs identifications retenues ; si une mention n'en a pas, le lien est signalé et complété quand elle reçoit sa personne (règle 5 ter). Deux mentions identifiées à la même personne ne donnent rien (signalé).
   - **Automatiques** : dès que les deux mentions d'une preuve de relation ont leur personne (preuve écrite après les identifications, `new person from M`, `identify … retained`, `retain M as P`), la preuve conclut son lien : sur la question du lien (créée si besoin), la conclusion non écartée qui relie déjà les deux mêmes personnes reçoit la preuve comme soutien ; sinon une conclusion est créée, `proposed`, `probable`, avec la preuve comme preuve principale. Le message le dit (« conclu K5 · Père de Marie Specht : Pierre Specht (P2) père de Marie Specht (P4), proposée, probable, d'après E8 » ; « E20 ajoutée aux preuves de K5 »).
   - **Affichage** : la chronologie de `see P` prend les liens des conclusions de relation non écartées et des preuves de relation : le lien affiche le code de la conclusion, ou « preuve seule » avec les codes E. Les questions de relation figurent dans la section Questions de `see P` de la personne sur laquelle elles portent.
   - **Migration** (schéma 8 → 9) : chaque rôle de parenté et chaque lien d'une preuve de fait devient une preuve de relation de même citation, qualité et nature (un rôle vise la mention principale du fait, ou l'époux, l'épouse pour leurs parents ; `Spouse` devient `Husband` ou `Wife` selon le sexe connu) ; chaque rôle de parenté et chaque lien d'une conclusion de fait devient une conclusion de relation de même statut, confiance et justification, sur la question du lien, avec pour preuve principale la preuve de relation correspondante. Une conclusion retenue qui dirait le même lien qu'une autre déjà retenue y est fusionnée. `Relationship` rejoint les questions par défaut.
5 sexies. **Conclusions automatiques des preuves d'une mention.** Quand une mention reçoit sa personne (identification retenue : `new person from M`, `identify M as P retained …`, `retain M as P`, ou une preuve écrite dans le bloc de la mention après l'identification), chaque preuve de fait où la mention tient le rôle principal (enfant, baptisé, défunt, époux, épouse, titulaire : `born`, `baptized`, `died`, `buried`, `married`, `named`, `worked as`, `lived at`) crée une conclusion (décision de Frédéric, 2026-12-08) :
   - sur la question de même type de fait déjà liée à la personne ; parmi elles, une question bornée dans le temps (règle 8 bis) prend la preuve quand sa borne contient la date de la preuve (la plus étroite d'abord), la question sans borne prend les autres ; pour la profession et la résidence (`Occupation`, `Residence`), une preuve datée qu'aucune borne ne contient crée la question de son année (« Profession de Jean Muller en 1785 », message `question Q6 créée : « … », d'après la date de E3`) ; sinon aucune question n'est créée ; une question liée à d'autres personnes ne convient que si elles sont toutes des personnes de la preuve (un mariage avec un autre conjoint ne convient pas), et la question liée au plus de personnes passe en premier (« Mariage de Jean et Catherine » avant « Mariage de Jean »), puis l'ordre des codes ;
   - statut `proposed`, confiance `possible`, preuve principale la preuve, et tout ce que `new conclusion` en reprendrait (règle 5 bis) ; une autre mention principale non identifiée est laissée de côté et complétée plus tard (règle 5 ter) ;
   - rien n'est fait quand la preuve appuie ou contredit déjà une conclusion de ce type de fait où la personne participe (après le complément de la règle 5 ter), ni pour les témoins, déclarants, parties d'un jugement… ;
   - une ligne par conclusion sous l'instruction (`conclu K3 · Profession de Johann d'après E3, proposée, possible : Johann (P1, titulaire) ; profession « Gastgeber »`).

   **Remplacement.** Un `new conclusion` sur la même question dont `supported by` cite la preuve d'une conclusion automatique restée telle quelle (proposée, possible, sans justification ni note, une seule preuve, aucun lien entre conclusions, participants et liens non écrits) la remplace : la conclusion automatique est supprimée, et la conclusion écrite prend son code quand c'est sa preuve principale (`remplace la conclusion automatique K3 d'après E3`). Une conclusion automatique retenue, écartée ou modifiée reste. La naissance calculée d'après un âge (règle 4 quater) n'est jamais remplacée.
5 septies. **Hypothèses de recherche** (grammaire 0.30, décisions de Frédéric du 2026-12-08). Une hypothèse (code `H…`, table `hypothesis`) est une réponse envisagée à une question qu'**aucune preuve ne soutient**. Ce n'est pas une conclusion : une conclusion exige une preuve, une hypothèse exige un raisonnement.
   - **Création** : `new hypothesis` dans le bloc d'une question, ou `new hypothesis for QUESTION …` hors bloc. Clauses de `new conclusion` : participants, lien (question `Relationship` seulement), `on`, `until`, `at LIEU`, attributs, `note` ; `because` est obligatoire ; où chercher est une démarche à faire (`new search in … for H1`, règle 5 octies ; la clause `check` de la version 0.30 est retirée). Un statut, une confiance, `supported by` ou `refuted by` sont des erreurs de syntaxe. Sans participant écrit, les personnes de la question prennent son rôle principal (enfant, baptisé, défunt, titulaire ; pour un mariage, époux ou épouse selon le sexe connu). Rien n'est repris d'une preuve. Message : `hypothèse · Q3 Décès de Jean Specht : entre 1796 et 1811, Ittenheim — sans preuve`.
   - **Cycle** : ouverte (`open`), confirmée (`confirmed`) ou abandonnée (`abandoned`), sans confiance. `confirm H1 [STATUT] CONFIANCE [clauses] supported by E…` crée une conclusion sur la question de l'hypothèse, exactement comme `new conclusion` (reprise depuis la preuve principale, règle 5 bis : la preuve fait foi, pas l'hypothèse), dans la même instruction que le passage de l'hypothèse à « confirmée » (colonne `id_conclusion`) ; le message dit « confirme l'hypothèse H1 » et l'écart entre ce que disait l'hypothèse et ce que dit la conclusion. `abandon H1 [refuted by E…] [because "…"]` l'abandonne, avec les preuves qui la réfutent (table `hypothesis_evidence`). `reopen H1` rouvre une hypothèse abandonnée ; une hypothèse confirmée ne se rouvre pas, on agit sur sa conclusion. Rien n'est automatique : aucune preuve ne confirme ni ne réfute une hypothèse d'elle-même.
   - **Affichage** : seulement dans la section Questions de `see P` (lignes hachurées sous les conclusions de la question, code en pointillés, italique, couleur propre, étiquette « hypothèse » à la place de l'icône statut et confiance, colonne preuves « aucune preuve » et « à chercher », ou « devenue K7 », ou « réfutée par »), dans `see Q` (sous les conclusions, après « Hypothèses · sans preuve ») et dans `ls hypotheses`. Jamais dans le titre, la frise, la chronologie, la famille, `see E` ni les messages de reprise. Une hypothèse qui donne à la personne son rôle principal fait entrer sa question dans `see P` et `ls questions of P`. `see H1` montre le cheminement de sa question.
5 octies. **Journal de recherches** (grammaire 0.31, propositions retenues par Frédéric le 2026-12-09, maquette B).
   - **Démarche** (code `R…`, table `research`) : `new search in SOURCE|"texte"` dans le bloc d'une question (qui est sous-entendue) ou hors bloc avec `for QUESTION|HYPOTHÈSE {, …}` (obligatoire hors bloc ; une hypothèse amène sa question). La source est un code `S…` (une source peut n'avoir aucune citation : son dépôt et sa cote servent à `ls todo`), ou un texte libre pour ce qui n'est pas une source. `locator "…"` : la partie examinée. Résultat, au plus un : `found [C…]` (les citations obtenues, de la même source), `nothing` (néant), `pending` (en attente : demande envoyée), `unavailable` (lacune : registre manquant, détruit, illisible). Sans résultat, la démarche est **à faire** et n'a pas de date (`dated` y est une erreur de syntaxe) ; avec un résultat, `dated JJ/MM/AAAA` (jour complet) donne le jour de la démarche, par défaut aujourd'hui.
   - **Compléter** : `complete R5 [dated …] RÉSULTAT [locator …] [note …] [for …]` donne le résultat d'une démarche à faire ou en attente ; une démarche faite ne change plus (erreur : écrire une nouvelle démarche).
   - **Note** (code `N…`, table `research_note`) : `new note for QUESTION "…" [dated …]`, ou `new note "…"` dans le bloc d'une question.
   - **État d'une question** : en cours ; résolue, d'elle-même quand une conclusion est retenue et que rien ne reste ouvert (aucune hypothèse ouverte, aucune démarche à faire ou en attente), ou par `close QUESTION [because "synthèse"]`, qui demande une conclusion retenue ; en sommeil par `suspend QUESTION because "…"`. `reopen QUESTION` efface l'état écrit.
   - **Réfutation** : `abandon H… refuted by E…|R…` ; une démarche n'y est permise que si son résultat est `nothing`. Une démarche ne soutient jamais rien.
   - **Événements** : la création d'une question, chaque conclusion créée ou changée de statut (proposée, retenue, écartée), chaque hypothèse ouverte, confirmée, abandonnée ou rouverte, chaque question résolue, mise en sommeil ou rouverte est datée dans `research_event`, quelle que soit l'instruction (y compris les conclusions automatiques). `undo` et `redo` les défont et refont avec le reste, sans en écrire de nouveaux.
   - **Affichage** : dans la section Questions de `see P`, l'état sous le libellé de la question (« en cours » avec « 2 à faire · 1 en attente », « résolue », « en sommeil ») et une ligne « ▸ Journal » qui termine la question, dépliée quand la question est en cours et a des démarches à faire : les démarches à faire, puis les entrées datées de la plus récente à la plus ancienne (démarches faites ou en attente, notes, événements). `see Q` montre l'état et le journal ; `see S` les démarches faites dans la source ; `see R` et `see N` la question de la démarche ou de la note. `ls todo [of PERSONNE|QUESTION|SOURCE]` : démarches à faire et en attente, groupées par dépôt ; `ls searches [of …]` : toutes, à faire d'abord puis les plus récentes. `ls hypotheses` remplace la colonne « à chercher » par « à faire » (les démarches de l'hypothèse).
6. **`at`.** Dans une preuve, `at "texte"` est le lieu tel qu'écrit. Dans une conclusion, `at CODE` désigne un lieu normalisé défini par `new place`.
7. **Dates.** `on` donne le début et `until` la fin, chacun au plus une fois. `written` n'est permis que dans une preuve : il stocke la date telle qu'écrite dans le document. L'analyse calcule la fourchette en jours juliens. Pour `about`, `before`, `after` et `between`, les champs année, mois et jour gardent la première date saisie et la fourchette porte l'intervalle. Une date s'écrit jour en premier (`31/05/1986`, `05/1850`) ou en ISO (`1986-05-31`, `1850-05`) ; l'année seule (`1850`) vaut pour les deux, et l'année a toujours quatre chiffres. Calendrier républicain : `12/01/0002 (republican)` ou `0002-01-12 (republican)` pour le 12 vendémiaire an II ; le mois 13 désigne les jours complémentaires.
8. **`new person ... from M`** crée la personne et une identification retenue pour la mention. `identify` ajoute ou modifie une identification, avec le statut `proposed` par défaut. Une mention peut être identifiée à une personne existante dès sa déclaration : `mentions @jean as P1 proved` équivaut à `mentions @jean` puis `identify @jean as P1 retained proved`. Le statut y vaut `retained` par défaut (`as P1 proposed possible` pour une simple piste), la confiance est obligatoire, la justification facultative. La mention et son identification forment une seule instruction : si la personne n'existe pas, la mention n'est pas créée. Les preuves écrites ensuite dans le bloc de la mention sont conclues comme après une identification (règle 5 sexies).

   **Questions par défaut.** Toute création de personne (`new person`, `new person from M`, carte « Personnes liées » de la console) crée en plus, dans la même instruction atomique, une question liée à la personne (`about`) pour chaque type de fait par défaut (réglés par `set default questions`). Les questions sont créées dans l'ordre de tri des questions d'une personne (`Name`, `Birth`, `Baptism`, `Banns`, `Marriage`, `Death`, `Burial`, puis les autres). Libellé généré : type de fait en français, puis le nom tel qu'écrit dans la mention identifiée (preuve `Name`, rôle `Holder`), à défaut le code de la personne : « Naissance de Jean Muller », « Nom d'Anne Roth », « Décès de P3 ». Si la personne reçoit un nom local, chaque question reçoit ce nom suivi de `_` et du type en minuscules (`@jean_name`, `@jean_birth`), utilisable aussitôt (`from @jean_birth:`). Le message de création affiche chaque code, avec son nom et son libellé. Il n'y a plus de clause pour choisir les questions à la création (grammaire 0.21 : `with questions` est retiré, c'est une erreur de syntaxe) : une autre question s'ajoute ensuite avec `new question TYPE about P3`. Avec `set default questions none`, aucune question n'est créée.

8 bis. **Questions bornées dans le temps** (grammaire 0.37). Une question précise n'a qu'une réponse (GPS) : la profession, la résidence ou le nom d'une personne qui changent au cours de sa vie se cherchent sur plusieurs questions de même type, chacune bornée par `on DATE` (une date, `about`, `before`, `after`, `between … and …`) et/ou `until DATE`, comme les dates d'une conclusion. Le libellé généré se termine par la borne : « en 1785 », « le 12/03/1785 », « vers 1785 », « après 1918 », « entre 1918 et 1945 », « de 1918 à 1945 », « jusqu'en 1945 ». Les questions d'une même personne et d'un même type forment un **groupe**, calculé (rien n'est stocké) ; la question sans borne est la **principale** (pour le nom : celle qui donne le titre de `see P`, les noms retenus des questions bornées s'affichent dessous, « puis Jean Müller après 1918 »). Une seule conclusion retenue par question, toujours. Quand une question bornée est créée, elle prend aux autres questions de son groupe (sans borne, ou de borne plus large) les conclusions automatiques restées telles quelles (règle 5 sexies) dont la date tombe dans sa borne (`déplacé K6 de Q1 vers Q9, d'après sa date`). Affichage : dans `see P`, les questions d'un même type (au moins deux, hors relations) se suivent sous un titre pliable « Profession (3) » qui résume leurs réponses retenues dans l'ordre des bornes, les réponses égales successives fusionnées (« cultivateur 1785–1790 · aubergiste 1802 ») ; chaque question y donne sa borne (ou « principale ») ; la chronologie place la réponse de chaque question bornée. `see Q` donne la période et les autres questions du groupe ; `ls questions of P` trie chaque groupe (principale, puis par borne) et ajoute une colonne « période » dès qu'une question est bornée.

   **`new question TYPE ["libellé"] [about P…] [on DATE] [until DATE]`** : le libellé est facultatif. Omis, il est généré comme pour les questions par défaut d'une personne : type de fait en français, puis le nom de chaque personne de `about` (nom écrit dans sa mention identifiée, à défaut son code), reliés par « , » et « et » : « Naissance de Jean Muller », « Mariage de Jean Muller et Anne Roth ». Sans `about`, le libellé est le type de fait seul (« Naissance »). Le libellé généré est stocké (il ne suit pas un changement de nom ultérieur) et affiché dans le message de création.

   **`set default questions Name, Birth, Death`** remplace la liste des types par défaut ; `set default questions none` la vide. Le réglage est gardé dans la base (colonne `fact_type.default_question`), donc commun à toutes les sessions. Valeur initiale : `Name`, `Birth`, `Death`, `Relationship`. Le type `Relationship` donne deux questions, « Père de … » et « Mère de … » (noms locaux `@jean_father`, `@jean_mother`).
9. **Changements de statut.** `retain K4` échoue si une autre conclusion de la même question est déjà retenue : il faut d'abord `reject` l'ancienne. `retain M2 as P1` agit sur une identification.
10. **Liens.** `link K4 replaces K1` : la conclusion K4 remplace K1, et les deux doivent répondre à la même question. `derives from` n'a pas cette contrainte.
11. **Attributs.** Leur rang est celui de l'ordre d'apparition dans l'instruction. `first`, `last`, `nickname` et `occupation` sont des raccourcis vers les types d'attributs de même nom ; `attribute NAME STRING` couvre les types ajoutés plus tard. `named "Frédéric" "Specht"` équivaut à `named first "Frédéric" last "Specht"` : les deux textes suivent directement le verbe, le prénom d'abord, aucun n'est vide, et `first` ou `last` ne peut pas s'y ajouter. Pour un prénom ou un nom seul, le mot-clé est obligatoire (`named last "Specht"`). Les conclusions et les hypothèses n'ont que `first` et `last`.
12. **Exécution et erreurs.** Il n'y a pas de transaction visible ; le retour en arrière se fait par saisie entière avec `undo` (règle 12 bis). Chaque instruction est validée (syntaxe, codes, règles de gestion) puis écrite immédiatement dans la base. Une instruction est atomique : en interne, elle s'exécute dans une transaction courte, ce qui permet de vérifier la règle « au moins une preuve soutient chaque conclusion », puisque `new conclusion` écrit la conclusion et ses liens `supported by` ensemble. Un bloc `from` n'écrit rien en lui-même : chacun de ses éléments est une instruction. À la première erreur, signalée avec son numéro de ligne, le script s'arrête : les instructions déjà appliquées restent en place et l'instruction fautive n'écrit rien.
12 bis. **`undo` et `redo`.** Chaque saisie de la console qui modifie la base (une ligne, un bloc, un fichier `.load`) forme un *lot* : toutes les lignes insérées, modifiées ou supprimées, y compris par les créations automatiques, sont notées dans le journal de la base (tables `change_set`, `change_log`) avec leurs valeurs avant et après. Une saisie qui n'écrit rien (`see`, `ls`, erreur avant toute écriture) ne crée pas de lot ; `pin`, `help` et les commandes en point ne passent pas par le DSL. `undo` défait le dernier lot non annulé, en une transaction : la base revient exactement à l'état d'avant la saisie. `undo` répété remonte les lots un à un, sans limite. `redo` refait le dernier lot annulé ; une nouvelle saisie qui modifie la base efface les lots annulés, qui ne peuvent plus être refaits. Le journal est dans la base : il survit au redémarrage du serveur ; il est vidé quand l'ouverture fait monter la version du schéma. Les codes générés suivent le plus grand code existant : un code annulé est donc réattribué au prochain objet du même type. Les noms locaux (`@nom`) des objets annulés sont oubliés. Résultat (console web) : « Annulé » ou « Refait », la date et l'heure de la saisie, son texte coloré, puis les codes supprimés (barrés), rétablis ou recréés, et modifiés ; « Rien à annuler. » ou « Rien à refaire. » sinon. La carte de la saisie annulée est grisée, et chaque code supprimé est barré dans la conversation et les épingles ; `redo` les rétablit. `undo` et `redo` s'écrivent seuls dans leur saisie, sinon c'est une erreur de syntaxe.
13. **Requêtes.** Elles sont en lecture seule et peuvent figurer dans un script : elles voient l'état courant de la base, donc toutes les instructions déjà exécutées. Le résultat est structuré (lignes, ou arbre pour `see`) : la console web le reçoit en JSON et le dessine. Les lignes sont dans l'ordre de création.
14. **`ls`.** `ls repositories`, `ls sources` et `ls places` donnent tous les objets du type. `ls sources of D1` se limite aux sources d'un dépôt. `ls citations` donne toutes les citations, et `ls citations of S1` celles d'une source : le code doit être celui d'une source. Le résultat est en français, comme celui de `see` : titres (`Sources`, `Lieux`, `Citations de S1`, `Questions de P1`, `Preuves de C1`…), colonnes et valeurs (types de fait, rôles, qualité, nature, classification, qualificatifs de date) ; les textes libres restent tels que saisis. Colonnes : dépôts : `code`, `nom`, `adresse`, `url`, `sources` (leur nombre) ; sources : `code`, `titre`, `type`, `classification`, `dépôt` ; lieux : `code`, `libellé`, `type`, `dans` (lieu parent) ; citations : `code`, `new source`, `référence`, `texte`. `ls questions` donne toutes les questions, et `ls questions of P1` celles liées à une personne (le code doit être celui d'une personne) : les questions qui la concernent (`about`) et celles dont une conclusion lui donne un rôle qui fait du fait le sien (`Child`, `Baptized`, `Deceased`, `Husband`, `Wife`, `Holder`) ; une question où elle n'est que témoin (`Witness`) n'y figure pas ; une question de relation y figure pour la personne sur laquelle elle porte (« Père de … » pour l'enfant), le lien restant visible dans la chronologie ; soit la même définition et le même ordre que la section Questions de `see` (par type de fait : `Name`, `Birth`, `Baptism`, `Banns`, `Marriage`, `Death`, `Burial`, puis les autres ; à type égal, ordre de création). `ls questions` sans `of` garde l'ordre de création. Colonnes des questions : `code`, `type` (type de fait), `libellé`, `conclusions` (nombre), `retenue` (conclusion retenue, vide sinon). `ls evidences` donne toutes les preuves ; `ls evidences of C1`, `of S1` ou `of P1` les limite à une citation, à une source ou à une personne (le code doit être l'un de ces trois). Les preuves d'une personne sont celles où figure une mention identifiée à cette personne, sauf identification écartée (`rejected`) ; une colonne `rôle` donne alors son rôle. Colonnes des preuves : `code`, `type` (type de fait), `qualité`, `nature` (type de preuve), `date` (JJ/MM/AAAA, « jusqu'à » pour la date de fin), `lieu` (tel qu'écrit), `new citation`.
15. **`see`.** Fiche d'un objet. `see` accepte le code d'une personne, d'une source, d'une citation, d'une mention, d'une preuve ou d'une question (fiche d'une question : cheminement de la recherche en colonnes, question → conclusions concurrentes, la retenue d'abord → preuves qui les soutiennent ou les réfutent → citations et sources → mentions et personnes identifiées, avec les liens `replaces` et `derives from` entre conclusions, y compris vers une autre question ; fiche d'une mention : nom écrit, nom local, citation et source, preuves avec son rôle, identifications ; fiche d'une preuve : type de fait, date, lieu, qualité, nature, valeurs, source et citation, mentions avec leur rôle et leurs personnes, transcription, conclusions soutenues ou réfutées) ; les autres types répondent par une erreur « not yet supported ». La fiche est en français, avec les correspondances suivantes pour les valeurs saisies en anglais : statuts `retained`/`proposed`/`rejected` → retenue, proposée, écartée ; confiance `proved`/`probable`/`possible`/`improbable` → prouvée, probable, possible, improbable ; qualité `primary`/`secondary`/`undetermined` → primaire, secondaire, indéterminée ; type de preuve `direct`/`indirect` → directe, indirecte ; classification `original`/`derivative`/`authored` → originale, dérivée, rédigée ; liens `replaces`/`derives from` → remplace, découle de ; types de fait et rôles de base traduits (Birth → Naissance, Child → enfant…). Les dates sont affichées jour en premier, avec les qualificatifs en français (vers, avant, après, entre … et …).

    **`find` (console web)** : `find MOTS` est une commande de la console, hors de la grammaire : pendant la frappe, le menu de la complétion propose, groupés par type (Personnes, Mentions, Dépôts, Sources, Citations, au plus 20 par groupe), les objets qui contiennent tous les mots tapés, dans n'importe quel ordre, sans tenir compte des majuscules ni des accents. Une personne est cherchée par ses noms (noms conclus : conclusions non écartées des questions `Name` ; noms écrits dans les mentions identifiées à elle, identification non écartée) et affichée avec son code, son nom, sa naissance, son décès et les autres graphies trouvées, une mention par le nom écrit, une source par son titre, sa référence et son dépôt, une citation par sa référence et sa transcription. Choisir un résultat ouvre sa fiche (`see P1`, `see M3`, `see S2`, `see C4`). Envoyée telle quelle, `find` dit seulement combien de résultats il y a. Nouveau mot réservé : `find`. `see` n'accepte qu'un code (ou un nom local `@nom`) : pour trouver une personne par son nom, c'est `find`.

    **Codes cherchés par leur nom (console web)** : partout où la grammaire attend un code (`at LIEU`, `in LIEU_PARENT`, `about PERSONNE`, `supported by PREUVE`, `for QUESTION`, `from CODE:`, `identify M`, `retain M1 as PERSONNE`, `link K1 replaces K`, participant `CODE as ROLE`, lien `as LIEN of CODE`, `ls citations of SOURCE`…), on peut taper des mots au lieu du code, avec ou sans guillemets (`at stras`, `supported by naissance jean`). Pendant la frappe, le menu de la complétion propose (au plus 20 par type) les objets du type attendu qui contiennent tous les mots tapés, dans n'importe quel ordre, sans tenir compte des majuscules ni des accents, groupés par type quand plusieurs types sont permis (`from` : sources, citations, questions). Champs cherchés : personne, ses noms (comme `find`) ; mention, son nom écrit ; dépôt, nom, adresse ; source, titre, référence, dépôt ; citation, référence, transcription ; lieu, son libellé et ceux des lieux qui le contiennent (`at ittenheim bas-rhin`), les lieux trouvés par leur propre libellé d'abord ; question, son libellé et son type de fait ; conclusion et hypothèse, le libellé de leur question, leur justification, leur note (et le lieu, les valeurs d'une conclusion) ; preuve, son type de fait en anglais ou en français, les noms écrits de ses mentions, son lieu écrit, ses valeurs, sa note, la référence de sa citation et le titre de sa source ; démarche, sa source, son objet, la partie examinée, sa note ; note, son texte. Dans un bloc `from C1:`, seules les mentions de cette citation sont proposées ; dans une conclusion ou une hypothèse, `as LIEN of` attend une personne. Choisir un objet remplace les mots tapés par son code : l'instruction envoyée contient toujours un code, la grammaire ne change pas. Un début de code (`P`, `P1`), un nom local `@nom` ou un mot-clé valide à cet endroit gardent la complétion habituelle, qui affiche aussi le nom des personnes, mentions, sources, citations, lieux et questions. `see` n'accepte qu'un code : la recherche d'une fiche se fait par `find`.

    **`see P1`** : dossier complet d'une personne. Le dossier a pour titre le code de la personne suivi de son nom retenu (à défaut, le premier nom conclu). Il n'a pas de section propre aux noms : les noms apparaissent avec les autres questions, sous les questions de type `Name`. Le titre porte une icône du sexe (♂ bleu, ♀ rose, « ♂?♀ » si les mentions se contredisent, rien s'il est inconnu). Sur la même ligne que le nom : la naissance (`°`, à défaut le baptême `b.`) et le décès (`†`, à défaut l'inhumation `(†)`), chacun avec sa date et son lieu, sans codes ; la valeur vient de la conclusion retenue, à défaut d'une conclusion proposée, à défaut d'une preuve, marquées « (proposée) » ou « (preuve seule) ». Il contient, dans cet ordre :
    - la chronologie : une ligne de vie par personne sur un même axe des années, la personne d'abord (mise en valeur, hors de tout groupe), puis les groupes Parents, Unions et enfants (chaque conjoint, la date et le lieu du mariage au-dessus de sa ligne, puis ses enfants en retrait, triés par date de naissance), Fratrie, Autres liens (oncle, parrain, beau-père…, une ligne par personne, les liens vus depuis la personne en italique devant son nom : « filleul de, neveu de »). Un groupe n'apparaît que s'il a au moins une personne ; un clic sur son titre (ou Entrée) le plie ou le déplie (▾/▸), plié il donne le nombre de personnes qu'il cache ; à l'ouverture, Fratrie et Autres liens sont pliés, les autres groupes dépliés. Les liens sont déduits des conclusions de relation non écartées (règle 5 quater) puis des preuves de relation (règle 4 ter), en remplaçant chaque mention par les personnes auxquelles elle est identifiée (identification non écartée) ; `Husband` et `Wife` d'un mariage donnent aussi un conjoint et la date du mariage. Chaque personne (et chaque mention sans personne) est une pilule unique, code et nom, cliquable en entier (`see`). À côté du nom, un lien seulement proposé porte l'icône statut et confiance, un lien qui ne repose sur aucune conclusion le badge « preuve seule » (codes des preuves dans l'infobulle). Une mention sans personne (son code M le dit) a, à la place de sa ligne, le bouton « Créer la personne » (`new person from M… proved`). Une ligne va de la naissance (à défaut le baptême) au décès (à défaut l'inhumation), d'abord d'après la conclusion retenue, puis proposée, puis une preuve (« (proposée) », « (preuve seule) ») ; une personne sans date a « aucune date ». Un conjoint sans mariage conclu porte « sans mariage connu », un mariage non retenu « (proposé) » ou « (preuve seule) » ; un enfant sans autre parent connu va sous « autre parent inconnu ». Le dossier donne aussi le sexe de la personne, d'après ses mentions identifiées (identification non écartée) : masculin, féminin, « — » ou « contradictoire » avec les mentions de chaque sexe ;
    - les questions où la personne est l'acteur principal, triées par type de fait (`Name`, `Birth`, `Baptism`, `Banns`, `Marriage`, `Death`, `Burial`, puis les autres types), et à type égal dans l'ordre de création ; en tableau, une ligne par question, en quatre colonnes : question, conclusion, évaluation (icône statut et confiance), preuves. Toutes les conclusions sont montrées, une ligne chacune, la retenue d'abord, seule en couleurs pleines, puis les proposées (gris clair), puis les écartées (gris clair et barrées sur toute la ligne), dans l'ordre de création à statut égal ; la question n'est écrite qu'une fois, sur la première ligne. Sous chaque conclusion, ses liens entre personnes et sa justification. La colonne preuves donne les preuves de la conclusion (code et date), regroupées par position, une ligne chacune : « soutenue par », puis « réfutée par » (en rouge). Le cheminement de la question s'ouvre par son code (`see Q`). Les conclusions écartées ne sont montrées qu'ici et dans `see Q` (barrées) : ni le titre, ni la chronologie, ni la section Conclusions de `see E`, ni les messages de création ne les citent ;
    - les mentions rattachées à la personne (section « Mentions »), en tableau, une ligne par mention : mention (son code seul), rôle dans ses preuves (un rôle répété dans plusieurs preuves n'est écrit qu'une fois : « défunt E20, E21 »), preuves, référence (`locator`) de la citation, ou son code si elle n'en a pas, évaluation de l'identification (icône statut et confiance) et justification.

    **`see D1`** : fiche d'un dépôt. Elle a pour titre le code du dépôt suivi de son nom, puis son adresse et un bouton « consulter ↗ » vers son url (s'ils sont renseignés), et la liste de ses sources (code, titre, type, référence, nombre de citations). Dans `see S1`, le dépôt est un lien vers cette fiche.

    **`see S1`** : fiche d'une source. Elle a pour titre le code de la source suivi de son titre, puis une ligne avec son type, sa classification, son dépôt, sa référence et son url (ceux qui sont renseignés). Elle contient, dans cet ordre :
    - les citations de la source : code, référence (`locator`), nombre de mentions et de preuves, et le début du texte ;
    - les personnes identifiées par les mentions de ses citations, avec leur nom retenu et, pour chaque mention, la citation, le statut et la confiance de l'identification (y compris les identifications proposées ou écartées).

    **`see C1`** : fiche d'une citation. Elle a pour titre le code de la citation suivi de sa référence (`locator`), et contient, dans cet ordre :
    - la source (code et titre) et le texte de la citation (le texte forme une section « Transcription », et un bouton « consulter ↗ » ouvre l'url de la source) ;
    - les mentions de la citation, avec le nom tel qu'écrit (preuve `Name` dont la mention est `Holder`) et les personnes auxquelles elles sont identifiées (statut, confiance), ou « not identified » ;
    - les preuves extraites de la citation : type, date (jour en premier, suivie de la forme `written` entre guillemets), lieu tel qu'écrit, attributs, qualité et type de preuve, rôles des mentions, note, puis les conclusions qu'elles soutiennent (`supports`) ou réfutent (`refutes`), avec leur question, leur statut et leur confiance.

## Analyseur syntaxique (Python)

Module `dsl_syntax.py` : analyseur récursif descendant écrit à la main, sans bibliothèque externe. `parse(texte)` renvoie un arbre de dataclasses figées (`Script`, `Source`, `Evidence`, `Conclude`, `FromBlock`…) ou lève `DslSyntaxError` (ligne, colonne, message, `pretty()` avec la ligne fautive). Tests : `test_dsl_syntax.py` (exemples A à D de ce document et cas d'erreur).

**Découpage en lignes logiques.** Les lignes vides sont ignorées. Une ligne plus indentée que la précédente la prolonge, sauf si la précédente se termine par `:` (elle ouvre alors un bloc). Les éléments d'un bloc ont la même indentation ; l'indentation se fait avec des espaces, les tabulations sont refusées. Seuls `from CODE:` et la création d'une source, d'une citation ou d'une question peuvent se terminer par `:`.

**Jetons.** Mot (`@?[A-Za-z][A-Za-z0-9_-]*` ; avec `@`, c'est un nom local ; mots-clés insensibles à la casse, codes sensibles à la casse), chaîne (`\"` et `\\` comme seuls échappements ; entre triples guillemets, sur plusieurs lignes et sans échappement : le texte va jusqu'aux guillemets fermants, quelles que soient les lignes et leur indentation, perd une première et une dernière ligne vides et l'indentation commune), âge (`60y`, `57y10m5d` : chiffres suivis de `y`, `m`, `d` dans cet ordre), nombre/date (`-?[0-9][0-9.-]*`, forme vérifiée ensuite), ponctuation `= : , ( )`.

**Virgules.** Elles sont facultatives entre clauses. Dans une liste de codes (`supported by E1, E3`, `about P1, P2`), une virgule continue la liste seulement si elle est suivie d'un code qui n'est pas lui-même le début d'une clause `CODE as NAME`. `supported by E1, E3, P1 as Child` est donc lu comme deux clauses.

**Contrôlé par l'analyseur** : syntaxe, indentation, forme des dates, clauses répétées, au moins une clause `CODE as NAME` dans une preuve, `supported by` obligatoire dans une conclusion, `written` réservé aux preuves, `new conclusion` avec code de question hors bloc et sans code dans un bloc. **Laissé à la couche suivante (base de données)** : existence et unicité des codes, type de l'objet désigné par un code, valeurs des dates (mois 1-12, jour 1-31, mois 13 républicain), éléments permis selon le propriétaire du bloc (`from Q1:` n'accepte que des conclusions).

## Schéma

Les colonnes `code` sont en place dans `genealogy_evidence_sqlite.sql` (tables `new source`, `new citation`, `mention`, `evidence`, `new person`, `new question`, `conclusion` et `new place`). La base garantit l'unicité par table et la forme ; l'unicité entre tables est vérifiée par le DSL. Les autres clauses du DSL correspondent aux colonnes existantes.

## Coloration syntaxique (IHM)

Le lexique est prévu pour une coloration par classes de jetons :

| Classe | Jetons |
|---|---|
| mot-clé | `new`, `source`, `citation`, `from`, `born`, `buried`…, `conclusion`, `see`, `person`, `supported by`, `on`, `at`, `as`… |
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
@strasbourg = new place "Strasbourg" type municipality
@ittenheim = new place "Ittenheim" type municipality

@town_hall = new repository "Strasbourg town hall (example)"
@parish = new repository "Strasbourg parish (example)"
new source "Civil birth record (example)" repository @town_hall type "civil registration" classification original:
    new citation locator "birth record (example)"
            text "Frédéric Specht, born 31 May 1986 in Strasbourg":
        mentions @m_birth
        @m_birth:
            @e_birth = born on 1986-05-31 written "31 May 1986", at "Strasbourg" primary direct
            @e_name = named first "Frédéric", last "Specht" primary direct

new source "Baptism record (example)" repository @parish type "parish register" classification original:
    new citation locator "baptism record (example)"
            text "Frédéric Specht, born 31 May 1986 in Strasbourg, baptized 20 October 1986 in Ittenheim":
        mentions @m_baptism
        @m_baptism:
            @e_birth2 = born on 1986-05-31, at "Strasbourg" secondary direct
            @e_name2 = named first "Frédéric", last "Specht" primary direct
            @e_baptism = baptized on 1986-10-20, at "Ittenheim" primary direct

@fred = new person from @m_birth proved "Person created from this mention."
identify @m_baptism as @fred retained probable
    "Same name, birth date and place as the birth record; no document links the two records; a homonym is not excluded."

new question Birth "Birth of Frédéric Specht" about @fred:
    new conclusion retained proved
        supported by @e_birth, @e_birth2
        because "The civil record states the birth explicitly; the baptism record confirms it."

new question Name "Name of Frédéric Specht" about @fred:
    new conclusion retained proved
        supported by @e_name, @e_name2
        because "Both records give the same name."

new question Baptism "Baptism of Frédéric Specht" about @fred:
    new conclusion retained probable
        supported by @e_baptism
        because "Single record; relies on the probable identification of the baptism mention."
```

Chaque conclusion reprend de sa preuve principale (la première de `supported by`) la personne et son rôle, la date, le lieu normalisé (`Strasbourg`, `Ittenheim`) et les attributs du nom (règle 5 bis).

## Exemple B : une troisième source donne une autre date, puis révision

Dans une autre session : les objets de l'exemple A sont désignés par les codes affichés à leur création (`P1`, `Q1`, `K1`).

```
@family = new repository "Family papers (example)"
new source "Family bible (example)" repository @family classification derivative:
    new citation:
        mentions @m_bible
        @m_bible:
            @e_bible = born on 1986-05-30 written "30 mai 1986" primary direct

identify @m_bible as P1 proposed possible "Same name; the date differs by one day."

from Q1:
    new conclusion proposed possible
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
ls sources
ls places
ls citations of S1
ls questions of P1
ls evidences of P1
see P1
see S1
see C1
```

Les fiches `see` sont dessinées par la console web (voir les captures du projet). Dans les fiches, le statut et la confiance forment une seule icône, le mot en infobulle : des barres de signal pour la confiance (4 barres allumées prouvée, 3 probable, 2 possible, 1 improbable), avec dans le coin haut gauche le symbole du statut, sans rond (retenue : ✓, proposée : ?, écartée : ✕) ; l'icône est en noir et blanc, de la couleur du texte.

## Points ouverts

- **Mise à jour et suppression.** Requises par le projet, pas encore conçues. Pistes : `update CODE` avec les mêmes clauses qu'à la création ; `delete CODE` refusé tant que d'autres objets en dépendent, avec la liste de ces objets.
- **Autres requêtes.** Par exemple les preuves d'une citation, les conclusions d'une question, `see` pour les autres types d'objets (lieux, questions, conclusions), des filtres `where`.

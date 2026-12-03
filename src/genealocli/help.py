"""Help on the DSL, in French: topics, index, keyword meanings, signatures.

The help is data (`Topic`), so that the terminal renders it as text and the
web console as HTML with clickable examples. Every example is checked by the
tests: each one parses, and the full scenario (`help example`) runs on an
empty base.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Topic:
    name: str                       # what `help NAME` takes
    title: str
    group: str
    summary: str                    # one line, shown in the index
    signature: str = ""             # one line, shown while typing
    syntax: str = ""                # grammar of the statement
    text: str = ""                  # explanation
    examples: tuple = ()            # DSL snippets, ready to copy
    see: tuple = ()                 # related topics
    aliases: tuple = ()             # other words that lead here (French included)


GROUPS = (
    "Couche source",
    "Couche preuve",
    "Couche conclusion",
    "Révision",
    "Requêtes",
    "Éléments communs",
    "Guides",
)

_T = Topic

TOPICS = (
    # ------------------------------------------------------------- source layer
    _T("source", "source : créer une source", "Couche source",
       "un document consulté (acte, registre, livre, site)",
       signature='[CODE =] source "titre" [type "…"] [origin original|derivative|authored] '
                 '[reference "…"] [url "…"]',
       syntax='[CODE =] source "titre"\n'
              '    [type "type de source"]\n'
              '    [origin original | derivative | authored]\n'
              '    [reference "cote, référence"]\n'
              '    [url "adresse"]',
       text="Une source est le document lui-même. Les clauses sont facultatives et dans "
            "n'importe quel ordre. origin indique si c'est l'original, une copie ou une "
            "transcription (derivative), ou un travail d'auteur (authored). Sans CODE =, "
            "le code est généré (S1, S2…). Les citations de la source se saisissent "
            "ensuite dans un bloc from.",
       examples=(
           'S1 = source "Registre des naissances de Strasbourg, 1986" '
           'type "civil registration" origin original',
           'S2 = source "Bible familiale" origin derivative reference "Archives privées"',
           'from S1:\n'
           '    C1 = citation locator "acte n° 1234"\n'
           '        text "Frédéric Specht, né le 31 mai 1986"',
       ),
       see=("citation", "from", "list"),
       aliases=("sources", "document", "registre", "acte")),

    _T("citation", "citation : citer un passage d'une source", "Couche source",
       "un passage précis d'une source (page, acte, folio)",
       signature='[CODE =] citation of SOURCE [locator "…"] [text "…"]   '
                 '(dans from SOURCE: sans of)',
       syntax='[CODE =] citation of SOURCE [locator "emplacement"] [text "transcription"]\n'
              '\n'
              'dans un bloc from SOURCE: (sans of) :\n'
              '    [CODE =] citation [locator "emplacement"] [text "transcription"]',
       text="Une citation désigne un endroit précis d'une source : locator dit où "
            "(page, numéro d'acte), text recopie ce qu'on y lit. Hors bloc, of SOURCE "
            "est obligatoire. Dans un bloc from S1:, la citation est rattachée à S1 et "
            "s'écrit sans of. Les mentions et preuves de la citation se saisissent "
            "ensuite dans un bloc from CITATION:.",
       examples=(
           'C3 = citation of S1 locator "acte n° 1234" '
           'text "Frédéric Specht, né le 31 mai 1986 à Strasbourg"',
           'from S1:\n'
           '    C4 = citation locator "folio 12"\n'
           '        text "baptisé le 20 octobre 1986"',
           'list citations of S1',
       ),
       see=("source", "from", "mention", "evidence"),
       aliases=("citations", "extrait", "passage", "cite", "citer")),

    _T("place", "place : créer un lieu normalisé", "Couche source",
       "un lieu normalisé, utilisé par les conclusions (at L1)",
       signature='[CODE =] place "nom" [type NOM] [in LIEU] [coords LAT LON]',
       syntax='[CODE =] place "nom" [type NOM] [in LIEU_PARENT] [coords LATITUDE LONGITUDE]',
       text="Un lieu normalisé est une conclusion du chercheur : c'est lui que désigne "
            "at CODE dans une conclusion. Une preuve garde au contraire le lieu tel "
            "qu'écrit (at \"texte\"). in rattache le lieu à un lieu parent, coords "
            "donne latitude et longitude en degrés décimaux. Code généré : L1, L2…",
       examples=(
           'L1 = place "Strasbourg" type municipality coords 48.5734 7.7521',
           'L3 = place "Bas-Rhin" type department\n'
           'L4 = place "Ittenheim" type municipality in L3',
           'list places',
       ),
       see=("conclude", "list"),
       aliases=("lieu", "lieux", "places", "ville", "commune")),

    _T("from", "from : bloc rattaché à un objet", "Couche source",
       "un bloc indenté dont les éléments appartiennent à une source, une citation "
       "ou une question",
       signature="from CODE:   puis éléments indentés, ligne vide pour finir",
       syntax='from SOURCE:      citation …   et   from CITATION: imbriqué\n'
              'from CITATION:    mention …    et   evidence …\n'
              'from QUESTION:    conclude …   (sans code de question)',
       text="Une ligne from CODE: ouvre un bloc : les lignes suivantes, indentées de "
            "4 espaces, appartiennent à l'objet CODE. Ce qu'on peut y mettre dépend "
            "du type de l'objet. Dans la console, une ligne vide termine le bloc et "
            "l'exécute. Une ligne plus indentée que la précédente la prolonge (ligne "
            "de continuation). Un bloc n'écrit rien lui-même : chacun de ses éléments "
            "est une instruction.",
       examples=(
           'from S1:\n'
           '    C1 = citation locator "acte n° 1234"\n'
           '    from C1:\n'
           '        M1 = mention\n'
           '        E1 = evidence Birth primary direct\n'
           '            M1 as Child, on 1986-05-31, at "Strasbourg"',
           'from Q1:\n'
           '    K1 = conclude retained proved\n'
           '        P1 as Child, on 1986-05-31, at L1\n'
           '        supported by E1',
       ),
       see=("citation", "evidence", "conclude", "console"),
       aliases=("bloc", "block", "blocs", "indentation")),

    # ------------------------------------------------------------- evidence layer
    _T("mention", "mention : une personne nommée dans une citation", "Couche preuve",
       "une personne telle qu'elle apparaît dans une citation",
       signature="[CODE =] mention   (dans from CITATION:)",
       syntax="from CITATION:\n    [CODE =] mention",
       text="Une mention représente une personne telle qu'elle apparaît dans le "
            "document, avant toute conclusion sur son identité. Elle n'existe que dans "
            "un bloc from CITATION:. Les preuves la désignent par CODE as ROLE, et "
            "person ... from MENTION ou identify la relient à une personne.",
       examples=(
           'from C1:\n'
           '    M1 = mention\n'
           '    M2 = mention',
       ),
       see=("evidence", "person", "identify"),
       aliases=("mentions", "individu")),

    _T("evidence", "evidence : saisir une preuve", "Couche preuve",
       "ce qu'une citation affirme : un fait, ses mentions, sa date et son lieu tels "
       "qu'écrits",
       signature="[CODE =] evidence TYPE [primary|secondary] [direct|indirect] "
                 "MENTION as ROLE [on DATE] [until DATE] [at \"lieu écrit\"] [given …] "
                 "[note \"…\"]",
       syntax='from CITATION:\n'
              '    [CODE =] evidence TYPE_DE_FAIT\n'
              '        [primary | secondary] [direct | indirect]\n'
              '        MENTION as ROLE { , MENTION as ROLE }   (au moins une)\n'
              '        [on DATE] [until DATE] [at "lieu tel qu\'écrit"]\n'
              '        [given "…"] [family "…"] [nickname "…"] [occupation "…"]\n'
              '        [attribute TYPE "valeur"] [note "…"]',
       text="Une preuve (evidence) dit ce qu'une citation affirme, sans l'interpréter. "
            "Elle n'existe que dans un bloc from CITATION:. TYPE_DE_FAIT est un fait "
            "connu de la base (Birth, Baptism, Marriage, Death, Burial, Name, "
            "Occupation, Residence). Au moins une clause MENTION as ROLE est "
            "obligatoire, avec des mentions de la même citation. primary/secondary "
            "est la qualité de l'information (témoin direct ou non), direct/indirect "
            "dit si elle répond directement à la question. La date peut garder sa "
            "forme écrite (written), le lieu reste du texte libre. Les clauses sont "
            "séparées par des virgules facultatives et peuvent continuer sur les "
            "lignes suivantes, plus indentées.",
       examples=(
           'from C1:\n'
           '    M1 = mention\n'
           '    E1 = evidence Birth primary direct\n'
           '        M1 as Child, on 1986-05-31 written "31 mai 1986", at "Strasbourg"\n'
           '    E2 = evidence Name primary direct\n'
           '        M1 as Holder, given "Frédéric", family "Specht"',
           'from C2:\n'
           '    M3 = mention\n'
           '    M4 = mention\n'
           '    E7 = evidence Marriage primary direct\n'
           '        M3 as Husband, M4 as Wife, on 1955-06-18, at "Ittenheim"',
       ),
       see=("mention", "dates", "attributes", "values", "conclude"),
       aliases=("preuve", "preuves", "fait", "faits", "naissance", "baptême",
                "mariage", "décès", "primary", "secondary", "direct", "indirect")),

    # ------------------------------------------------------------- conclusion layer
    _T("person", "person : créer une personne", "Couche conclusion",
       "une personne conclue, souvent créée à partir d'une mention",
       signature='[CODE =] person [from MENTION CONFIANCE ["justification"]]',
       syntax='[CODE =] person\n'
              '[CODE =] person from MENTION CONFIANCE ["justification"]',
       text="Une personne est une conclusion : l'individu que le chercheur pense "
            "reconnaître derrière une ou plusieurs mentions. person from M1 crée la "
            "personne et une identification retenue de M1, avec un niveau de "
            "confiance (proved, probable, possible, improbable). Les autres mentions "
            "se rattachent ensuite avec identify. Le nom, la naissance, etc. ne sont "
            "pas des attributs de la personne : ce sont des conclusions (question puis "
            "conclude).",
       examples=(
           'P1 = person from M1 proved "Personne créée à partir de l\'acte de naissance."',
           'P2 = person',
           'show P1',
       ),
       see=("identify", "question", "conclude", "show", "example"),
       aliases=("personne", "personnes", "individu", "persons")),

    _T("identify", "identify : relier une mention à une personne", "Couche conclusion",
       "dire qu'une mention désigne une personne",
       signature='identify MENTION as PERSONNE [retained|proposed|rejected] CONFIANCE '
                 '["justification"]',
       syntax='identify MENTION as PERSONNE [STATUT] CONFIANCE ["justification"]',
       text="identify rattache une mention à une personne. Le statut vaut proposed "
            "s'il est omis ; une mention n'a qu'une identification retenue à la fois. "
            "Plusieurs identifications concurrentes d'une même mention sont "
            "possibles : on en retient une avec retain M2 as P1.",
       examples=(
           'identify M2 as P1 retained probable\n'
           '    "Même nom, même date et même lieu de naissance que M1."',
           'identify M3 as P1 proposed possible "Même nom ; la date diffère d\'un jour."',
       ),
       see=("person", "retain", "values"),
       aliases=("identification", "identifier", "rattacher", "relier")),

    _T("question", "question : poser une question de recherche", "Couche conclusion",
       "un fait à établir (naissance de X, nom de X), qui regroupe les conclusions",
       signature='[CODE =] question TYPE "libellé" [about PERSONNE {, PERSONNE}]',
       syntax='[CODE =] question TYPE_DE_FAIT "libellé" [about PERSONNE { , PERSONNE }]',
       text="Une question porte sur un type de fait (Birth, Name…) et regroupe les "
            "conclusions qui y répondent, y compris les conclusions concurrentes. "
            "about relie la question aux personnes concernées. Les conclusions se "
            "saisissent ensuite dans un bloc from QUESTION: ou avec conclude QUESTION.",
       examples=(
           'Q1 = question Birth "Naissance de Frédéric Specht" about P1',
           'Q2 = question Marriage "Mariage de Jean et Marie" about P2, P3',
       ),
       see=("conclude", "from", "values"),
       aliases=("questions", "recherche", "problème")),

    _T("conclude", "conclude : conclure sur une question", "Couche conclusion",
       "la réponse du chercheur à une question, appuyée sur des preuves",
       signature="[CODE =] conclude [QUESTION] [STATUT] CONFIANCE PERSONNE as ROLE "
                 "[on DATE] [at LIEU] supported by PREUVE {, PREUVE} [because \"…\"]",
       syntax='[CODE =] conclude QUESTION [STATUT] CONFIANCE clauses…\n'
              'dans from QUESTION: (sans code de question) :\n'
              '    [CODE =] conclude [STATUT] CONFIANCE clauses…\n'
              '\n'
              'clauses :  PERSONNE as ROLE   on DATE   until DATE   at LIEU\n'
              '           given/family/nickname/occupation "…"   attribute TYPE "…"\n'
              '           note "…"   supported by PREUVE {, PREUVE}   (obligatoire)\n'
              '           refuted by PREUVE {, PREUVE}   because "justification"',
       text="Une conclusion répond à une question : elle reprend un fait sous forme "
            "structurée (personnes et rôles, date, lieu normalisé, attributs). "
            "supported by est obligatoire, la première preuve listée est la preuve "
            "principale ; refuted by liste les preuves contraires. La confiance est "
            "obligatoire, le statut vaut proposed s'il est omis, et une question n'a "
            "qu'une conclusion retenue. Ici at désigne un lieu normalisé (code L…), "
            "pas un texte.",
       examples=(
           'from Q1:\n'
           '    K1 = conclude retained proved\n'
           '        P1 as Child, on 1986-05-31, at L1\n'
           '        supported by E1, E3\n'
           '        because "L\'acte de naissance l\'indique ; le baptême le confirme."',
           'K2 = conclude Q2 retained proved P1 as Holder, '
           'given "Frédéric", family "Specht" supported by E2',
           'K5 = conclude Q1 proposed possible P1 as Child, on 1986-05-30\n'
           '    supported by E6 refuted by E1 because "Source dérivée ; contredit K1."',
       ),
       see=("question", "retain", "link", "dates", "attributes", "values"),
       aliases=("conclusion", "conclusions", "conclure", "supported", "refuted",
                "because")),

    # ------------------------------------------------------------- revision
    _T("retain", "retain, reject, propose : changer un statut", "Révision",
       "retenir, écarter ou proposer une conclusion ou une identification",
       signature="retain|reject|propose CONCLUSION   ou   retain|reject|propose MENTION "
                 "as PERSONNE",
       syntax='retain  CONCLUSION        reject  CONCLUSION        propose CONCLUSION\n'
              'retain  MENTION as PERSONNE   (même chose pour reject et propose)',
       text="Ces instructions changent le statut d'une conclusion (K…) ou d'une "
            "identification (MENTION as PERSONNE). Une question n'a qu'une conclusion "
            "retenue : pour en retenir une autre, il faut d'abord écarter (reject) "
            "l'ancienne. De même pour les identifications d'une mention.",
       examples=(
           'reject K1\nretain K4',
           'retain M3 as P1',
           'propose K2',
       ),
       see=("link", "conclude", "identify", "values"),
       aliases=("reject", "propose", "statut", "retenir", "écarter", "proposer",
                "révision", "revision")),

    _T("link", "link : relier deux conclusions", "Révision",
       "dire qu'une conclusion en remplace une autre ou en découle",
       signature='link CONCLUSION replaces|derives from CONCLUSION [because "…"]',
       syntax='link CONCLUSION replaces CONCLUSION [because "motif"]\n'
              'link CONCLUSION derives from CONCLUSION [because "motif"]',
       text="replaces relie deux conclusions de la même question : la première "
            "remplace la seconde. derives from n'a pas cette contrainte : une "
            "conclusion découle d'une autre (par exemple un âge au décès tiré d'une "
            "date de naissance).",
       examples=(
           'link K4 replaces K1 because "Nouvel examen des registres."',
           'link K7 derives from K1',
       ),
       see=("retain", "conclude"),
       aliases=("lien", "liens", "replaces", "derives", "remplace")),

    # ------------------------------------------------------------- queries
    _T("list", "list : lister des objets", "Requêtes",
       "lister les sources, les lieux ou les citations",
       signature="list sources | list places | list citations [of SOURCE]",
       syntax="list sources\nlist places\nlist citations [of SOURCE]",
       text="Requêtes en lecture seule, dans l'ordre de création. list citations of S1 "
            "se limite aux citations d'une source. Dans la console web, un code de "
            "source cliqué lance list citations of S….",
       examples=("list sources", "list places", "list citations", "list citations of S1"),
       see=("show", "source", "citation", "place"),
       aliases=("lister", "liste", "requête", "requêtes", "query", "sources",
                "places", "citations")),

    _T("show", "show : dossier complet d'une personne", "Requêtes",
       "tout ce qui concerne une personne : noms, identifications, questions, preuves",
       signature="show PERSONNE",
       syntax="show PERSONNE",
       text="Affiche le dossier d'une personne : ses noms conclus, les mentions qui "
            "lui sont rattachées (avec citation et source), puis chaque question qui "
            "la concerne avec ses conclusions et les preuves pour et contre. Pour "
            "l'instant, show n'accepte que le code d'une personne.",
       examples=("show P1",),
       see=("list", "person"),
       aliases=("afficher", "dossier", "fiche", "voir")),

    # ------------------------------------------------------------- shared
    _T("dates", "dates : écrire une date", "Éléments communs",
       "dates exactes, approximatives, intervalles, calendriers julien et républicain",
       signature='on [about|before|after] AAAA[-MM[-JJ]] [(julian|republican)] '
                 '[written "…"]   ·   on between AAAA and AAAA',
       syntax='on DATE   until DATE\n'
              '\n'
              'DATE = [about | before | after] ISO\n'
              '     | between ISO and ISO\n'
              '       puis [(gregorian | julian | republican)] [written "texte"]\n'
              'ISO  = AAAA | AAAA-MM | AAAA-MM-JJ',
       text="on donne la date (ou le début), until la fin. Les dates s'écrivent au "
            "format ISO, avec la précision connue : année, mois ou jour. about, "
            "before, after et between expriment l'incertitude. Le calendrier se met "
            "entre parenthèses (grégorien par défaut) ; en républicain, 0002-01-12 "
            "est le 12 vendémiaire an II et le mois 13 désigne les jours "
            "complémentaires. written garde la date telle qu'écrite, dans une preuve "
            "seulement.",
       examples=(
           'on 1986-05-31',
           'on 1850-03',
           'on about 1850',
           'on before 1900-03',
           'on between 1850 and 1860',
           'on 1700-02-11 (julian)',
           'on 0002-01-12 (republican) written "12 vendémiaire an II"',
       ),
       see=("evidence", "conclude"),
       aliases=("date", "on", "until", "written", "about", "before", "after",
                "between", "calendrier", "julian", "republican", "gregorian",
                "républicain", "julien")),

    _T("attributes", "attributs : nom, prénom, profession…", "Éléments communs",
       "les valeurs d'un fait : prénom, nom, surnom, profession, autres attributs",
       signature='given "…"  family "…"  nickname "…"  occupation "…"  '
                 'attribute TYPE "…"',
       syntax='given "prénom"   family "nom"   nickname "surnom"   occupation "métier"\n'
              'attribute TYPE "valeur"',
       text="Les attributs se placent dans une preuve ou une conclusion, dans l'ordre "
            "voulu (cet ordre est conservé). given, family, nickname et occupation "
            "sont des raccourcis ; attribute TYPE \"valeur\" couvre les autres types "
            "d'attributs connus de la base. Le nom d'une personne est une preuve "
            "(evidence Name) puis une conclusion (question Name).",
       examples=(
           'from C1:\n'
           '    E2 = evidence Name primary direct\n'
           '        M1 as Holder, given "Frédéric", family "Specht"',
           'occupation "cultivateur"',
       ),
       see=("evidence", "conclude"),
       aliases=("attribut", "attribute", "given", "family", "nickname", "occupation",
                "nom", "prénom", "surnom", "profession", "métier", "name")),

    _T("codes", "codes : nommer et désigner les objets", "Éléments communs",
       "CODE = …, codes générés, références entre instructions",
       syntax='CODE = instruction     (CODE : une lettre puis lettres, chiffres, _ ou -)',
       text="CODE = devant une instruction donne un code à l'objet créé. Sans code, "
            "l'application en génère un : S source, C citation, M mention, E preuve, "
            "P personne, Q question, K conclusion, L lieu, suivi du numéro libre "
            "suivant. Pour désigner un objet plus loin dans le même script, donnez-lui "
            "un code. Un code est unique dans toute la base et doit être défini avant "
            "d'être utilisé. Les mots-clés ne peuvent pas servir de code.",
       examples=('S1 = source "Registre paroissial"', 'source "Registre paroissial"'),
       see=("source", "from"),
       aliases=("code", "identifiant", "référence")),

    _T("values", "valeurs : statuts, confiance, qualité, origine", "Éléments communs",
       "les listes de valeurs fixes du DSL",
       syntax='statut     : retained | proposed | rejected\n'
              'confiance  : proved | probable | possible | improbable\n'
              'qualité    : primary | secondary          (preuve)\n'
              'type       : direct | indirect            (preuve)\n'
              'origine    : original | derivative | authored   (source)\n'
              'calendrier : gregorian | julian | republican',
       text="Le statut dit si une conclusion ou une identification est retenue, "
            "proposée ou écartée. La confiance est une échelle ordinale, de prouvé à "
            "improbable. Les types de faits, rôles et types d'attributs sont des "
            "listes de la base : Tab les propose pendant la saisie.",
       examples=('K1 = conclude Q1 retained probable P1 as Child supported by E1',),
       see=("conclude", "identify", "evidence", "source"),
       aliases=("valeur", "statuts", "status", "confiance", "confidence", "proved",
                "probable", "possible", "improbable", "retained", "proposed",
                "rejected", "origin", "original", "derivative", "authored",
                "qualité", "rôle", "rôles", "role", "roles")),

    # ------------------------------------------------------------- guides
    _T("example", "exemple complet : d'une source à une conclusion", "Guides",
       "un scénario entier à copier : sources, citations, preuves, personne, "
       "conclusions",
       text="Saisie complète de la naissance et du nom d'une personne à partir de "
            "deux actes. Chaque partie peut être collée telle quelle dans la console, "
            "dans l'ordre (une ligne vide exécute un bloc).",
       examples=(
           'L1 = place "Strasbourg" type municipality',
           'S1 = source "Acte de naissance (exemple)" type "civil registration" '
           'origin original\n'
           'from S1:\n'
           '    C1 = citation locator "acte n° 1234"\n'
           '        text "Frédéric Specht, né le 31 mai 1986 à Strasbourg"\n'
           '    from C1:\n'
           '        M1 = mention\n'
           '        E1 = evidence Birth primary direct\n'
           '            M1 as Child, on 1986-05-31 written "31 mai 1986", '
           'at "Strasbourg"\n'
           '        E2 = evidence Name primary direct\n'
           '            M1 as Holder, given "Frédéric", family "Specht"',
           'S2 = source "Acte de baptême (exemple)" type "parish register" '
           'origin original\n'
           'from S2:\n'
           '    C2 = citation locator "registre 1986, folio 12"\n'
           '    from C2:\n'
           '        M2 = mention\n'
           '        E3 = evidence Birth secondary direct\n'
           '            M2 as Child, on 1986-05-31, at "Strasbourg"',
           'P1 = person from M1 proved "Créée à partir de l\'acte de naissance."',
           'identify M2 as P1 retained probable "Même nom, même date de naissance."',
           'Q1 = question Birth "Naissance de Frédéric Specht" about P1\n'
           'from Q1:\n'
           '    K1 = conclude retained proved\n'
           '        P1 as Child, on 1986-05-31, at L1\n'
           '        supported by E1, E3\n'
           '        because "L\'acte de naissance l\'indique ; le baptême le confirme."',
           'Q2 = question Name "Nom de Frédéric Specht" about P1\n'
           'K2 = conclude Q2 retained proved P1 as Holder, given "Frédéric", '
           'family "Specht" supported by E2',
           'show P1',
       ),
       see=("source", "evidence", "person", "conclude", "show"),
       aliases=("exemple", "exemples", "examples", "scénario", "tutoriel", "tutorial",
                "démarrer", "start")),

    _T("console", "console : touches et commandes", "Guides",
       "saisie, blocs, complétion, historique et commandes de la console",
       syntax='help [SUJET]      aide sur le DSL (aussi : aide, ?, .help)\n'
              '.load FICHIER     exécute un script\n'
              '.json             bascule l\'affichage JSON des résultats\n'
              '.clear            efface l\'écran (console web)\n'
              '.quit             quitte (Ctrl-D, console du terminal)',
       text="Entrée exécute une instruction d'une ligne. Une ligne qui finit par : "
            "(from S1:) ouvre un bloc : Entrée passe alors à la ligne, indentée, et "
            "une ligne vide exécute le tout. Alt+Entrée (terminal) ou Maj+Entrée "
            "(web) insère une ligne de continuation. Tab complète selon la position : "
            "mots-clés valides à cet endroit, codes du bon type, types de faits et "
            "rôles. La barre du bas rappelle la syntaxe de l'instruction en cours. "
            "Haut et Bas parcourent l'historique. Dans la console web, les codes sont "
            "cliquables, comme les exemples de l'aide, et on peut déposer un fichier "
            ".gen sur la page.",
       examples=('help evidence', 'help dates', 'help example'),
       see=("example", "codes"),
       aliases=("aide", "help", "touches", "clavier", "commandes", "commande",
                "raccourcis", "keys", "load", "json", "quit")),
)

TOPIC_BY_NAME = {t.name: t for t in TOPICS}

# Statement keyword -> topic, for signatures and error hints.
STATEMENT_TOPIC = {
    "source": "source", "citation": "citation", "place": "place", "from": "from",
    "mention": "mention", "evidence": "evidence", "person": "person",
    "identify": "identify", "question": "question", "conclude": "conclude",
    "retain": "retain", "reject": "retain", "propose": "retain", "link": "link",
    "list": "list", "show": "show",
}

# Short meaning of every keyword, shown next to completions.
KEYWORD_DOC = {
    "source": "créer une source", "citation": "citer un passage d'une source",
    "place": "créer un lieu normalisé", "from": "bloc rattaché à un objet",
    "mention": "personne nommée dans la citation", "evidence": "saisir une preuve",
    "person": "créer une personne", "question": "poser une question",
    "conclude": "conclure sur une question", "identify": "relier mention et personne",
    "retain": "retenir", "reject": "écarter", "propose": "remettre en proposition",
    "link": "relier deux conclusions", "list": "lister", "show": "dossier d'une personne",
    "of": "de (source)", "type": "type", "origin": "original, copie ou travail d'auteur",
    "reference": "cote, référence", "url": "adresse web", "locator": "emplacement dans la source",
    "text": "transcription", "in": "lieu parent", "coords": "latitude longitude",
    "as": "rôle", "on": "date (début)", "until": "date de fin",
    "at": "lieu", "note": "note libre", "given": "prénom", "family": "nom de famille",
    "nickname": "surnom", "occupation": "profession", "attribute": "autre attribut",
    "primary": "information de première main", "secondary": "information de seconde main",
    "direct": "répond directement", "indirect": "répond indirectement",
    "about": "vers (date) / personnes concernées", "before": "avant (date)",
    "after": "après (date)", "between": "entre deux dates", "and": "et (between … and …)",
    "written": "date telle qu'écrite", "supported": "preuves à l'appui",
    "refuted": "preuves contraires", "by": "par", "because": "justification",
    "replaces": "remplace", "derives": "découle de",
    "retained": "statut : retenue", "proposed": "statut : proposée",
    "rejected": "statut : écartée", "proved": "confiance : prouvé",
    "probable": "confiance : probable", "possible": "confiance : possible",
    "improbable": "confiance : improbable", "original": "document original",
    "derivative": "copie, transcription", "authored": "travail d'auteur",
    "gregorian": "calendrier grégorien", "julian": "calendrier julien",
    "republican": "calendrier républicain", "sources": "toutes les sources",
    "places": "tous les lieux", "citations": "citations",
}

KIND_LABEL = {
    "source": "source", "citation": "citation", "mention": "mention",
    "evidence": "preuve", "person": "personne", "question": "question",
    "conclusion": "conclusion", "place": "lieu",
}


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------

def _fold(text: str) -> str:
    """Lower case, without accents."""
    text = unicodedata.normalize("NFD", text.strip().lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


_INDEX: dict = {}
for _t in TOPICS:
    for _w in (_t.name,) + _t.aliases:
        _INDEX.setdefault(_fold(_w), _t.name)
for _kw, _topic in STATEMENT_TOPIC.items():
    _INDEX.setdefault(_kw, _topic)

_STOP = {"un", "une", "le", "la", "les", "des", "de", "du", "d", "l", "creer", "comment",
         "ecrire", "saisir", "ajouter", "faire", "exemple", "a", "en", "pour", "sur",
         "how", "to", "create", "add", "write"}


def find(query: str) -> Optional[Topic]:
    """The topic for a word or a short question ('personne', 'créer une citation')."""
    q = _fold(query)
    if not q:
        return None
    if q in _INDEX:
        return TOPIC_BY_NAME[_INDEX[q]]
    words = [w for w in re.split(r"[^a-z0-9]+", q) if w]
    content = [w for w in words if w not in _STOP]
    for w in content or words:
        if w in _INDEX:
            return TOPIC_BY_NAME[_INDEX[w]]
        if w.endswith("s") and w[:-1] in _INDEX:
            return TOPIC_BY_NAME[_INDEX[w[:-1]]]
    return None


def suggest(query: str, n: int = 3) -> list:
    """Topic names close to a misspelled query."""
    q = _fold(query)
    out: list = []
    for word in difflib.get_close_matches(q, list(_INDEX), n=n * 2, cutoff=0.6):
        name = _INDEX[word]
        if name not in out:
            out.append(name)
    return out[:n]


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

@dataclass
class HelpResult:
    """Result of `help [subject]`: the index, a topic, or not found."""
    kind: str                       # index | topic | notfound
    topic: Optional[Topic] = None
    query: str = ""
    suggestions: list = field(default_factory=list)
    line: int = 0

    def to_data(self) -> dict:
        data: dict = {"result": "help", "kind": self.kind}
        if self.kind == "index":
            data["title"] = "Aide du DSL"
            data["intro"] = INTRO
            data["groups"] = [
                {"title": g, "topics": [{"name": t.name, "summary": t.summary}
                                        for t in TOPICS if t.group == g]}
                for g in GROUPS]
            data["tips"] = TIPS
        elif self.kind == "topic":
            t = self.topic
            data.update(name=t.name, title=t.title, summary=t.summary, syntax=t.syntax,
                        text=t.text, examples=list(t.examples), see=list(t.see))
        else:
            data.update(query=self.query, suggestions=self.suggestions,
                        message=f"Pas d'aide sur « {self.query} ».")
        return data


INTRO = ("Les mots-clés du DSL sont en anglais. Tapez help SUJET pour la syntaxe et des "
         "exemples, par exemple help citation ou help person.")
TIPS = [
    "help example : un scénario complet, d'une source à une conclusion",
    "Tab : complète selon la position (mots-clés, codes, types de faits, rôles)",
    "la barre du bas rappelle la syntaxe de l'instruction en cours",
]

_HELP_LINE = re.compile(r"^\s*(?:help|aide|\?|\.help)(?:\s+(?P<arg>[^=\s].*?))?\s*$", re.I | re.S)


def is_help_command(text: str) -> bool:
    """`help`, `help SUJET`, `aide …`, `? …` or `.help …` on one line."""
    return "\n" not in text.strip() and _HELP_LINE.match(text) is not None


def help_for(text: str) -> HelpResult:
    """Answers a help command line (see `is_help_command`)."""
    m = _HELP_LINE.match(text)
    arg = (m.group("arg") or "").strip() if m else text.strip()
    if not arg or _fold(arg) in ("index", "sommaire", "sujets", "topics", "tout"):
        return HelpResult("index")
    topic = find(arg)
    if topic is not None:
        return HelpResult("topic", topic)
    return HelpResult("notfound", query=arg, suggestions=suggest(arg))

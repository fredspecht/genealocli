"""Help on the DSL, in French: topics, index, keyword meanings, signatures.

The help is data (`Topic`), so that the web console renders it as HTML with
clickable examples. Every example is checked by the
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


def _roles_syntax() -> str:
    """Roles allowed by fact type, from roles.py, with their French label."""
    from .fr import fr
    from .roles import FACT_TYPE_ROLES
    import textwrap
    width = max(len(t) for t in FACT_TYPE_ROLES) + 1
    lines = []
    for t, roles in FACT_TYPE_ROLES.items():
        if not roles:
            continue
        items = ", ".join(f"{r} ({fr(r)})".replace(" ", "\u00a0") for r in roles)
        lines.append(textwrap.fill(items, 76, initial_indent=f"{t:<{width}}: ",
                                   subsequent_indent=" " * (width + 2),
                                   break_on_hyphens=False).replace("\u00a0", " "))
    return "\n".join(lines)

def _links_syntax() -> str:
    """Links between mentions, from relations.py, with their French label."""
    from .relations import RELATIONS
    import textwrap
    groups = (("parents et enfants", ("parent", "child")), ("conjoints", ("spouse",)),
              ("fratrie", ("sibling", "half_sibling")),
              ("grands-parents", ("grandparent", "grandchild")),
              ("oncles, neveux, cousins", ("uncle_aunt", "nephew_niece", "cousin")),
              ("alliance", ("parent_in_law", "child_in_law", "sibling_in_law")),
              ("famille recomposée", ("step_parent", "step_child")),
              ("parrainage, tutelle", ("godparent", "godchild", "guardian", "ward")))
    lines = ["MENTION as LIEN [of MENTION] [QUALITÉ]   (sous un verbe de fait)",
             "LIEN of MENTION [QUALITÉ]                (ligne d'un bloc de mention)", ""]
    for g, kinds in groups:
        items = ", ".join(f"{label} ({text})".replace(" ", "\u00a0")
                          for label, (kind, _, text) in RELATIONS.items() if kind in kinds)
        lines.append(f"{g} :")
        lines.append(textwrap.fill(items, 76, initial_indent="    ", subsequent_indent="    ",
                                   break_on_hyphens=False).replace("\u00a0", " "))
    return "\n".join(lines)


TOPICS = (
    _T("new", "new : créer un objet", "Couche source",
       "toute création commence par new, suivi du type de l'objet",
       signature="[@nom =] new TYPE …   (repository, source, citation, place, person, question, "
                 "conclusion, hypothesis, search, note)",
       syntax='[@nom =] new source "titre" …            [@nom =] new person [from MENTION …]\n'
              '[@nom =] new citation of SOURCE …       [@nom =] new question TYPE …\n'
              '[@nom =] new place "nom" …              [@nom =] new conclusion for QUESTION …\n'
              '[@nom =] new search in SOURCE|"…" …     [@nom =] new hypothesis for QUESTION …\n'
              '[@nom =] new repository "nom" …         [@nom =] new note for QUESTION "…"\n'
              '\n'
              'les autres instructions : VERBE CODE …\n'
              '    see P1   identify M2 as P1   retain K4\n'
              '    confirm H1 …   close Q1   complete R5 …',
       text="Chaque instruction commence par un verbe, suivi de son objet, puis "
            "de ses compléments. new crée un objet du type nommé ; l'application lui "
            "attribue son code. Les autres verbes (see, identify, retain, reject, "
            "propose, link, confirm, abandon, reopen, close, suspend, complete) agissent "
            "sur un objet existant et prennent son code seul : le code dit déjà le type "
            "de l'objet, et l'application vérifie qu'il convient au verbe (identify P1 "
            "est une erreur). Les compléments (from M1, as P1, for Q1, supported by E1) "
            "prennent aussi le code seul. Dans un bloc, la question, "
            "la source ou la citation est sous-entendue : new conclusion sans for, "
            "new citation sans of. Restent à part : mentions @a, @b, les blocs from "
            "CODE: et @mention:, les verbes de preuve (born, buried…), ls, set "
            "default questions, undo et redo.",
       examples=('new person',
                 'new question Birth about P1:\n'
                 '    new conclusion retained proved supported by E1',
                 'see P1'),
       see=("source", "person", "conclusion", "codes", "see"),
       aliases=("créer", "création", "créations", "nouveau", "nouvelle")),

    # ------------------------------------------------------------- source layer
    _T("repository", "repository : créer un dépôt", "Couche source",
       "un lieu de conservation (archives, bibliothèque), partagé par ses sources",
       signature='[@nom =] new repository|repo "nom" [address "…"] [url "…"]',
       syntax='[@nom =] new repository | repo "nom"\n'
              '    [address "adresse postale"]\n'
              '    [url "adresse web"]',
       text="Un dépôt est le lieu physique où des sources sont conservées. On le crée une "
            "fois, puis chaque source s'y rattache (obligatoirement à un dépôt et un seul) par son code : new source \"…\" repo D1. "
            "Le code (D1, D2…) est attribué par l'application. Deux dépôts ne peuvent pas "
            "avoir le même nom (majuscules et espaces ignorés) : l'erreur donne le code du "
            "dépôt existant. ls repositories donne les dépôts avec leur nombre de sources, "
            "ls sources of D1 les sources d'un dépôt, see D1 sa fiche. Là où un code de "
            "dépôt est attendu, on peut taper son nom (repo bas-rhin) et choisir dans le "
            "menu (help find).",
       examples=(
           'new repository "Archives départementales du Bas-Rhin" '
           'address "6 rue Philippe Dollinger, Strasbourg" url "https://archives.bas-rhin.fr"',
           '@ad67 = new repo "AD67"\n'
           'new source "Registre paroissial de Wissembourg" repo @ad67 ref "3 E 543/2"\n'
           'new source "Registre paroissial d\'Ittenheim" repo @ad67 ref "3 E 215/4"',
           'ls repositories',
           'ls sources of D1',
       ),
       see=("source", "ls", "see"),
       aliases=("repo", "repositories", "dépôt", "dépôts", "archives", "bibliothèque")),

    _T("source", "source : créer une source", "Couche source",
       "un document consulté (acte, registre, livre, site)",
       signature='[@nom =] new source "titre" repository|repo DÉPÔT [type "…"] [classification|classif original|derivative|authored] '
                 '[reference|ref "…"] [url "…"] [:]',
       syntax='[@nom =] new source "titre"\n'
              '    repository | repo DÉPÔT\n'
              '    [type "type de source"]\n'
              '    [classification | classif original | derivative | authored]\n'
              '    [reference | ref "cote, référence"]\n'
              '    [url "adresse"]\n'
              '    [:   puis ses citations, indentées]',
       text="new source crée une source, le document lui-même. repository est obligatoire, les autres clauses sont facultatives, dans "
            "n'importe quel ordre. classification (ou son abréviation classif) indique si "
            "c'est l'original, une copie ou une transcription (derivative), ou un travail "
            "d'auteur (authored). repository (ou "
            "son abréviation repo) rattache la source à son dépôt, le lieu où elle est "
            "conservée (une source a un dépôt et un seul), créé auparavant avec new repository (help repository). reference (ou "
            "son abréviation ref) indique la cote de la source dans ce dépôt. Le code (S1, "
            "S2…) est attribué par l'application et affiché à la création. Terminée par "
            "« : », la création ouvre directement le bloc des citations de la source.",
       examples=(
           'new source "Registre des naissances de Strasbourg, 1986" repo D1 '
           'type "civil registration" classification original',
           '@ad67 = new repository "Archives départementales du Bas-Rhin"\n'
           'new source "Registre paroissial de Wissembourg, 1750-1760" '
           'repo @ad67 reference "3 E 543/2"',
           'new source "Bible familiale" repo D2 classif derivative',
           'new source "Registre des naissances de Strasbourg, 1986" repo D1 classification original:\n'
           '    new citation locator "acte n° 1234"\n'
           '        text "Frédéric Specht, né le 31 mai 1986"',
       ),
       see=("repository", "citation", "from", "ls"),
       aliases=("sources", "document", "registre", "acte")),

    _T("citation", "citation : citer un passage d'une source", "Couche source",
       "un passage précis d'une source (page, acte, folio)",
       signature='[@nom =] new citation of SOURCE [locator "…"] [text "…"] [:]   '
                 '(dans un bloc de source : sans of)',
       syntax='[@nom =] new citation of SOURCE [locator "emplacement"] [text "transcription"] [:]\n'
              '\n'
              'dans le bloc d\'une source (sans of) :\n'
              '    [@nom =] new citation [locator "emplacement"] [text "transcription"] [:]\n'
              '\n'
              'transcription sur plusieurs lignes, entre triples guillemets :\n'
              '    text """\n'
              '        première ligne\n'
              '        deuxième ligne\n'
              '        """',
       text="Une citation désigne un endroit précis d'une source : locator dit où "
            "(page, numéro d'acte), text recopie ce qu'on y lit. Hors bloc, of SOURCE "
            "est obligatoire. Dans le bloc d'une source, la citation lui est rattachée et "
            "s'écrit sans of. Terminée par « : », la création ouvre le bloc de la "
            "citation, où se saisissent ses mentions et ses preuves. "
            "Une transcription qui garde ses retours à la ligne s'écrit entre triples "
            "guillemets \"\"\" … \"\"\" : le texte peut alors courir sur plusieurs lignes et "
            "contenir des guillemets simples sans échappement. Les lignes vides juste après "
            "les guillemets ouvrants et juste avant les fermants sont ignorées, de même que "
            "l'indentation commune aux lignes du texte. Dans la console, Entrée passe à la "
            "ligne tant que les guillemets ne sont pas refermés. Les triples guillemets "
            "valent partout où une chaîne est attendue (note, because…).",
       examples=(
           'new citation of S1 locator "acte n° 1234" '
           'text "Frédéric Specht, né le 31 mai 1986 à Strasbourg"',
           'new source "Registre paroissial d\'Ittenheim" repo D1:\n'
           '    new citation locator "folio 12" text "baptisé le 20 octobre 1986":\n'
           '        mentions @m\n'
           '        @m:\n'
           '            baptized on 20/10/1986 primary direct',
           'new citation of S1 locator "folio 12 v°" text """\n'
           '    L\'an mil sept cent quatre-vingt-six, le vingt octobre,\n'
           '    a été baptisé Jean, fils légitime de Joseph Specht\n'
           '    et d\'Anne Roth, son épouse.\n'
           '    """',
           'ls citations of S1',
       ),
       see=("source", "from", "mention", "verbs"),
       aliases=("citations", "extrait", "passage", "cite", "citer")),

    _T("place", "place : créer un lieu normalisé", "Couche source",
       "un lieu normalisé, utilisé par les conclusions (at L1)",
       signature='[@nom =] new place "nom" [type NOM] [in LIEU] [coords LAT LON]',
       syntax='[@nom =] new place "nom" [type NOM] [in LIEU_PARENT] [coords LATITUDE LONGITUDE]',
       text="Un lieu normalisé est une conclusion du chercheur : c'est lui que désigne "
            "at LIEU dans une conclusion. Une preuve garde au contraire le lieu tel "
            "qu'écrit (at \"texte\"). in rattache le lieu à un lieu parent, coords "
            "donne latitude et longitude en degrés décimaux. Code attribué : L1, L2…\n\n"
            "Là où un code de lieu est attendu (at LIEU, in LIEU_PARENT), on peut taper "
            "le nom du lieu (at stras, at ittenheim bas-rhin) : le menu propose les lieux "
            "dont le nom, avec celui des lieux qui le contiennent, a tous les mots tapés ; "
            "le choix met leur code (help find).",
       examples=(
           'new place "Strasbourg" type municipality coords 48.5734 7.7521',
           '@bas_rhin = new place "Bas-Rhin" type department\n'
           'new place "Ittenheim" type municipality in @bas_rhin',
           'ls places',
       ),
       see=("conclusion", "ls"),
       aliases=("lieu", "lieux", "places", "ville", "commune")),

    _T("from", "from : bloc rattaché à un objet", "Couche source",
       "un bloc indenté dont les éléments appartiennent à une source, une citation "
       "ou une question",
       signature="from CODE:  ou  new source|citation|question …:   puis éléments indentés",
       syntax='new source …:   ou   from SOURCE:      new citation …   (et son bloc)\n'
              'new citation …: ou   from CITATION:    mentions …   et   @mention: (preuves)\n'
              'new question …: ou   from QUESTION:    new conclusion, new hypothesis,\n'
              '                                        new search, new note (sans for QUESTION)',
       text="Une création de source, de citation ou de question terminée par « : » "
            "ouvre le bloc du nouvel objet. from CODE: (ou from @nom:) rouvre le bloc "
            "d'un objet existant. Les lignes suivantes, indentées de 4 espaces, "
            "appartiennent à l'objet. Ce qu'on peut y mettre dépend du type de l'objet. Dans la console, une ligne vide termine le bloc et "
            "l'exécute. Une ligne plus indentée que la précédente la prolonge (ligne "
            "de continuation). Un bloc n'écrit rien lui-même : chacun de ses éléments "
            "est une instruction. from ne prend que le code (ou le nom @) : le code "
            "dit déjà le type de l'objet.",
       examples=(
           'new source "Acte de naissance" repo D1 classification original:\n'
           '    new citation locator "acte n° 1234":\n'
           '        mentions @m\n'
           '        @m:\n'
           '            born on 31/05/1986 at "Strasbourg" primary direct',
           'from Q1:\n'
           '    new conclusion retained proved supported by E1',
       ),
       see=("citation", "verbs", "conclusion", "console"),
       aliases=("bloc", "block", "blocs", "indentation")),

    # ------------------------------------------------------------- evidence layer
    _T("mention", "mentions : les personnes nommées dans une citation", "Couche preuve",
       "les personnes telles qu'elles apparaissent dans une citation",
       signature="mentions @nom [as PERSONNE [STATUT] CONFIANCE [\"justification\"]] {, @nom …}",
       syntax="new citation …:   ou   from CITATION:\n"
              "    mentions @nom [identification] { , @nom [identification] }   (une mention par nom)\n"
              'identification : as PERSONNE [STATUT] CONFIANCE ["justification"]',
       text="Une mention représente une personne telle qu'elle apparaît dans le "
            "document, avant toute conclusion sur son identité. Elle n'existe que dans "
            "le bloc d'une citation, et se crée toujours avec un nom : mentions @jean, "
            "@marie, @pierre crée une mention par nom (virgules facultatives) et "
            "affiche le code attribué à chacune ; mentions @jean en crée une seule. "
            "Les preuves la désignent par @nom as ROLE. Si la personne existe déjà, as la "
            "relie aussitôt à la mention : mentions @jean as P1 proved, @paul. "
            "L'identification est alors retenue, sauf si un autre statut est écrit "
            "(as P1 proposed possible) ; la confiance est obligatoire. Les preuves "
            "écrites ensuite sous @jean: sont conclues pour la personne, comme après "
            "identify. Sinon, new person from @nom ou identify la relient plus tard à "
            "une personne.",
       examples=(
           'from C1:\n'
           '    mentions @jean, @marie, @pierre',
           'from C1:\n'
           '    mentions @jean',
           'from C1:\n'
           '    mentions @jean as P1 proved,\n'
           '        @anne as P2 probable "Même âge, même village",\n'
           '        @paul',
       ),
       see=("verbs", "person", "identify"),
       aliases=("mentions", "individu", "personnes nommées")),

    _T("verbs", "preuves : bloc de mention et verbes", "Couche preuve",
       "ce qu'une citation affirme d'une mention : un verbe (born, buried…), les autres "
       "mentions, la date et le lieu tels qu'écrits",
       signature="@MENTION:  puis  [@nom =] VERBE [MENTION [as Husband|Wife]] [on DATE] "
                 "[at \"lieu écrit\"] [age ÂGE] [primary|secondary] [direct|indirect] "
                 "[MENTION as ROLE] [MENTION as LIEN of MENTION] [first …] [last …] [note \"…\"]",
       syntax='new citation …:   ou   from CITATION:\n'
              '    mentions @sujet, @autre\n'
              '    @sujet:                                (bloc de mention, ou M7:)\n'
              '        [@nom =] VERBE [compléments]       (une ligne par preuve)\n'
              '            [primary | secondary] [direct | indirect]\n'
              '            [on DATE] [until DATE] [at "lieu tel qu\'écrit"]\n'
              '            [age ÂGE]          (âge de la dernière mention nommée)\n'
              '            [MENTION as ROLE] [MENTION as LIEN of MENTION]\n'
              '            [first "…"] [last "…"] [nickname "…"] [occupation "…"]\n'
              '            [attribute TYPE "valeur"] [note "…"]\n'
              '        [@nom =] is LIEN of MENTION [QUALITÉ]   (preuve de relation)\n'
              '\n'
              'verbe               type de fait   rôle du sujet\n'
              'born                Birth          Child\n'
              'baptized            Baptism        Baptized\n'
              'announced MENTION   Banns          Husband (MENTION : Wife)\n'
              'married MENTION     Marriage       Husband (MENTION : Wife)\n'
              'died                Death          Deceased\n'
              'buried              Burial         Deceased\n'
              'named "…" "…"       Name           Holder (prénom puis nom, ou first / last)\n'
              'worked as "…"       Occupation     Holder (profession)\n'
              'lived at "…"        Residence      Holder (lieu)\n'
              'testified           Judgment       Witness\n'
              'sued MENTION        Judgment       Plaintiff (MENTION : Defendant)\n'
              'judged              Judgment       Judge',
       text="Une preuve dit ce qu'une citation affirme, sans l'interpréter. Elle "
            "s'écrit dans le bloc d'une mention (@pierre: ou M7:), lui-même dans le "
            "bloc de sa citation (ou seul, par le code de la mention). Chaque ligne "
            "du bloc est une preuve et commence par un verbe, qui donne le type de "
            "fait et le rôle de la mention du bloc, le sujet : buried fait une "
            "inhumation (Burial) dont le sujet est le défunt (Deceased). married, "
            "announced et sued prennent une deuxième mention : @jean: married @anne "
            "fait de Jean l'époux et d'Anne l'épouse ; @anne: married @jean as Husband "
            "part de l'épouse. announced est la publication des bans (Banns) d'un "
            "mariage, avec les mêmes rôles : @jean: announced @anne. worked as \"tisserand\" donne la profession, lived at \"Barr\" "
            "le lieu. named \"Frédéric\" \"Specht\" donne le prénom puis le nom, toujours les "
            "deux ; named first \"Frédéric\" last \"Specht\" les nomme, dans l'ordre voulu, "
            "et permet de n'en donner qu'un. Les autres personnes du fait (témoin, déclarant, officiant…) "
            "s'écrivent MENTION as ROLE (help roles) ; les liens de famille (père, "
            "mère, conjoint, parrain…) s'écrivent MENTION as LIEN, vers le sujet, ou "
            "MENTION as LIEN of MENTION, et chacun devient une preuve de relation à "
            "part (help relations) ; une ligne is LIEN of MENTION (@pierre: is father "
            "of @joseph) en est une aussi. Ces clauses vont sur la ligne du verbe ou sur les "
            "lignes suivantes, plus indentées ; toutes les mentions viennent de la même "
            "citation et doivent avoir été créées avec mentions. Le sujet ne prend "
            "pas d'autre rôle dans la même preuve. primary/secondary est la "
            "qualité de l'information (témoin direct ou non), direct/indirect dit si "
            "elle répond directement à la question. La date peut garder sa forme "
            "écrite (written), le lieu reste du texte libre. age donne l'âge que le "
            "document attribue à la dernière mention nommée : le sujet (ou la "
            "mention de married, announced et sued) juste après le verbe, sinon la mention de "
            "la dernière clause MENTION as … ; en années (60y), mois (10m) et jours "
            "(5d), seuls ou combinés dans cet ordre (57y10m5d), un âge par mention "
            "et par preuve. Quand la mention a sa personne (new person from, identify … "
            "retained), l'âge crée une conclusion proposée, possible, sur la question "
            "Naissance : 60 ans le 31/05/1986 donne « vers 1926 », même si la "
            "question a déjà des conclusions. Les clauses sont séparées par des "
            "virgules facultatives.",
       examples=(
           'from C1:\n'
           '    mentions @fred\n'
           '    @fred:\n'
           '        born on 31/05/1986 written "31 mai 1986" at "Strasbourg" primary direct\n'
           '        named first "Frédéric" last "Specht" primary direct',
           'from C2:\n'
           '    mentions @jean, @marie\n'
           '    @jean:\n'
           '        married @marie age 21y on 18/06/1955 at "Ittenheim" primary direct\n'
           '            @jean as Husband age 25y',
           'from C4:\n'
           '    mentions @jean, @marie\n'
           '    @jean:\n'
           '        announced @marie on 02/06/1955 at "Ittenheim" primary direct',
           'from C3:\n'
           '    mentions @peter, @anna, @hans\n'
           '    @peter:\n'
           '        buried on 01/02/1665 at "Heiligenstein" age 60y primary direct\n'
           '            @anna as Widow, @hans as Witness',
       ),
       see=("mention", "roles", "relations", "dates", "attributes", "values", "conclusion"),
       aliases=("verbes", "verbe", "preuve", "preuves", "fait", "faits", "naissance",
                "baptême", "mariage", "bans", "publication", "décès", "inhumation", "primary", "secondary",
                "direct", "indirect", "âge", "age", "born", "baptized", "announced", "married",
                "died", "buried", "named", "worked", "lived", "testified", "sued",
                "judged")),

    # ------------------------------------------------------------- conclusion layer
    _T("person", "new person : créer une personne", "Couche conclusion",
       "une personne conclue, souvent créée à partir d'une mention",
       signature='[@nom =] new person [from MENTION CONFIANCE ["justification"]]',
       syntax='[@nom =] new person [from MENTION CONFIANCE ["justification"]]',
       text="Une personne est une conclusion : l'individu que le chercheur pense "
            "reconnaître derrière une ou plusieurs mentions. new person from M1 crée la "
            "personne et une identification retenue de M1, avec un niveau de "
            "confiance (proved, probable, possible, improbable). Les autres mentions "
            "se rattachent ensuite avec identify. Le nom, la naissance, etc. ne sont "
            "pas des attributs de la personne : ce sont des conclusions (new question puis "
            "new conclusion). Chaque personne créée reçoit aussitôt les questions par défaut "
            "(Name, Birth, Death et Relationship au départ, à changer avec set default "
            "questions ; Relationship donne deux questions, « Père de … » et « Mère de "
            "… »), liées "
            "à la personne (about), avec un libellé généré à partir du nom écrit dans la "
            "mention : « Naissance de Jean Muller » (à défaut, le code de la personne). "
            "Une autre question s'ajoute ensuite avec new question TYPE about P. Si la personne a un nom "
            "local (@jean), chaque question en reçoit un : @jean_name, @jean_birth…, "
            "utilisable aussitôt dans from @jean_birth:. Les preuves de relation de la "
            "mention (père, conjoint, enfants…) deviennent des conclusions de relation "
            "proposées dès que chaque mention liée a sa personne. En attendant, la chronologie de see P les montre "
            "avec leur code M, et la console web propose de créer leurs personnes "
            "(new person from M… proved). Les conclusions déjà faites dont la preuve "
            "principale cite la mention sont complétées : la personne y prend le rôle de "
            "la mention (père, mère…), sauf si la conclusion est écartée, si ses "
            "participants ont été écrits dans new conclusion, ou si le rôle est déjà tenu ; "
            "le message de création le dit. Chaque preuve où la mention est le sujet "
            "est conclue sur la question de même type de la personne (conclusion "
            "proposée, possible), comme avec identify.",
       examples=(
           '@fred = new person from M1 proved "Personne créée à partir de l\'acte de naissance."',
           '@jean = new person from @m_jean proved',
           '@marie = new person from @m_marie probable',
           'new person',
           'see P1',
       ),
       see=("identify", "question", "set", "conclusion", "see", "example"),
       aliases=("personne", "personnes", "individu", "persons")),

    _T("set", "set default questions : questions créées par défaut", "Couche conclusion",
       "choisir les questions créées avec chaque nouvelle personne",
       signature='set default questions TYPE {, TYPE} | none',
       syntax='set default questions TYPE_DE_FAIT { , TYPE_DE_FAIT }\n'
              'set default questions none',
       text="Remplace la liste des types de faits dont chaque création de personne "
            "(new person, new person from M, carte Personnes liées) crée une question. Le réglage "
            "est gardé dans la base (il vaut pour toutes les sessions) ; au départ : Name, "
            "Birth, Death, Relationship (les questions « Père de … » et « Mère de … »). "
            "none vide la liste : les personnes sont alors créées sans "
            "question.",
       examples=(
           'set default questions Name, Birth, Baptism, Marriage, Death, Burial, Relationship',
           'set default questions none',
       ),
       see=("person", "question", "values"),
       aliases=("default", "défaut", "réglage", "préselection", "présélection")),

    _T("identify", "identify : relier une mention à une personne", "Couche conclusion",
       "dire qu'une mention désigne une personne",
       signature='identify MENTION as PERSONNE [retained|proposed|rejected] CONFIANCE '
                 '["justification"]',
       syntax='identify MENTION as PERSONNE [STATUT] CONFIANCE ["justification"]',
       text="identify rattache une mention à une personne. Le statut vaut proposed "
            "s'il est omis ; une mention n'a qu'une identification retenue à la fois. "
            "Une mention peut aussi être identifiée dès sa déclaration (mentions @jean as "
            "P1 proved), retenue par défaut. "
            "Plusieurs identifications concurrentes d'une même mention sont "
            "possibles : on en retient une avec retain M2 as P1. Une identification "
            "retenue complète les conclusions déjà faites à partir de la preuve de la "
            "mention, comme new person from M1. Elle conclut aussi chaque preuve où la "
            "mention est le sujet (born, buried, worked as…) : une conclusion "
            "proposée, possible, sur la question de même type que la personne a déjà "
            "(Profession de Johann), avec ce que new conclusion reprendrait de la preuve. "
            "Sans question de ce type, rien n'est conclu ; une preuve écrite après "
            "l'identification est conclue de même.",
       examples=(
           'identify M2 as P1 retained probable\n'
           '    "Même nom, même date et même lieu de naissance que M1."',
           'identify M3 as P1 proposed possible "Même nom ; la date diffère d\'un jour."',
       ),
       see=("person", "retain", "values"),
       aliases=("identification", "identifier", "rattacher", "relier")),

    _T("question", "new question : poser une question de recherche", "Couche conclusion",
       "un fait à établir (naissance de X, nom de X), qui regroupe les conclusions",
       signature='[@nom =] new question TYPE ["libellé"] [about PERSONNE {, PERSONNE}] [on DATE] [until DATE] [:]',
       syntax='[@nom =] new question TYPE_DE_FAIT ["libellé"] [about PERSONNE { , PERSONNE }] [on DATE] [until DATE] [:]',
       text="Une question porte sur un type de fait (Birth, Name…) et regroupe les "
            "conclusions qui y répondent, y compris les conclusions concurrentes. "
            "about relie la question aux personnes concernées. Les conclusions se "
            "saisissent dans le bloc de la question (création terminée par « : », ou "
            "from QUESTION:) ou avec new conclusion for QUESTION. Le libellé est facultatif : "
            "omis, il est généré à partir du type de fait et des noms des personnes "
            "(« Naissance de Jean Muller », « Mariage de Jean Muller et Marie Roth ») ; "
            "sans personne, c'est le type de fait seul (« Naissance »). Une question précise "
            "n'a qu'une réponse : une profession, une résidence ou un nom qui changent se "
            "cherchent sur plusieurs questions bornées dans le temps par on et until "
            "(« Profession de Jean Muller en 1785 », « Nom de Jean Muller après 1918 »). "
            "Les questions d'un même type d'une personne forment un groupe dans see P ; "
            "celle sans borne est la principale. Une preuve de profession ou de résidence "
            "datée crée d'elle-même la question de son année.",
       examples=(
           'new question Birth about P1:\n'
           '    new conclusion retained proved supported by E1',
           'new question Marriage about P2, P3',
           'new question Name "Nom de jeune fille de Marie" about P3',
           'new question Occupation about P1 on 1785',
           'new question Name about P1 on after 1918',
       ),
       see=("conclusion", "from", "ls", "values"),
       aliases=("questions", "recherche", "problème")),

    _T("conclusion", "new conclusion : conclure sur une question", "Couche conclusion",
       "la réponse du chercheur à une question, reprise de sa preuve principale",
       signature="[@nom =] new conclusion [for QUESTION] [STATUT] CONFIANCE [clauses…] "
                 "supported by PREUVE {, PREUVE} [because \"…\"]",
       syntax='[@nom =] new conclusion for QUESTION [STATUT] CONFIANCE [clauses…] supported by PREUVE…\n'
              'dans le bloc d\'une question (sans for QUESTION) :\n'
              '    [@nom =] new conclusion [STATUT] CONFIANCE [clauses…] supported by PREUVE…\n'
              '\n'
              'clauses facultatives, reprises de la preuve principale si absentes :\n'
              '           PERSONNE as ROLE   PERSONNE as LIEN of PERSONNE\n'
              '           on DATE   until DATE   at LIEU\n'
              '           first/last/nickname/occupation "…"   attribute TYPE "…"\n'
              'autres :   note "…"   refuted by PREUVE {, PREUVE}   because "justification"',
       text="Une conclusion répond à une question : elle reprend un fait sous forme "
            "structurée (personnes et rôles, date, lieu normalisé, attributs). "
            "supported by est obligatoire, la première preuve listée est la preuve "
            "principale ; refuted by liste les preuves contraires. La confiance est "
            "obligatoire, le statut vaut proposed s'il est omis, et une question n'a "
            "qu'une conclusion retenue. "
            "Ce que la conclusion n'écrit pas est repris de la preuve principale : "
            "chaque mention devient la personne de son identification retenue, avec "
            "son rôle ; la date ; le lieu normalisé dont le nom est celui du lieu écrit "
            "dans la preuve ; les attributs (prénom, nom…). Une clause écrite remplace "
            "toute sa catégorie : avec on, la date n'est pas reprise, mais les personnes "
            "et le lieu le sont. Si la preuve a un autre type de fait que la question "
            "(une naissance conclue d'un baptême), seules les personnes sont reprises, "
            "par leur rôle principal (baptisé devient enfant ; témoins et officiant sont laissés) : "
            "date et lieu s'écrivent. Les valeurs sont copiées. Une mention principale "
            "(enfant, baptisé, défunt, époux, épouse, titulaire) sans identification "
            "retenue est une erreur ; une autre mention non identifiée, ou un lieu "
            "écrit sans lieu normalisé de même nom, est laissé de côté et signalé ; "
            "la mention laissée est ajoutée plus tard, quand sa personne est créée "
            "(new person from M2) ou son identification retenue. "
            "Une conclusion automatique (proposée, possible, créée quand la mention "
            "a reçu sa personne) restée telle quelle est remplacée par la conclusion "
            "écrite qui cite sa preuve dans supported by : la conclusion écrite "
            "prend son code si c'est sa preuve principale. "
            "Une relation (père, mère, conjoint, parrain…) se conclut sur une question "
            "de type Relationship : la conclusion reprend le lien de sa preuve de "
            "relation principale entre les personnes des deux mentions (P1 père de "
            "P3), et le complète quand une mention reçoit sa personne ; PERSONNE as "
            "LIEN of PERSONNE l'écrit. Un lien n'est permis que dans la conclusion "
            "d'une relation. La plupart des conclusions de relation se font seules : "
            "dès que les deux mentions d'une preuve de relation ont leur personne, une "
            "conclusion proposée, probable, est créée sur la question du lien (« Père "
            "de Joseph Specht », créée si besoin), ou la preuve s'ajoute à la "
            "conclusion qui dit déjà ce lien (help relations). Le "
            "message de création dit ce qui a été repris. Ici at désigne un lieu "
            "normalisé (code L…), pas un texte. Partout, un code peut se chercher par "
            "son nom : at stras, supported by naissance jean, P1 as Father of michel "
            "(help find).",
       examples=(
           'from Q1:\n'
           '    new conclusion retained proved supported by E1, E3\n'
           '        because "L\'acte de naissance l\'indique ; le baptême le confirme."',
           'new conclusion for Q2 retained proved supported by E2',
           'new question Birth "Naissance de Jean Specht" about P3:\n'
           '    new conclusion retained proved on 11/03/1755, at L1 supported by E7',
           'new conclusion for Q1 proposed possible P1 as Child, on 30/05/1986\n'
           '    supported by E6 refuted by E1 because "Source dérivée ; contredit K1."',
           'new question Relationship "Père de Joseph Specht" about P3:\n'
           '    new conclusion retained proved P1 as Father of P3 supported by E4, E9',
       ),
       see=("question", "hypothesis", "retain", "link", "dates", "attributes", "values"),
       aliases=("conclusions", "conclure", "conclude", "supported", "refuted",
                "because", "reprise")),

    _T("hypothesis", "new hypothesis : poser une hypothèse de recherche", "Couche conclusion",
       "une réponse envisagée à une question, sans aucune preuve : elle oriente la recherche",
       signature='[@nom =] new hypothesis [for QUESTION] [clauses…] because "raisonnement"',
       syntax='[@nom =] new hypothesis for QUESTION [clauses…] because "…"\n'
              'dans le bloc d\'une question (sans for QUESTION) :\n'
              '    [@nom =] new hypothesis [clauses…] because "…"\n'
              '\n'
              'clauses facultatives :\n'
              '           PERSONNE as ROLE   PERSONNE as LIEN of PERSONNE\n'
              '           on DATE   until DATE   at LIEU\n'
              '           first/last/nickname/occupation "…"   attribute TYPE "…"   note "…"\n'
              '\n'
              'confirm H… [STATUT] CONFIANCE [clauses…] supported by PREUVE… [because "…"]\n'
              'abandon H… [refuted by PREUVE|DÉMARCHE {, …}] [because "…"]\n'
              'reopen H…',
       text="Une hypothèse (code H…) n'est pas une conclusion : aucune preuve ne la "
            "soutient. Une conclusion exige une preuve, une hypothèse exige un "
            "raisonnement : because est obligatoire. Elle n'a ni confiance ni statut "
            "retenue, proposée, écartée (ils mesurent des preuves) : elle est ouverte, "
            "confirmée ou abandonnée. supported by, refuted by, un statut ou une "
            "confiance y sont des erreurs. Où chercher est une démarche à faire : "
            "new search in SOURCE for H1 (help search). Sans "
            "PERSONNE as ROLE, les personnes de la question prennent son rôle principal "
            "(enfant, défunt, titulaire ; époux ou épouse selon le sexe connu). "
            "Un lien (P7 as Father of P1) n'est permis que sur une question de type "
            "Relationship. "
            "confirm H crée une conclusion sur la question de l'hypothèse, exactement "
            "comme new conclusion : ce qui n'est pas écrit est repris de la preuve principale, "
            "pas de l'hypothèse, car c'est la preuve qui fait foi ; l'hypothèse passe "
            "confirmée et renvoie à la conclusion (« devenue K7 ») ; le message signale "
            "l'écart entre l'hypothèse et la conclusion. abandon H la clôt, avec les "
            "preuves qui la réfutent, ou les démarches qui n'ont rien trouvé (néant) ; reopen H rouvre une hypothèse abandonnée (une "
            "hypothèse confirmée ne se rouvre pas : on agit sur sa conclusion). "
            "Rien n'est automatique : une preuve nouvelle ne confirme ni ne réfute une "
            "hypothèse d'elle-même. "
            "Les hypothèses n'apparaissent que dans la section Questions de see P "
            "(lignes hachurées sous les conclusions de leur question), dans see Q "
            "(sous les conclusions) et dans ls hypotheses ; jamais dans le titre, la "
            "frise, la chronologie, la famille ni see E. see H1 montre le cheminement "
            "de sa question. undo défait une saisie d'hypothèse comme les autres.",
       examples=(
           'from Q3:\n'
           '    new hypothesis on between 1796 and 1811 at L1\n'
           '        because "Dernier acte connu à Ittenheim en 1796."',
           'new hypothesis for Q4 P7 as Father of P1 because "Seul Specht marié à Ittenheim vers 1750."',
           'confirm H1 retained probable on 14/02/1803, at L1 supported by E50',
           'abandon H2 refuted by E36 because "Parrain le 02/03/1796."',
           'abandon H5 refuted by R3',
           'reopen H2',
           'ls hypotheses of P1',
       ),
       see=("conclusion", "question", "search", "ls", "see", "undo"),
       aliases=("hypothesize", "hypothèse", "hypothèses", "hypotheses", "confirm",
                "abandon", "reopen", "piste", "confirmer", "abandonner")),

    _T("search", "new search, new note, close, suspend : le journal de recherches", "Couche conclusion",
       "noter les démarches (y compris sans résultat), ce qui reste à faire, des notes datées "
       "et l'état d'une question",
       signature='[@nom =] new search in SOURCE|"…" [for QUESTION|H… {, …}] [locator "…"] '
                 '[dated DATE] [found [C…] | nothing | pending | unavailable] [note "…"]',
       syntax='[@nom =] new search in SOURCE [for QUESTION|HYPOTHÈSE {, …}] [locator "partie examinée"]\n'
              '         [dated JJ/MM/AAAA] [found [CITATION {, CITATION}] | nothing | pending | unavailable]\n'
              '         [note "…"]\n'
              '[@nom =] new search in "ce qu\'on cherche, sans source" for QUESTION …\n'
              'complete R… [dated DATE] found|nothing|pending|unavailable [note "…"]\n'
              'dans le bloc d\'une question (for facultatif) :\n'
              '    new search in SOURCE …\n'
              '    new note "note" [dated DATE]\n'
              '\n'
              'new note for QUESTION "note" [dated DATE]\n'
              'close QUESTION [because "synthèse"]\n'
              'suspend QUESTION because "pourquoi la recherche attend"\n'
              'reopen QUESTION\n'
              'ls todo [of PERSONNE | QUESTION | SOURCE]\n'
              'ls searches [of PERSONNE | QUESTION | SOURCE]',
       text="Une démarche (code R…) dit : j'ai consulté (ou je dois consulter) telle "
            "source pour telle question. Le résultat : found (trouvé, avec les citations "
            "obtenues : found C37), nothing (néant : la recherche négative, qui compte "
            "autant que les autres), pending (en attente : demande envoyée, document "
            "commandé), unavailable (lacune : registre manquant, détruit, illisible). "
            "Sans résultat, la démarche est à faire : c'est le plan de recherche. "
            "complete R5 nothing (ou found, pending, unavailable) donne plus tard le "
            "résultat d'une démarche à faire ou en attente ; une démarche faite ne change "
            "plus, on en écrit une nouvelle. La source est un code S… (créez la source "
            "au besoin, même sans citation : son dépôt et sa cote servent à ls todo), "
            "ou un texte libre pour ce qui n'est pas une source (« interroger la cousine "
            "Marthe »). locator dit la partie examinée (« sépultures 1790-1795 ») : c'est "
            "ce qui rend un néant probant. for nomme les questions et les hypothèses "
            "visées (une hypothèse amène sa question) ; dans le bloc d'une question, "
            "la question est sous-entendue. dated donne le jour de la démarche "
            "(par défaut aujourd'hui) ; une démarche à faire n'a pas de date. "
            "Une démarche qui n'a rien trouvé peut réfuter une hypothèse : "
            "abandon H2 refuted by R1. "
            "new note for QUESTION ajoute à une question une note datée (code N…) : une réflexion qui "
            "n'est ni une conclusion ni une hypothèse. "
            "L'état d'une question : en cours ; résolue, d'elle-même quand une conclusion "
            "est retenue et que rien ne reste ouvert (aucune hypothèse ouverte, aucune "
            "démarche à faire ou en attente), ou par close Q (qui demande une conclusion "
            "retenue ; because en donne la synthèse) ; en sommeil, par suspend Q (because "
            "obligatoire). reopen Q la remet en cours. "
            "Le journal d'une question réunit, datés, les démarches, les notes et ce "
            "qui est arrivé à la question, à ses conclusions (proposée, retenue, écartée) "
            "et à ses hypothèses (ouverte, confirmée, abandonnée), noté automatiquement. "
            "Il se déplie sous chaque question dans see P (« ▸ Journal »), et figure "
            "dans see Q. see S montre les démarches faites dans la source, néants "
            "compris. ls todo donne les démarches à faire et en attente, groupées par "
            "dépôt (pour préparer une visite aux archives) ; ls searches toutes les "
            "démarches. see R1 et see N1 montrent la question de la démarche ou de la note.",
       examples=(
           'from Q3:\n'
           '    new search in S3 locator "sépultures 1790-1795" dated 05/12/2026 nothing\n'
           '        note "Registre complet, aucune sépulture."\n'
           '    new search in S15 for H1\n'
           '    new note "Catherine Weber dite veuve en 1811 : borne haute."',
           'new search in S8 for Q3 dated 06/12/2026 found C37',
           'new search in "Courriel aux AD67 : 3 E 215/5" for Q3 pending',
           'complete R5 dated 12/12/2026 nothing',
           'new note for Q3 "Voir aussi les tables des successions." dated 08/12/2026',
           'close Q2 because "Acte de baptême explicite : né la veille."',
           'suspend Q60 because "Attendre la numérisation des registres protestants."',
           'reopen Q60',
           'ls todo',
           'ls searches of S3',
       ),
       see=("hypothesis", "question", "ls", "see", "source"),
       aliases=("searches", "recherche", "recherches", "démarche", "démarches", "journal",
                "note", "log", "complete", "note datée", "close", "suspend", "todo", "à faire", "néant",
                "recherche négative", "plan de recherche", "résolue", "sommeil")),

    # ------------------------------------------------------------- revision
    _T("retain", "retain, reject, propose : changer un statut", "Révision",
       "retenir, écarter ou proposer une conclusion ou une identification",
       signature="retain|reject|propose CONCLUSION   ou   "
                 "retain|reject|propose MENTION as PERSONNE",
       syntax='retain CONCLUSION   reject CONCLUSION   propose CONCLUSION\n'
              'retain MENTION as PERSONNE   (même chose pour reject et propose)',
       text="Ces instructions changent le statut d'une conclusion (K…) ou d'une "
            "identification (MENTION as PERSONNE). Une question n'a qu'une conclusion "
            "retenue : pour en retenir une autre, il faut d'abord écarter (reject) "
            "l'ancienne. De même pour les identifications d'une mention.",
       examples=(
           'reject K1\nretain K4',
           'retain M3 as P1',
           'propose K2',
       ),
       see=("link", "conclusion", "identify", "values"),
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
       see=("retain", "conclusion", "undo"),
       aliases=("lien", "liens", "replaces", "derives", "remplace")),

    _T("undo", "undo, redo : annuler la dernière saisie", "Révision",
       "annuler la dernière saisie qui a modifié la base, ou la refaire",
       signature='undo | redo   (seul dans la saisie)',
       syntax='undo\n'
              'redo',
       text="undo annule la dernière saisie qui a modifié la base : tout ce qui a été "
            "envoyé en une fois, une ligne, un bloc entier ou un fichier .load, avec ce "
            "que l'application a créé en même temps (questions par défaut, conclusions "
            "complétées, naissance calculée, preuves de relation). Les see, ls, pin "
            "et help ne comptent pas : undo annule la dernière saisie qui a écrit "
            "quelque chose. Si une saisie s'est arrêtée sur une erreur, undo annule ce "
            "qui avait déjà été enregistré. undo répété remonte les saisies une à une. "
            "redo refait la dernière saisie annulée ; toute nouvelle saisie qui modifie "
            "la base efface ce qui pouvait être refait. L'historique de la base est gardé "
            "dans la base : undo fonctionne aussi après un redémarrage du serveur (il est "
            "vidé quand une nouvelle version change le schéma). Un code annulé est "
            "réattribué au prochain objet créé ; dans la conversation et les épingles, "
            "il apparaît grisé et barré. Les noms @ des objets annulés sont oubliés. "
            "Après undo, la flèche Haut rappelle la saisie annulée : on la corrige et on "
            "la renvoie. undo et redo s'écrivent seuls dans leur saisie.",
       examples=('undo', 'redo'),
       see=("retain", "console", "codes"),
       aliases=("annuler", "annulation", "défaire", "refaire", "redo", "retour")),

    # ------------------------------------------------------------- queries
    _T("ls", "ls : lister des objets", "Requêtes",
       "lister les dépôts, les sources, les lieux, les citations, les questions, les preuves ou les hypothèses",
       signature="ls repositories | ls sources [of DÉPÔT] | ls places | ls citations [of SOURCE] "
                 "| ls questions [of PERSONNE] | ls evidences [of CODE] "
                 "| ls hypotheses [of PERSONNE] | ls todo [of CODE] | ls searches [of CODE]",
       syntax="ls repositories\nls sources [of DÉPÔT]\nls places\nls citations [of SOURCE]\n"
              "ls questions [of PERSONNE]\n"
              "ls evidences [of CITATION | SOURCE | PERSONNE]\n"
              "ls hypotheses [of PERSONNE]\n"
              "ls todo [of PERSONNE | QUESTION | SOURCE]\n"
              "ls searches [of PERSONNE | QUESTION | SOURCE]",
       text="Requêtes en lecture seule, dans l'ordre de création. ls repositories donne "
            "les dépôts et leur nombre de sources, ls sources of D1 les sources d'un "
            "dépôt. ls citations of S1 "
            "se limite aux citations d'une source. ls questions of P1 donne les "
            "questions liées à une personne, comme la section Questions de see P : "
            "celles qui la concernent (about) et celles dont une conclusion lui donne "
            "le rôle principal (enfant, baptisé, défunt, époux, épouse, titulaire) ; "
            "une question où elle n'est que père, mère, témoin… n'y figure pas, "
            "dans le même ordre que see (par type de fait). Colonnes des questions : code, type de fait, libellé, nombre "
            "de conclusions et conclusion retenue. ls evidences donne les preuves : "
            "toutes, celles d'une citation (of C1), d'une source (of S1) ou d'une "
            "personne (of P1 : les preuves où figure une mention identifiée à la "
            "personne, identification non écartée, avec son rôle dans la colonne rôle). "
            "Colonnes des preuves : code, type, qualité, nature (type de preuve), date "
            "(JJ/MM/AAAA), lieu tel qu'écrit, citation. Le résultat est en français : "
            "titres, colonnes et valeurs (types de fait, rôles, qualité, nature, "
            "classification), comme see ; les mots-clés à saisir restent en anglais. "
            "ls hypotheses donne la liste de recherche : les hypothèses, ouvertes "
            "d'abord, avec leur question, ce qu'elles envisagent, leur état et les "
            "démarches à faire ; of P1 se limite aux questions de la personne, comme see. "
            "ls todo donne les démarches à faire et en attente, groupées par dépôt ; "
            "ls searches toutes les démarches, à faire d'abord puis les plus récentes "
            "(help search).",
       examples=("ls repositories", "ls sources", "ls sources of D1", "ls places", "ls citations", "ls citations of S1",
                 "ls questions", "ls questions of P1", "ls evidences",
                 "ls evidences of C1", "ls evidences of P1", "ls hypotheses of P1",
                 "ls todo", "ls searches of P1"),
       see=("see", "repository", "source", "citation", "place", "question", "verbs"),
       aliases=("lister", "liste", "requête", "requêtes", "query", "sources",
                "places", "citations")),

    _T("see", "see : fiche d'une personne, d'une source, d'une citation, d'une mention, d'une preuve ou d'une question", "Requêtes",
       "dossier d'une personne (identifications, questions, preuves), fiche d'une source, "
       "d'une citation, d'une mention, d'une preuve ou d'une question",
       signature="see CODE   (personne P, dépôt D, source S, citation C, mention M, preuve E, "
                 "question Q, hypothèse H, démarche R, note N)",
       syntax="see PERSONNE\nsee DÉPÔT\nsee SOURCE\nsee CITATION\n"
              "see MENTION\nsee PREUVE\nsee QUESTION\n"
              "see HYPOTHÈSE\nsee DÉMARCHE\nsee NOTE",
       text="see prend le code seul : le code dit le type de la fiche (see P1, "
            "see S1) ; see n'accepte qu'un code (pour trouver une personne par son nom : "
            "help find). see P1 affiche le dossier d'une personne : son nom retenu en titre (dans la console "
            "web, suivi sur la même ligne de sa naissance, à défaut son baptême, et de son décès, "
            "à défaut son inhumation, puis la chronologie de sa famille en lignes de vie), chaque question qui "
            "la concerne (dont ses questions de nom) avec ses conclusions et les preuves "
            "pour et contre, puis les mentions qui lui sont rattachées (avec leur citation). Les questions sont triées par type : Name, Birth, Baptism, "
            "Banns, Marriage, Death, Burial, puis les autres types ; à type égal, dans l'ordre "
            "de création. see D1 affiche la fiche d'un dépôt : son nom, son adresse, un bouton "
            "« consulter ↗ » qui ouvre son url, et ses sources. see S1 affiche la fiche d'une source : son titre, son type, "
            "sa classification, son dépôt, sa référence, un bouton « consulter ↗ » en haut à droite qui ouvre son url, ses citations (référence, début du "
            "texte, nombre de mentions et de preuves), puis les personnes identifiées par "
            "ses mentions (avec la mention, la citation, le statut et la confiance). "
            "see C1 affiche la fiche d'une citation : sa source (un "
            "bouton « consulter ↗ » ouvre son url), sa référence et son texte, ses mentions (avec le nom écrit et les personnes "
            "identifiées) et, sous chaque mention, les preuves où elle figure avec son rôle. "
            "see E1 affiche la fiche d'une preuve : type de fait, date (jour en premier et "
            "telle qu'écrite), lieu, qualité, nature et valeurs, sa source et sa citation avec "
            "les mentions qui y figurent (rôle et personnes), la transcription, puis les "
            "conclusions qu'elle soutient ou réfute. see M1 affiche la fiche d'une mention : le nom écrit, son nom "
            "local (@nom) s'il a été donné dans la session, sa citation et sa source "
            "d'origine, les preuves où elle intervient (avec son rôle), puis les personnes "
            "auxquelles elle est identifiée (statut, confiance, justification). "
            "see Q1 affiche le cheminement d'une question, en colonnes de gauche à droite : "
            "la question, ses conclusions concurrentes (la retenue d'abord, avec statut, "
            "confiance et justification), les preuves qui les soutiennent (trait vert, épais "
            "pour la preuve principale) ou les réfutent (pointillé rouge), leurs citations et "
            "sources, puis les mentions et les personnes identifiées ; des flèches violettes "
            "montrent les liens entre conclusions (remplace, découle de), y compris vers une "
            "conclusion d'une autre question. "
            "Dans see P, chaque question porte son état sous son libellé (en cours, "
            "résolue, en sommeil) et se termine par son journal (« ▸ Journal », déplié "
            "quand la question est en cours et a des démarches à faire) : les démarches "
            "à faire, puis, datées et de la plus récente à la plus ancienne, les "
            "démarches faites ou en attente, les notes et ce qui est arrivé aux "
            "conclusions, aux hypothèses et à la question. see Q montre son état et son "
            "journal sous le cheminement, see S les démarches faites dans la source ; "
            "see H, see R et see N montrent la question de l'hypothèse, de la "
            "démarche ou de la note (help search). "
            "Les lieux et les conclusions n'ont pas de fiche. La fiche "
            "est en français : statuts (retenue, proposée, écartée), confiance (prouvée, "
            "probable…), qualité, types de fait et rôles de base sont traduits ; les "
            "mots-clés à saisir restent en anglais.",
       examples=("see P1", "see S1", "see C1", "see M1", "see E1", "see Q1"),
       see=("ls", "person", "source", "citation", "search"),
       aliases=("afficher", "dossier", "fiche", "voir")),

    _T("find", "find : chercher en direct une personne, une mention, une source ou une citation", "Requêtes",
       "recherche en direct dans le menu de la complétion ; un code se cherche aussi par son nom",
       signature="find MOTS   (choisir un résultat dans le menu)",
       syntax="find MOTS",
       text="find cherche pendant la frappe : dès les premières lettres, le menu de la "
            "complétion propose les résultats, groupés par type : Personnes, Mentions, "
            "Dépôts, Sources, Citations. Un résultat est proposé quand il contient tous les mots "
            "tapés, dans n'importe quel ordre et même partiellement, sans tenir compte des "
            "majuscules ni des accents (muller trouve Müller). Une personne est cherchée "
            "par ses noms conclus et les noms écrits dans les mentions identifiées à elle ; "
            "une mention par le nom écrit ; un dépôt par son nom et son adresse ; "
            "une source par son titre, sa référence et son "
            "dépôt ; une citation par sa référence et sa transcription. Chaque ligne donne "
            "le code et le libellé, puis : pour une personne sa naissance et son décès, "
            "pour une mention sa citation, sa source et ses personnes, pour une source sa "
            "référence et son dépôt, pour une citation sa source et le passage trouvé. "
            "Haut et Bas choisissent, Entrée ou un clic ouvre la fiche (see P1, "
            "see M3…), Échap ferme le menu. Au plus 20 résultats par groupe. "
            "Envoyée telle quelle, find dit seulement combien de résultats il y a.\n\n"
            "Un code se cherche de la même façon partout où une instruction l'attend : "
            "au lieu du code, taper des mots (at stras, about spe, supported by naissance "
            "jean, identify muller, retain M1 as jean mul, from naissance "
            "jean, P1 as Father of michel). Le menu propose les objets du type attendu qui "
            "contiennent tous les mots, groupés par type quand plusieurs sont permis ; Entrée "
            "ou un clic remplace les mots tapés par le code choisi, et la saisie continue. "
            "On cherche une personne par ses noms, une mention par son nom écrit, un dépôt "
            "par son nom ou son adresse, une source "
            "par son titre, sa référence ou son dépôt, une citation par sa référence ou sa "
            "transcription, un lieu par son nom et ceux des lieux qui le contiennent, une "
            "question, une conclusion ou une hypothèse par le libellé de sa question (et sa "
            "justification, sa note, son lieu), une preuve par son type de fait (en anglais "
            "ou en français), les noms écrits de ses mentions, son lieu écrit, sa citation "
            "et sa source, une démarche par sa source, son objet et la partie examinée, une "
            "note par son texte. Dans un bloc from C1:, seules les mentions de la citation "
            "sont proposées. Un début de code (P, P1) ou un nom @ garde la complétion des "
            "codes, qui montre le nom de chacun. see n'accepte qu'un code : pour trouver une "
            "fiche, c'est find.",
       examples=("find specht", "find jean mul", "find ittenheim"),
       see=("see", "console", "ls"),
       aliases=("chercher", "recherche", "rechercher", "trouver")),

    # ------------------------------------------------------------- shared
    _T("dates", "dates : écrire une date", "Éléments communs",
       "dates exactes, approximatives, intervalles, calendriers julien et républicain",
       signature='on [about|before|after] [[JJ/]MM/]AAAA [(julian|republican)] '
                 '[written "…"]   ·   on between AAAA and AAAA',
       syntax='on DATE   until DATE\n'
              '\n'
              'DATE = [about | before | after] JOUR\n'
              '     | between JOUR and JOUR\n'
              '       puis [(gregorian | julian | republican)] [written "texte"]\n'
              'JOUR = JJ/MM/AAAA | MM/AAAA | AAAA\n'
              '     | AAAA-MM-JJ | AAAA-MM          (ISO, aussi accepté)',
       text="on donne la date (ou le début), until la fin. Les dates s'écrivent jour "
            "en premier, comme à l'affichage (31/05/1986, 05/1850, 1850), ou au format "
            "ISO (1986-05-31, 1850-05), avec la précision connue : année, mois ou jour. "
            "Jour et mois s'écrivent sur un ou deux chiffres (5/3/1850), l'année "
            "toujours sur quatre (12/03/50 est refusé). about, "
            "before, after et between expriment l'incertitude. Le calendrier se met "
            "entre parenthèses (grégorien par défaut) ; en républicain, 12/01/0002 "
            "est le 12 vendémiaire an II et le mois 13 désigne les jours "
            "complémentaires. written garde la date telle qu'écrite, dans une preuve "
            "seulement. see affiche les dates jour en premier et en français : "
            "31/05/1986, 05/1850, vers 1850, avant 03/1900, entre 05/1850 et 08/1850, "
            "11/02/1700 (julien), 12/01/an II en républicain.",
       examples=(
           'on 31/05/1986',
           'on 03/1850',
           'on about 1850',
           'on before 03/1900',
           'on between 1850 and 1860',
           'on 11/02/1700 (julian)',
           'on 12/01/0002 (republican) written "12 vendémiaire an II"',
           'on 1986-05-31',
       ),
       see=("verbs", "conclusion"),
       aliases=("date", "on", "until", "written", "about", "before", "after",
                "between", "calendrier", "julian", "republican", "gregorian",
                "républicain", "julien")),

    _T("attributes", "attributs : nom, prénom, profession…", "Éléments communs",
       "les valeurs d'un fait : prénom, nom, surnom, profession, autres attributs",
       signature='first "…"  last "…"  nickname "…"  occupation "…"  '
                 'attribute TYPE "…"',
       syntax='first "prénom"   last "nom"   nickname "surnom"   occupation "métier"\n'
              'attribute TYPE "valeur"',
       text="Les attributs se placent dans une preuve ou une conclusion, dans l'ordre "
            "voulu (cet ordre est conservé). first, last, nickname et occupation "
            "sont des raccourcis ; attribute TYPE \"valeur\" couvre les autres types "
            "d'attributs connus de la base. Le nom d'une personne est une preuve "
            "(named, type de fait Name : named \"prénom\" \"nom\" suffit) puis une conclusion (new question Name).",
       examples=(
           'from C1:\n'
           '    M1:\n'
           '        named first "Frédéric" last "Specht" primary direct',
           'occupation "cultivateur"',
       ),
       see=("verbs", "conclusion"),
       aliases=("attribut", "attribute", "first", "last", "nickname", "occupation",
                "nom", "prénom", "surnom", "profession", "métier", "name")),

    _T("codes", "codes et noms : désigner les objets", "Éléments communs",
       "codes attribués à la création, noms locaux @nom, références entre instructions",
       syntax='new TYPE …            → l\'application attribue le code\n'
              '@nom = new TYPE …     → le nom désigne l\'objet dans la session\n'
              'new source …:  new citation …:  new question …:   → ouvre le bloc de l\'objet créé\n'
              'VERBE CODE …          → le code dit le type de l\'objet (see P1, identify M2 as P1)',
       text="On ne saisit pas de code : l'application attribue à chaque objet créé "
            "le numéro libre suivant (S source, C citation, M mention, E preuve, "
            "P personne, Q question, K conclusion, L lieu, H hypothèse, R démarche, N note) et l'affiche dans le "
            "message de création. Pour désigner l'objet plus loin, deux moyens : "
            "terminer la création d'une source, d'une citation ou d'une question par "
            "« : » pour ouvrir directement son bloc, ou lui donner un nom local "
            "(@fred = new person, mentions @fred) utilisable à la place d'un code (@fred as Child, "
            "new person from @fred, from @acte:). Un nom vit le temps du script ou de la "
            "session de la console ; ensuite, on utilise le code affiché, unique dans "
            "toute la base. La forme CODE = … reste acceptée pour imposer un code. "
            "Les codes ignorent la casse : see c1 équivaut à see C1 (ils sont "
            "enregistrés en majuscules) ; les noms locaux @nom gardent la leur.",
       examples=('new source "Registre paroissial" repo D1',
                 '@acte = new source "Registre paroissial" repo D1\nfrom @acte:\n'
                 '    new citation locator "folio 12"'),
       see=("source", "from", "mention"),
       aliases=("code", "identifiant", "référence", "nom", "noms", "@", "alias",
                "nom local")),

    _T("values", "valeurs : statuts, confiance, qualité, classification", "Éléments communs",
       "les listes de valeurs fixes du DSL",
       syntax='statut         : retained | proposed | rejected\n'
              'confiance      : proved | probable | possible | improbable\n'
              'qualité        : primary | secondary          (preuve)\n'
              'type           : direct | indirect            (preuve)\n'
              'classification : original | derivative | authored   (source)\n'
              'calendrier     : gregorian | julian | republican',
       text="Le statut dit si une conclusion ou une identification est retenue, "
            "proposée ou écartée. La confiance est une échelle ordinale, de prouvé à "
            "improbable. Les types de faits, rôles (voir help roles) et types "
            "d'attributs sont des listes de la base : Tab les propose pendant la saisie.",
       examples=('new conclusion for Q1 retained probable P1 as Child supported by E1',),
       see=("conclusion", "identify", "verbs", "source"),
       aliases=("valeur", "statuts", "status", "confiance", "confidence", "proved",
                "probable", "possible", "improbable", "retained", "proposed",
                "rejected", "classification", "classif", "original", "derivative",
                "authored",
                "qualité")),

    _T("roles", "rôles : qui fait quoi dans un fait", "Éléments communs",
       "les rôles permis pour chaque type de fait",
       syntax=_roles_syntax(),
       text="Le rôle dit ce qu'une mention (dans une preuve) ou une personne (dans "
            "une conclusion) est dans le fait. La liste est fermée : un rôle qui "
            "n'est pas permis pour le type de fait est refusé, avec la liste des "
            "rôles permis (pour une conclusion, le type est celui de la question). "
            "Tab ne propose que les rôles du fait en cours. Le sujet d'un fait (Child, "
            "Baptized, Deceased, Husband et Wife d'un mariage ou d'une publication des "
            "bans, Holder) en fait un fait de sa vie ; Husband et Wife d'un mariage "
            "ou d'une publication des bans (Banns) forment un couple et donnent le "
            "sexe de la mention. Witness, Declarant, Officiant et les rôles d'un "
            "jugement (Judgment : Plaintiff demandeur, Defendant défendeur, Witness "
            "témoin, Judge juge) ne créent aucun lien familial. Les liens de famille ne "
            "sont pas des rôles : père, mère, conjoint, parrain… sont des preuves de "
            "relation (help relations) ; @pierre as Father sous un baptême en crée "
            "une.",
       examples=('from C1:\n    M1:\n        baptized primary direct\n'
                 '            M2 as Father, M3 as Mother, M4 as Witness',
                 'from C2:\n    @roth:\n        sued @weber on 12/03/1950 primary direct\n'
                 '            @jean as Witness age 50y',
                 'from C2:\n    @jean:\n        testified age 50y on 12/03/1950 primary direct'),
       see=("verbs", "relations", "conclusion", "values"),
       aliases=("rôle", "rôles", "role", "roles", "Child", "Baptized",
                "Husband", "Wife", "Deceased", "Witness", "Holder", "Declarant", "Officiant",
                "témoin", "officiant", "déclarant",
                "Judgment", "Plaintiff", "Defendant", "Judge", "jugement", "demandeur",
                "défendeur", "juge", "procès")),

    _T("relations", "relations : père, mère, conjoint… comme preuves", "Éléments communs",
       "chaque lien de famille écrit dans un document est une preuve de relation",
       signature="MENTION as LIEN [of MENTION] [QUALITÉ]   |   is LIEN of MENTION   (bloc de mention)",
       syntax=_links_syntax(),
       text="Un lien écrit dans un document (Pierre est le père de Joseph) est une "
            "preuve de relation à part entière (type Relationship) : son code E, sa "
            "qualité (primary/secondary, direct/indirect), ses conclusions. Trois "
            "écritures : dans le bloc de la mention, une ligne is LIEN of MENTION "
            "(@pierre: is father of @joseph secondary direct) ; sous un verbe de fait, "
            "MENTION as LIEN, vers le sujet du verbe (@pierre as Father sous le "
            "baptême de Joseph) ; ou MENTION as LIEN of MENTION, vers une autre "
            "mention (@jean as Uncle of @joseph). Sous un verbe, chaque lien crée sa "
            "preuve, de la qualité du fait sauf si une qualité suit le lien (@anne as "
            "Wife secondary) ; le message de création donne leurs codes. Les deux "
            "mentions viennent de la même citation. La liste est fermée ; un lien "
            "répété dans une preuve est refusé. Le lien est gardé tel qu'écrit, son "
            "inverse est calculé à l'affichage. Un lien comme Father, Daughter ou "
            "Widow donne le sexe de la mention ; deux sexes contraires pour une même "
            "mention sont une erreur. Dès que les deux mentions ont leur personne, la "
            "preuve crée une conclusion proposée, probable, sur la question du lien : "
            "« Père de Joseph Specht » (une par personne pour le père et la mère, "
            "créées avec chaque personne), « Jean Specht, oncle de Joseph Specht » "
            "pour les autres liens ; si une conclusion dit déjà ce lien, la preuve "
            "s'y ajoute. Les liens parent, enfant, conjoint et frère ou sœur forment "
            "la chronologie de see P ; les autres son groupe « Autres liens ».",
       examples=('from C2:\n    @joseph:\n        baptized on 02/07/1763 primary direct\n'
                 '            @pierre as Father, @anne as Mother, @jean as Godfather\n'
                 '            @jean as Uncle of @joseph secondary',
                 'from C3:\n    @pierre:\n        died on 04/01/1802 primary direct\n'
                 '            @anne as Widow, @marie as Declarant\n'
                 '    @marie:\n        is daughter of @pierre secondary direct'),
       see=("verbs", "roles", "conclusion", "see"),
       aliases=("relation", "relationship", "lien de famille", "sexe", "sex",
                "parenté", "famille", "père", "mère", "parrain", "marraine", "conjoint",
                "Father", "Mother", "Spouse", "Godfather", "Godmother",
                "fratrie", "frère", "sœur", "fille", "fils", "tante", "cousin",
                "Daughter", "Son", "Brother", "Sister", "Widow", "Widower", "Uncle",
                "Aunt", "Nephew", "Niece")),

    # ------------------------------------------------------------- guides
    _T("example", "exemple complet : d'une source à une conclusion", "Guides",
       "un scénario entier à copier : sources, citations, preuves, personne, "
       "conclusions",
       text="Saisie complète de la naissance et du nom d'une personne à partir de "
            "deux actes, sans saisir aucun code : l'application les attribue et les "
            "affiche, les noms @… relient les objets entre eux. Chaque partie peut "
            "être collée telle quelle dans la console, dans l'ordre (une ligne vide "
            "exécute un bloc).",
       examples=(
           '@strasbourg = new place "Strasbourg" type municipality',
           '@mairie = new repository "Mairie de Strasbourg (exemple)"',
           '@paroisse = new repository "Paroisse de Strasbourg (exemple)"',
           'new source "Acte de naissance (exemple)" repo @mairie type "civil registration" '
           'classification original:\n'
           '    new citation locator "acte n° 1234"\n'
           '            text "Frédéric Specht, né le 31 mai 1986 à Strasbourg":\n'
           '        mentions @m_naissance\n'
           '        @m_naissance:\n'
           '            @e_naissance = born on 31/05/1986 written "31 mai 1986" '
           'at "Strasbourg" primary direct\n'
           '            @e_nom = named first "Frédéric" last "Specht" primary direct',
           'new source "Acte de baptême (exemple)" repo @paroisse type "parish register" '
           'classification original:\n'
           '    new citation locator "registre 1986, folio 12":\n'
           '        mentions @m_bapteme\n'
           '        @m_bapteme:\n'
           '            @e_naissance2 = born on 31/05/1986 at "Strasbourg" secondary direct',
           '@fred = new person from @m_naissance proved "Créée à partir de l\'acte de naissance."',
           'identify @m_bapteme as @fred retained probable "Même nom, même date de naissance."',
           'new question Birth "Naissance de Frédéric Specht" about @fred:\n'
           '    new conclusion retained proved supported by @e_naissance, @e_naissance2\n'
           '        because "L\'acte de naissance l\'indique ; le baptême le confirme."',
           'new question Name "Nom de Frédéric Specht" about @fred:\n'
           '    new conclusion retained proved supported by @e_nom',
           'see @fred',
       ),
       see=("source", "verbs", "person", "conclusion", "see"),
       aliases=("exemple", "exemples", "examples", "scénario", "tutoriel", "tutorial",
                "démarrer", "start")),

    _T("bases", "bases : plusieurs bases de données", "Guides",
       "lister, ouvrir et créer des bases ; passer de l'une à l'autre",
       syntax='ls bases          liste les bases du dossier\n'
              'use NOM           ouvre une autre base\n'
              'new base NOM      crée une base et l\'ouvre',
       text="Une base est un fichier .db ; la liste montre celles du dossier de la base "
            "ouverte au démarrage. Le nom de la base, en haut de l'écran, ouvre le même choix : un clic "
            "change de base, Ctrl + clic (Cmd + clic sur Mac) l'ouvre dans un autre onglet du "
            "navigateur, où les deux bases restent côte à côte. Chaque base garde sa "
            "conversation, ses épingles, son historique de saisie et son undo. Après use, le menu "
            "propose les bases pendant la saisie ; le nom s'écrit avec ou sans guillemets. "
            "Ces commandes s'écrivent seules sur leur ligne et sont refusées dans un script .gen. "
            "Au démarrage, genealocli rouvre la dernière base utilisée ; "
            "genealocli --db FICHIER en choisit une autre. Pour renommer ou supprimer une base, "
            "arrêtez le serveur puis renommez ou supprimez son fichier.",
       see=("console", "undo"),
       aliases=("base", "use", "ls bases", "new base", "base de données", "database",
                "changer de base", "nouvelle base")),

    _T("console", "console : touches et commandes", "Guides",
       "saisie, blocs, complétion, historique et commandes de la console",
       syntax='help [SUJET]      aide sur le DSL (aussi : aide, ?, .help)\n'
              '.load FICHIER     exécute un script\n'
              '.json             bascule l\'affichage JSON des résultats\n'
              '.clear            efface l\'écran (aussi Ctrl+L)\n'
              'undo              annule la dernière saisie qui a modifié la base\n'
              'redo              refait la dernière saisie annulée\n'
              'ls bases          liste les bases (help bases)\n'
              'use NOM           ouvre une autre base\n'
              'new base NOM      crée une base et l\'ouvre\n'
              'pin               déplace à droite le résultat de la dernière commande\n'
              'unpin             retire la dernière épingle\n'
              'unpin all         retire toutes les épingles',
       text="Entrée exécute une instruction d'une ligne. Une ligne qui finit par : "
            "(new source \"…\": ou from S1:) ouvre un bloc : Entrée passe alors à la ligne, indentée, et "
            "une ligne vide exécute le tout. Entre triples guillemets (une transcription "
            "sur plusieurs lignes, help citation), Entrée passe à la ligne jusqu'aux "
            "guillemets fermants. Maj+Entrée "
            "insère une ligne de continuation. Tab complète selon la position : "
            "mots-clés valides à cet endroit, codes et noms @ du bon type, types de faits et "
            "rôles. La ligne sous la saisie rappelle la syntaxe de l'instruction en cours. "
            "Recherche : find suivi de mots (find jean mul) propose aussitôt, dans le menu de la complétion, les personnes, mentions, dépôts, sources et citations qui les contiennent, groupées par type ; Haut et Bas choisissent, Entrée ou un clic affiche la fiche choisie, Échap ferme le menu (help find). De même, partout où un code est attendu, taper des mots à sa place (at stras, about spe, supported by naissance jean) propose aussitôt les objets du bon type trouvés ; le choix met leur code (help find). "
            "Haut et Bas parcourent l'historique. Les codes sont "
            "cliquables, comme les exemples de l'aide, et on peut déposer un fichier "
            ".gen sur la page. pin déplace le résultat de la dernière commande dans le "
            "panneau de droite : il quitte la conversation, avec la ligne pin elle-même. "
            "Les épingles s'empilent, la plus récente en haut, "
            "chacune a son bouton ×, unpin retire la dernière épinglée et unpin all les retire toutes. "
            "Une épingle retirée ne revient pas dans la conversation : relancez la commande "
            "(flèche Haut) pour la revoir. Une épingle est une copie "
            "figée : elle ne change pas si la base change ensuite.",
       examples=('help verbs', 'help dates', 'help example'),
       see=("example", "codes", "bases"),
       aliases=("aide", "help", "touches", "clavier", "commandes", "commande",
                "raccourcis", "keys", "load", "json", "pin", "unpin", "épingler",
                "épingle", "désépingler")),
)

TOPIC_BY_NAME = {t.name: t for t in TOPICS}

# Statement keyword -> topic, for signatures and error hints.
STATEMENT_TOPIC = {
    "new": "new",
    "repository": "repository", "repo": "repository",
    "source": "source", "citation": "citation", "place": "place", "from": "from",
    "mention": "mention", "mentions": "mention", "person": "person",
    "identify": "identify", "question": "question", "conclusion": "conclusion",
    "hypothesis": "hypothesis", "confirm": "hypothesis", "abandon": "hypothesis",
    "reopen": "hypothesis",
    "search": "search", "note": "search", "complete": "search", "close": "search",
    "suspend": "search", "is": "relations",
    "retain": "retain", "reject": "retain", "propose": "retain", "link": "link",
    "ls": "ls", "see": "see", "find": "find", "set": "set", "verbs": "verbs",
    "undo": "undo", "redo": "undo",
    **{verb: "verbs" for verb in ("born", "baptized", "announced", "married", "died", "buried", "named",
                                  "worked", "lived", "testified", "sued", "judged")},
}

# Short meaning of every keyword, shown next to completions.
KEYWORD_DOC = {
    "new": "créer un objet : new source, new person, new conclusion…",
    "source": "source : new source, see S…", "citation": "citation : new citation, see C…",
    "place": "lieu normalisé : new place", "from": "bloc rattaché à un objet",
    "mention": "mention : identify M…, retain M… as P…, see M…",
    "evidence": "preuve : see E…", "conclusion": "conclusion : new conclusion, retain K…",
    "hypothesis": "hypothèse : new hypothesis, confirm H…",
    "complete": "complete R… : résultat d'une démarche à faire",
    "is": "is LIEN of MENTION : preuve de relation",
    "mentions": "plusieurs mentions : mentions @a, @b",
    "born": "preuve de naissance (Birth) : le sujet est l'enfant",
    "baptized": "preuve de baptême (Baptism) : le sujet est le baptisé",
    "announced": "publication des bans (Banns) : announced @future épouse",
    "married": "preuve de mariage (Marriage) : married @épouse",
    "died": "preuve de décès (Death) : le sujet est le défunt",
    "buried": "preuve d'inhumation (Burial) : le sujet est le défunt",
    "named": "preuve de nom (Name) : named \"prénom\" \"nom\", ou first, last…",
    "worked": "preuve de profession (Occupation) : worked as \"…\"",
    "lived": "preuve de résidence (Residence) : lived at \"…\"",
    "testified": "jugement (Judgment) : le sujet est témoin",
    "sued": "jugement (Judgment) : sued @défendeur",
    "judged": "jugement (Judgment) : le sujet est le juge",
    "person": "personne : new person, see P…", "question": "question : new question, see Q…",
    "identify": "relier mention et personne",
    "confirm": "confirmer une hypothèse par une conclusion (supported by)",
    "abandon": "abandonner une hypothèse (refuted by, because)",
    "reopen": "rouvrir une hypothèse abandonnée, ou une question résolue ou en sommeil",
    "hypotheses": "hypothèses de recherche",
    "search": "démarche de recherche : new search in SOURCE, complete R…",
    "for": "pour (questions, hypothèses)", "dated": "jour de la démarche ou de la note",
    "found": "résultat : trouvé (citations)", "nothing": "résultat : néant (recherche négative)",
    "pending": "résultat : en attente (demande envoyée)",
    "unavailable": "résultat : lacune (registre manquant, illisible)",
    "close": "question résolue (because : synthèse)",
    "suspend": "question en sommeil (because obligatoire)",
    "searches": "démarches de recherche", "todo": "démarches à faire et en attente",
    "retain": "retenir", "reject": "écarter", "propose": "remettre en proposition",
    "link": "relier deux conclusions", "ls": "lister", "find": "chercher une personne, une mention, un dépôt, une source ou une citation, en direct", "see": "fiche d'une personne, d'un dépôt, d'une source, d'une citation, d'une mention, d'une preuve, d'une question ou d'une hypothèse",
    "of": "de (dépôt, citation, source ou personne)", "type": "type", "classification": "original, copie ou travail d'auteur",
    "classif": "classification (abréviation)",
    "reference": "cote, référence", "ref": "cote (abréviation de reference)", "url": "adresse web",
    "repository": "dépôt : new repository ; lieu de conservation d'une source (repository D…)",
    "repo": "dépôt (abréviation de repository)", "address": "adresse postale du dépôt",
    "repositories": "tous les dépôts", "locator": "emplacement dans la source",
    "text": "transcription", "in": "lieu parent ; new search in : où l'on cherche",
    "coords": "latitude longitude",
    "as": "rôle", "on": "date (début)", "until": "date de fin",
    "at": "lieu", "age": "âge de la mention : 60y, 57y10m5d",
    "note": "note libre ; new note for QUESTION : note datée", "first": "prénom", "last": "nom de famille",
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
    "republican": "calendrier républicain", "sources": "toutes les sources, ou celles d'un dépôt (of D…)",
    "places": "tous les lieux", "citations": "citations",
    "questions": "questions", "evidences": "preuves",
    "set": "set default questions : questions par défaut",
    "undo": "annuler la dernière saisie qui a modifié la base",
    "redo": "refaire la dernière saisie annulée",
    "bases": "les bases du dossier", "base": "créer une base et l'ouvrir",
    "use": "ouvrir une autre base",
    "pin": "déplacer à droite le résultat de la dernière commande",
    "unpin": "retirer la dernière épingle du panneau droit",
    "unpin all": "retirer toutes les épingles du panneau droit",
    "default": "les questions par défaut", "none": "aucune question",
}

KIND_LABEL = {
    "repository": "dépôt",
    "source": "source", "citation": "citation", "mention": "mention",
    "evidence": "preuve", "person": "personne", "question": "question",
    "conclusion": "conclusion", "place": "lieu", "hypothesis": "hypothèse",
    "search": "démarche", "note": "note",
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
    "find mots : chercher en direct personnes, mentions, dépôts, sources et citations",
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

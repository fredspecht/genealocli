-- ============================================================
-- Genealogy database centred on evidence (v3: the `code` is the primary key)
-- Three layers:  SOURCE -> EVIDENCE -> CONCLUSION
--   source layer     : repository, source, citation
--   evidence layer   : evidence, mention, involvement, evidence_attribute
--   conclusion layer : question, conclusion, person, identification, ...
--   hypotheses       : hypothesis (answers that no evidence supports), ...
--   research log     : research, research_note, research_event
-- DBMS: SQLite 3 (deferrable foreign keys: SQLite >= 3.6)
--
-- IMPORTANT: run  PRAGMA foreign_keys = ON;  on every connection
-- (SQLite ignores foreign keys by default).
--
-- Every object the DSL can name is identified by its `code` (D1, S1, C1, M1, E1,
-- P1, Q1, K1, L1, H1, R1, N1), which is its primary key; the foreign keys (id_source,
-- id_citation...) hold codes. Codes are never changed once assigned.
-- Uniqueness is enforced per table here; uniqueness ACROSS tables is checked
-- by the DSL (see genealogy_dsl_grammar.md). Generated codes sort in creation
-- order with the collation code_order of the application (P2 before P10).
--
-- Schema version: PRAGMA user_version (see database.py).
--
-- A conclusion must be inserted inside an explicit transaction
-- (BEGIN ... COMMIT) together with its first supporting evidence link
-- (table conclusion_evidence, stance = 'supports'): the rule "every
-- conclusion is supported by at least one evidence" is checked at COMMIT.
-- ============================================================

PRAGMA foreign_keys = ON;
PRAGMA user_version = 14;

-- ------------------------------------------------------------
-- Reference tables
-- ------------------------------------------------------------

CREATE TABLE fact_type (
    id_fact_type     INTEGER PRIMARY KEY,
    label            TEXT NOT NULL UNIQUE,
    -- 1: a question of this type is created with every new person
    default_question INTEGER NOT NULL DEFAULT 0 CHECK (default_question IN (0, 1))
);

CREATE TABLE attribute_type (
    id_attribute_type INTEGER PRIMARY KEY,
    label             TEXT NOT NULL UNIQUE
);

CREATE TABLE calendar (
    id_calendar INTEGER PRIMARY KEY,
    label       TEXT NOT NULL UNIQUE
);

-- Roles: closed list, written by roles.py at each opening of the base.
-- kinship: meaning of the role for the family (NULL: no family link).
CREATE TABLE role (
    id_role INTEGER PRIMARY KEY,
    label   TEXT NOT NULL UNIQUE,
    kinship TEXT CHECK (kinship IN ('principal', 'father', 'mother', 'husband', 'wife',
                                    'husband_father', 'husband_mother', 'wife_father',
                                    'wife_mother', 'spouse')),
    sex     TEXT CHECK (sex IN ('M', 'F'))      -- sex given by the role, if any
);

-- Links between two mentions (`M1 as Daughter of M2`): closed list, written
-- by relations.py at each opening of the base. kind: parent, child, spouse,
-- sibling... (its inverse is computed); sex: given by the word, if any.
CREATE TABLE relation_type (
    id_relation_type INTEGER PRIMARY KEY,
    label            TEXT NOT NULL UNIQUE,
    kind             TEXT NOT NULL,
    sex              TEXT CHECK (sex IN ('M', 'F'))
);

-- Roles allowed for each fact type (in evidences and conclusions).
CREATE TABLE fact_type_role (
    id_fact_type INTEGER NOT NULL REFERENCES fact_type (id_fact_type),
    id_role      INTEGER NOT NULL REFERENCES role (id_role),
    PRIMARY KEY (id_fact_type, id_role)
);

-- Ordinal confidence scale (rank 1 = strongest). Editable without schema change.
CREATE TABLE confidence_level (
    code  TEXT PRIMARY KEY,
    label TEXT NOT NULL UNIQUE,
    rank  INTEGER NOT NULL UNIQUE
);

-- ------------------------------------------------------------
-- Places (hierarchical: reflexive association "located in").
-- Used by conclusions only; an evidence keeps the place as written.
-- ------------------------------------------------------------

CREATE TABLE place (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    label           TEXT NOT NULL,
    place_type      TEXT,
    latitude        REAL CHECK (latitude  BETWEEN  -90 AND  90),
    longitude       REAL CHECK (longitude BETWEEN -180 AND 180),
    id_parent_place TEXT    REFERENCES place (code) ON DELETE SET NULL
);

-- ============================================================
-- SOURCE LAYER
-- ============================================================

-- Where sources are kept (archives, library, private collection); shared by
-- all the sources it holds (each source has exactly one). Two repositories never have the same name.
CREATE TABLE repository (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    name    TEXT NOT NULL UNIQUE COLLATE NOCASE,
    address TEXT,
    url     TEXT
);

CREATE TABLE source (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    title       TEXT NOT NULL,
    reference   TEXT,
    id_repository TEXT NOT NULL REFERENCES repository (code) ON DELETE RESTRICT,
    source_type TEXT,
    classification TEXT CHECK (classification IN ('original', 'derivative', 'authored')),
    url         TEXT
);

-- A precise passage of a source (page, record number, transcription)
CREATE TABLE citation (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_source     TEXT    NOT NULL REFERENCES source (code) ON DELETE RESTRICT,
    locator       TEXT,
    transcription TEXT
);

-- ============================================================
-- EVIDENCE LAYER: what a citation says, as written. Never corrected.
-- ============================================================

-- A person as the document mentions them (not yet a real person)
CREATE TABLE mention (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_citation TEXT    NOT NULL REFERENCES citation (code) ON DELETE RESTRICT,
    -- sex given by the document (roles and links of the mention), if any
    sex         TEXT CHECK (sex IN ('M', 'F')),
    UNIQUE (code, id_citation)
);

CREATE TABLE evidence (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_citation         TEXT    NOT NULL REFERENCES citation (code) ON DELETE RESTRICT,
    id_fact_type        INTEGER NOT NULL REFERENCES fact_type (id_fact_type),
    information_quality TEXT NOT NULL DEFAULT 'undetermined'
                        CHECK (information_quality IN ('primary', 'secondary', 'undetermined')),
    evidence_kind       TEXT NOT NULL DEFAULT 'undetermined'
                        CHECK (evidence_kind IN ('direct', 'indirect', 'undetermined')),
    description         TEXT,
    place_text          TEXT,
    UNIQUE (code, id_citation)
);

-- Weak entity EVIDENCE_ATTRIBUTE, identified by (evidence, rank).
-- A name is an evidence of type 'Name' with attributes 'Given name', 'Family name'.
CREATE TABLE evidence_attribute (
    id_evidence       TEXT    NOT NULL REFERENCES evidence (code) ON DELETE CASCADE,
    rank              INTEGER NOT NULL DEFAULT 1 CHECK (rank >= 1),
    id_attribute_type INTEGER NOT NULL REFERENCES attribute_type (id_attribute_type),
    value             TEXT NOT NULL,
    PRIMARY KEY (id_evidence, rank)
);

-- Ternary association "involves" (EVIDENCE - MENTION - ROLE).
-- id_citation is a technical column: the composite foreign keys force the
-- evidence and the mention to come from the same citation.
CREATE TABLE involvement (
    id_evidence TEXT    NOT NULL,
    id_mention  TEXT    NOT NULL,
    id_role     INTEGER NOT NULL REFERENCES role (id_role),
    id_citation TEXT    NOT NULL,
    PRIMARY KEY (id_evidence, id_mention, id_role),
    FOREIGN KEY (id_evidence, id_citation)
        REFERENCES evidence (code, id_citation) ON DELETE CASCADE,
    FOREIGN KEY (id_mention, id_citation)
        REFERENCES mention (code, id_citation) ON DELETE CASCADE
);

-- A link written in an evidence between two mentions of its citation:
-- "id_mention is <relation> of id_mention_to" (M1 as Daughter of M2).
-- Stored as written; the inverse link is computed when read.
CREATE TABLE mention_relation (
    id_evidence      TEXT    NOT NULL,
    id_mention       TEXT    NOT NULL,
    id_relation_type INTEGER NOT NULL REFERENCES relation_type (id_relation_type),
    id_mention_to    TEXT    NOT NULL,
    id_citation      TEXT    NOT NULL,
    PRIMARY KEY (id_evidence, id_mention, id_relation_type, id_mention_to),
    CHECK (id_mention <> id_mention_to),
    FOREIGN KEY (id_evidence, id_citation)
        REFERENCES evidence (code, id_citation) ON DELETE CASCADE,
    FOREIGN KEY (id_mention, id_citation)
        REFERENCES mention (code, id_citation) ON DELETE CASCADE,
    FOREIGN KEY (id_mention_to, id_citation)
        REFERENCES mention (code, id_citation) ON DELETE CASCADE
);

-- The age of a mention given by an evidence (`@jean as Deceased age 60y`),
-- as written: years, months, days, each NULL when not given.
CREATE TABLE mention_age (
    id_evidence TEXT    NOT NULL,
    id_mention  TEXT    NOT NULL,
    id_citation TEXT    NOT NULL,
    years       INTEGER CHECK (years >= 0),
    months      INTEGER CHECK (months >= 0),
    days        INTEGER CHECK (days >= 0),
    PRIMARY KEY (id_evidence, id_mention),
    CHECK (years IS NOT NULL OR months IS NOT NULL OR days IS NOT NULL),
    FOREIGN KEY (id_evidence, id_citation)
        REFERENCES evidence (code, id_citation) ON DELETE CASCADE,
    FOREIGN KEY (id_mention, id_citation)
        REFERENCES mention (code, id_citation) ON DELETE CASCADE
);

-- ============================================================
-- CONCLUSION LAYER: what the researcher retains. Revisable.
-- ============================================================

CREATE TABLE person (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*')
);

-- A question groups the competing conclusions ("Birth of Frédéric Specht").
-- The type of a conclusion is the type of its question.
-- id_relation_type: for a question of type 'Relationship' created by the
-- application ("Père de Jean Muller": Father), the link it asks about, from
-- the person it is about (question_person) seen as the target of the link.
CREATE TABLE question (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_fact_type INTEGER NOT NULL REFERENCES fact_type (id_fact_type),
    label        TEXT NOT NULL,
    id_relation_type INTEGER REFERENCES relation_type (id_relation_type),
    -- state of the research (schema 12): NULL = automatic (in progress, or
    -- resolved when a conclusion is retained and nothing is left open),
    -- 'closed' (`close Q because "…"`), 'suspended' (`suspend Q because "…"`)
    state        TEXT CHECK (state IN ('closed', 'suspended')),
    state_reason TEXT,                     -- the synthesis, or why it waits
    state_on     TEXT                      -- ISO date of the change of state
);

-- Optional link between a question and the persons it concerns
CREATE TABLE question_person (
    id_question TEXT    NOT NULL REFERENCES question (code) ON DELETE CASCADE,
    id_person   TEXT    NOT NULL REFERENCES person (code),
    PRIMARY KEY (id_question, id_person)
);

-- "At least one supporting evidence per conclusion":
-- (code, id_main_evidence, main_stance) is a DEFERRED composite
-- foreign key to conclusion_evidence. main_stance is frozen to 'supports',
-- so the referenced link must be a supporting one.
CREATE TABLE conclusion (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_question      TEXT    NOT NULL REFERENCES question (code),
    status           TEXT NOT NULL DEFAULT 'proposed'
                     CHECK (status IN ('retained', 'proposed', 'rejected')),
    confidence       TEXT NOT NULL REFERENCES confidence_level (code),
    justification    TEXT,
    description      TEXT,
    id_place         TEXT    REFERENCES place (code),
    id_main_evidence TEXT    NOT NULL,
    main_stance      TEXT NOT NULL DEFAULT 'supports' CHECK (main_stance = 'supports'),
    -- 1 when `conclude` wrote its participants, 0 when they were taken from
    -- the main evidence (and are completed when a mention gets its person)
    participants_written INTEGER NOT NULL DEFAULT 0 CHECK (participants_written IN (0, 1)),
    -- 1 when `conclude` wrote its links between persons (`P1 as Son of P2`),
    -- 0 when they were taken from the main evidence (and are completed)
    relations_written INTEGER NOT NULL DEFAULT 0 CHECK (relations_written IN (0, 1)),
    FOREIGN KEY (code, id_main_evidence, main_stance)
        REFERENCES conclusion_evidence (id_conclusion, id_evidence, stance)
        DEFERRABLE INITIALLY DEFERRED
);

-- At most one retained conclusion per question
CREATE UNIQUE INDEX uq_conclusion_retained
    ON conclusion (id_question) WHERE status = 'retained';

-- Association "supports" (CONCLUSION - EVIDENCE), with its stance
CREATE TABLE conclusion_evidence (
    id_conclusion TEXT    NOT NULL REFERENCES conclusion (code) ON DELETE CASCADE,
    id_evidence   TEXT    NOT NULL REFERENCES evidence (code) ON DELETE CASCADE,
    stance        TEXT NOT NULL DEFAULT 'supports' CHECK (stance IN ('supports', 'refutes')),
    PRIMARY KEY (id_conclusion, id_evidence),
    UNIQUE (id_conclusion, id_evidence, stance)
);

-- Weak entity CONCLUSION_ATTRIBUTE, identified by (conclusion, rank)
CREATE TABLE conclusion_attribute (
    id_conclusion     TEXT    NOT NULL REFERENCES conclusion (code) ON DELETE CASCADE,
    rank              INTEGER NOT NULL DEFAULT 1 CHECK (rank >= 1),
    id_attribute_type INTEGER NOT NULL REFERENCES attribute_type (id_attribute_type),
    value             TEXT NOT NULL,
    PRIMARY KEY (id_conclusion, rank)
);

-- Ternary association "participates" (CONCLUSION - PERSON - ROLE)
CREATE TABLE participation (
    id_conclusion TEXT    NOT NULL REFERENCES conclusion (code) ON DELETE CASCADE,
    id_person     TEXT    NOT NULL REFERENCES person (code),
    id_role       INTEGER NOT NULL REFERENCES role (id_role),
    PRIMARY KEY (id_conclusion, id_person, id_role)
);

-- A link between two persons concluded by a conclusion: "id_person is
-- <relation> of id_person_to" (P1 as Son of P2), written in `conclude` or
-- taken from the links between mentions of its main evidence.
CREATE TABLE conclusion_relation (
    id_conclusion    TEXT    NOT NULL REFERENCES conclusion (code) ON DELETE CASCADE,
    id_person        TEXT    NOT NULL REFERENCES person (code),
    id_relation_type INTEGER NOT NULL REFERENCES relation_type (id_relation_type),
    id_person_to     TEXT    NOT NULL REFERENCES person (code),
    PRIMARY KEY (id_conclusion, id_person, id_relation_type, id_person_to),
    CHECK (id_person <> id_person_to)
);

-- ============================================================
-- HYPOTHESES (grammar 0.30, schema 11)
-- A research hypothesis: an answer to a question that NO evidence supports.
-- It is not a conclusion: no confidence, no retained / proposed / rejected
-- status, no supporting evidence; its justification (the reasoning) is
-- mandatory. Nothing that reads the conclusions (title, timeline, family,
-- automatic conclusions) reads it. Its life: open, then confirmed (by a
-- conclusion that an evidence supports, id_conclusion) or abandoned (with the
-- evidences that refute it, if any).
-- ============================================================

CREATE TABLE hypothesis (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_question   TEXT NOT NULL REFERENCES question (code),
    status        TEXT NOT NULL DEFAULT 'open'
                  CHECK (status IN ('open', 'confirmed', 'abandoned')),
    justification TEXT NOT NULL,           -- because "…": the reasoning
    description   TEXT,                    -- note "…"
    id_place      TEXT REFERENCES place (code),
    id_conclusion TEXT REFERENCES conclusion (code) ON DELETE SET NULL,
    abandon_reason TEXT                    -- abandon H… because "…"
);

CREATE TABLE hypothesis_participant (
    id_hypothesis TEXT    NOT NULL REFERENCES hypothesis (code) ON DELETE CASCADE,
    id_person     TEXT    NOT NULL REFERENCES person (code),
    id_role       INTEGER NOT NULL REFERENCES role (id_role),
    PRIMARY KEY (id_hypothesis, id_person, id_role)
);

CREATE TABLE hypothesis_relation (
    id_hypothesis    TEXT    NOT NULL REFERENCES hypothesis (code) ON DELETE CASCADE,
    id_person        TEXT    NOT NULL REFERENCES person (code),
    id_relation_type INTEGER NOT NULL REFERENCES relation_type (id_relation_type),
    id_person_to     TEXT    NOT NULL REFERENCES person (code),
    PRIMARY KEY (id_hypothesis, id_person, id_relation_type, id_person_to),
    CHECK (id_person <> id_person_to)
);

CREATE TABLE hypothesis_attribute (
    id_hypothesis     TEXT    NOT NULL REFERENCES hypothesis (code) ON DELETE CASCADE,
    rank              INTEGER NOT NULL DEFAULT 1 CHECK (rank >= 1),
    id_attribute_type INTEGER NOT NULL REFERENCES attribute_type (id_attribute_type),
    value             TEXT NOT NULL,
    PRIMARY KEY (id_hypothesis, rank)
);

-- The evidences that refute an hypothesis (never one that supports it: an
-- hypothesis with a supporting evidence is a conclusion, `confirm`).
CREATE TABLE hypothesis_evidence (
    id_hypothesis TEXT NOT NULL REFERENCES hypothesis (code) ON DELETE CASCADE,
    id_evidence   TEXT NOT NULL REFERENCES evidence (code) ON DELETE CASCADE,
    PRIMARY KEY (id_hypothesis, id_evidence)
);

-- ============================================================
-- RESEARCH LOG (grammar 0.31, schema 12)
-- A search (code R): a source consulted, or to consult, for one or more
-- questions, with its result: found (the citations it gave), nothing (a
-- negative search), pending (a request sent, a document ordered),
-- unavailable (missing, destroyed or unreadable register). Without a result
-- it is still to do: the research plan. A note (code N): a dated thought on
-- a question. research_event: what happened to the questions, conclusions
-- and hypotheses, day by day, written by TEMP triggers (research_log.py).
-- ============================================================

CREATE TABLE research (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_source   TEXT REFERENCES source (code),
    label       TEXT,                      -- what is searched, without a source
    locator     TEXT,                      -- the part examined ("burials 1790-1795")
    result      TEXT CHECK (result IN ('found', 'nothing', 'pending', 'unavailable')),
    done_on     TEXT,                      -- ISO date of the search (of the request: pending)
    description TEXT,                      -- note "…"
    recorded_at TEXT NOT NULL,             -- local date and time of the last entry
    CHECK (id_source IS NOT NULL OR label IS NOT NULL),
    CHECK ((result IS NULL) = (done_on IS NULL))
);

CREATE TABLE research_question (
    id_research TEXT NOT NULL REFERENCES research (code) ON DELETE CASCADE,
    id_question TEXT NOT NULL REFERENCES question (code) ON DELETE CASCADE,
    PRIMARY KEY (id_research, id_question)
);

-- The hypotheses a search is meant to check (`search … for H1`)
CREATE TABLE research_hypothesis (
    id_research   TEXT NOT NULL REFERENCES research (code) ON DELETE CASCADE,
    id_hypothesis TEXT NOT NULL REFERENCES hypothesis (code) ON DELETE CASCADE,
    PRIMARY KEY (id_research, id_hypothesis)
);

-- The citations a search found (`found C37`)
CREATE TABLE research_citation (
    id_research TEXT NOT NULL REFERENCES research (code) ON DELETE CASCADE,
    id_citation TEXT NOT NULL REFERENCES citation (code) ON DELETE CASCADE,
    PRIMARY KEY (id_research, id_citation)
);

-- The negative searches that refute an hypothesis (`abandon H2 refuted by R1`)
CREATE TABLE hypothesis_research (
    id_hypothesis TEXT NOT NULL REFERENCES hypothesis (code) ON DELETE CASCADE,
    id_research   TEXT NOT NULL REFERENCES research (code) ON DELETE CASCADE,
    PRIMARY KEY (id_hypothesis, id_research)
);

CREATE TABLE research_note (
    code TEXT NOT NULL PRIMARY KEY
        CHECK (code GLOB '[A-Za-z]*' AND code NOT GLOB '*[^A-Za-z0-9_-]*'),
    id_question TEXT NOT NULL REFERENCES question (code) ON DELETE CASCADE,
    text        TEXT NOT NULL,
    dated       TEXT NOT NULL,             -- ISO date
    recorded_at TEXT NOT NULL
);

-- subject question: kind created, closed, suspended, reopened (detail: the
-- synthesis or the reason); conclusion: created as or changed to retained,
-- proposed, rejected; hypothesis: open (created), confirmed, abandoned
-- (detail: the reason), reopened.
CREATE TABLE research_event (
    id_event    INTEGER PRIMARY KEY,
    id_question TEXT NOT NULL REFERENCES question (code) ON DELETE CASCADE,
    happened_on TEXT NOT NULL,             -- ISO date
    recorded_at TEXT NOT NULL,             -- local date and time
    subject     TEXT NOT NULL CHECK (subject IN ('question', 'conclusion', 'hypothesis')),
    kind        TEXT NOT NULL,
    code        TEXT,                      -- the conclusion or hypothesis (no key)
    detail      TEXT
);

-- Directed association "relates to" between two conclusions.
--   replaces     : the 'from' conclusion replaces the 'to' conclusion
--   derives_from : the 'from' conclusion is deduced from the 'to' conclusion
-- Competition is NOT expressed here: it goes through the question.
CREATE TABLE conclusion_link (
    id_conclusion_from TEXT    NOT NULL REFERENCES conclusion (code) ON DELETE CASCADE,
    id_conclusion_to   TEXT    NOT NULL REFERENCES conclusion (code) ON DELETE CASCADE,
    link_type          TEXT NOT NULL CHECK (link_type IN ('replaces', 'derives_from')),
    reason             TEXT,
    PRIMARY KEY (id_conclusion_from, id_conclusion_to, link_type),
    CHECK (id_conclusion_from <> id_conclusion_to)
);

-- Association "identified as": candidate persons for a mention (competing)
CREATE TABLE identification (
    id_mention    TEXT    NOT NULL REFERENCES mention (code) ON DELETE CASCADE,
    id_person     TEXT    NOT NULL REFERENCES person (code),
    status        TEXT NOT NULL DEFAULT 'proposed'
                  CHECK (status IN ('retained', 'proposed', 'rejected')),
    confidence    TEXT NOT NULL REFERENCES confidence_level (code),
    justification TEXT,
    PRIMARY KEY (id_mention, id_person)
);

-- At most one retained identification per mention
CREATE UNIQUE INDEX uq_identification_retained
    ON identification (id_mention) WHERE status = 'retained';

-- ============================================================
-- DATES
-- Kept as written in the source (original calendar), plus a Julian day
-- range used to sort and compare across calendars.
-- "before 1900": julian_day_min is NULL; "after 1900": julian_day_max is NULL.
-- The French Republican calendar has 13 months (the 13th = complementary days).
--
-- A date row belongs to exactly ONE object, an evidence, a conclusion or an
-- hypothesis (schema 11),
-- and is never shared. Each object has at most one 'start' and one 'end' date.
-- ============================================================

CREATE TABLE genealogical_date (
    id_date         INTEGER PRIMARY KEY,
    id_calendar     INTEGER NOT NULL REFERENCES calendar (id_calendar),
    id_evidence     TEXT    REFERENCES evidence (code) ON DELETE CASCADE,
    id_conclusion   TEXT    REFERENCES conclusion (code) ON DELETE CASCADE,
    id_hypothesis   TEXT    REFERENCES hypothesis (code) ON DELETE CASCADE,
    -- schema 13: the bound of a question in time (« Profession de Jean
    -- Muller en 1785 »), grammar 0.37
    id_question     TEXT    REFERENCES question (code) ON DELETE CASCADE,
    bound           TEXT NOT NULL DEFAULT 'start' CHECK (bound IN ('start', 'end')),
    year            INTEGER,
    month           INTEGER CHECK (month BETWEEN 1 AND 13),
    day             INTEGER CHECK (day BETWEEN 1 AND 31),
    qualifier       TEXT NOT NULL DEFAULT 'exact'
                    CHECK (qualifier IN ('exact', 'about', 'before', 'after', 'between')),
    julian_day_min  INTEGER,
    julian_day_max  INTEGER,
    original_text   TEXT,
    CHECK ((id_evidence IS NOT NULL) + (id_conclusion IS NOT NULL)
           + (id_hypothesis IS NOT NULL) + (id_question IS NOT NULL) = 1),
    CHECK (julian_day_min IS NULL OR julian_day_max IS NULL
           OR julian_day_min <= julian_day_max),
    CHECK (day IS NULL OR month IS NOT NULL),
    CHECK (year IS NOT NULL OR original_text IS NOT NULL),
    UNIQUE (id_evidence, bound),
    UNIQUE (id_conclusion, bound),
    UNIQUE (id_hypothesis, bound),
    UNIQUE (id_question, bound)
);

-- ============================================================
-- Journal of the changes (undo / redo, grammar 0.28, schema 10)
-- One change_set per input of the console (a line, a block, a .load file)
-- that changed the base; one change_log row per row inserted, updated or
-- deleted, with its values before and after, as JSON. The rows are written
-- by TEMP triggers that journal.install creates at each opening: they are
-- never stored in the file. The journal is emptied when the schema changes.
-- ============================================================

CREATE TABLE change_set (
    id_change_set INTEGER PRIMARY KEY,
    entered_at    TEXT NOT NULL,           -- local date and time, ISO 8601
    input         TEXT NOT NULL,           -- the text entered
    state         TEXT NOT NULL DEFAULT 'done' CHECK (state IN ('done', 'undone'))
);

CREATE TABLE change_log (
    id_change_log INTEGER PRIMARY KEY,
    id_change_set INTEGER NOT NULL REFERENCES change_set (id_change_set) ON DELETE CASCADE,
    table_name    TEXT NOT NULL,
    operation     TEXT NOT NULL CHECK (operation IN ('insert', 'update', 'delete')),
    row_id        INTEGER NOT NULL,        -- rowid of the row
    old_values    TEXT,                    -- JSON object, update and delete
    new_values    TEXT                     -- JSON object, insert and update
);

-- ------------------------------------------------------------
-- Indexes on the most used foreign keys
-- ------------------------------------------------------------

CREATE INDEX idx_place_parent         ON place (id_parent_place);
CREATE INDEX idx_citation_source      ON citation (id_source);
CREATE INDEX idx_mention_citation     ON mention (id_citation);
CREATE INDEX idx_evidence_citation    ON evidence (id_citation);
CREATE INDEX idx_evidence_type        ON evidence (id_fact_type);
CREATE INDEX idx_involvement_mention  ON involvement (id_mention);
CREATE INDEX idx_relation_mention     ON mention_relation (id_mention);
CREATE INDEX idx_relation_mention_to  ON mention_relation (id_mention_to);
CREATE INDEX idx_question_type        ON question (id_fact_type);
CREATE INDEX idx_question_person      ON question_person (id_person);
CREATE INDEX idx_conclusion_question  ON conclusion (id_question);
CREATE INDEX idx_conclusion_place     ON conclusion (id_place);
CREATE INDEX idx_concl_evid_evidence  ON conclusion_evidence (id_evidence);
CREATE INDEX idx_participation_person ON participation (id_person);
CREATE INDEX idx_crelation_person     ON conclusion_relation (id_person);
CREATE INDEX idx_crelation_person_to  ON conclusion_relation (id_person_to);
CREATE INDEX idx_link_to              ON conclusion_link (id_conclusion_to);
CREATE INDEX idx_hypothesis_question  ON hypothesis (id_question);
CREATE INDEX idx_hparticipant_person  ON hypothesis_participant (id_person);
CREATE INDEX idx_research_source     ON research (id_source);
CREATE INDEX idx_rquestion_question   ON research_question (id_question);
CREATE INDEX idx_rhypothesis_hyp      ON research_hypothesis (id_hypothesis);
CREATE INDEX idx_note_question        ON research_note (id_question);
CREATE INDEX idx_event_question       ON research_event (id_question);
CREATE INDEX idx_identification_pers  ON identification (id_person);
CREATE INDEX idx_date_julian_range    ON genealogical_date (julian_day_min, julian_day_max);

CREATE INDEX idx_change_log_set       ON change_log (id_change_set);

-- ------------------------------------------------------------
-- Views
-- ------------------------------------------------------------

-- Names as written in the documents (evidence of type 'Name')
CREATE VIEW v_mention_name AS
SELECT i.id_mention,
       e.code AS id_evidence,
       MAX(CASE WHEN aty.label = 'Given name'  THEN ea.value END) AS given_name,
       MAX(CASE WHEN aty.label = 'Family name' THEN ea.value END) AS family_name
FROM evidence e
JOIN fact_type          ft  ON ft.id_fact_type = e.id_fact_type AND ft.label = 'Name'
JOIN involvement        i   ON i.id_evidence = e.code
JOIN role               r   ON r.id_role = i.id_role AND r.label = 'Holder'
JOIN evidence_attribute ea  ON ea.id_evidence = e.code
JOIN attribute_type     aty ON aty.id_attribute_type = ea.id_attribute_type
GROUP BY i.id_mention, e.code;

-- Names concluded for persons (conclusion of a question of type 'Name')
CREATE VIEW v_person_name AS
SELECT p.id_person,
       c.code AS id_conclusion,
       c.status,
       c.confidence,
       MAX(CASE WHEN aty.label = 'Given name'  THEN ca.value END) AS given_name,
       MAX(CASE WHEN aty.label = 'Family name' THEN ca.value END) AS family_name
FROM conclusion c
JOIN question             q   ON q.code = c.id_question
JOIN fact_type            ft  ON ft.id_fact_type = q.id_fact_type AND ft.label = 'Name'
JOIN participation        p   ON p.id_conclusion = c.code
JOIN role                 r   ON r.id_role = p.id_role AND r.label = 'Holder'
JOIN conclusion_attribute ca  ON ca.id_conclusion = c.code
JOIN attribute_type       aty ON aty.id_attribute_type = ca.id_attribute_type
GROUP BY p.id_person, c.code;

-- ------------------------------------------------------------
-- Reference data
-- ------------------------------------------------------------

INSERT INTO calendar (label) VALUES
    ('Gregorian'), ('Julian'), ('French Republican');

INSERT INTO fact_type (label) VALUES
    ('Birth'), ('Baptism'), ('Marriage'), ('Death'), ('Burial'),
    ('Name'), ('Occupation'), ('Residence'), ('Judgment'), ('Relationship'), ('Banns');
UPDATE fact_type SET default_question = 1 WHERE label IN ('Name', 'Birth', 'Death', 'Relationship');

-- The first roles, in their historical order; roles.sync (roles.py) adds
-- the others, their kinship and the table fact_type_role.
INSERT INTO role (label) VALUES
    ('Child'), ('Husband'), ('Wife'), ('Deceased'), ('Witness'), ('Holder'), ('Baptized');

INSERT INTO attribute_type (label) VALUES
    ('Given name'), ('Family name'), ('Nickname'), ('Occupation');

INSERT INTO confidence_level (code, label, rank) VALUES
    ('proved',     'Proved',     1),
    ('probable',   'Probable',   2),
    ('possible',   'Possible',   3),
    ('improbable', 'Improbable', 4);

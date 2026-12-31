"""Syntax highlighting of the DSL (Pygments lexer and colour styles).

Token classes follow the table of the grammar ("Coloration syntaxique"):
keyword, status, confidence, code, string, date, punctuation. Other words
(fact types, roles, place types such as `Birth`, `Child`) are labels.
"""

from __future__ import annotations

from pygments.lexer import RegexLexer, bygroups, words
from pygments.token import (
    Comment, Error, Keyword, Literal, Name, Number, Operator, Punctuation,
    String, Text, Whitespace,
)

from .dsl.syntax import CONFIDENCES, KEYWORDS, STATUSES

# Custom token types, one per class of the grammar table
Status = Keyword.Status
Confidence = Keyword.Confidence
Code = Name.Code
Label = Name.Label
Date = Literal.Date
MetaCommand = Comment.Meta

_DATE_WORDS = ("between", "written")
_QUALIFIERS = ("about", "before", "after")
_CALENDARS = ("gregorian", "julian", "republican")
_LEVEL_WORDS = set(STATUSES) | set(CONFIDENCES)
_PLAIN_KEYWORDS = sorted(KEYWORDS - _LEVEL_WORDS - set(_DATE_WORDS) - set(_QUALIFIERS)
                         - set(_CALENDARS) - {"and"}, key=len, reverse=True)
_ISO = r"-?\d{4}(?:-\d{1,2}(?:-\d{1,2})?)?(?![\d./])"
_DMY = r"(?:\d{1,2}/)?\d{1,2}/\d{4}(?![\d./-])"     # DD/MM/YYYY, MM/YYYY


class GenealogyDslLexer(RegexLexer):
    name = "Genealogy DSL"
    aliases = ["genealogy", "gdsl"]
    filenames = ["*.gen"]
    flags = 0

    tokens = {
        "root": [
            (r"^\.[a-z]+.*$", MetaCommand),                  # console commands (.help, .load)
            (r"(?im)^(?:pin|unpin(?:[ \t]+all)?)(?=[ \t]*$)", Keyword),  # console commands
            (r"(?im)^use(?=[ \t]|$)", Keyword),
            (r"(?im)^(ls)([ \t]+)(bases)(?=[ \t]*$)", bygroups(Keyword, Whitespace, Keyword)),
            (r"(?im)^(new)([ \t]+)(base)(?=[ \t]|$)", bygroups(Keyword, Whitespace, Keyword)),
            (r"\s+", Whitespace),
            (r'"""[\s\S]*?"""', String),                   # transcription on several lines
            (r'"""[\s\S]*', String),                         # ... still being typed
            (r'"(?:[^"\\\n]|\\.)*"', String),
            (r'"[^\n]*', Error),                               # unterminated string
            (r"@[A-Za-z][A-Za-z0-9_-]*", Code),                # local names (@fred)
            (_DMY, Date),
            (_ISO, Date),
            # ages: 60y, 10m, 5d, 57y10m5d
            (r"(?=\d+[yYmMdD])(?:\d+[yY])?(?:\d+[mM])?(?:\d+[dD])?(?![A-Za-z0-9_])", Number),
            (r"-?\d+(?:\.\d+)?", Number),
            (r"(\()(\s*)((?i:gregorian|julian|republican))(\s*)(\))",
             bygroups(Date, Whitespace, Date, Whitespace, Date)),
            # about/before/after are date qualifiers only before a date
            (r"(?i:about|before|after)(?=\s+-?\d)", Date),
            (r"(?i:between|written)\b", Date),
            (r"(?i:and)(?=\s+-?\d)", Date),
            (words(STATUSES, prefix=r"(?i)\b", suffix=r"\b"), Status),
            (words(CONFIDENCES, prefix=r"(?i)\b", suffix=r"\b"), Confidence),
            (words(_PLAIN_KEYWORDS + ["about", "before", "after", "and"],
                   prefix=r"(?i)\b", suffix=r"(?![A-Za-z0-9_-])"), Keyword),
            # codes: letters then at least one digit (S1, E12, K3, C1-bis)
            (r"[A-Za-z][A-Za-z_]*\d[A-Za-z0-9_-]*", Code),
            # a word just before '=' is a code too
            (r"[A-Za-z][A-Za-z0-9_-]*(?=\s*=)", Code),
            (r"[A-Za-z][A-Za-z0-9_-]*", Label),
            (r"=", Operator),
            (r"[:,()]", Punctuation),
            (r".", Text),
        ]
    }


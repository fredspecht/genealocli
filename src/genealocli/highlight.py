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
_ISO = r"-?\d{4}(?:-\d{1,2}(?:-\d{1,2})?)?(?![\d.])"


class GenealogyDslLexer(RegexLexer):
    name = "Genealogy DSL"
    aliases = ["genealogy", "gdsl"]
    filenames = ["*.gen"]
    flags = 0

    tokens = {
        "root": [
            (r"^\.[a-z]+.*$", MetaCommand),                  # REPL commands (.help)
            (r"(?im)^(?:pin|unpin(?:[ \t]+all)?)(?=[ \t]*$)", Keyword),  # console commands
            (r"\s+", Whitespace),
            (r'"(?:[^"\\\n]|\\.)*"', String),
            (r'"[^\n]*', Error),                               # unterminated string
            (r"@[A-Za-z][A-Za-z0-9_-]*", Code),                # local names (@fred)
            (_ISO, Date),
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


# prompt_toolkit / Pygments style names. Readable on dark and light terminals.
STYLE = {
    "pygments.keyword": "bold #3b82f6",
    "pygments.keyword.status": "bold #d946ef",
    "pygments.keyword.confidence": "bold #f59e0b",
    "pygments.name.code": "bold #10b981",
    "pygments.name.label": "#06b6d4",
    "pygments.literal.date": "#ef4444",
    "pygments.literal.string": "#84cc16",
    "pygments.number": "#ef4444",
    "pygments.operator": "#9ca3af",
    "pygments.punctuation": "#9ca3af",
    "pygments.comment.meta": "italic #a78bfa",
    "pygments.error": "bg:#7f1d1d #ffffff",
    # output
    "ok": "#10b981",
    "kind": "",
    "code": "bold #10b981",
    "title": "bold underline",
    "header": "bold",
    "dim": "#9ca3af",
    "link": "underline #3b82f6",
    "status": "#d946ef",
    "confidence": "#f59e0b",
    "error": "bold #ef4444",
    "prompt": "bold #3b82f6",
    "continuation": "#9ca3af",
    "bottom-toolbar": "noreverse bg:#1f2937 #e5e7eb",
    "toolbar.sig": "#e5e7eb",
    "toolbar.dim": "#9ca3af",
}


def pygments_style():
    """The same colours as a Pygments style, for `genealocli highlight`."""
    from pygments.style import Style
    from pygments.token import string_to_tokentype

    styles = {string_to_tokentype(key[len("pygments."):].title()): value
              for key, value in STYLE.items() if key.startswith("pygments.")}
    return type("GenealogyDslStyle", (Style,), {"styles": styles})

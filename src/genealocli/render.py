"""Text rendering of results, as (style, text) fragments.

The fragments can be printed in colour by prompt_toolkit, or joined into plain
text (`plain`) for scripts, pipes and tests.
"""

from __future__ import annotations

import unicodedata

from .help import HelpResult
from .fr import fr
from .results import Changed, CitationSheet, Created, Dossier, MentionSheet, SourceSheet, Table

MAX_CELL = 60


ESCAPE = "[ZeroWidthEscape]"
LINK_LABEL = "Consulter"
_OSC8 = "\x1b]8;;"
_ST = "\x1b\\"


def link(url: str, label: str = LINK_LABEL) -> list:
    """A terminal hyperlink (OSC 8): the label is shown, a click opens the url.

    Terminals that know OSC 8 (Windows Terminal, iTerm2, GNOME, VS Code...)
    show only the label; `without_links` swaps it back for the url where the
    output cannot carry the link (pipes, scripts, old consoles).
    """
    safe = "".join(ch for ch in url if ch >= " " and ch != "\x7f")
    return [(ESCAPE, f"{_OSC8}{safe}{_ST}"), ("class:link", label), (ESCAPE, f"{_OSC8}{_ST}")]


def without_links(fragments: list) -> list:
    """Replace each terminal link by its url as plain text."""
    out, url = [], None
    for style, text in fragments:
        if style == ESCAPE and text.startswith(_OSC8):
            target = text[len(_OSC8):-len(_ST)]
            if target:
                url = target
                out.append(("class:dim", target))
            else:
                url = None
        elif url is None:
            out.append((style, text))
    return out


def plain(fragments: list) -> str:
    return "".join(text for _, text in without_links(fragments))


def _width(text: str) -> int:
    return sum(0 if unicodedata.combining(ch) else 1 for ch in text)


def _cell(value) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    return text if len(text) <= MAX_CELL else text[: MAX_CELL - 1] + "…"


def render(result) -> list:
    if isinstance(result, Created):
        name = f" ({result.name})" if result.name else ""
        label = f"  {result.label}" if result.label else ""
        return [("class:ok", "created "), ("class:kind", result.kind + " "),
                ("class:code", result.code), ("class:dim", name), ("", label + "\n")]
    if isinstance(result, Changed):
        return [("class:ok", "ok "), ("", result.message + "\n")]
    if isinstance(result, Table):
        return _table(result)
    if isinstance(result, Dossier):
        return _dossier(result)
    if isinstance(result, CitationSheet):
        return _citation(result)
    if isinstance(result, SourceSheet):
        return _source(result)
    if isinstance(result, MentionSheet):
        return _mention(result)
    if isinstance(result, HelpResult):
        return render_help(result)
    return [("", repr(result) + "\n")]


def dsl_fragments(text: str, indent: str = "") -> list:
    """DSL text coloured with the lexer, as fragments (one indent per line)."""
    from .highlight import GenealogyDslLexer
    out: list = [("", indent)]
    for ttype, value in GenealogyDslLexer(stripnl=False, ensurenl=False).get_tokens(text):
        style = "class:pygments." + ".".join(ttype).lower() if ttype else ""
        parts = value.split("\n")
        for i, part in enumerate(parts):
            if i:
                out.append(("", "\n" + indent))
            if part:
                out.append((style, part))
    return out


def _wrap(text: str, width: int = 78, indent: str = "  ") -> str:
    import textwrap
    return "\n".join(textwrap.wrap(text, width, initial_indent=indent,
                                    subsequent_indent=indent)) + "\n"


def render_help(h: HelpResult) -> list:
    data = h.to_data()
    if h.kind == "index":
        out = [("class:title", data["title"] + "\n"), ("", _wrap(data["intro"]))]
        for group in data["groups"]:
            out.append(("class:header", f"\n{group['title']}\n"))
            for t in group["topics"]:
                out += [("", "  "), ("class:pygments.keyword", t["name"].ljust(11)),
                        ("", " " + t["summary"] + "\n")]
        out.append(("", "\n"))
        for tip in data["tips"]:
            out += [("class:dim", "  · " + tip + "\n")]
        return out
    if h.kind == "notfound":
        out = [("class:error", data["message"])]
        if data["suggestions"]:
            out.append(("", " Vouliez-vous dire : " + ", ".join(
                f"help {s}" for s in data["suggestions"]) + " ?"))
        return out + [("class:dim", "\n  help : liste des sujets\n")]
    out = [("class:title", data["title"] + "\n"), ("class:dim", "  " + data["summary"] + "\n")]
    if data["syntax"]:
        out.append(("class:header", "\nSyntaxe\n"))
        out += dsl_fragments(data["syntax"], "  ") + [("", "\n")]
    if data["text"]:
        out.append(("", "\n" + _wrap(data["text"])))
    if data["examples"]:
        out.append(("class:header", "\nExemples\n"))
        for ex in data["examples"]:
            out += dsl_fragments(ex, "  ") + [("", "\n\n")]
    if data["see"]:
        out.append(("class:dim", "Voir aussi : " + ", ".join(
            f"help {s}" for s in data["see"]) + "\n"))
    return out


def _table(t: Table) -> list:
    cells = [[_cell(v) for v in row] for row in t.rows]
    widths = [max([_width(c)] + [_width(r[i]) for r in cells]) for i, c in enumerate(t.columns)]
    out = [("class:title", f"{t.title} ({len(t.rows)})\n")]
    if not t.rows:
        return out + [("class:dim", "  (aucun résultat)\n")]
    head = "  ".join(c.ljust(w) for c, w in zip(t.columns, widths)).rstrip()
    out += [("class:header", "  " + head + "\n")]
    for row in cells:
        out.append(("", "  "))
        for i, (value, w) in enumerate(zip(row, widths)):
            pad = " " * (w - _width(value)) + ("  " if i < len(row) - 1 else "")
            style = "class:code" if i == 0 else ""
            out.append((style, value))
            out.append(("", pad if i < len(row) - 1 else ""))
        out.append(("", "\n"))
    return out


def _level(status, confidence) -> list:
    return [("class:dim", "["), ("class:status", fr(status)), ("class:dim", ", "),
            ("class:confidence", fr(confidence)), ("class:dim", "]")]


# The output of `show` is in French; the DSL keywords stay in English.
NONE_FR = "(aucune)"
_STANCE_FR = {"supports": "soutenue par", "refutes": "réfutée par"}
_STANCE_FROM_EVIDENCE_FR = {"supports": "soutient", "refutes": "réfute"}
_LINK_FR = {"replaces": "remplace", "derives_from": "découle de"}


def _period(start, end) -> str:
    return f"{start} jusqu'à {end}" if start and end else (start or "")


def _dossier(d: Dossier) -> list:
    out = [("class:title", "Personne "), ("class:code", d.code)]
    out += [("", f"  {d.name}\n")] if d.name else [("class:dim", "  (aucun nom conclu)\n")]

    out.append(("class:header", "  Identifications\n"))
    if not d.identifications:
        out.append(("class:dim", f"    {NONE_FR}\n"))
    for i in d.identifications:
        # the citation by its locator (its code when it has none), the source by its title
        out += [("", "    "), ("class:code", i["mention"]), ("", "  ")]
        out += [("", i["locator"])] if i["locator"] else [("class:code", i["citation"])]
        out += [("", f", {i['title']}  ")]
        out += _level(i["status"], i["confidence"]) + [("", "\n")]
        if i["justification"]:
            out.append(("class:dim", f"        {i['justification']}\n"))

    out.append(("class:header", "  Questions\n"))
    if not d.questions:
        out.append(("class:dim", f"    {NONE_FR}\n"))
    for q in d.questions:
        out += [("", "    "), ("class:code", q["code"]), ("", f"  {fr(q['fact_type'])}\n")]
        for k in q["conclusions"]:
            out += [("", "      "), ("class:code", k["code"])]
            facts = []
            if k["start"]:
                facts.append(_period(k["start"], k["end"]))
            if k["place"]:
                facts.append(f"{k['place']['label']} ({k['place']['code']})")
            if k["attributes"]:
                facts.append(" ".join(a["value"] for a in k["attributes"]))
            if facts:
                out.append(("", "  " + ", ".join(facts)))
            out += [("", "  ")] + _level(k["status"], k["confidence"]) + [("", "\n")]
            if k["participants"]:
                parts = ", ".join(f"{p['person']} comme {fr(p['role'])}"
                                  for p in k["participants"])
                out.append(("class:dim", f"          participants : {parts}\n"))
            for stance in ("supports", "refutes"):
                evs = [e for e in k["evidence"] if e["stance"] == stance]
                if not evs:
                    continue
                out.append(("", f"          {_STANCE_FR[stance]} "))
                for j, e in enumerate(evs):
                    if j:
                        out.append(("", ", "))
                    out += [("class:code", e["code"]),
                            ("", f" ({fr(e['fact_type'])}, {fr(e['quality'])}, {fr(e['kind'])}, "
                                 f"{e['citation']}/{e['source']}")]
                    if e["date"]:
                        out.append(("", f", {e['date']}"))
                    if e["place"]:
                        out.append(("", f", {e['place']}"))
                    out.append(("", ")"))
                out.append(("", "\n"))
            for link in k["links"]:
                verb = _LINK_FR.get(link["type"], link["type"])
                reason = f" : {link['reason']}" if link["reason"] else ""
                out.append(("class:dim", f"          {verb} {link['target']}{reason}\n"))
            if k["note"]:
                out.append(("class:dim", f"          note : {k['note']}\n"))
            if k["because"]:
                out.append(("class:dim", f"          justification : {k['because']}\n"))
    return out


def _evidence_date(e: dict) -> str:
    """Date of an evidence in a citation sheet: day first, then as written."""
    text = _period(e["date"], e["end"])
    if e["written"]:
        text = f'{text} (\u00ab {e["written"]} \u00bb)' if text else f'\u00ab {e["written"]} \u00bb'
    return text


def _citation(c: CitationSheet) -> list:
    out = [("class:title", "Citation "), ("class:code", c.code)]
    out += [("", f"  {c.locator}\n")] if c.locator else [("", "\n")]
    out += [("class:header", "  Source "), ("class:code", c.source["code"]),
            ("", f"  {c.source['title']}\n")]
    if c.text:
        out += [("class:header", "  Texte "), ("", f" \u00ab {c.text} \u00bb\n")]

    out.append(("class:header", "  Mentions\n"))
    if not c.mentions:
        out.append(("class:dim", f"    {NONE_FR}\n"))
    for m in c.mentions:
        out += [("", "    "), ("class:code", m["code"])]
        out += [("", f"  {m['name']}")] if m["name"] else [("class:dim", "  (sans nom)")]
        if not m["identifications"]:
            out.append(("class:dim", "  non identifiée"))
        for j, i in enumerate(m["identifications"]):
            out.append(("", ", " if j else "  identifiée à "))
            out += [("class:code", i["person"]), ("", " ")] + _level(i["status"], i["confidence"])
        out.append(("", "\n"))

    out.append(("class:header", "  Preuves\n"))
    if not c.evidences:
        out.append(("class:dim", f"    {NONE_FR}\n"))
    for e in c.evidences:
        facts = [x for x in (_evidence_date(e), e["place"]) if x]
        if e["attributes"]:
            facts.append(" ".join(a["value"] for a in e["attributes"]))
        out += [("", "    "), ("class:code", e["code"]), ("", f"  {fr(e['fact_type'])}")]
        if facts:
            out.append(("", "  " + ", ".join(facts)))
        out.append(("class:dim", f"  ({fr(e['quality'])}, {fr(e['kind'])})\n"))
        if e["roles"]:
            out.append(("class:dim", "        rôles : "))
            for j, r in enumerate(e["roles"]):
                if j:
                    out.append(("class:dim", ", "))
                out += [("class:code", r["mention"]), ("class:dim", f" comme {fr(r['role'])}")]
            out.append(("", "\n"))
        for k in e["conclusions"]:
            out += [("", f"        {_STANCE_FROM_EVIDENCE_FR[k['stance']]} "), ("class:code", k["code"]),
                    ("", " ("), ("class:code", k["question"]), ("", f" {fr(k['fact_type'])})  ")]
            out += _level(k["status"], k["confidence"]) + [("", "\n")]
        if e["note"]:
            out.append(("class:dim", f"        note : {e['note']}\n"))
    return out


EXCERPT = 80


def _excerpt(text: str) -> str:
    return text if len(text) <= EXCERPT else text[:EXCERPT - 1].rstrip() + "\u2026"


def _count(n: int, word: str) -> str:
    return f"{n} {word}" + ("s" if n > 1 else "")


def _source(s: SourceSheet) -> list:
    out = [("class:title", "Source "), ("class:code", s.code), ("", f"  {s.title}\n")]
    details = [f"{k} {v}" for k, v in (("type", s.source_type), ("classification", fr(s.classification)),
                                       ("dépôt", s.repository), ("référence", s.reference)) if v]
    if details or s.url:
        out.append(("class:dim", "  " + " \u00b7 ".join(details)))
        if s.url:
            out.append(("class:dim", " \u00b7 " if details else ""))
            out += link(s.url)
        out.append(("", "\n"))

    out.append(("class:header", "  Citations\n"))
    if not s.citations:
        out.append(("class:dim", f"    {NONE_FR}\n"))
    for c in s.citations:
        out += [("", "    "), ("class:code", c["code"])]
        if c["locator"]:
            out.append(("", f"  {c['locator']}"))
        out.append(("class:dim", f"  ({_count(c['mentions'], 'mention')}, "
                                 f"{_count(c['evidences'], 'preuve')})\n"))
        if c["text"]:
            out.append(("class:dim", f"        \u00ab {_excerpt(c['text'])} \u00bb\n"))

    out.append(("class:header", "  Personnes\n"))
    if not s.persons:
        out.append(("class:dim", f"    {NONE_FR}\n"))
    for p in s.persons:
        out += [("", "    "), ("class:code", p["code"])]
        out += [("", f"  {p['name']}")] if p["name"] else [("class:dim", "  (aucun nom conclu)")]
        out.append(("class:dim", "  par "))
        for j, v in enumerate(p["via"]):
            if j:
                out.append(("class:dim", ", "))
            out += [("class:code", v["mention"]), ("class:dim", " ("), ("class:code", v["citation"]),
                    ("class:dim", ") ")] + _level(v["status"], v["confidence"])
        out.append(("", "\n"))
    return out


def _mention(m: MentionSheet) -> list:
    out = [("class:title", "Mention "), ("class:code", m.code)]
    out += [("", f"  {m.name}")] if m.name else [("class:dim", "  (sans nom)")]
    if m.local_names:
        out.append(("class:dim", "  nom local " + ", ".join(m.local_names)))
    out.append(("", "\n"))
    out += [("class:header", "  Citation "), ("class:code", m.citation["code"])]
    out += [("", f"  {m.citation['locator']}\n")] if m.citation["locator"] else [("", "\n")]
    out += [("class:header", "  Source "), ("class:code", m.source["code"]),
            ("", f"  {m.source['title']}\n")]

    out.append(("class:header", "  Preuves\n"))
    if not m.evidences:
        out.append(("class:dim", f"    {NONE_FR}\n"))
    for e in m.evidences:
        facts = [x for x in (_evidence_date(e), e["place"]) if x]
        if e["attributes"]:
            facts.append(" ".join(a["value"] for a in e["attributes"]))
        out += [("", "    "), ("class:code", e["code"]), ("", f"  {fr(e['fact_type'])}")]
        if facts:
            out.append(("", "  " + ", ".join(facts)))
        out.append(("", "  comme " + ", ".join(fr(r) for r in e["roles"])))
        out.append(("class:dim", f"  ({fr(e['quality'])}, {fr(e['kind'])})\n"))

    out.append(("class:header", "  Identifications\n"))
    if not m.identifications:
        out.append(("class:dim", "    (non identifiée)\n"))
    for i in m.identifications:
        out += [("", "    "), ("class:code", i["person"])]
        out += [("", f"  {i['name']}  ")] if i["name"] else [("class:dim", "  (aucun nom conclu)  ")]
        out += _level(i["status"], i["confidence"]) + [("", "\n")]
        if i["justification"]:
            out.append(("class:dim", f"        {i['justification']}\n"))
    return out

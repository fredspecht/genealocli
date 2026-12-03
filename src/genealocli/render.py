"""Text rendering of results, as (style, text) fragments.

The fragments can be printed in colour by prompt_toolkit, or joined into plain
text (`plain`) for scripts, pipes and tests.
"""

from __future__ import annotations

import unicodedata

from .help import HelpResult
from .results import Changed, Created, Dossier, Table

MAX_CELL = 60


def plain(fragments: list) -> str:
    return "".join(text for _, text in fragments)


def _width(text: str) -> int:
    return sum(0 if unicodedata.combining(ch) else 1 for ch in text)


def _cell(value) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    return text if len(text) <= MAX_CELL else text[: MAX_CELL - 1] + "…"


def render(result) -> list:
    if isinstance(result, Created):
        how = " (generated code)" if result.generated else ""
        return [("class:ok", "created "), ("class:kind", result.kind + " "),
                ("class:code", result.code), ("class:dim", how), ("", "\n")]
    if isinstance(result, Changed):
        return [("class:ok", "ok "), ("", result.message + "\n")]
    if isinstance(result, Table):
        return _table(result)
    if isinstance(result, Dossier):
        return _dossier(result)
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
        return out + [("class:dim", "  (none)\n")]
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
    return [("class:dim", "["), ("class:status", status), ("class:dim", ", "),
            ("class:confidence", confidence), ("class:dim", "]")]


def _dossier(d: Dossier) -> list:
    out = [("class:title", "Person "), ("class:code", d.code), ("", "\n")]

    out.append(("class:header", "  Names\n"))
    if not d.names:
        out.append(("class:dim", "    (no concluded name)\n"))
    for n in d.names:
        out += [("", "    "), ("class:code", n["conclusion"]), ("", f"  {n['name']}  ")]
        out += _level(n["status"], n["confidence"]) + [("", "\n")]

    out.append(("class:header", "  Identifications\n"))
    if not d.identifications:
        out.append(("class:dim", "    (none)\n"))
    for i in d.identifications:
        label = i["locator"] or i["title"]
        out += [("", "    "), ("class:code", i["mention"]),
                ("", f"  {label} ({i['citation']}, {i['source']})  ")]
        out += _level(i["status"], i["confidence"]) + [("", "\n")]
        if i["justification"]:
            out.append(("class:dim", f"        {i['justification']}\n"))

    out.append(("class:header", "  Questions\n"))
    if not d.questions:
        out.append(("class:dim", "    (none)\n"))
    for q in d.questions:
        out += [("", "    "), ("class:code", q["code"]), ("", f"  {q['label']}"),
                ("class:dim", f"  ({q['fact_type']})\n")]
        for k in q["conclusions"]:
            out += [("", "      "), ("class:code", k["code"]), ("", "  ")]
            out += _level(k["status"], k["confidence"])
            facts = []
            if k["start"]:
                facts.append(k["start"] + (f" until {k['end']}" if k["end"] else ""))
            if k["place"]:
                facts.append(f"{k['place']['label']} ({k['place']['code']})")
            if k["attributes"]:
                facts.append(" ".join(a["value"] for a in k["attributes"]))
            if facts:
                out.append(("", "  " + ", ".join(facts)))
            out.append(("", "\n"))
            if k["participants"]:
                parts = ", ".join(f"{p['person']} as {p['role']}" for p in k["participants"])
                out.append(("class:dim", f"          participants: {parts}\n"))
            for stance in ("supports", "refutes"):
                evs = [e for e in k["evidence"] if e["stance"] == stance]
                if not evs:
                    continue
                label = "supported by" if stance == "supports" else "refuted by"
                out.append(("", f"          {label} "))
                for j, e in enumerate(evs):
                    if j:
                        out.append(("", ", "))
                    out += [("class:code", e["code"]),
                            ("", f" ({e['fact_type']}, {e['quality']}, {e['kind']}, "
                                 f"{e['citation']}/{e['source']}")]
                    if e["date"]:
                        out.append(("", f", {e['date']}"))
                    if e["place"]:
                        out.append(("", f", {e['place']}"))
                    out.append(("", ")"))
                out.append(("", "\n"))
            for link in k["links"]:
                verb = "replaces" if link["type"] == "replaces" else "derives from"
                reason = f": {link['reason']}" if link["reason"] else ""
                out.append(("class:dim", f"          {verb} {link['target']}{reason}\n"))
            if k["because"]:
                out.append(("class:dim", f"          because: {k['because']}\n"))
    return out

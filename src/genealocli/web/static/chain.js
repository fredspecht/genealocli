/* MAQUETTE : enchaînement source -> citation -> mention -> personne dans les fiches show.
   Variante choisie par ?chain=A|B|C dans l'URL. */
const CHAIN = (new URLSearchParams(location.search).get("chain") || "").toUpperCase();

const personLinks = (ps) => ps.length
  ? ps.map((p) => el("span", { class: `ch-person ${p.status}` }, codeLink(p.code), " ",
      p.name || "(aucun nom conclu)",
      p.status !== "retained" ? el("span", { class: "dim" }, ` (${fr(p.status)})`) : null))
  : [el("span", { class: "dim" }, "non identifiée")];

/* ---------- A : fil d'Ariane au-dessus du titre (ascendants seulement) */
function crumbs(chain, focus) {
  const items = [[chain.source.code, chain.source.title]];
  if (focus.kind === "mention") {
    const c = chain.citations.find((x) => x.code === focus.citation);
    items.push([c.code, c.locator || ""]);
  }
  const nodes = [];
  items.forEach(([code, label], i) => {
    nodes.push(el("span", { class: "crumb" }, codeLink(code), " ", el("span", {}, label)));
    nodes.push(el("span", { class: "crumb-sep" }, "›"));
  });
  return el("div", { class: "crumbs" }, nodes);
}

/* ---------- B : arbre indenté avec traits */
function treeNode(code, label, extra, opts = {}) {
  return el("div", { class: `tn${opts.current ? " current" : ""}${opts.dim ? " off" : ""}` },
    codeLink(code), label ? el("span", { class: "tn-label" }, label) : null, extra || null);
}
function tree(chain, focus) {
  const root = el("li", {}, treeNode(chain.source.code, chain.source.title, null,
    {}));
  const cits = el("ul", {});
  for (const c of chain.citations) {
    const onPath = focus.kind === "source" || c.code === focus.code || c.code === focus.citation;
    const li = el("li", {}, treeNode(c.code, c.locator,
      onPath ? null : el("span", { class: "dim" }, plural(c.mentions.length, "mention")),
      { current: c.code === focus.code, dim: !onPath }));
    if (onPath && c.mentions.length) {
      li.append(el("ul", {}, c.mentions.map((m) => el("li", {},
        treeNode(m.code, m.name || "(sans nom)",
          el("span", { class: "row" }, el("span", { class: "ch-arrow" }, "→"), personLinks(m.persons)),
          { current: m.code === focus.code, dim: focus.kind === "mention" && m.code !== focus.code })))));
    }
    cits.append(li);
  }
  root.append(cits);
  return el("ul", { class: "chain-tree" }, root);
}

/* ---------- C : schéma en colonnes avec flèches */
function columns(chain, focus) {
  const cits = focus.kind === "source" ? chain.citations
    : chain.citations.filter((c) => c.code === focus.code || c.code === focus.citation);
  const others = chain.citations.length - cits.length;
  const rows = cits.reduce((n, c) => n + Math.max(1, c.mentions.length), 0);
  const grid = el("div", { class: "chain-cols" });
  const head = (t, col) => el("div", { class: "cc-head", style: `grid-column:${col}` }, t);
  const arrowH = (col) => el("div", { class: "cc-head cc-arrow", style: `grid-column:${col}` }, "→");
  grid.append(head("source", 1), arrowH(2), head("citation" + (cits.length > 1 ? "s" : ""), 3), arrowH(4),
    head("mentions", 5), arrowH(6), head("personnes", 7));
  const box = (cls, row, span, col, ...kids) => el("div",
    { class: `cc-box ${cls}`, style: `grid-row:${row} / span ${span}; grid-column:${col}` }, ...kids);
  const link = (row, span, col) => el("div", { class: "cc-link", style: `grid-row:${row} / span ${span}; grid-column:${col}` });
  grid.append(box("", 2, rows, 1,
    codeLink(chain.source.code), el("div", { class: "cc-label" }, chain.source.title),
    others ? el("div", { class: "dim cc-more" }, `+ ${plural(others, "autre citation")}`) : null));
  let r = 2;
  for (const c of cits) {
    const span = Math.max(1, c.mentions.length);
    grid.append(link(r, span, 2), box(c.code === focus.code ? "current" : "", r, span, 3,
      codeLink(c.code), el("div", { class: "cc-label" }, c.locator || "")));
    if (!c.mentions.length) grid.append(el("div", { class: "dim cc-none", style: `grid-row:${r}; grid-column:5` }, "aucune mention"));
    c.mentions.forEach((m, i) => {
      const cur = m.code === focus.code, off = focus.kind === "mention" && !cur;
      grid.append(link(r + i, 1, 4),
        box(`${cur ? "current" : ""}${off ? " off" : ""}`, r + i, 1, 5, codeLink(m.code),
          el("div", { class: "cc-label" }, m.name || "(sans nom)")),
        link(r + i, 1, 6),
        el("div", { class: `cc-persons${off ? " off" : ""}`, style: `grid-row:${r + i}; grid-column:7` },
          m.persons.length ? m.persons.map((p) => el("div", { class: `cc-box person-box ${p.status}` },
            codeLink(p.code), el("div", { class: "cc-label" }, p.name || "(aucun nom conclu)",
              p.status !== "retained" ? el("span", { class: "dim" }, ` · ${fr(p.status)}`) : null)))
          : el("div", { class: "dim cc-none" }, "non identifiée")));
    });
    r += span;
  }
  return el("div", { class: "chain-wrap" }, grid);
}

function addChain(card, data, focus) {
  if (!CHAIN || !data.chain || !data.chain.source) return card;
  const fieldsEl = card.querySelector(":scope > .fields");
  if (CHAIN === "A") {
    if (focus.kind === "source") return card;
    card.prepend(crumbs(data.chain, focus));
    // Le fil remplace les champs « source » / « citation ».
    fieldsEl?.querySelectorAll(".field").forEach((f) => {
      const l = f.querySelector(".field-label").textContent;
      if (l === "source" || l === "citation") f.remove();
    });
    if (fieldsEl && !fieldsEl.children.length) fieldsEl.remove();
    return card;
  }
  const section = [el("h4", { class: "ch-title" }, "Enchaînement"),
    CHAIN === "B" ? tree(data.chain, focus) : columns(data.chain, focus)];
  // Sur la fiche source, le schéma remplace la section Citations ;
  // ailleurs il remplace les champs source / citation et se place avant la première section.
  const h4s = [...card.querySelectorAll(":scope > h4")];
  if (focus.kind === "source") {
    const h = h4s.find((x) => x.textContent === "Citations");
    h.nextElementSibling.remove();
    h.replaceWith(...section);
  } else {
    fieldsEl?.querySelectorAll(".field").forEach((f) => {
      const l = f.querySelector(".field-label").textContent;
      if (l === "source" || l === "citation") f.remove();
    });
    if (fieldsEl && !fieldsEl.children.length) fieldsEl.remove();
    h4s[0].before(...section);
  }
  card.classList.add(`chain-${CHAIN}`);
  return card;
}

const _renderSource = renderSource, _renderCitation = renderCitation, _renderMention = renderMention;
renderSource = (s) => addChain(_renderSource(s), s, { kind: "source", code: s.code });
renderCitation = (c) => addChain(_renderCitation(c), c, { kind: "citation", code: c.code });
renderMention = (m) => addChain(_renderMention(m), m, { kind: "mention", code: m.code, citation: m.citation.code });

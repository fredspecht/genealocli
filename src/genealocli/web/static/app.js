/* genealocli web console: a console in the browser, results drawn as HTML. */
"use strict";

const $ = (sel) => document.querySelector(sel);
const input = $("#input");
const hl = $("#hl");
const transcript = $("#transcript");
const scroller = $("#scroll");
const menu = $("#completions");

const state = {
  base: "",           // name of the base of this tab, sent with every request
  views: {},          // base -> its conversation, pins and history while another is shown
  codes: {},          // code -> kind (source, person...)
  labels: {},         // French labels of the values shown by see
  history: [],        // oldest first
  histPos: null,      // index while browsing, null otherwise
  draft: "",
  tokens: [],         // highlight of the current input
  tokensText: "",
  tokensFresh: false, // true once the server coloured the current text
  hlSeq: 0,
  json: false,
  menuItems: [],
  menuSel: 0,
  menuStart: 0,
  queue: Promise.resolve(),
  last: null,         // last command and its result, for pin
  pins: 0,
};

// ------------------------------------------------------------------ helpers

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ base: state.base, ...body }),
  };
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

function scrollDown() {
  scroller.scrollTop = scroller.scrollHeight;
}

// ------------------------------------------------------------------ codes

/** A code that can be clicked: show a person, a source, a citation or a mention, or
 *  insert any other code at the cursor. */
function codeLink(code, text) {
  if (!code) return "";
  const kind = state.codes[code];
  if (!kind) return el("span", { class: text ? null : "t-code", "data-code": code }, text ?? code);
  const action = clickCommand(code, kind);
  return el("span", {
    class: text ? "code-link text-link" : "code-link", tabindex: "0", role: "button", "data-code": code,
    title: action ? `${code} · ${kind} · click: ${action}` : `${kind} · click to insert`,
    onclick: () => onCode(code),
    onkeydown: (e) => { if (e.key === "Enter") onCode(code); },
  }, text ?? code);
}

function clickCommand(code, kind) {
  if (["person", "repository", "source", "citation", "mention", "evidence", "question", "hypothesis", "search", "note"].includes(kind)) return `see ${code}`;
  return null;
}

function onCode(code) {
  const cmd = clickCommand(code, state.codes[code]);
  if (cmd) run(cmd);
  else insertAtCursor(code);
}

/** Text in which known codes become links. */
function linkify(text) {
  if (text === null || text === undefined) return [];
  const out = [];
  const re = /[A-Za-z][A-Za-z_]*\d[A-Za-z0-9_-]*/g;
  let last = 0;
  for (const m of String(text).matchAll(re)) {
    if (!(m[0] in state.codes)) continue;
    out.push(String(text).slice(last, m.index), codeLink(m[0]));
    last = m.index + m[0].length;
  }
  out.push(String(text).slice(last));
  return out;
}

/** A free text (justification, note, transcription, where to look…) with
 *  every web address turned into a link that opens in a new tab: http(s)://…
 *  or www.…; the punctuation that ends a sentence, and a closing bracket or
 *  quote that does not belong to the address, stay outside the link. */
const URL_RE = /\b(?:https?:\/\/|www\.)[^\s<>"«»]+/gi;
function freeText(text) {
  if (text === null || text === undefined || text === "") return [];
  const str = String(text);
  const out = [];
  let last = 0;
  for (const m of str.matchAll(URL_RE)) {
    let url = m[0];
    while (/[.,;:!?'’)\]]$/.test(url)) {
      const end = url.slice(-1);
      if (end === ")" && (url.match(/\(/g) || []).length >= (url.match(/\)/g) || []).length) break;
      if (end === "]" && (url.match(/\[/g) || []).length >= (url.match(/\]/g) || []).length) break;
      url = url.slice(0, -1);
    }
    out.push(str.slice(last, m.index));
    const href = /^www\./i.test(url) ? `https://${url}` : url;
    out.push(el("a", { class: "free-link", href, target: "_blank", rel: "noopener noreferrer",
                       title: `Ouvrir ${href} dans un nouvel onglet` }, url));
    last = m.index + url.length;
  }
  out.push(str.slice(last));
  return out;
}

function setCodes(codes) {
  if (!codes) return;
  state.codes = codes;
  const n = Object.keys(codes).length;
  $("#count").textContent = `· ${n} code${n === 1 ? "" : "s"}`;
}

// ------------------------------------------------------------------ highlighting

function renderTokens(target, tokens) {
  target.replaceChildren(...tokens.map(([cls, text]) =>
    cls ? el("span", { class: "t-" + cls }, text) : document.createTextNode(text)));
}

function paintInput() {
  const text = input.value;
  // Keep the colours of the unchanged beginning while the server answers.
  let p = 0;
  const old = state.tokensText;
  while (p < text.length && p < old.length && text[p] === old[p]) p++;
  const tokens = [];
  let used = 0;
  for (const [cls, t] of state.tokens) {
    if (used >= p) break;
    const piece = t.slice(0, p - used);
    tokens.push([cls, piece]);
    used += piece.length;
  }
  if (p < text.length) tokens.push(["", text.slice(p)]);
  renderTokens(hl, tokens);
  hl.append("​");            // keeps the height of a trailing newline
  state.tokens = tokens;
  state.tokensText = text;
  state.tokensFresh = false;
  autoGrow();
  requestHighlight(text);
}

let hlTimer = null;
function requestHighlight(text) {
  clearTimeout(hlTimer);
  const seq = ++state.hlSeq;
  hlTimer = setTimeout(async () => {
    try {
      const pos = input.selectionStart;
      const { tokens, signature } = await api("/api/highlight", { text, pos });
      if (seq !== state.hlSeq || input.value !== text) return;
      showSignature(text, signature);
      state.tokens = tokens;
      state.tokensText = text;
      state.tokensFresh = true;
      renderTokens(hl, tokens);
      hl.append("​");
    } catch (_) { /* server gone: keep plain text */ }
  }, 25);
}

// ------------------------------------------------------------------ signature

const sigBar = $("#signature");

/** The syntax of the statement being typed, under the input. */
function showSignature(text, sig) {
  if (/^\s*(use(\s|$)|ls\s+bases\s*$|new\s+base(\s|$))/i.test(text)) {
    sigBar.replaceChildren(el("span", { class: "dim" },
      "ls bases : les bases  ·  use NOM : en ouvrir une autre  ·  new base NOM : en créer une  · "), helpLink("help bases"));
    return;
  }
  const console_ = /^\s*(pin|unpin(?:\s+all)?)\s*$/i.exec(text);
  if (console_) {
    const what = console_[1].toLowerCase().replace(/\s+/g, " ");
    sigBar.replaceChildren(el("span", { class: "dim" }, {
      "pin": "pin : déplace à droite le résultat de la dernière commande",
      "unpin": "unpin : retire la dernière épingle  ·  unpin all : les retire toutes",
      "unpin all": "unpin all : retire toutes les épingles du panneau droit",
    }[what] + "  · "), helpLink("help console"));
    return;
  }
  if (/^\s*(help|aide|\?|\.help)\b/i.test(text)) {
    sigBar.replaceChildren(el("span", { class: "dim" },
      "help SUJET : new, source, citation, verbs, person, conclusion, dates, example…"));
    return;
  }
  if (!sig) {
    sigBar.replaceChildren(el("span", { class: "dim" }, "Tapez ",
      helpLink("help"), " pour l'aide, ", helpLink("help example"),
      " pour un scénario complet."));
    return;
  }
  const code = el("span", { class: "sig" });
  renderTokens(code, sig.tokens);
  sigBar.replaceChildren(code, el("span", { class: "dim" }, "  · "), helpLink(`help ${sig.topic}`));
}

/** A link that runs a help command. */
function helpLink(cmd, label) {
  return el("a", {
    class: "help-link", href: "#", title: `exécuter ${cmd}`,
    onclick: (e) => { e.preventDefault(); run(cmd); },
  }, label || cmd);
}

let caretTimer = null;
function caretMoved() {
  clearTimeout(caretTimer);
  caretTimer = setTimeout(() => requestHighlight(input.value), 60);
}

function autoGrow() {
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
}

// ------------------------------------------------------------------ editing

function setInput(text, caret = text.length) {
  input.value = text;
  input.setSelectionRange(caret, caret);
  paintInput();
}

function insertAtCursor(text) {
  const { selectionStart: s, selectionEnd: e, value } = input;
  const before = value.slice(0, s);
  const pad = before && !/\s$/.test(before) ? " " : "";
  setInput(before + pad + text + value.slice(e), s + pad.length + text.length);
  input.focus();
}

// A transcription between triple quotes runs over several lines: inside
// it, Enter goes to the next line, keeping the indentation.
const TRIPLE_RE = /"""[\s\S]*?"""/g;
const maskTriples = (text) => text.replace(TRIPLE_RE, (m) => '"' + "_".repeat(m.length - 2) + '"');
const inTriple = (text) => maskTriples(text).includes('"""');

/** Indentation of the line after one of a `mentions` statement: one step more
 *  while a comma announces another mention, else back to that of `mentions`
 *  (its blocks `@jean:` come next). Null outside such a statement. */
function mentionsIndent(before) {
  const lines = maskTriples(before).split("\n");
  const width = (l) => l.length - l.trimStart().length;
  let i = lines.length - 1;
  while (i > 0 && !/^\s*mentions\b/i.test(lines[i]) && lines[i].trim() && width(lines[i - 1]) <= width(lines[i])
         && !lines[i - 1].trimEnd().endsWith(":")) i--;
  const head = width(lines[i]);
  if (!/^\s*mentions\b/i.test(lines[i]) || lines.slice(i + 1).some((l) => width(l) <= head)) return null;
  return lines[lines.length - 1].trimEnd().endsWith(",") ? head + 4 : head;
}

function newline() {
  const { selectionStart: s, value } = input;
  const lineStart = value.lastIndexOf("\n", s - 1) + 1;
  const line = value.slice(lineStart, s);
  let indent = line.length - line.trimStart().length;
  if (inTriple(value.slice(0, s))) { /* same indentation */ }
  else if (line.trimEnd().endsWith(":")) indent += 4;
  else if (!line.trim()) indent = Math.max(0, indent - 4);
  else indent = mentionsIndent(value.slice(0, s)) ?? indent;
  const ins = "\n" + " ".repeat(indent);
  setInput(value.slice(0, s) + ins + value.slice(input.selectionEnd), s + ins.length);
}

/** A block (line ending with ':') ends with an empty line; a transcription
 *  between triple quotes with its closing quotes; anything else runs at once. */
function isComplete(text) {
  if (inTriple(text)) return false;
  const lines = maskTriples(text).split("\n");
  if (!lines.some((l) => l.trimEnd().endsWith(":"))) return true;
  return lines.length > 1 && lines[lines.length - 1].trim() === "";
}

function caretLine() {
  const { selectionStart: s, value } = input;
  const first = !value.slice(0, s).includes("\n");
  const last = !value.slice(s).includes("\n");
  return { first, last };
}

function historyMove(delta) {
  const h = state.history;
  if (!h.length) return false;
  if (state.histPos === null) {
    if (delta > 0) return false;
    state.draft = input.value;
    state.histPos = h.length;
  }
  const pos = state.histPos + delta;
  if (pos < 0) return true;
  if (pos >= h.length) {
    state.histPos = null;
    setInput(state.draft);
    return true;
  }
  state.histPos = pos;
  setInput(h[pos]);
  return true;
}

// ------------------------------------------------------------------ completion

async function complete() {
  const text = input.value;
  const pos = input.selectionStart;
  let res;
  try {
    res = await api("/api/complete", { text, pos });
  } catch (_) { return; }
  if (input.value !== text) return;
  const items = res.items;
  if (!items.length) return;
  if (res.search) { openMenu(items, res.start); return; }
  if (items.length === 1) {
    replaceWord(res.start, pos, items[0].text + " ");
    return;
  }
  // Insert the common prefix, then show the menu.
  let prefix = items[0].text;
  for (const it of items) {
    while (!it.text.startsWith(prefix)) prefix = prefix.slice(0, -1);
  }
  let end = pos;
  if (prefix.length > res.word.length) {
    replaceWord(res.start, pos, prefix);
    end = res.start + prefix.length;
  }
  openMenu(items, res.start, end);
}

function replaceWord(start, end, text) {
  const v = input.value;
  setInput(v.slice(0, start) + text + v.slice(end), start + text.length);
}

function openMenu(items, start) {
  state.menuItems = items;
  state.menuSel = 0;
  state.menuStart = start;
  // `find`: a heading before the items of each group (Personnes, Mentions…)
  const rows = [];
  state.menuEls = items.map((it, i) => {
    if (it.group && it.group !== items[i - 1]?.group) {
      const n = items.filter((x) => x.group === it.group).length;
      rows.push(el("li", { class: "group", role: "presentation" }, it.group, " ", el("span", { class: "count" }, `(${n})`)));
    }
    const li = el("li", {
      role: "option", class: it.name ? "person-hit" : null, title: it.name && it.meta ? it.meta : null,
      onmousedown: (e) => { e.preventDefault(); state.menuSel = i; acceptMenu(); },
    }, el("span", { class: "t" }, it.text), it.name ? el("span", { class: "n" }, it.name) : null,
       el("span", { class: "k" }, it.name ? it.meta : it.meta || it.kind));
    rows.push(li);
    return li;
  });
  menu.replaceChildren(...rows);
  menu.classList.remove("below");
  menu.hidden = false;
  // never wider than the prompt: long results are cut (full text in the tooltip)
  if (menu.offsetParent) menu.style.maxWidth = `${menu.offsetParent.clientWidth - menu.offsetLeft}px`;
  // open below the prompt when the space above it is too short (fresh console)
  const bar = document.querySelector("header");
  if (menu.getBoundingClientRect().top < (bar ? bar.getBoundingClientRect().bottom : 0)) menu.classList.add("below");
  selectMenu(0);
}

function selectMenu(i) {
  const n = state.menuItems.length;
  state.menuSel = (i + n) % n;
  state.menuEls.forEach((li, j) => li.setAttribute("aria-selected", j === state.menuSel));
  const li = state.menuEls[state.menuSel];
  // the heading of the first item of a group stays in view
  const head = li?.previousElementSibling;
  (head && head.classList.contains("group") ? head : li)?.scrollIntoView({ block: "nearest" });
  li?.scrollIntoView({ block: "nearest" });
}

function closeMenu() {
  menu.hidden = true;
  state.menuItems = [];
}

function acceptMenu() {
  const it = state.menuItems[state.menuSel];
  closeMenu();
  if (!it) return;
  if (it.command) {
    // a result of `find`: its sheet (see P1, see S2…)
    setInput(it.command);
    submit();
    return;
  }
  replaceWord(state.menuStart, input.selectionStart, it.text + " ");
}

// `find jean mul`: the results found are offered while typing, in the
// completion menu; choosing one shows its sheet. Wherever the grammar
// expects a code (`at saint pi`, `supported by naissance jean`, `about
// spe`), the objects found by their name; choosing one puts its code in
// place of the words typed. The server tells when a line is such a search.
const LIVE_SEARCH = /\S/u;
const isLive = (it) => it.run || it.live;
let liveTimer = null;
function liveSearch() {
  clearTimeout(liveTimer);
  const before = input.value.slice(0, input.selectionStart);
  if (!LIVE_SEARCH.test(before.slice(before.lastIndexOf("\n") + 1))) {
    if (state.menuItems.some(isLive)) closeMenu();
    return;
  }
  liveTimer = setTimeout(async () => {
    const text = input.value;
    const pos = input.selectionStart;
    let res;
    try { res = await api("/api/complete", { text, pos }); } catch (_) { return; }
    if (input.value !== text || input.selectionStart !== pos) return;
    if (res.search && res.items.length) openMenu(res.items, res.start);
    else closeMenu();
  }, 120);
}

// ------------------------------------------------------------------ keys

input.addEventListener("keydown", (e) => {
  const menuOpen = !menu.hidden;
  if (menuOpen) {
    if (e.key === "ArrowDown" || (e.key === "Tab" && !e.shiftKey)) {
      e.preventDefault(); selectMenu(state.menuSel + 1); return;
    }
    if (e.key === "ArrowUp" || (e.key === "Tab" && e.shiftKey)) {
      e.preventDefault(); selectMenu(state.menuSel - 1); return;
    }
    if (e.key === "Enter") { e.preventDefault(); acceptMenu(); return; }
    if (e.key === "Escape") { e.preventDefault(); closeMenu(); return; }
    // the live search (find, places) stays open while typing: liveSearch refreshes it
    if (!state.menuItems.some(isLive)) closeMenu();
  }
  if (e.key === "Enter") {
    e.preventDefault();
    if (e.shiftKey || e.altKey) { newline(); return; }
    const text = input.value;
    if (!text.trim() || text.trim().startsWith(".") || isComplete(text)) submit();
    else newline();
    return;
  }
  if (e.key === "Tab") {
    e.preventDefault();
    complete();
    return;
  }
  if (e.key === "ArrowUp" && caretLine().first) {
    if (historyMove(-1)) e.preventDefault();
    return;
  }
  if (e.key === "ArrowDown" && caretLine().last) {
    if (historyMove(+1)) e.preventDefault();
    return;
  }
  if (e.key.toLowerCase() === "l" && e.ctrlKey) {
    e.preventDefault();
    transcript.replaceChildren();
    return;
  }
  if (e.key === "Escape") setInput("");
});

input.addEventListener("input", () => {
  state.histPos = null;
  paintInput();
  liveSearch();
});
input.addEventListener("blur", () => setTimeout(closeMenu, 100));
input.addEventListener("click", caretMoved);
input.addEventListener("keyup", (e) => {
  if (e.key.startsWith("Arrow") || e.key === "Home" || e.key === "End") caretMoved();
});

document.addEventListener("keydown", (e) => {
  // Typing anywhere goes to the prompt, as in a terminal.
  if (document.activeElement.matches("input, textarea") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key.length === 1 && !window.getSelection().toString()) input.focus();
});

$("#prompt-form").addEventListener("submit", (e) => { e.preventDefault(); submit(); });

// ------------------------------------------------------------------ running

function submit() {
  const text = input.value.replace(/\s+$/, "");
  if (!text.trim()) return;
  const fresh = state.tokensFresh && state.tokensText === input.value;
  const tokens = fresh ? state.tokens : null;
  setInput("");
  run(text, tokens);
}

async function run(text, tokens, opts = {}) {
  const entry = el("div", { class: "entry" });
  // A card like the pins: the command on top, a grey rule, then its result.
  const cmd = el("div", { class: "cmd" + (opts.loaded ? " loaded" : "") });
  const body = el("span", { class: "body" });
  if (opts.loaded) body.append(el("span", { class: "dim" }, opts.loaded));
  else if (tokens) renderTokens(body, trimTokens(tokens, text.length));
  else body.textContent = text;
  cmd.append(body);
  const out = el("div", { class: "out" }, el("div", { class: "pending" }, "running"));
  entry.append(cmd, out);
  transcript.append(entry);
  scrollDown();

  if (!opts.loaded && state.history[state.history.length - 1] !== text) {
    state.history.push(text);
  }
  state.histPos = null;
  // Statements run one after the other, in the order they were typed.
  const turn = state.queue.then(() => execute(text, tokens, opts, entry, body, out));
  state.queue = turn.catch(() => {});
  return turn;
}

async function execute(text, tokens, opts, entry, body, out) {
  try {
    // Typed before the base had changed: it runs, and shows, in the new one.
    if (entry.parentNode !== transcript) transcript.append(entry);
    const res = await api("/api/run", { text, remember: !opts.loaded, script: !!opts.loaded });
    setCodes(res.codes);
    // The change set of an input that changed the base: `undo` greys its card.
    if (res.change_set) entry.dataset.changeSet = res.change_set;
    for (const r of res.results) if (r.result === "undone") markUndone(r);
    if (!tokens && !opts.loaded) {   // the colours had not arrived yet
      try { renderTokens(body, (await api("/api/highlight", { text })).tokens); } catch (_) { /* */ }
    }
    if (res.client === "clear") { transcript.replaceChildren(); return; }
    if (res.client === "use") {
      await showBase(res.base);
      entry.remove();
      return;
    }
    if (res.client === "json") { toggleJson(); entry.remove(); return; }
    if (res.client === "pin") {
      // pin moves the result: on success both the result and the pin line
      // leave the conversation; only a refusal stays in it.
      const refused = pin();
      if (refused) out.replaceChildren(refused); else entry.remove();
      return;
    }
    if (res.client === "unpin") { out.replaceChildren(unpinLast()); return; }
    if (res.client === "unpin all") { out.replaceChildren(unpinAll()); return; }
    // What `pin` would move to the right panel: the last result without error.
    state.last = res.error || !res.results.length ? null
      : { res, cmd: body.cloneNode(true), loaded: res.loaded, entry };
    out.replaceChildren(...renderResults(res));
    if (res.loaded) {
      const pre = el("pre");
      renderTokens(pre, res.loaded.tokens);
      out.prepend(el("details", { class: "script" },
        el("summary", {}, `script ${res.loaded.path}`), pre));
    }
    if (!out.children.length) entry.removeChild(out);
  } catch (err) {
    out.replaceChildren(el("div", { class: "error" },
      `Cannot reach the genealocli server (${err.message}). Is it still running?`));
  } finally {
    scrollDown();
    input.focus();
  }
}

function trimTokens(tokens, n) {
  const out = [];
  let used = 0;
  for (const [cls, t] of tokens) {
    if (used >= n) break;
    out.push([cls, t.slice(0, n - used)]);
    used += t.length;
  }
  return out;
}

// ------------------------------------------------------------------ results

function renderResults(res) {
  const nodes = [];
  if (state.json) {
    if (res.results.length || res.error) {
      const data = res.error ? { results: res.results, error: res.error } : res.results;
      nodes.push(el("pre", { class: "json" }, JSON.stringify(data, null, 2)));
    }
    return nodes;
  }
  // Consecutive "created" lines are grouped on one line, as a block makes many.
  let created = [];
  const flush = () => {
    if (!created.length) return;
    nodes.push(renderCreated(created));
    created = [];
  };
  for (const r of res.results) {
    if (r.result === "created") {
      created.push(r);
      // A conclusion: what it took from its main evidence, under its line.
      if (r.inherited || r.skipped) {
        flush();
        if (r.inherited) nodes.push(el("div", { class: "line-inherit" }, linkify(r.inherited)));
        for (const s of r.skipped || []) nodes.push(el("div", { class: "line-inherit line-skipped" }, "⚠ ", linkify(s)));
      }
      // A conclusion: its links between persons, written or taken.
      if (r.links) { flush(); for (const l of r.links) nodes.push(el("div", { class: "line-inherit" }, linkify(l))); }
      // A person from a mention: the conclusions completed with it.
      if (r.completions) { flush(); nodes.push(...renderCompletions(r.completions)); }
      // A new person: offer to create the persons of its relatives still mentions.
      if (r.linked) { flush(); nodes.push(renderLinked(r.linked)); }
      // Births computed from the ages of a mention.
      if (r.computed) { flush(); nodes.push(...renderCompletions(r.computed)); }
      continue;
    }
    flush();
    nodes.push(renderOne(r));
    if (r.completions) nodes.push(...renderCompletions(r.completions));
  }
  flush();
  if (res.error) nodes.push(renderError(res.error));
  return nodes;
}

/** Lines under a person created from a mention (or a retained
 *  identification): the conclusions completed with it, those left and why. */
function renderCompletions(lines) {
  return lines.map((l) => l.kind === "skip"
    ? el("div", { class: "line-inherit line-skipped" }, "⚠ ", linkify(l.text))
    : el("div", { class: "line-inherit" + (l.kind === "dim" ? " dim" : "") }, linkify(l.text)));
}

function renderOne(r) {
  switch (r.result) {
    case "changed":
      return el("div", { class: "line-ok" }, el("span", { class: "mark" }, "✓ "), linkify(r.message));
    case "table": return renderTable(r);
    case "bases": return renderBases(r);
    case "person": return renderPerson(r);
    case "citation": return renderCitation(r);
    case "repository": return renderRepository(r);
    case "source": return renderSource(r);
    case "mention": return renderMention(r);
    case "evidence": return renderEvidence(r);
    case "question": return renderQuestion(r);
    case "help": return renderHelp(r);
    case "undone": return renderUndone(r);
    default: return el("pre", { class: "json" }, JSON.stringify(r, null, 2));
  }
}

// ------------------------------------------------------------------ undo / redo

/** Card of `undo` / `redo`: the input cancelled or played again, then the
 *  codes concerned. Removed codes no longer exist: shown struck, not links. */
function renderUndone(r) {
  const undo = r.action === "undo";
  if (!r.change_set) return el("div", { class: "note" }, undo ? "Rien à annuler." : "Rien à refaire.");
  const box = el("div", { class: "undone-card" },
    el("div", { class: "line-ok" }, el("span", { class: "mark" }, undo ? "↶ " : "↷ "),
      undo ? "Annulé" : "Refait", el("span", { class: "dim" }, ` · saisie du ${r.entered_at}`)));
  const pre = el("pre", { class: "undone-input" });
  const lines = r.input.split("\n");
  if (r.tokens) renderTokens(pre, r.tokens); else pre.textContent = r.input;
  if (lines.length > 6) {
    box.append(el("details", { class: "script" },
      el("summary", {}, `${lines[0]}  … (${lines.length} lignes)`), pre));
  } else box.append(pre);
  const row = (label, codes, struck) => {
    if (!codes.length) return;
    const div = el("div", { class: "undone-codes" }, el("span", { class: "dim" }, label + " : "));
    codes.forEach((c, i) => {
      if (i) div.append(", ");
      div.append(struck ? el("span", { class: "t-code code-undone" }, c) : codeLink(c));
    });
    box.append(div);
  };
  row(undo ? "Supprimés" : "Supprimés de nouveau", r.removed, true);
  row(undo ? "Rétablis" : "Recréés", r.restored, false);
  row("Modifiés", r.modified, false);
  return box;
}

/** After `undo` / `redo`: greys (or brings back) the card of the input and
 *  strikes the codes that no longer exist everywhere in the page. */
function markUndone(r) {
  if (!r.change_set) return;
  for (const card of document.querySelectorAll(`[data-change-set="${r.change_set}"]`)) {
    card.classList.toggle("undone", r.action === "undo");
  }
  for (const c of r.removed) {
    for (const node of document.querySelectorAll(`[data-code="${CSS.escape(c)}"]`)) node.classList.add("code-undone");
  }
  for (const c of r.restored) {
    for (const node of document.querySelectorAll(`[data-code="${CSS.escape(c)}"]`)) node.classList.remove("code-undone");
  }
}

// ------------------------------------------------------------------ help

function renderHelp(h) {
  if (h.kind === "index") {
    return el("div", { class: "help" },
      el("div", { class: "title" }, h.title),
      el("p", {}, h.intro),
      h.groups.map((g) => el("div", { class: "help-group" },
        el("h4", {}, g.title),
        el("ul", {}, g.topics.map((t) => el("li", {},
          helpLink(`help ${t.name}`, t.name), el("span", { class: "dim" }, " " + t.summary)))))),
      el("ul", { class: "tips" }, h.tips.map((t) => el("li", { class: "dim" }, t))));
  }
  if (h.kind === "notfound") {
    const div = el("div", { class: "help" }, h.message, " ");
    if (h.suggestions.length) {
      div.append("Vouliez-vous dire ");
      h.suggestions.forEach((s, i) => { if (i) div.append(", "); div.append(helpLink(`help ${s}`)); });
      div.append(" ? ");
    }
    div.append(el("span", { class: "dim" }, "Liste des sujets : "), helpLink("help"));
    return div;
  }
  const box = el("div", { class: "help" },
    el("div", { class: "title" }, h.title),
    el("div", { class: "dim" }, h.summary));
  if (h.syntax) {
    const pre = el("pre", { class: "syntax" });
    renderTokens(pre, h.syntax_tokens);
    box.append(el("h4", {}, "Syntaxe"), pre);
  }
  if (h.text) box.append(el("p", {}, h.text));
  if (h.examples.length) {
    box.append(el("h4", {}, "Exemples ", el("span", { class: "dim" }, "· cliquer pour insérer dans la saisie")));
    h.examples.forEach((ex, i) => box.append(exampleBlock(ex, h.example_tokens[i])));
  }
  if (h.see.length) {
    const see = el("div", { class: "see dim" }, "Voir aussi : ");
    h.see.forEach((s, i) => { if (i) see.append(", "); see.append(helpLink(`help ${s}`, s)); });
    box.append(see);
  }
  return box;
}

/** An example of the help: click to put it in the input, or copy it. */
function exampleBlock(text, tokens) {
  const pre = el("pre", {
    class: "example", tabindex: "0", role: "button", title: "insérer dans la saisie",
    onclick: () => useExample(text),
    onkeydown: (e) => { if (e.key === "Enter") useExample(text); },
  });
  renderTokens(pre, tokens || [["", text]]);
  const copy = el("button", {
    class: "btn copy", type: "button", title: "copier dans le presse-papiers",
    onclick: async (e) => {
      e.stopPropagation();
      try { await navigator.clipboard.writeText(text); copy.textContent = "copié"; }
      catch (_) { copy.textContent = "impossible"; }
      setTimeout(() => { copy.textContent = "copier"; }, 1200);
    },
  }, "copier");
  return el("div", { class: "example-wrap" }, pre, copy);
}

function useExample(text) {
  // A block must end with an empty line to run, as when typed.
  setInput(text);
  input.focus();
  scrollDown();
}

function renderCreated(list) {
  const div = el("div", { class: "line-ok" }, el("span", { class: "mark" }, "✓ "), "created ");
  list.forEach((r, i) => {
    if (i) div.append(", ");
    div.append(el("span", { class: "kind" }, r.kind + " "),
      r.kind === "person" && r.label ? personLink(r.code, r.label) : codeLink(r.code));
    if (r.name) div.append(el("span", { class: "note" }, ` (${r.name})`));
    // A mention identified in its declaration (`mentions @jean as P1 proved`).
    if (r.identified) {
      const i = r.identified;
      div.append(" → ", personLink(i.person, i.name), " ", badges(i.status, i.confidence));
    }
  });
  return div;
}

// ------------------------------------------------------------------ relatives of a new person

/** Card under `created person P3`: the mentions linked to its mention in the
 *  evidences (father, mother...) that no person stands for yet, all ticked.
 *  It sends ordinary `new person from M… proved` statements. */
function renderLinked(linked) {
  const boxes = linked.mentions.map((m) => el("input", {
    type: "checkbox", "data-mention": m.mention, checked: "", onchange: refresh }));
  const opts = el("div", { class: "offer-opts linked-opts" }, linked.mentions.map((m, i) =>
    el("label", { class: "offer-opt" }, boxes[i],
      el("span", { class: "code" }, m.mention),
      el("span", {}, m.name || "(sans nom)"),
      el("span", { class: "dim" }, m.links.join(", ")),
      el("span", { class: "offer-en" }, m.evidence.join(", ")))));
  const go = el("button", { type: "button", class: "offer-go", onclick: create });
  const later = el("button", { type: "button", class: "offer-later", onclick: () => close(
    `Aucune personne liée créée pour ${linked.person}.`) }, "Plus tard");
  const card = el("div", { class: "offer linked" },
    el("div", { class: "title" }, `Personnes liées à ${linked.person}`),
    el("div", { class: "dim" }, "Mentions liées dans les preuves, sans personne encore. "
      + "Une personne par mention cochée (new person from … proved)."),
    opts,
    el("div", { class: "offer-acts" }, go, later));
  const chosen = () => boxes.filter((b) => b.checked).map((b) => b.dataset.mention);
  function refresh() {
    const n = chosen().length;
    go.textContent = n ? `Créer ${n} personne${n > 1 ? "s" : ""}` : "Aucune mention cochée";
    go.disabled = !n;
  }
  function close(text) {
    card.replaceWith(el("div", { class: "offer-done dim" }, text));
  }
  function create() {
    const codes = chosen();
    if (!codes.length) return;
    close(`${codes.length} personne${codes.length > 1 ? "s" : ""} demandée${codes.length > 1 ? "s" : ""} (${codes.join(", ")}).`);
    run(codes.map((c) => `new person from ${c} proved`).join("\n"));
  }
  refresh();
  return card;
}

function renderError(err) {
  const div = el("div", { class: "error" });
  if (err.line) {
    const what = err.kind === "syntax" ? "Syntax error" : "Error";
    const col = err.column ? `, column ${err.column}` : "";
    div.append(`${what}, line ${err.line}${col}: `);
  }
  div.append(err.message);
  if (err.source) {
    // The text is proportional: the faulty word is underlined instead of
    // being pointed at by a caret on the next line.
    const src = el("span", { class: "src" });
    const text = err.source.replace(/^\s+/, "");
    const shift = err.source.length - text.length;
    const at = err.column ? err.column - 1 - shift : -1;
    const m = at >= 0 ? /^\S*/.exec(text.slice(at)) : null;
    const span = at >= 0 ? [at, at + Math.max(1, m[0].length)] : null;
    renderMarked(src, [["", text]], span);
    api("/api/highlight", { text })
      .then(({ tokens }) => renderMarked(src, tokens, span)).catch(() => {});
    div.append(src);
  }
  if (err.hint) div.append(renderHint(err.hint));
  return div;
}

/** Suggestion under an error: "Vouliez-vous dire", syntax, help link. */
function renderHint(hint) {
  const box = el("div", { class: "hint" });
  for (const line of hint.split("\n")) {
    const m = /^Aide : (help(?: \S+)?)$/.exec(line);
    if (m) box.append(el("div", {}, "Aide : ", helpLink(m[1])));
    else box.append(el("div", {}, line));
  }
  return box;
}

/** Tokens with the characters [from, to) wrapped in a <mark>. */
function renderMarked(target, tokens, span) {
  if (!span) { renderTokens(target, tokens); return; }
  const [from, to] = span;
  const before = [], inside = [], after = [];
  let pos = 0;
  for (const [cls, t] of tokens) {
    const a = t.slice(0, Math.max(0, from - pos));
    const b = t.slice(Math.max(0, from - pos), Math.max(0, to - pos));
    const c = t.slice(Math.max(0, to - pos));
    if (a) before.push([cls, a]);
    if (b) inside.push([cls, b]);
    if (c) after.push([cls, c]);
    pos += t.length;
  }
  const part = (toks) => { const s = el("span"); renderTokens(s, toks); return s; };
  const mark = el("mark", { class: "err-at" }, inside.length ? part(inside) : "\u00a0");
  target.replaceChildren(part(before), mark, part(after));
}

const CODE_COLUMNS = new Set(["code", "source", "dans", "retenue", "citation"]);
const WIDE_COLUMNS = new Set(["titre", "texte", "référence", "libellé", "recherche"]);
// columns that hold codes among other words (lists of codes, « S3 Sépultures… »)
const LINKED_COLUMNS = new Set(["questions", "pour", "citations", "recherche", "à faire", "dépôt"]);

function renderTable(t) {
  const wrap = el("div", {},
    el("div", { class: "title" }, t.title, " ", el("span", { class: "count" }, `(${t.rows.length})`)));
  if (!t.rows.length) {
    wrap.append(el("div", { class: "empty" }, "(aucun résultat)"));
    return wrap;
  }
  wrap.append(tableNode(t.columns || Object.keys(t.rows[0]), t.rows));
  return wrap;
}

function tableNode(cols, rows) {
  const table = el("table", {},
    el("thead", {}, el("tr", {}, cols.map((c) => el("th", {}, c)))),
    el("tbody", {}, rows.map((row) => el("tr", {}, cols.map((c) => {
      const v = row[c];
      const cell = CODE_COLUMNS.has(c) ? codeLink(v) : LINKED_COLUMNS.has(c) && typeof v === "string" ? linkify(v)
        : typeof v === "string" ? freeText(v) : (v ?? "");
      return el("td", { class: WIDE_COLUMNS.has(c) ? "wide" : null }, cell);
    })))));
  return el("div", { class: "table-wrap" }, table);
}

// The output of see is in French; the DSL keywords stay in English.
const fr = (v) => (v === null || v === undefined ? v : state.labels[v] ?? v);
const NONE = "(aucune)";
const period = (start, end) => (start && end ? `${start} jusqu'à ${end}` : start || "");

/** Status and confidence as one icon, the words in the tooltip: the
 *  confidence signal bars (4 lit proved, 3 probable, 2 possible, 1
 *  improbable) with the status sign in the top left corner, without a round
 *  (retained ✓, proposed …, rejected ✕), in black and white.
 *  Given only one of the two, the sign or the bars alone. */
const STATUS_SVG = {
  retained: '<path d="M2 6.4l2.6 2.6L10 3.2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
  proposed: '<path d="M3.6 4.1a2.4 2.4 0 1 1 3.4 2.2c-.7.35-1 .8-1 1.5v.3" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/><circle cx="6" cy="10.5" r="1.1" fill="currentColor"/>',
  rejected: '<path d="M2.8 2.8l6.4 6.4M9.2 2.8l-6.4 6.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
};
const CONF_BARS = { proved: 4, probable: 3, possible: 2, improbable: 1 };
function statusSign(status) {
  const node = el("span", { class: `st-sign ${status}` });
  node.innerHTML = `<svg viewBox="0 0 12 12" aria-hidden="true">${STATUS_SVG[status] || ""}</svg>`;
  return node;
}
const confBars = (confidence) => el("span", { class: `conf-bars ${confidence}` },
  [1, 2, 3, 4].map((n) => el("i", { class: n <= (CONF_BARS[confidence] || 0) ? "on" : null })));
function badges(status, confidence) {
  const what = [status ? fr(status) : null, confidence ? `confiance : ${fr(confidence)}` : null].filter(Boolean).join(", ");
  if (!what) return null;
  return el("span", { class: ["sc-icon", status, confidence, status && confidence ? "both" : null].filter(Boolean).join(" "),
    title: what, "aria-label": what, role: "img" },
    confidence ? confBars(confidence) : null, status ? statusSign(status) : null);
}

const cardField = (label, value) => el("div", { class: "field" },
  el("div", { class: "field-label" }, label), el("div", { class: "field-value" }, value));

const extButton = (url) => el("a", { class: "ext-button", href: url, target: "_blank", rel: "noopener noreferrer",
                                     title: `Ouvrir ${url} dans un nouvel onglet (hors de genealocli)` },
  "consulter", el("span", { class: "ext-arrow", "aria-hidden": "true" }, "↗"));

const CONFIDENCE_ORDER = ["proved", "probable", "possible", "improbable"];
// a rejected conclusion is shown only in the Questions of see P (and in see Q)
const STATUS_ORDER = ["retained", "proposed"];

/** The key conclusion of a fact type for a person, with its question ({k, q}): the retained one, else the most
 *  confident proposed one, among the questions of that type (never a
 *  rejected one). A conclusion where the person has no role of their
 *  own (`own`: only the father in the birth of a child, a witness...) is not
 *  a key fact of theirs. */
function keyFact(questions, type, code) {
  const all = [];
  for (const q of questions.filter((x) => x.fact_type === type)) {
    for (const k of q.conclusions) {
      const mine = k.participants.filter((x) => x.person === code);
      if (mine.length && !mine.some((x) => x.own)) continue;
      all.push({ k, q });
    }
  }
  const rank = ({ k }) => STATUS_ORDER.indexOf(k.status) * 10 + CONFIDENCE_ORDER.indexOf(k.confidence);
  return all.filter(({ k }) => STATUS_ORDER.includes(k.status)).sort((x, y) => rank(x) - rank(y))[0] || null;
}

/** Calendar position of a displayed date (JJ/MM/AAAA, MM/AAAA, AAAA, with
 *  "vers", "avant"...): {y, m, d, approx}, or null when it has no year. */
function dateParts(s) {
  if (!s) return null;
  let m = s.match(/(\d{1,2})\/(\d{1,2})\/(\d{4})/);
  if (m) return { y: +m[3], m: +m[2], d: +m[1], approx: /vers|avant|après|entre|julien|\ban\b/.test(s) };
  if ((m = s.match(/(\d{1,2})\/(\d{4})/))) return { y: +m[2], m: +m[1], d: 15, approx: true };
  if ((m = s.match(/(\d{4})/))) return { y: +m[1], m: 7, d: 1, approx: true };
  return null;
}

/** Whole years from a to b, "≈ " in front when a date is not exact. */
function yearsBetween(a, b) {
  let n = b.y - a.y;
  if (b.m < a.m || (b.m === a.m && b.d < a.d)) n--;
  return `${a.approx || b.approx ? "≈ " : ""}${n} an${n > 1 ? "s" : ""}`;
}

/** Time from a to b: days under two months, then months, then years. */
function timeBetween(a, b) {
  const days = Math.round((Date.UTC(b.y, b.m - 1, b.d) - Date.UTC(a.y, a.m - 1, a.d)) / 864e5);
  if (days < 0) return null;
  const approx = a.approx || b.approx;
  if (days < 60 && !approx) return days === 1 ? "1 jour" : `${days} jours`;
  if (days < 365) return `${approx ? "≈ " : ""}${Math.max(1, Math.round(days / 30.44))} mois`;
  return yearsBetween(a, b);
}

/** Life lines of a person and their family, on one time axis: a bar from
 *  birth to death for each parent, brother or sister, the person, each
 *  spouse with the children of their union under them. Under each bar, the
 *  birth and the death with their place and the age reached; a date between
 *  two years ("entre 1815 et 1820") is hatched over that interval, an
 *  unknown end fades out. The person's bar has a dot for each fact of their
 *  own (dashed when not retained), a spouse's bar a dot for the marriage,
 *  with its date and place above it. A tinted band marks the person's life,
 *  dashed lines their birth, marriages and death. */
const LIFE_SIGN = { Birth: "°", Baptism: "b.", Death: "†", Burial: "(†)" };

/** A displayed date as a span on the axis: {a, b, range}; "entre A et B"
 *  goes from A to the end of B. */
function dateSpan(s) {
  const a = dateParts(s);
  if (!a) return null;
  if (/entre/.test(s)) {
    // the end is the second date, to the end of its month or year when it
    // has no day ("entre 1815 et 1820": to 31/12/1820)
    const second = s.split(/\set\s/).pop();
    const full = second.match(/(\d{1,2})\/(\d{1,2})\/(\d{4})/), month = second.match(/(\d{1,2})\/(\d{4})/);
    const ys = s.match(/\d{4}/g);
    const b = full ? { y: +full[3], m: +full[2], d: +full[1] }
      : month ? { y: +month[2], m: +month[1], d: 28 } : { y: +ys[ys.length - 1], m: 12, d: 31 };
    return { a, b: { ...b, approx: true }, range: true };
  }
  return { a, b: a, range: false };
}
const yearNum = (p) => p.y + (p.m - 1) / 12 + (p.d - 1) / 365;
/** Colours of the places of life on the person's bar (see P chronology). */
const PLACE_COLOURS = ["#4e79a7", "#e08a2c", "#59a14f", "#b07aa1", "#9c755f", "#76b7b2", "#d4a6c8", "#8cd17d"];

function lifeLines(d) {
  const f = { parents: [], unions: [], siblings: [], others: [], ...(d.family || {}) };
  // the other links (godfather, uncle…), one row per person with all its links
  const others = [];
  for (const o of f.others) {
    const seen = others.find((x) => x.code === o.code);
    if (seen) { seen.labels.push(o.label); seen.links.push(o); } else others.push({ ...o, labels: [o.label], links: [o] });
  }
  // the person's own facts (the marriages and banns come from the unions)
  // (a question bounded in time gives its own fact: each occupation, grammar 0.37)
  const own = [...new Set(d.questions.map((q) => q.fact_type))]
    .filter((t) => !["Name", "Marriage", "Banns"].includes(t))
    .flatMap((t) => {
      const qs = d.questions.filter((q) => q.fact_type === t);
      return qs.some((q) => q.bound) ? qs.map((q) => keyFact([q], t, d.code)) : [keyFact(d.questions, t, d.code)];
    }).filter((x) => x && x.k.start && dateParts(x.k.start))
    .map(({ k, q }) => ({ type: q.fact_type, date: period(k.start, k.end), at: dateParts(k.start), place: k.place && k.place.label, status: k.status }));
  const ownOf = (types) => types.map((t) => own.find((e) => e.type === t)).find(Boolean) || null;
  // the ends of a line: birth else baptism, death else burial, from the best
  // dated source (retained, proposed conclusion, evidence: family.line)
  const withAt = (x) => (x ? { ...x, at: dateParts(x.date) } : null);
  const meLine = f.line || { birth: ownOf(["Birth", "Baptism"]), death: ownOf(["Death", "Burial"]) };
  const me = { code: d.code, name: d.name, birth: withAt(meLine.birth), death: withAt(meLine.death) };
  const lineOf = (p) => p.line || p;
  // the date of a union: its dated marriage conclusion, else its dated
  // banns conclusion (publication des bans), else its marriage evidence
  const unionDate = (u) => {
    const m = u.marriage, b = u.banns;
    if (m && m.from === "conclusion" && m.date && dateParts(m.date)) return { ...m, type: "Marriage" };
    if (b && b.date && dateParts(b.date)) return { ...b, type: "Banns" };
    return m ? { ...m, type: "Marriage" } : null;
  };
  const marriages = f.unions.map(unionDate).filter((m) => m && m.date && dateParts(m.date));

  const everyone = [...f.parents, ...f.siblings, me, ...f.unions.flatMap((u) => [u.spouse, ...u.children]), ...others].filter(Boolean);
  const years = [...everyone.flatMap((p) => [lineOf(p).birth, lineOf(p).death]), ...marriages, ...own]
    .filter(Boolean).flatMap((x) => (x.date.match(/\d{4}/g) || []).map(Number));
  if (!years.length) return null;
  // the axis runs from a year before the first date to a year after the last
  const y0 = Math.min(...years) - 1, y1 = Math.max(...years) + 2;
  const x = (v) => `${((typeof v === "number" ? v : yearNum(v)) - y0) / (y1 - y0) * 100}%`;

  const ageSpan = (b, s) => {
    if (!s.range) return timeBetween(b, s.a);
    const n1 = parseInt(yearsBetween(b, s.a).replace(/^≈ /, ""), 10);
    return `${n1} à ${yearsBetween(b, s.b).replace(/^≈ /, "")}`;
  };
  // the person's bar coloured by place of life: from each dated fact with a
  // place (burial apart) and each residence (all its conclusions not
  // rejected) to the next one; one colour per place, in order of appearance;
  // a proposed fact gives a striped segment; the place is told on hover
  const homes = [...own.filter((e) => e.place && e.type !== "Burial"),
    ...d.questions.filter((q) => q.fact_type === "Residence").flatMap((q) => q.conclusions)
      .filter((k) => k.status !== "rejected" && k.start && dateParts(k.start) && k.place)
      .map((k) => ({ type: "Residence", date: period(k.start, k.end), at: dateParts(k.start), place: k.place.label, status: k.status }))]
    .filter((e, i, all) => all.findIndex((o) => o.date === e.date && o.place === e.place) === i)
    .sort((a, b) => yearNum(a.at) - yearNum(b.at));
  const homeColour = {};
  homes.forEach((e) => { if (!(e.place in homeColour)) homeColour[e.place] = PLACE_COLOURS[Object.keys(homeColour).length % PLACE_COLOURS.length]; });
  const homeSegments = (s, e) => {
    const segs = [];
    // before the first place known: the plain bar
    const first = yearNum(homes[0].at);
    if (first > s) segs.push(el("div", { class: "ll-bar self seg", style: `left:${x(s)};width:calc(${x(Math.min(first, e))} - ${x(s)})` }));
    homes.forEach((h, i) => {
      const a = Math.max(yearNum(h.at), s), b = Math.min(i + 1 < homes.length ? yearNum(homes[i + 1].at) : e, e);
      if (b <= a) return;
      segs.push(el("div", { class: "ll-bar self seg" + (h.status !== "retained" ? " unsure" : ""),
        title: `${h.place} : ${fr(h.type).toLowerCase()} ${h.date}${h.status !== "retained" ? " (proposée)" : ""}`,
        style: `left:${x(a)};width:calc(${x(b)} - ${x(a)});background-color:${homeColour[h.place]}` }));
    });
    return segs;
  };
  const UNSURE = { proposed: "proposée", evidence: "preuve seule" };
  const end = (x) => x
    ? [`${LIFE_SIGN[x.type] || ""} `, el("span", { class: "ll-d" }, x.date), x.place ? el("span", { class: "ll-pl" }, `, ${x.place}`) : null,
       UNSURE[x.status] ? el("span", { class: "ll-unsure" }, ` (${UNSURE[x.status]})`) : null]
    : null;
  const bar = (person, self) => {
    // a relative read in an evidence that no person stands for yet (its code
    // M says so): the button that creates the person, in place of its line
    if (!self && person.mention) return [el("span", { class: "ll-text none" },
      el("button", { type: "button", class: "fam-create", title: `new person from ${person.code} proved`,
        onclick: (e) => { e.currentTarget.disabled = true; run(`new person from ${person.code} proved`); } }, "Créer la personne"))];
    const p = self ? person : lineOf(person);
    const bs = p.birth && dateSpan(p.birth.date), ds = p.death && dateSpan(p.death.date);
    if (!bs && !ds) return [el("span", { class: "ll-text none" }, "aucune date")];
    const s = bs ? yearNum(bs.a) : Math.max(y0, yearNum(ds.a) - 25);
    const e = ds ? yearNum(ds.a) : Math.min(y1, yearNum(bs.a) + 25);
    const parts = self && homes.length && bs
      ? homeSegments(s, e)
      : [el("div", { class: "ll-bar" + (self ? " self" : "") + (!bs ? " fade-l" : "") + (!ds ? " fade-r" : ""),
        style: `left:${x(s)};width:calc(${x(e)} - ${x(s)})` })];
    if (ds && ds.range) parts.push(el("div", { class: "ll-bar range", title: p.death.date,
      style: `left:${x(ds.a)};width:calc(${x(ds.b)} - ${x(ds.a)})` }));
    const age = bs && ds ? ageSpan(bs.a, ds) : null;
    parts.push(el("span", { class: "ll-text", style: `left:${x(s)}` },
      bs ? end(p.birth) : "° ?", el("span", { class: "ll-sep" }, " – "), ds ? end(p.death) : "† ?",
      age ? el("span", { class: "ll-age" }, ` (${age.replace(/^≈ /, "")})`) : null));
    return parts;
  };
  const dot = (at, cls, title) => el("span", { class: "ll-dot" + (cls ? ` ${cls}` : ""), style: `left:${x(at)}`, title });
  // each row belongs to the group above it (folded with it)
  let cur = null;
  const row = (label, plot, cls = "") => el("div", { class: `ll-row ${cls}`, "data-g": cur },
    el("div", { class: "ll-who" }, label), el("div", { class: "ll-plot" }, plot));
  // the link to a relative, when it is not retained: read in evidence only,
  // or only proposed (short badge)
  const linkMark = (x) => !x || x.mention ? null : famOnlyEvidence(x)
    ? el("span", { class: "badge evidence-only", title: `lien lu dans une preuve, sans conclusion (${(x.evidence || []).join(", ")})` }, "preuve seule")
    : x.status && x.status !== "retained" ? badges(x.status, x.confidence) : null;
  const who = (p) => [famLink(p.code, famName(p)), linkMark(p)];
  // a group title folds or unfolds its rows; folded, it gives their number
  // Fratrie and Autres liens start folded (folded once the chart is measured)
  const foldAtStart = [];
  const group = (title, folded = false) => {
    const g = cur = title;
    const head = el("div", { class: "ll-row group", "data-head": g, role: "button", tabindex: "0", "aria-expanded": "true",
      title: "Cliquer pour plier ou déplier",
      onclick: () => toggle(), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } } },
      el("div", { class: "ll-who" }, el("span", { class: "ll-chev", "aria-hidden": "true" }, "▾"), title, el("span", { class: "ll-count" })));
    const toggle = () => {
      const chart = head.parentElement;
      const folded = head.classList.toggle("folded");
      head.setAttribute("aria-expanded", String(!folded));
      head.querySelector(".ll-chev").textContent = folded ? "▸" : "▾";
      const hidden = [...chart.querySelectorAll(`.ll-row[data-g="${g}"]`)];
      hidden.forEach((r) => r.classList.toggle("ll-hidden", folded));
      // the persons it hides (a spouse and their children count each)
      head.querySelector(".ll-count").textContent = folded ? ` (${hidden.length})` : "";
    };
    if (folded) foldAtStart.push(toggle);
    return head;
  };

  // the person's own line comes first, out of any group (never folded)
  const rows = [row(famLink(d.code, d.name || "(aucun nom conclu)"), [...bar(me, true),
    ...own.map((e) => dot(e.at, e.status !== "retained" ? "proposed" : "", `${fr(e.type)} ${e.date}`)),
    ...marriages.map((m) => dot(dateParts(m.date), m.status && m.status !== "retained" ? "proposed" : "", `${fr(m.type)} ${m.date}`))], "me")];
  if (f.parents.length) {
    rows.push(group("Parents"));
    f.parents.forEach((p) => rows.push(row(who(p), bar(p))));
  }
  if (f.unions.length) {
    rows.push(group("Unions et enfants"));
    f.unions.forEach((u) => {
      const r = u.spouse ? row(who(u.spouse), bar(u.spouse))
        : row(el("span", { class: "dim" }, "autre parent inconnu"), null);
      r.classList.add("spouse");
      const m = unionDate(u);
      const mUnsure = !m ? null : m.from === "evidence" ? "preuve seule" : m.status && m.status !== "retained" ? fr(m.status) : null;
      if (m && m.date && dateParts(m.date)) r.lastChild.append(dot(dateParts(m.date), mUnsure ? "proposed" : "", `${fr(m.type)} ${m.date}`),
        el("span", { class: "ll-marriage", style: `left:${x(dateParts(m.date))}` },
          m.type === "Banns" ? "bans " : "x ", el("span", { class: "ll-d" }, m.date), m.place ? el("span", { class: "ll-pl" }, `, ${m.place}`) : null,
          mUnsure ? el("span", { class: "ll-unsure" }, ` (${mUnsure})`) : null));
      else if (u.spouse) r.lastChild.append(el("span", { class: "ll-marriage left" }, "sans mariage connu"));
      rows.push(r);
      u.children.forEach((c) => rows.push(row(who(c), bar(c), "child" + (c.mention ? " mention" : ""))));
    });
  }
  if (f.siblings.length) {
    rows.push(group("Fratrie", true));
    f.siblings.forEach((p) => rows.push(row(who(p), bar(p), p.mention ? "mention" : "")));
  }
  // the other links (godfather, uncle…), as seen from the person: « filleul de »
  if (others.length) {
    rows.push(group("Autres liens", true));
    others.forEach((o) => {
      // the mark of the best of its links
      const best = o.links.find((l) => l.status === "retained") || o.links.find((l) => l.status) || o.links[0];
      rows.push(row([el("span", { class: "ll-rel" }, o.labels.join(", ")), famLink(o.code, famName(o)), linkMark(best)],
        bar(o), o.mention ? "mention" : ""));
    });
  }
  const ticks = [];
  for (let y = Math.ceil(y0 / 10) * 10; y <= y1; y += 10) ticks.push(el("span", { style: `left:${x(y)}` }, String(y)));
  rows.push(el("div", { class: "ll-row axis" }, el("div", { class: "ll-who" }), el("div", { class: "ll-axis" }, ticks)));

  const chart = el("div", { class: "lifelines" }, rows);
  const over = el("div", { class: "ll-over" });
  if (me.birth && me.death) over.append(el("div", { class: "ll-life", style: `left:${x(me.birth.at)};width:calc(${x(me.death.at)} - ${x(me.birth.at)})` }));
  [me.birth, ...marriages.map((m) => ({ at: dateParts(m.date) })), me.death].filter(Boolean)
    .forEach((e) => over.append(el("div", { class: "ll-guide", style: `left:${x(e.at)}` })));
  chart.append(over);
  // the names column is as wide as its longest name, the axis takes the rest;
  // then a text that would leave the chart on the right ends on its right edge
  requestAnimationFrame(() => {
    // from the left of the column to the right of its last item (margins included)
    const names = [...chart.querySelectorAll(".ll-row:not(.group):not(.axis) .ll-who")].map((w) => {
      const last = w.lastElementChild;
      return last ? last.getBoundingClientRect().right - w.getBoundingClientRect().left : 0;
    });
    if (names.length) chart.style.setProperty("--who", `${Math.ceil(Math.max(...names)) + 18}px`);
    chart.querySelectorAll(".ll-text").forEach((t) => {
      if (t.offsetLeft + t.offsetWidth > t.parentElement.clientWidth) { t.style.left = "auto"; t.style.right = "0"; }
    });
    // folded only now, so that their names and texts were measured (before the first paint)
    foldAtStart.forEach((toggle) => toggle());
  });
  return chart;
}

/** Mentions of a person, one row each: the mention first, then what it is
 *  in its evidences (a role repeated in several evidences is listed once:
 *  « défunt E20, E21 »), the citation, the identification (status only when
 *  it is not retained) and its justification. */
function personMentions(ids) {
  const roles = (i) => {
    const by = new Map();
    for (const r of i.roles || []) {
      const key = r.role ? fr(r.role) : `${r.link} ${r.name || r.mention}`;
      if (!by.has(key)) by.set(key, { label: r.role ? fr(r.role) : [`${r.link} `, mentionLink(r.mention, r.name)], evidence: [] });
      by.get(key).evidence.push(r.evidence);
    }
    return [...by.values()];
  };
  const sep = (i) => (i ? el("span", { class: "pm-sep" }, " · ") : null);
  return el("table", { class: "pm" },
    el("thead", {}, el("tr", {}, ["mention", "rôle", "preuve", "citation", "évaluation", "justification"].map((h) =>
      el("th", { class: h === "évaluation" ? "c" : null }, h)))),
    el("tbody", {}, ids.map((i) => {
      const rs = roles(i);
      return el("tr", { class: i.status === "rejected" ? "off" : null },
        el("td", {}, codeLink(i.mention)),
        el("td", { class: "pm-role" }, rs.map((r, n) => [sep(n), r.label]).flat(Infinity)),
        el("td", { class: "pm-ev" }, rs.map((r, n) => [sep(n), ...codeList(r.evidence)]).flat(Infinity)),
        el("td", { class: "pm-cit" }, codeLink(i.citation, i.locator || i.citation)),
        el("td", { class: "pm-st" }, badges(i.status, i.confidence)),
        el("td", { class: "pm-why" }, freeText(i.justification)));
    })));
}

/** Birth (baptism when the birth is not known) and death (burial when the
 *  death is not known) of a person, on the line of its name: the short sign,
 *  the date and the place, from the retained conclusion, then a proposed one,
 *  then an evidence (marked « proposée », « preuve seule »). */
function lifeSpan(d) {
  const line = (d.family && d.family.line) || {};
  const UNSURE = { proposed: "proposée", evidence: "preuve seule" };
  const one = (x) => x && x.date ? el("span", { class: "ls-end", title: fr(x.type) },
    el("span", { class: "ls-sign" }, LIFE_SIGN[x.type]), " ", el("span", { class: "t-date" }, x.date),
    x.place ? el("span", { class: "ls-pl" }, `, ${x.place}`) : null,
    UNSURE[x.status] ? el("span", { class: "ll-unsure" }, ` (${UNSURE[x.status]})`) : null) : null;
  const ends = [one(line.birth), one(line.death)].filter(Boolean);
  return ends.length ? el("span", { class: "lifespan" }, ends) : null;
}

function renderPerson(d) {
  const card = el("div", { class: "person sectioned" },
    el("h3", {}, codeLink(d.code),
      d.name ? el("span", { class: "name" }, d.name) : el("span", { class: "dim" }, "(aucun nom conclu)"),
      personSex(d.sex), lifeSpan(d)),
    // the retained names of the Name questions bounded in time (grammar 0.37)
    (d.other_names || []).length ? el("div", { class: "other-names" }, d.other_names.flatMap((x, i) => [
      i ? " · " : null, "puis ", el("span", { class: "name" }, x.name), x.bound ? ` ${x.bound}` : null, " ", codeLink(x.question)])) : null);

  const lines = lifeLines(d);
  if (lines) card.append(el("h4", {}, "Chronologie"), lines);

  card.append(el("h4", {}, "Questions"));
  card.append(d.questions.length ? personQuestions(d.questions) : el("div", { class: "empty" }, NONE));

  card.append(el("h4", {}, "Mentions"));
  card.append(d.identifications.length ? personMentions(d.identifications) : el("div", { class: "empty" }, NONE));
  return card;
}

/** A link between persons of a conclusion (`P1 as Son of P2`): « P1 Jean
 *  Muller fils de P2 Judith Roth » (`short`: without the second name). */
const relationLine = (x) => [personLink(x.person, x.name), " ",
  el("i", { class: "rel-label" }, x.label), " ", personLink(x.to, x.to_name)];
const relationLines = (k, cls) => (k.relations || []).map((x) =>
  el("div", { class: cls }, "lien : ", relationLine(x)));
/** The answer of a kinship question (« Père », about one person): the
 *  person its conclusion names, in one pill, without the link (« père de »)
 *  nor the person asked about. */
const kinAnswer = (k, about) => (k.relations || []).flatMap((x) =>
  about.includes(x.to) ? [personLink(x.person, x.name)]
  : about.includes(x.person) ? [personLink(x.to, x.to_name)] : relationLine(x));

/** Questions of a person: every conclusion of a question on its own row,
 *  retained first, then proposed (light grey), then rejected (light grey,
 *  struck through), in creation order
 *  within a status; the question is written once, over all its rows. Each
 *  row gives the conclusion, its status, its confidence and its evidences
 *  (code and date) grouped by stance, one line each (soutenue par, then
 *  réfutée par). */
const codeList = (codes) => codes.flatMap((c, i) => (i ? [", ", codeLink(c)] : [codeLink(c)]));

function personQuestions(questions) {
  const facts = (k) => {
    const f = [];
    if (k.start) f.push(el("span", { class: "t-date" }, period(k.start, k.end)));
    if (k.place) f.push(el("span", {}, k.place.label));
    if (k.attributes.length) f.push(el("span", {}, k.attributes.map((a) => a.value).join(" ")));
    const node = el("span", { class: "facts" });
    f.forEach((x, i) => { if (i) node.append(", "); node.append(x); });
    return node;
  };
  const conclusionCell = (k, q) => {
    if (!k) return el("td", {}, el("span", { class: "pq-none" }, "aucune conclusion"));
    if (q.asks) return el("td", {},
      el("span", { class: "pq-k" }, codeLink(k.code), kinAnswer(k, q.about || [])),
      k.because ? el("div", { class: "because pq-sub" }, freeText(k.because)) : null);
    return el("td", {},
      el("span", { class: "pq-k" }, codeLink(k.code), facts(k)),
      relationLines(k, "pq-sub pq-rel"),
      k.because ? el("div", { class: "because pq-sub" }, freeText(k.because)) : null);
  };
  const evidenceCell = (k) => {
    const lines = [["supports", "soutenue par"], ["refutes", "réfutée par"]].map(([stance, label]) => {
      const evs = k.evidence.filter((e) => (stance === "supports") === (e.stance === "supports"));
      if (!evs.length) return null;
      return el("div", { class: `pq-evl ${stance}` }, el("span", { class: "pq-stance" }, label), evs.flatMap((e, i) => [
        i ? el("span", { class: "pm-sep" }, "·") : null,
        el("span", { class: "pq-ev" }, codeLink(e.code), e.date ? el("span", { class: "t-date" }, e.date) : null)]));
    }).filter(Boolean);
    return lines.length ? el("td", {}, lines) : el("td", { class: "dim" }, "—");
  };
  const ORDER = { retained: 0, proposed: 1, rejected: 2 };
  const qRows = (q, grouped) => {
      const ks = q.conclusions.map((k, i) => [k, i])
        .sort((x, y) => (ORDER[x[0].status] ?? 3) - (ORDER[y[0].status] ?? 3) || x[1] - y[1]).map(([k]) => k);
      // a kinship question gives the link it asks for: « Père »; in a
      // group, a question bounded in time gives its bound (« en 1785 »),
      // the one without a bound is the principal one
      const label = q.asks || (q.fact_type === "Relationship" ? q.label
        : grouped ? q.bound || "principale" : q.bound ? `${fr(q.fact_type)} ${q.bound}` : fr(q.fact_type));
      const qCell = el("td", { class: "pq-q" },
        el("span", { class: "row pq-nowrap" }, codeLink(q.code), el("span", { class: grouped && !q.bound ? "label pq-principal" : "label" }, label)),
        q.journal ? questionState(q.journal.state) : null);
      const hs = q.hypotheses || [];
      const jRow = journalRow(q.journal);
      const last = jRow ? -1 : hs.length - 1;     // the journal row ends the question
      qCell.rowSpan = Math.max(ks.length, 1) + hs.length + (jRow ? 1 : 0);
      const hRows = hs.map((h, i) => hypothesisRow(h, q, [i ? null : "h-first",
        i === last ? "pq-last" : null]));
      if (jRow) hRows.push(jRow);
      if (!ks.length) return [el("tr", { class: hs.length || jRow ? "pq-first" : "pq-first pq-last" }, qCell,
        el("td", { colspan: 2 }, el("span", { class: "pq-none" }, "aucune conclusion")), el("td", { class: "dim" }, "—")),
        ...hRows];
      return [...ks.map((k, i) => el("tr", { class: [i ? null : "pq-first", i === ks.length - 1 && !hs.length && !jRow ? "pq-last" : null, k.status === "rejected" ? "off k-rejected" : k.status === "proposed" ? "off" : null].filter(Boolean).join(" ") || null },
        i ? null : qCell,
        conclusionCell(k, q),
        el("td", { class: "pq-st" }, badges(k.status, k.confidence)),
        evidenceCell(k))), ...hRows];
  };
  // The questions of one fact type (two or more, kinship apart) form a
  // group (grammar 0.37): a title row that folds them, with the count and
  // the retained answers in the order of their bounds.
  const runs = [];
  for (const q of questions) {
    const last = runs[runs.length - 1];
    if (last && last.type === q.fact_type && q.fact_type !== "Relationship") last.qs.push(q);
    else runs.push({ type: q.fact_type, qs: [q] });
  }
  return el("table", { class: "pq" },
    el("thead", {}, el("tr", {}, el("th", {}, "question"), el("th", {}, "conclusion"),
      el("th", { class: "c" }, "évaluation"), el("th", {}, "preuves"))),
    runs.map((r) => r.qs.length < 2 ? el("tbody", {}, qRows(r.qs[0], false))
      : questionGroup(r.type, r.qs, r.qs.flatMap((q) => qRows(q, true)))));
}

/** The retained answers of a group of questions, in the order of their
 *  bounds: « cultivateur 1785–1790 · aubergiste 1802 ». Successive equal
 *  answers are merged, with the span of their years. */
function groupSummary(qs) {
  const items = [];
  for (const q of qs) {
    const k = q.conclusions.find((x) => x.status === "retained");
    if (!k) continue;
    const value = k.attributes.length ? k.attributes.map((a) => a.value).join(" ") : k.place ? k.place.label : "";
    // the years of the answer, else those of the bound of its question
    const ys = `${k.start || ""} ${k.end || ""}`.match(/\d{4}/g) || (q.bound || "").match(/\d{4}/g) || [];
    const last = items[items.length - 1];
    if (last && last.value === value) last.years.push(...ys.map(Number));
    else items.push({ value, years: ys.map(Number) });
  }
  return items.map((x) => {
    if (!x.years.length) return x.value;
    const a = Math.min(...x.years), b = Math.max(...x.years);
    return [x.value, a === b ? `${a}` : `${a}–${b}`].filter(Boolean).join(" ");
  });
}

function questionGroup(type, qs, rows) {
  const summary = groupSummary(qs);
  const body = el("tbody", { class: "pq-group" });
  const toggle = () => {
    const folded = body.classList.toggle("folded");
    head.setAttribute("aria-expanded", String(!folded));
    head.querySelector(".ll-chev").textContent = folded ? "▸" : "▾";
  };
  const head = el("tr", { class: "pq-ghead", role: "button", tabindex: "0", "aria-expanded": "true",
    title: "Cliquer pour plier ou déplier", onclick: () => toggle(),
    onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } } },
    el("td", { colspan: 4 },
      el("span", { class: "ll-chev", "aria-hidden": "true" }, "▾"),
      el("span", { class: "pq-gtype" }, fr(type)), el("span", { class: "pq-gcount" }, ` (${qs.length})`),
      summary.length ? el("span", { class: "pq-gsum" }, summary.join(" · "))
        : el("span", { class: "pq-gsum dim" }, "aucune conclusion retenue")));
  body.append(head, ...rows);
  return body;
}

// ------------------------------------------------------------------ hypotheses

/** Research hypotheses (grammar 0.30): answers that no evidence supports.
 *  Drawn apart from the conclusions everywhere: dashed code, hatched
 *  background, italics, their own colour, the word « hypothèse » instead of
 *  the status and confidence icon. Open, confirmed (« devenue K7 ») or
 *  abandoned (struck through, with the evidences that refute it). */
const H_STATE = { open: "ouverte", confirmed: "confirmée", abandoned: "abandonnée" };
const hCode = (code) => el("span", { class: "h-code", title: "hypothèse · sans preuve" }, codeLink(code));
const hTag = (text) => el("span", { class: "h-tag" }, text);

function hypothesisFacts(h, q) {
  if (q && q.asks) return el("span", { class: "h-facts" }, kinAnswer(h, q.about || []));
  const facts = [];
  if (h.start) facts.push(period(h.start, h.end));
  if (h.place) facts.push(h.place.label);
  if (h.attributes && h.attributes.length) facts.push(h.attributes.map((a) => a.value).join(" "));
  const node = el("span", { class: "h-facts" }, facts.join(", "));
  if (!facts.length && !(h.relations || []).length) node.append(el("span", { class: "dim" }, "(sans date ni lieu)"));
  return node;
}

function hypothesisLines(h, q, cls) {
  return [
    q && q.asks ? null : relationLines(h, `${cls} pq-rel`),
    el("div", { class: `h-why ${cls}` }, "« ", freeText(h.because), " »"),
    h.abandon_reason ? el("div", { class: `h-why ${cls}` }, "abandonnée : « ", freeText(h.abandon_reason), " »") : null,
  ];
}

/** What stands in the « preuves » column of an hypothesis. */
function hypothesisEvidence(h) {
  if (h.status === "confirmed") return [el("div", { class: "pq-evl" }, el("span", { class: "pq-stance" }, "devenue"),
    h.conclusion ? codeLink(h.conclusion) : el("span", { class: "dim" }, "(conclusion supprimée)"))];
  const out = [];
  if (h.refuted_by.length) out.push(el("div", { class: "pq-evl refutes" }, el("span", { class: "pq-stance" }, "réfutée par"),
    h.refuted_by.flatMap((e, i) => [i ? el("span", { class: "pm-sep" }, "·") : null,
      el("span", { class: "pq-ev" }, e.search ? rCode(e.code) : codeLink(e.code),
        e.search ? el("span", { class: "dim" }, "néant") : null,
        e.date ? el("span", { class: "t-date" }, e.date) : null)])));
  else out.push(el("div", { class: "h-none" }, "aucune preuve"));
  if (h.status === "open") out.push(...hypothesisSearches(h));
  return out;
}

/** The searches to do (or pending) meant to check an open hypothesis. */
function hypothesisSearches(h) {
  return (h.searches || []).map((x) => el("div", { class: "h-check" },
    el("b", {}, x.result === "pending" ? "en attente : " : "à faire : "), rCode(x.code), " ", linkify(x.what)));
}

function hypothesisRow(h, q, extra) {
  const cls = ["h-row", h.status !== "open" ? "h-closed" : null, h.status === "abandoned" ? "h-abandoned" : null, ...extra];
  return el("tr", { class: cls.filter(Boolean).join(" ") },
    el("td", {}, el("span", { class: "pq-k" }, hCode(h.code), hypothesisFacts(h, q)), hypothesisLines(h, q, "pq-sub")),
    el("td", { class: "pq-st" }, hTag("hypothèse"), el("span", { class: "h-state" }, H_STATE[h.status])),
    el("td", {}, hypothesisEvidence(h)));
}

// ------------------------------------------------------------------ research log

/** The research log of a question (grammar 0.31): its state under its
 *  label, then a foldable « Journal » row that closes the question in the
 *  Questions of see P: the searches to do first, then the dated entries,
 *  newest first (searches done or pending, notes, what happened to the
 *  conclusions, hypotheses and the question). See Q draws the same table. */
const SEARCH_RESULT = { found: "trouvé", nothing: "néant", pending: "en attente", unavailable: "lacune" };
const rCode = (code) => el("span", { class: "r-code" }, codeLink(code));
const rRes = (result) => el("span", { class: `r-res r-${result || "todo"}` }, result ? SEARCH_RESULT[result] : "à faire");
const jTag = (text, cls = "") => el("span", { class: `j-tag ${cls}` }, text);

function questionState(st) {
  if (!st) return null;
  let sub = null;
  if (st.state === "open") sub = [st.todo ? `${st.todo} à faire` : null, st.pending ? `${st.pending} en attente` : null].filter(Boolean).join(" · ") || null;
  else if (st.state === "closed" && st.date) sub = `le ${st.date}`;
  else if (st.state === "suspended" && st.date) sub = `depuis le ${st.date}`;
  const title = st.reason ? `« ${st.reason} »` : null;
  return el("div", { class: "qs" }, el("span", { class: `qs-chip qs-${st.state}`, title }, st.label),
    sub ? el("span", { class: "qs-sub" }, sub) : null);
}

function searchWhat(s) {
  const out = [];
  if (s.source) out.push(codeLink(s.source.code), " ", s.source.title);
  if (s.source && s.label) out.push(" : ");
  if (s.label) out.push(...freeText(s.label));
  const ref = s.source ? [s.source.repository && s.source.repository.name, s.source.reference].filter(Boolean).join(" · ") : "";
  if (s.locator || ref) out.push(" ", el("span", { class: "dim" }, `(${[s.locator, ref].filter(Boolean).join(" · ")})`));
  return out;
}

function searchText(s) {
  return [
    ...searchWhat(s),
    s.citations.length ? [" → ", codeList(s.citations)] : null,
    s.hypotheses.length ? [" pour ", ...s.hypotheses.flatMap((c, i) => [i ? ", " : "", hCode(c)])] : null,
    s.refutes && s.refutes.length ? [el("span", { class: "dim" }, " · réfute "), ...s.refutes.flatMap((c, i) => [i ? ", " : "", hCode(c)])] : null,
    s.note ? el("div", { class: "r-note" }, freeText(s.note)) : null,
  ];
}

function eventText(e) {
  const out = [];
  if (e.text) out.push(e.text);
  if (e.subject === "question" && e.kind === "created") return out;
  if (e.conclusion) out.push(out.length ? " · " : "", "devenue ", codeLink(e.conclusion));
  if (e.refuted_by && e.refuted_by.length) out.push(out.length ? " · " : "", "réfutée par ", codeList(e.refuted_by));
  if (e.detail) out.push(el("div", { class: "r-note" }, "« ", freeText(e.detail), " »"));
  return out;
}

function journalLines(j) {
  const rows = j.todo.map((s) => el("tr", { class: "j-todo" }, el("td", { class: "jd" }), el("td", { class: "jk" }, rCode(s.code)),
    el("td", { class: "jr" }, rRes(null)), el("td", {}, searchText(s))));
  if (j.todo.length && j.entries.length) rows.push(el("tr", { class: "j-sep" }, el("td", { colspan: 4 })));
  for (const e of j.entries) {
    let code = null, tag, body;
    if (e.type === "search") { code = rCode(e.code); tag = rRes(e.result); body = searchText(e); }
    else if (e.type === "note") { code = rCode(e.code); tag = jTag("note"); body = freeText(e.text); }
    else {
      code = e.code ? (e.subject === "hypothesis" ? hCode(e.code) : codeLink(e.code)) : null;
      tag = jTag(e.label, `j-${e.subject} j-${e.kind}`);
      body = eventText(e);
    }
    rows.push(el("tr", { class: `j-${e.type}` }, el("td", { class: "jd" }, e.date), el("td", { class: "jk" }, code),
      el("td", { class: "jr" }, tag), el("td", {}, body)));
  }
  return el("table", { class: "jl" }, el("tbody", {}, rows));
}

function journalSummary(j) {
  const st = j.state;
  const parts = [];
  if (j.todo.length || st.pending) parts.push([j.todo.length ? `${j.todo.length} à faire` : null, st.pending ? `${st.pending} en attente` : null].filter(Boolean).join(", "));
  if (j.entries.length) {
    const dates = j.entries.map((e) => e.date).filter(Boolean);
    const span = dates.length && dates[dates.length - 1] !== dates[0] ? ` du ${dates[dates.length - 1]} au ${dates[0]}` : dates.length ? ` le ${dates[0]}` : "";
    parts.push(`${plural(j.entries.length, "entrée")}${span}`);
  }
  if (st.state === "closed") parts.push(`résolue${st.date ? ` le ${st.date}` : ""}${st.reason ? ` : « ${st.reason} »` : ""}`);
  if (st.state === "suspended") parts.push(`en sommeil${st.reason ? ` : « ${st.reason} »` : ""}`);
  return parts.join(" · ");
}

/** The foldable « Journal » row of a question in see P, or null. Unfolded
 *  when the question is in progress and has searches to do. */
function journalRow(j) {
  if (!j || (!j.todo.length && !j.entries.length)) return null;
  const open = j.state.state === "open" && j.todo.length > 0;
  const body = el("div", { class: "j-body" }, journalLines(j));
  const arrow = el("span", { class: "j-arrow" }, open ? "▾" : "▸");
  body.hidden = !open;
  const toggle = el("div", { class: "j-toggle", tabindex: "0", role: "button", "aria-expanded": String(open),
    onclick: () => flip(), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); flip(); } } },
    arrow, " ", el("b", {}, "Journal"), " · ", journalSummary(j));
  function flip() {
    body.hidden = !body.hidden;
    arrow.textContent = body.hidden ? "▸" : "▾";
    toggle.setAttribute("aria-expanded", String(!body.hidden));
  }
  return el("tr", { class: "j-row pq-last" }, el("td", { colspan: 3 }, el("div", { class: "j-wrap" }, toggle, body)));
}

const SEX = { M: "masculin", F: "féminin" };
const SEX_SIGN = { M: "♂", F: "♀" };

/** Sex of a person, from their mentions, as an icon beside its name (none
 *  when unknown); when the documents disagree, both signs, with the mentions
 *  of each sex in the tooltip. */
function personSex(sex) {
  if (!sex || !sex.value) return null;
  if (sex.value !== "conflict")
    return el("span", { class: `sex-icon ${sex.value}`, title: `sexe : ${SEX[sex.value]}` }, SEX_SIGN[sex.value]);
  const who = ["M", "F"].map((x) => `${SEX[x]} : ` + sex.mentions.filter((m) => m.sex === x).map((m) => m.mention).join(", "));
  return el("span", { class: "sex-icon conflict", title: `sexe contradictoire (${who.join(" ; ")})` }, "♂?♀");
}

const famName = (x) => x.name || (x.mention ? "(sans nom)" : "(aucun nom conclu)");

/** A person (or a mention with no person yet) of the family tree, or the
 *  item of a sheet in a chain tree: code and name in one pill, clickable as a
 *  whole (see). */
function famLink(code, name) {
  const kind = state.codes[code];
  if (!kind) return [el("span", { class: "t-code" }, code), el("span", {}, name)];
  return el("span", {
    class: "fam-link", tabindex: "0", role: "button", "data-code": code,
    title: `${code} · ${kind} · click: see ${kind} ${code}`,
    onclick: () => onCode(code),
    onkeydown: (e) => { if (e.key === "Enter") onCode(code); },
  }, el("span", { class: "fam-code" }, code), el("span", { class: "fam-name" }, name));
}

/** Link to a person, everywhere it is named: code and name in one pill, as
 *  in the family tree. */
const personLink = (code, name) => famLink(code, name || "(aucun nom conclu)");
/** Link to a mention, the same pill (the code tells it from a person). */
const mentionLink = (code, name) => famLink(code, name || "(sans nom)");

/** A link that rests on evidence only, with no conclusion. */
const famOnlyEvidence = (x) => x && !x.status && ((x.evidence && x.evidence.length) || x.from === "evidence");

const plural = (n, word) => `${n} ${word}${n > 1 ? "s" : ""}`;

/** Chain of a source, drawn as a tree: source, its citations, their mentions
 *  and the persons each mention is identified with. The item of the sheet is
 *  highlighted; on a citation or mention sheet, the branches off its path are
 *  folded (greyed, with their number of mentions). */
function chainNode(code, label, extra, cls = "") {
  // the item of the sheet: code and label in one pill, like the person in the family tree
  if (cls === "current") return el("div", { class: "tn current" }, famLink(code, label || ""), extra || null);
  if (state.codes[code] === "mention") return el("div", { class: `tn ${cls}` }, mentionLink(code, label), extra || null);
  return el("div", { class: `tn ${cls}` },
    codeLink(code), label ? el("span", { class: "tn-label" }, label) : null, extra || null);
}

function chainPersons(persons) {
  if (!persons.length) return el("span", { class: "dim" }, "non identifiée");
  return persons.map((p) => el("span", { class: `ch-person ${p.status}` }, personLink(p.code, p.name),
    p.status !== "retained" ? el("span", { class: "dim" }, ` (${fr(p.status)})`) : null));
}

/** Date, place and attributes of an evidence, comma-separated. */
function evidenceFacts(e) {
  const date = period(e.date, e.end);
  const facts = [];
  if (date || e.written) facts.push(el("span", {},
    date ? el("span", { class: "t-date" }, date) : null,
    e.written ? el("span", { class: "dim" }, `${date ? " " : ""}(« ${e.written} »)`) : null));
  if (e.place) facts.push(el("span", {}, e.place));
  if (e.attributes.length) facts.push(el("span", {}, e.attributes.map((a) => a.value).join(" ")));
  const node = el("span", { class: "facts" });
  facts.forEach((f, i) => { if (i) node.append(", "); node.append(f); });
  return node;
}

/** On a citation sheet, the evidences of a mention under it in the chain,
 *  with the role it holds in each. */
function chainEvidences(mention, evidences) {
  const items = evidences.flatMap((e) => e.roles.filter((r) => r.mention === mention).map((r) =>
    el("li", {}, el("div", { class: "tn" }, codeLink(e.code), el("span", { class: "label" }, fr(e.fact_type)),
      evidenceFacts(e), el("span", { class: "ch-role" }, "comme ", fr(r.role)),
      e.ages && e.ages[mention] ? el("span", { class: "age", title: "âge donné par la preuve" },
        `à ${e.ages[mention]}`) : null))));
  return items.length ? el("ul", {}, items) : null;
}

const NO_CITATION = "Aucune citation liée à cette source.";

function renderChain(chain, focus, evidences) {
  // see S: the tree stops at the citations (no mentions, no counts) and its
  // section is titled "Citations".
  const onSource = focus.kind === "source";
  const citations = el("ul", {});
  for (const c of chain.citations) {
    // see C: only the current citation under its source, no sister citations.
    if (focus.kind === "citation" && c.code !== focus.code) continue;
    const onPath = onSource || c.code === focus.code || c.code === focus.citation;
    const li = el("li", {}, chainNode(c.code, c.locator,
      onPath ? null : el("span", { class: "dim" }, plural(c.mentions.length, "mention")),
      c.code === focus.code ? "current" : onPath ? "" : "off"));
    if (onPath && !onSource) {
      const kids = c.mentions.map((m) => el("li", {}, chainNode(m.code, m.name || "(sans nom)",
        el("span", { class: "row" }, el("span", { class: "ch-arrow" }, "→"), chainPersons(m.persons)),
        m.code === focus.code ? "current" : focus.kind === "mention" ? "off" : ""),
        c.code === focus.code && evidences ? chainEvidences(m.code, evidences) : null));
      if (kids.length) li.append(el("ul", {}, kids));
    }
    citations.append(li);
  }
  const title = onSource ? "Citations" : focus.kind === "citation" ? "Mentions & preuves" : "Enchaînement";
  // see S of a source without citations: a message, not a tree reduced to
  // the source line.
  if (onSource && !chain.citations.length)
    return [el("h4", {}, title), el("div", { class: "empty" }, NO_CITATION)];
  return [el("h4", {}, title),
    el("ul", { class: "chain-tree" },
      el("li", {}, chainNode(chain.source.code, chain.source.title), citations))];
}


/** Fiche of a repository: same head as the source card, then its sources. */
function renderRepository(d) {
  const card = el("div", { class: "person source" },
    el("h3", {}, codeLink(d.code), el("span", { class: "name" }, d.name), d.url ? extButton(d.url) : null),
    d.address ? el("div", { class: "fields" }, cardField("adresse", d.address)) : null,
    el("h4", {}, "Sources"));
  card.append(d.sources.length
    ? tableNode(["code", "titre", "type", "référence", "citations"], d.sources.map((s) => ({
      code: s.code, titre: s.title, type: s.source_type, "référence": s.reference, citations: s.citations })))
    : el("div", { class: "empty" }, "Aucune source rattachée à ce dépôt."));
  return card;
}

function renderSource(s) {
  const fields = [["type", s.source_type], ["classification", fr(s.classification)], ["dépôt", s.repository && famLink(s.repository.code, s.repository.name)],
    ["référence", s.reference]].filter(([, v]) => v).map(([k, v]) => cardField(k, v));
  const card = el("div", { class: "person source" },
    el("h3", {}, codeLink(s.code),
      el("span", { class: "name" }, s.title), s.url ? extButton(s.url) : null),
    fields.length ? el("div", { class: "fields" }, fields) : null);

  card.append(...renderChain(s.chain, { kind: "source", code: s.code }));

  // the searches made in the source, the negative ones too (grammar 0.31)
  if (s.searches && s.searches.length) {
    card.append(el("h4", {}, "Recherches"), el("table", { class: "jl" }, el("tbody", {}, s.searches.map((x) =>
      el("tr", {}, el("td", { class: "jd" }, x.date || ""), el("td", { class: "jk" }, rCode(x.code)),
        el("td", { class: "jr" }, rRes(x.result)),
        el("td", {}, x.question_labels.flatMap((q, i) => [i ? ", " : "", codeLink(q.code), " ", q.label]),
          x.locator || x.label ? el("span", { class: "dim" }, ` · ${[x.label, x.locator].filter(Boolean).join(" · ")}`) : null,
          x.citations.length ? [" → ", codeList(x.citations)] : null,
          x.note ? el("div", { class: "r-note" }, freeText(x.note)) : null))))));
  }
  return card;
}

function renderCitation(c) {
  const card = el("div", { class: "person citation sectioned" },
    el("h3", {}, codeLink(c.code),
      c.locator ? el("span", { class: "name" }, c.locator) : null,
      c.source.url ? extButton(c.source.url) : null));

  card.append(...renderChain(c.chain, { kind: "citation", code: c.code }, c.evidences));
  if (c.text) card.append(el("h4", {}, "Transcription"), el("div", { class: "transcription" }, freeText(c.text)));

  return card;
}

/** Fiche of an evidence: same head as the source card (fact type in the
 *  title, grey fields), then the chain source -> citation -> evidences of the
 *  citation, the mentions of this one with their role and persons; then the
 *  transcription of the citation and the conclusions (not the rejected ones,
 *  shown only in the Questions of see P and in see Q). */
function renderEvidence(e) {
  const date = evidenceFacts({ ...e, place: null, attributes: [] });
  const fields = [["date", date.textContent ? date : null], ["lieu", e.place],
    ["qualité de l'information", fr(e.quality)], ["nature", fr(e.kind)],
    ["valeurs", e.attributes.map((a) => a.value).join(" ")]]
    .filter(([, v]) => v).map(([k, v]) => cardField(k, v));
  const card = el("div", { class: "person source evidence-sheet" },
    el("h3", {}, codeLink(e.code), el("span", { class: "name" }, fr(e.fact_type)),
      e.source.url ? extButton(e.source.url) : null),
    fields.length ? el("div", { class: "fields" }, fields) : null);

  const mentions = new Map();
  for (const c of e.chain.citations) for (const m of c.mentions) mentions.set(m.code, m);
  // Each mention of the evidence once: its roles, then the links written
  // from it ("fille de M8"); a mention with only links has no role.
  const order = [...new Set([...e.roles.map((r) => r.mention), ...e.relations.map((r) => r.mention)])];
  const roles = order.map((code) => {
    const m = mentions.get(code) || { name: null, persons: [] };
    const rs = e.roles.filter((r) => r.mention === code);
    const links = e.relations.filter((r) => r.mention === code);
    return el("li", {}, chainNode(code, m.name || "(sans nom)", [
      m.sex ? el("span", { class: "sex", title: `sexe : ${SEX[m.sex]}` }, SEX_SIGN[m.sex]) : null,
      rs.length ? el("span", { class: "ch-role" }, rs.map((r) => fr(r.role)).join(", ")) : null,
      links.length ? el("span", { class: "rel" }, links.flatMap((l, i) =>
        [i || rs.length ? "· " : "", `${l.label} `, mentionLink(l.target, l.target_name), " "])) : null,
      e.ages && e.ages[code] ? el("span", { class: "age", title: "âge donné par la preuve" },
        `à ${e.ages[code]}`) : null,
      el("span", { class: "row" }, el("span", { class: "ch-arrow" }, "→"), chainPersons(m.persons))]));
  });
  const citations = el("ul", {}, e.chain.citations.map((c) => {
    const on = c.code === e.citation.code;
    const li = el("li", {}, chainNode(c.code, c.locator,
      on ? null : el("span", { class: "dim" }, plural(c.mentions.length, "mention")), on ? "" : "off"));
    if (on) li.append(el("ul", {}, (c.evidences || []).map((x) => {
      const cur = x.code === e.code;
      return el("li", {}, el("div", { class: `tn ${cur ? "current" : "off"}` },
        cur ? famLink(x.code, fr(x.fact_type)) : [codeLink(x.code), el("span", { class: "label" }, fr(x.fact_type))],
        evidenceFacts(x)),
        cur && roles.length ? el("ul", {}, roles) : null);
    })));
    return li;
  }));
  card.append(el("h4", {}, "Enchaînement"), el("ul", { class: "chain-tree" },
    el("li", {}, chainNode(e.chain.source.code, e.chain.source.title), citations)));

  if (e.citation.text) card.append(el("h4", {}, "Transcription"),
    el("div", { class: "transcription" }, freeText(e.citation.text)));
  card.append(el("h4", {}, "Conclusions"));
  const kept = e.conclusions.filter((k) => k.status !== "rejected");
  card.append(kept.length ? el("table", { class: "evidence" }, el("tbody", {}, kept.map((k) =>
    el("tr", {},
      el("td", { class: `stance-${k.stance}` }, k.stance === "supports" ? "+ soutient" : "− réfute"),
      el("td", {}, codeLink(k.code)),
      el("td", {}, codeLink(k.question), " ", fr(k.fact_type)),
      el("td", {}, el("span", { class: "row" }, badges(k.status, k.confidence)))))))
    : el("div", { class: "empty" }, NONE));
  if (e.note) card.append(el("h4", {}, "Note"), el("div", {}, freeText(e.note)));
  return card;
}

/** Fiche of a mention: same look as the source card (white background,
 *  grey field labels above their values). */
function renderMention(m) {
  const card = el("div", { class: "person source mention" },
    el("h3", {}, codeLink(m.code),
      m.name ? el("span", { class: "name" }, m.name) : el("span", { class: "dim" }, "(sans nom)")),
    el("div", { class: "fields" }, cardField("sexe", mentionSex(m.sex)),
      m.local_names.length ? cardField("nom local", m.local_names.join(", ")) : null));

  card.append(...renderChain(m.chain, { kind: "mention", code: m.code, citation: m.citation.code }));

  card.append(el("h4", {}, "Preuves"));
  card.append(m.evidences.length ? el("ul", {}, m.evidences.map((e) => {
    const date = period(e.date, e.end);
    const facts = [];
    if (date || e.written) facts.push(el("span", {},
      date ? el("span", { class: "t-date" }, date) : null,
      e.written ? el("span", { class: "dim" }, `${date ? " " : ""}(« ${e.written} »)`) : null));
    if (e.place) facts.push(el("span", {}, e.place));
    if (e.attributes.length) facts.push(el("span", {}, e.attributes.map((a) => a.value).join(" ")));
    const factNode = el("span", { class: "facts" });
    facts.forEach((f, i) => { if (i) factNode.append(", "); factNode.append(f); });
    return el("li", {}, el("div", { class: "row" }, codeLink(e.code),
      el("span", { class: "label" }, fr(e.fact_type)), factNode,
      e.roles.length ? el("span", {}, "comme ", e.roles.map(fr).join(", ")) : null,
      e.age ? el("span", { class: "age", title: "âge donné par la preuve" }, `à ${e.age}`) : null,
      el("span", { class: "dim" }, `${fr(e.quality)}, ${fr(e.kind)}`)));
  })) : el("div", { class: "empty" }, NONE));

  if (m.relations && m.relations.length) {
    card.append(el("h4", {}, "Liens"), el("table", { class: "rels" }, el("tbody", {}, m.relations.map((r) =>
      el("tr", {},
        el("td", { class: r.direct ? "rel" : "rel rel-inv" }, r.label),
        el("td", {}, mentionLink(r.mention, r.name)),
        el("td", {}, codeLink(r.evidence)),
        el("td", { class: "dim" }, r.direct ? "" : `réciproque de « ${r.written} »`))))));
  }

  card.append(el("h4", {}, "Identifications"));
  card.append(m.identifications.length ? el("ul", {}, m.identifications.map((i) => el("li", {},
    el("div", { class: "row" }, personLink(i.person, i.name),
      badges(i.status, i.confidence)),
    i.justification ? el("div", { class: "because" }, freeText(i.justification)) : null)))
    : el("div", { class: "empty" }, "(non identifiée)"));
  return card;
}

/** Sex of a mention and what gives it: "féminin (E6 fille de M8)". */
function mentionSex(sex) {
  if (!sex || !sex.value) return el("span", {}, "— ", el("span", { class: "dim" }, "(aucune preuve ne l'indique)"));
  return el("span", {}, SEX[sex.value], " ", el("span", { class: "dim" }, "(",
    sex.sources.flatMap((x, i) => [i ? ", " : "", codeLink(x.evidence), ` ${x.label}`,
      ...(x.target ? [" ", mentionLink(x.target, x.target_name)] : [])]), ")"));
}

/** Fiche of a question: the path of the research as a flow in five columns,
 *  question -> conclusions -> evidences -> citations and sources -> mentions
 *  and persons, joined by curves (green: supports, dashed red: refutes, thick:
 *  main evidence) and by violet arrows between conclusions (replaces, derives
 *  from). The curves are drawn in an SVG over the columns, again whenever the
 *  flow changes size. */
const LINK_FR = { replaces: "remplace", derives_from: "découle de" };

function conclusionFacts(k) {
  const facts = [];
  if (k.start) facts.push(el("span", { class: "t-date" }, period(k.start, k.end)));
  const place = k.place && (k.place.label || k.place);
  if (place) facts.push(el("span", {}, place));
  if (k.attributes && k.attributes.length) facts.push(el("span", {}, k.attributes.map((a) => a.value).join(" ")));
  const node = el("span", { class: "facts" });
  if (!facts.length) node.append(el("span", { class: "dim" }, "(sans date ni lieu)"));
  facts.forEach((f, i) => { if (i) node.append(", "); node.append(f); });
  return node;
}

function renderQuestion(q) {
  const retained = q.conclusions.find((k) => k.status === "retained");
  const about = q.persons.map((p) => p.code);
  const sources = new Set(q.evidences.map((e) => e.source.code));
  const hyps = q.hypotheses || [];
  const count = [plural(q.conclusions.length, "conclusion"),
    hyps.length ? plural(hyps.length, "hypothèse") : null, plural(q.evidences.length, "preuve"),
    plural(sources.size, "source")].filter(Boolean).join(" · ");
  const card = el("div", { class: "person sectioned question-sheet" },
    el("h3", {}, codeLink(q.code), el("span", { class: "name" }, q.label)),
    el("div", { class: "fields" },
      cardField("type", fr(q.fact_type)),
      q.bound ? cardField("période", q.bound) : null,
      // the other questions of its group (same type, same persons, grammar 0.37)
      (q.group || []).length ? cardField("même groupe", el("span", { class: "row" }, q.group.flatMap((g, i) => [
        i ? el("span", { class: "dim" }, "·") : null, codeLink(g.code), el("span", {}, g.bound || "principale")]))) : null,
      q.persons.length ? cardField(q.persons.length > 1 ? "personnes" : "personne",
        q.persons.flatMap((p, i) => [i ? ", " : "", personLink(p.code, p.name)])) : null,
      cardField("réponse retenue", retained && q.asks
        ? el("span", { class: "row" }, codeLink(retained.code), kinAnswer(retained, about), el("span", { class: "dim" }, `· ${fr(retained.confidence)}`))
        : retained
        ? [el("span", { class: "row" }, codeLink(retained.code), conclusionFacts(retained), el("span", { class: "dim" }, `· ${fr(retained.confidence)}`)),
           ...relationLines(retained, "dim q-rel")]
        : "—"),
      cardField("contenu", count),
      q.journal ? cardField("recherche", [questionState(q.journal.state),
        q.journal.state.reason ? el("span", { class: "dim" }, ` « ${q.journal.state.reason} »`) : null]) : null));
  const journal = q.journal && (q.journal.todo.length || q.journal.entries.length)
    ? [el("h4", {}, "Journal"), journalLines(q.journal)] : [];

  card.append(el("h4", {}, "Cheminement"));
  if (!q.conclusions.length && !hyps.length) {
    card.append(el("div", { class: "empty" }, "Aucune conclusion pour cette question."), ...journal);
    return card;
  }

  const ids = new Map();
  const node = (key, cls, ...kids) => { const n = el("div", { class: `fl-node ${cls}` }, ...kids); ids.set(key, n); return n; };
  const col = (title, ...nodes) => el("div", { class: "fl-col" }, el("div", { class: "fl-title" }, title), ...nodes);

  const qNode = node("Q", "fl-q",
    el("div", { class: "fl-l1" }, codeLink(q.code), el("b", {}, q.asks || fr(q.fact_type))),
    q.persons.map((p) => el("div", { class: "fl-l2" }, personLink(p.code, p.name))));

  const kNode = (k) => node(k.code, `fl-k ${k.status}${k.status === "rejected" ? " k-rejected" : ""}`,
    ...(q.asks
      ? [el("div", { class: "fl-l1" }, codeLink(k.code), kinAnswer(k, about))]
      : [el("div", { class: "fl-l1" }, codeLink(k.code), conclusionFacts(k)),
         ...(k.relations || []).map((x) => el("div", { class: "fl-l2" }, relationLine(x)))]),
    el("div", { class: "fl-l1" }, badges(k.status, k.confidence)),
    k.because ? el("div", { class: "fl-why" }, freeText(k.because)) : null);
  const linkedNode = (k) => node(k.code, `fl-k fl-ext ${k.status === "rejected" ? "rejected k-rejected" : ""}`,
    el("div", { class: "fl-l1" }, codeLink(k.code), el("span", { class: "dim" }, "question"), codeLink(k.question), el("span", {}, fr(k.fact_type))),
    el("div", { class: "fl-l1" }, conclusionFacts(k)),
    el("div", { class: "fl-l1" }, badges(k.status, k.confidence)));

  const hNode = (h) => node(h.code, `fl-h${h.status !== "open" ? " h-closed" : ""}${h.status === "abandoned" ? " h-abandoned" : ""}`,
    el("div", { class: "fl-l1" }, hCode(h.code), hypothesisFacts(h, q)),
    el("div", { class: "fl-l1" }, hTag(H_STATE[h.status]),
      h.status === "confirmed" && h.conclusion ? el("span", { class: "dim h-small" }, "devenue ", codeLink(h.conclusion)) : null),
    hypothesisLines(h, q, "fl-why"),
    h.status === "open" ? hypothesisSearches(h) : null);

  const eNode = (e) => node(e.code, "fl-e",
    el("div", { class: "fl-l1" }, codeLink(e.code), el("b", {}, fr(e.fact_type))),
    el("div", {}, evidenceFacts(e)),
    el("div", { class: "fl-l2" }, `${fr(e.quality)}, ${fr(e.kind)}`));

  // One citation node per citation, one group of mentions per citation.
  const citations = new Map();
  for (const e of q.evidences) {
    const c = citations.get(e.citation.code) || { ...e.citation, source: e.source, evidences: [], mentions: new Map() };
    c.evidences.push(e.code);
    for (const r of e.roles) {
      const roles = c.mentions.get(r.mention) || [];
      if (!roles.includes(r.role)) roles.push(r.role);
      c.mentions.set(r.mention, roles);
    }
    for (const r of e.relations) if (!c.mentions.has(r.mention)) c.mentions.set(r.mention, []);
    citations.set(e.citation.code, c);
  }
  const cNode = (c) => node(c.code, "fl-c",
    el("div", { class: "fl-l1" }, codeLink(c.code), c.locator ? el("span", {}, c.locator) : el("span", { class: "dim" }, "(sans référence)")),
    el("div", { class: "fl-l2" }, codeLink(c.source.code), " ", c.source.title));
  const mNode = (c) => node(`m-${c.code}`, "fl-m", [...c.mentions].map(([code, roles]) => {
    const m = q.mentions[code] || { name: null, persons: [] };
    return el("div", { class: "fl-mention" },
      el("div", { class: "fl-l1" }, mentionLink(code, m.name),
        roles.length ? el("span", { class: "ch-role" }, roles.map(fr).join(", ")) : null),
      el("div", { class: "fl-l1 fl-persons" }, el("span", { class: "ch-arrow" }, "→"), chainPersons(m.persons)));
  }));

  const flow = el("div", { class: "flow" },
    col("Question", qNode),
    col("Conclusions", q.conclusions.map(kNode), q.linked.map(linkedNode),
      hyps.length ? el("div", { class: "fl-sep" }, "Hypothèses · sans preuve") : null, hyps.map(hNode)),
    col("Preuves", q.evidences.map(eNode)),
    col("Citations · sources", [...citations.values()].map(cNode)),
    col("Mentions → personnes", [...citations.values()].map(mNode)));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("fl-svg");
  flow.prepend(svg);

  const status = Object.fromEntries([...q.conclusions, ...q.linked].map((k) => [k.code, k.status]));
  const links = [];
  for (const k of q.conclusions) {
    for (const l of k.links) links.push({ from: k.code, to: l.target, type: l.type });
    for (const l of k.linked_by) if (!q.conclusions.some((x) => x.code === l.source))
      links.push({ from: l.source, to: k.code, type: l.type });
  }

  function draw() {
    const box0 = flow.getBoundingClientRect();
    if (!box0.width) return;
    const box = (key) => {
      const r = ids.get(key).getBoundingClientRect();
      return { l: r.left - box0.left, r: r.right - box0.left, m: (r.top + r.bottom) / 2 - box0.top };
    };
    const NS = svg.namespaceURI;
    svg.replaceChildren();
    svg.setAttribute("width", flow.scrollWidth);
    svg.setAttribute("height", flow.scrollHeight);
    const defs = document.createElementNS(NS, "defs");
    defs.innerHTML = '<marker id="fl-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" class="fl-link-head"/></marker>';
    svg.append(defs);
    const curve = (a, b, cls) => {
      const p = document.createElementNS(NS, "path"), dx = (b.l - a.r) / 2;
      p.setAttribute("d", `M${a.r},${a.m} C${a.r + dx},${a.m} ${b.l - dx},${b.m} ${b.l},${b.m}`);
      p.setAttribute("class", cls);
      svg.append(p);
    };
    for (const k of q.conclusions) {
      const off = k.status !== "retained" ? " off" : "";
      curve(box("Q"), box(k.code), `fl-line${off}`);
      for (const e of k.evidence)
        curve(box(k.code), box(e.code), `fl-${e.stance}${e.main ? " main" : ""}${off}`);
    }
    for (const h of hyps) {
      const off = h.status !== "open" ? " off" : "";
      curve(box("Q"), box(h.code), `fl-hyp${off}`);
      for (const e of h.refuted_by) if (ids.has(e.code)) curve(box(h.code), box(e.code), `fl-refutes${off}`);
      if (h.status === "confirmed" && ids.has(h.conclusion)) {
        // dotted arc on the left of the column, to the conclusion it became
        const a = box(h.code), b = box(h.conclusion), x = Math.min(a.l, b.l);
        const p = document.createElementNS(NS, "path");
        p.setAttribute("d", `M${x},${a.m} C${x - 30},${a.m} ${x - 30},${b.m} ${x},${b.m}`);
        p.setAttribute("class", "fl-hyp fl-hyp-arc");
        const t = document.createElementNS(NS, "text");
        t.textContent = "devenue";
        t.setAttribute("x", x - 27);
        t.setAttribute("y", (a.m + b.m) / 2 + 4);
        t.setAttribute("class", "fl-hyp-label");
        svg.append(p, t);
      }
    }
    for (const e of q.evidences) curve(box(e.code), box(e.citation.code), "fl-line");
    for (const c of citations.values()) curve(box(c.code), box(`m-${c.code}`), "fl-line");
    // links between conclusions: arcs on the left of the conclusions column
    for (const l of links) {
      if (!ids.has(l.from) || !ids.has(l.to)) continue;
      const a = box(l.from), b = box(l.to), x = Math.min(a.l, b.l);
      const p = document.createElementNS(NS, "path");
      p.setAttribute("d", `M${x},${a.m} C${x - 30},${a.m} ${x - 30},${b.m} ${x},${b.m}`);
      p.setAttribute("class", "fl-link");
      p.setAttribute("marker-end", "url(#fl-arrow)");
      const t = document.createElementNS(NS, "text");
      t.textContent = LINK_FR[l.type] || l.type;
      t.setAttribute("x", x - 27);
      t.setAttribute("y", (a.m + b.m) / 2 + 4);
      t.setAttribute("class", "fl-link-label");
      svg.append(p, t);
    }
  }
  new ResizeObserver(draw).observe(flow);

  card.append(el("div", { class: "flow-wrap" }, flow),
    el("div", { class: "fl-legend" },
      el("span", {}, el("i", { class: "fl-key supports" }), "soutient"),
      el("span", {}, el("i", { class: "fl-key refutes" }), "réfute"),
      el("span", {}, el("i", { class: "fl-key link" }), "lien entre conclusions"),
      el("span", {}, "trait épais : preuve principale"),
      el("span", {}, "gris clair : conclusion proposée"),
      el("span", {}, el("s", {}, "barré"), " : conclusion écartée"),
      hyps.length ? el("span", {}, el("i", { class: "fl-key hbox" }), "hypothèse : aucune preuve ne la soutient") : null,
      hyps.length ? el("span", {}, el("i", { class: "fl-key hyp" }), "hypothèse posée sur la question") : null),
    ...journal);
  return card;
}

// ------------------------------------------------------------------ pins

const pinPanel = $("#right-panel");

/** Moves the last result to the top of the right panel, as a frozen copy:
 *  its entry leaves the conversation. Returns the refusal to show, or null
 *  when it is done. */
function pin() {
  const last = state.last;
  if (!last) {
    return el("div", { class: "note" },
      "rien à épingler : la dernière commande n'a pas de résultat, ou il est déjà épinglé.");
  }
  // The card offering to create persons stays in the console only.
  const res = { ...last.res, results: last.res.results.map((r) => ({ ...r, linked: undefined })) };
  const now = new Date();
  const time = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  const card = el("section", { class: "pin-card" });
  if (last.entry.dataset.changeSet) card.dataset.changeSet = last.entry.dataset.changeSet;
  const close = el("button", {
    class: "pin-x", type: "button", title: "Désépingler", "aria-label": "Désépingler",
    onclick: () => { card.remove(); state.pins--; paintPins(); input.focus(); },
  }, "×");
  card.append(
    el("div", { class: "pin-top" },
      el("span", { class: "pin-cmd" }, last.cmd.cloneNode(true)),
      el("span", { class: "grow" }),
      el("span", { class: "pin-time" }, `épinglé à ${time}`), close),
    el("div", { class: "pin-body" }, renderResults(res)));
  state.pins++;
  paintPins(card);
  last.entry.remove();
  state.last = null;   // it has moved: a second pin has nothing left to take
  return null;
}

/** Removes the pin made last: the top card, as the newest is on top. */
function unpinLast() {
  const card = pinPanel.querySelector(".pin-card");
  if (!card) return el("div", { class: "note" }, "aucune épingle à retirer.");
  const what = card.querySelector(".pin-cmd").cloneNode(true);
  card.remove();
  state.pins--;
  paintPins();
  return el("div", { class: "line-ok" }, el("span", { class: "mark" }, "✓ "),
    "épingle ", el("span", { class: "pin-what" }, ...what.childNodes), " retirée");
}

function unpinAll() {
  const n = state.pins;
  state.pins = 0;
  paintPins();
  if (!n) return el("div", { class: "note" }, "aucune épingle à retirer.");
  return el("div", { class: "line-ok" }, el("span", { class: "mark" }, "✓ "),
    n === 1 ? "1 épingle retirée" : `${n} épingles retirées`);
}

/** Header (count or hint), then the cards, the newest first. */
function paintPins(added) {
  const cards = [...pinPanel.querySelectorAll(".pin-card")];
  if (added) cards.unshift(added);
  if (!state.pins) {
    pinPanel.replaceChildren(el("div", { class: "pins-empty dim" },
      "Tapez ", el("b", {}, "pin"), " pour déplacer ici le résultat de la dernière commande."));
    return;
  }
  const n = state.pins;
  pinPanel.replaceChildren(
    el("div", { class: "pins-head" },
      el("span", {}, n === 1 ? "1 résultat épinglé" : `${n} résultats épinglés · le plus récent en haut`),
      el("span", { class: "grow" }),
      el("span", {}, el("b", {}, "unpin"), " : la dernière · ", el("b", {}, "unpin all"), " : tout")),
    ...cards);
  if (added) pinPanel.scrollTop = 0;
}

// ------------------------------------------------------------------ chrome

function toggleJson() {
  state.json = !state.json;
  $("#json-toggle").setAttribute("aria-pressed", state.json);
  $("#mode").textContent = state.json ? "JSON view" : "";
}
$("#json-toggle").addEventListener("click", () => { toggleJson(); input.focus(); });

// style: the current one (style.css) or the serif one (serif.css, under html.serif),
// remembered in the browser; index.html applies it before the first paint
function setSerif(on) {
  document.documentElement.classList.toggle("serif", on);
  $("#style-toggle").setAttribute("aria-pressed", on);
  try { localStorage.setItem("genealocli-style", on ? "serif" : "current"); } catch (e) { /* private mode */ }
  autoGrow();
}
$("#style-toggle").setAttribute("aria-pressed", document.documentElement.classList.contains("serif"));
$("#style-toggle").addEventListener("click", () => {
  setSerif(!document.documentElement.classList.contains("serif")); input.focus();
});

// drag and drop of a script
const drop = $("#drop");
let dragDepth = 0;
window.addEventListener("dragenter", (e) => { e.preventDefault(); dragDepth++; drop.hidden = false; });
window.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; drop.hidden = true; } });
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", async (e) => {
  e.preventDefault();
  dragDepth = 0;
  drop.hidden = true;
  for (const file of e.dataTransfer.files) {
    const text = await file.text();
    await run(text, null, { loaded: `load ${file.name}` });
  }
});

// ------------------------------------------------------------------ bases

const baseButton = $("#db");
const baseMenu = $("#base-menu");

/** One base: a link, so that Ctrl + click opens it in another browser tab. */
function baseRow(b, current) {
  return el("a", {
    class: "base-row", href: baseUrl(b.name), title: b.path, "aria-current": b.name === current ? "true" : null,
    onclick: (e) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey) { closeBases(); return; }
      e.preventDefault();
      closeBases();
      if (b.name !== state.base) changeBase(`use "${b.name}"`, (msg) => transcript.append(el("div", { class: "error" }, msg)));
      input.focus();
    },
  }, el("span", { class: "mark" }, b.name === current ? "✓" : ""), el("span", { class: "n" }, b.name),
     el("span", { class: "k" }, `${b.persons} personne${b.persons > 1 ? "s" : ""} · ${b.modified}`));
}

/** Runs `use` or `new base` from the menu, after the statements already sent;
 *  `refused` shows the message when it fails. */
function changeBase(command, refused) {
  const turn = state.queue.then(async () => {
    try {
      const res = await api("/api/run", { text: command, remember: false });
      if (res.client === "use") { await showBase(res.base); return true; }
      refused(res.error.message);
    } catch (err) { refused(`Cannot reach the genealocli server (${err.message}).`); }
    return false;
  });
  state.queue = turn;
  return turn;
}

const baseUrl = (name) => `?base=${encodeURIComponent(name)}`;

function renderBases(r) {
  return el("div", { class: "bases" }, el("div", { class: "title" }, "Bases ", el("span", { class: "count" }, `(${r.items.length})`)),
    r.items.map((b) => baseRow(b, r.current)), el("div", { class: "dim" }, `dossier : ${r.folder}`));
}

function closeBases() {
  baseMenu.hidden = true;
  baseButton.setAttribute("aria-expanded", "false");
}

async function openBases() {
  let r;
  try {
    const res = await api("/api/run", { text: "ls bases", remember: false });
    if (res.error) { baseMenu.replaceChildren(el("div", { class: "error" }, res.error.message)); }
    r = res.results[0];
  } catch (err) {
    baseMenu.replaceChildren(el("div", { class: "error" }, `Cannot reach the genealocli server (${err.message}).`));
  }
  if (r) {
    const add = el("button", { class: "base-row", type: "button", onclick: () => { const form = newBaseForm(); add.replaceWith(form); form.querySelector("input").focus(); } },
      el("span", { class: "mark" }, "+"), "Nouvelle base…");
    baseMenu.replaceChildren(...r.items.map((b) => baseRow(b, r.current)), el("hr"), add,
      el("div", { class: "foot" }, /Mac/.test(navigator.platform) ? "Cmd" : "Ctrl", " + clic : ouvrir dans un autre onglet"));
  }
  const at = baseButton.getBoundingClientRect();
  baseMenu.style.left = `${at.left}px`;
  baseMenu.style.top = `${at.bottom + 6}px`;
  baseMenu.hidden = false;
  baseButton.setAttribute("aria-expanded", "true");
  (baseMenu.querySelector("[aria-current]") || baseMenu.querySelector(".base-row"))?.focus();
}

/** The name of the base to create, typed in the menu; a refusal shows there. */
function newBaseForm() {
  const name = el("input", { type: "text", placeholder: "nom de la nouvelle base", "aria-label": "Nom de la nouvelle base", spellcheck: "false" });
  const form = el("form", {
    class: "base-new",
    onsubmit: async (e) => {
      e.preventDefault();
      if (!name.value.trim()) return;
      baseMenu.querySelector(".error")?.remove();
      const done = await changeBase(`new base "${name.value.trim()}"`,
        (msg) => form.after(el("div", { class: "error" }, msg)));
      if (done) { closeBases(); input.focus(); }
    },
  }, el("span", { class: "mark" }, "+"), name);
  return form;
}

baseButton.addEventListener("click", () => { if (baseMenu.hidden) openBases(); else closeBases(); });
document.addEventListener("mousedown", (e) => {
  if (!baseMenu.hidden && !baseMenu.contains(e.target) && !baseButton.contains(e.target)) closeBases();
});
baseMenu.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); closeBases(); baseButton.focus(); return; }
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
  e.preventDefault();
  const rows = [...baseMenu.querySelectorAll(".base-row")];
  const i = rows.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : -1);
  rows[(i + rows.length) % rows.length]?.focus();
});

// What belongs to one base: P1 is another person in another base, so the
// results and the pins of a base are never left on the screen of the other.
const VIEW = { history: () => [], histPos: () => null, draft: () => "", last: () => null, pins: () => 0 };

/** Shows another base in this tab: puts away the conversation, the pins and
 *  the history of the current one, and brings back those of the other. */
async function showBase(name) {
  if (name === state.base) return;
  const query = baseUrl(name);
  const [meta, hist] = await Promise.all([api("/api/meta" + query), api("/api/history" + query)]);
  const old = { talk: document.createDocumentFragment(), pinned: document.createDocumentFragment(),
                text: input.value, top: scroller.scrollTop };
  for (const key of Object.keys(VIEW)) old[key] = state[key];
  old.talk.append(...transcript.childNodes);
  old.pinned.append(...pinPanel.childNodes);
  state.views[state.base] = old;
  const view = state.views[name];
  delete state.views[name];
  for (const [key, empty] of Object.entries(VIEW)) state[key] = view ? view[key] : empty();
  state.history = hist.items;
  state.histPos = null;
  setBase(meta);
  if (view) {
    transcript.append(view.talk);
    pinPanel.append(view.pinned);
    scroller.scrollTop = view.top;
  } else {
    welcome(meta);
    paintPins();
  }
  setInput(view ? view.text : "");
}

function setBase(meta) {
  state.base = meta.db;
  baseButton.textContent = meta.db;
  baseButton.title = `${meta.path} · changer de base`;
  document.title = `genealocli · ${meta.db}`;
  window.history.replaceState(null, "", baseUrl(meta.db));
  setCodes(meta.codes);
}

function welcome(meta) {
  transcript.append(el("div", { class: "welcome" },
    el("div", {}, el("span", { class: "spark" }, "✻ "), el("b", {}, "genealocli"),
      el("span", { class: "dim" }, `  v${meta.version}`)),
    el("div", {}, "base : ", meta.db),
    el("div", { class: "dim" },
      "Tapez une instruction du DSL. ", helpLink("help"), " : aide, ",
      helpLink("help example"), " : scénario complet. Cliquez un code pour l'ouvrir.")));
}

async function init() {
  try {
    // ?base=NAME: the base of this tab, kept when the page is reloaded
    const asked = new URLSearchParams(location.search).get("base");
    let meta = null;
    let missing = false;
    if (asked) {
      try { meta = await api("/api/meta" + baseUrl(asked)); }
      catch (err) { if (!err.message.startsWith("404")) throw err; missing = true; }
    }
    meta = meta || await api("/api/meta");
    state.history = (await api("/api/history" + baseUrl(meta.db))).items;
    setBase(meta);
    state.labels = meta.labels || {};
    welcome(meta);
    if (missing) {
      transcript.append(el("div", { class: "note" },
        `La base « ${asked} » n'existe pas dans ce dossier : la base « ${meta.db} » est ouverte à la place.`));
    }
    paintPins();
  } catch (err) {
    transcript.append(el("div", { class: "error" }, `Cannot reach the genealocli server: ${err.message}`));
  }
  paintInput();
  input.focus();
}

init();

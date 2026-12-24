// tree.js -- a game with variations, and the list of its moves

import { api, el, guard } from "./util.js";

// the marks of a PGN file ($1, $2, ...) that have a sign; the first six are in the menu of a move
const MARKS = { 1: ["!", "Good move"], 2: ["?", "Mistake"], 3: ["!!", "Very good move"], 4: ["??", "Blunder"],
  5: ["!?", "Interesting move"], 6: ["?!", "Doubtful move"], 7: ["\u25A1", "Only move"], 10: ["=", "Equal"], 13: ["\u221E", "Unclear"],
  14: ["+=", "White is a little better"], 15: ["=+", "Black is a little better"], 16: ["\u00B1", "White is better"],
  17: ["\u2213", "Black is better"], 18: ["+-", "White is winning"], 19: ["-+", "Black is winning"], 146: ["N", "New move"] };
const NOTES = ["nags", "comment", "before", "clk", "eval", "cmds"];      // what a node keeps of a file, as in tools/pgn.py

export class Tree {
  constructor(start) {     // start: what /api/position says about the first position
    this.start = start;
    this.root = { uci: "", san: "", kids: [], up: null, ply: 0, pos: start };
    this.at = this.root;
    this.box = null;        // the list of the moves; it is built again only when the tree changed
    this.shown = null;      // the one that list() gave last
  }

  // of(fen, moves) stands on the last move. of(tree), with a tree from /api/import, stands at
  // the start: it asks for one position only, however long the game is.
  static async of(fen, moves = []) {
    if (fen && fen.line) return new Tree(await api("position", { fen: fen.fen })).fill(fen);
    const end = await api("position", { fen, moves });
    const t = new Tree(moves.length ? await api("position", { fen: end.start }) : end);
    let n = t.root;
    moves.forEach((uci, i) => { n = t.add(n, uci, end.san[i]); });
    n.pos = end;
    t.at = n;
    return t;
  }

  add(node, uci, san) {
    let k = node.kids.find(x => x.uci === uci);
    if (!k) { k = { uci, san, kids: [], up: node, ply: node.ply + 1, pos: null }; node.kids.push(k); this.box = null; }
    return k;
  }

  fill({ comment, line }) {
    const lay = (nodes, n) => {
      for (const x of nodes) {
        const up = n;
        n = this.add(up, x.uci, x.san);
        for (const k of NOTES) {        // two variations can begin with the same move: they become one
          if (x[k] === undefined) continue;
          if (k === "nags" || k === "cmds") n[k] = [...new Set([...n[k] || [], ...x[k]])];
          else n[k] = k === "comment" && n[k] && n[k] !== x[k] ? n[k] + " " + x[k] : x[k];
        }
        for (const v of x.vars || []) lay(v, up);
        first(up);
      }
    };
    if (comment) this.root.comment = comment;
    lay(line, this.root);
    return this;
  }

  // the tree as /api/pgn takes it: api("pgn", { tree: tree.data(), headers })
  data() {
    const line = (n, first) => {        // first: the way out of n; later the first child goes on
      const out = [];
      for (let k = first; k; k = k.kids[0]) {
        const x = { uci: k.uci, san: k.san };
        for (const f of NOTES) if (k[f] && k[f].length) x[f] = k[f];
        if (k !== first || k === n.kids[0]) {
          const vars = k.up.kids.slice(1).map(o => line(k.up, o));
          if (vars.length) x.vars = vars;
        }
        out.push(x);
      }
      return out;
    };
    return { fen: this.start.start, comment: this.root.comment || "", line: line(this.root, this.root.kids[0]) };
  }

  path(node = this.at) {
    const out = [];
    for (let n = node; n.up; n = n.up) out.unshift(n);
    return out;
  }
  moves(node = this.at) { return this.path(node).map(n => n.uci); }
  main() { const out = []; for (let n = this.root; n.kids.length; n = n.kids[0]) out.push(n.kids[0]); return out; }
  end() { let n = this.at; while (n.kids.length) n = n.kids[0]; return n; }

  async position(node = this.at) {
    if (!node.pos) node.pos = await api("position", { fen: this.start.start, moves: this.moves(node) });
    return node.pos;
  }

  async play(uci) {        // a move from the current position, a new variation if it is new
    const known = this.at.kids.find(k => k.uci === uci), from = this.at;
    if (known) { this.at = known; return; }
    const pos = await api("position", { fen: this.start.start, moves: [...this.moves(), uci] });
    const n = this.add(from, uci, pos.san[pos.san.length - 1]);
    n.pos = pos;
    this.at = n;
  }

  // the move and all after it; the current move stays if it is not one of them
  remove(node) {
    if (!node.up) return;
    if (this.path().includes(node)) this.at = node.up;
    node.up.kids = node.up.kids.filter(k => k !== node);
    first(node.up);
    this.box = null;
  }

  // the move where the variation of node leaves its line, or null on the main line
  branch(node) {
    for (let n = node; n.up; n = n.up) if (n.up.kids[0] !== n) return n;
    return null;
  }
  // the variation of node takes the place of the line it leaves; all: up to the main line
  promote(node, all = false) {
    for (let b; (b = this.branch(node));) {
      b.up.kids = [b, ...b.up.kids.filter(k => k !== b)];
      first(b.up);
      this.box = null;
      if (!all) return;
    }
  }

  comment(node, text) {
    node.comment = text.trim();
    this.box = null;
  }
  // nag 1 to 6 replaces another one of these; the same again takes it away
  mark(node, nag) {
    const had = node.nags || [], rest = had.filter(x => x > 6);
    node.nags = had.includes(nag) ? rest : [nag, ...rest];
    this.box = null;
  }

  // the move number and colour of a ply: 1 is the first move of this game
  number(ply) {
    const black = this.start.turn === "b" ? 1 : 0, k = ply - 1 + black;
    return { no: this.start.number + Math.floor(k / 2), white: k % 2 === 0 };
  }

  // The list of the moves. mark(node) can give an element that is shown behind a move. With
  // onEdit the moves have a menu; onEdit() is called after it changed the tree.
  list(onClick, mark = () => null, onEdit = null) {
    const old = this.shown, held = old && old.contains(document.activeElement) ? document.activeElement : null;
    if (!this.box || this.box.edit !== !!onEdit) this.box = this.build(onEdit);
    const box = this.shown = this.box;
    Object.assign(box, { go: onClick, changed: onEdit });
    for (const n of box.nodes) {
      const m = mark(n), e = n.line;
      if (m ? !e.mark || !e.mark.isEqualNode(m) : e.mark) {
        if (e.mark) e.mark.remove();
        e.mark = m || null;
        if (m) e.append(m);
      }
    }
    const cur = this.at.line && box.nodes.includes(this.at) ? this.at.line : null;
    if (box.cur !== cur || !box.stop) {
      if (box.cur) { box.cur.classList.remove("cur"); box.cur.removeAttribute("aria-current"); }
      if (cur) { cur.classList.add("cur"); cur.setAttribute("aria-current", "true"); }
      box.cur = cur;
      stop(box, cur || (box.nodes[0] && box.nodes[0].line));
      // a new list after a change of another move: Tab and the arrows go on from that move
      const was = old && old !== box && old.stop && old.stop.node;
      if (was && old.cur && old.cur.node === this.at && box.nodes.includes(was)) stop(box, was.line);
      if (cur && box.more) cur.after(box.more); else if (box.more) box.more.remove();
    }
    // a page puts the list in again each time, and an element that was away has lost the focus
    if (held) queueMicrotask(() => {
      if (!box.isConnected || box.contains(document.activeElement)) return;
      const to = held === old.more && cur ? box.more : box.stop;
      if (to) to.focus({ preventScroll: true });
    });
    return box;
  }

  build(edit) {
    const box = el("div.moves", { role: "group", translate: false });
    box.setAttribute("aria-label", "Moves");
    Object.assign(box, { nodes: [], edit: !!edit, cur: null, stop: null, top: 0, more: null });
    const move = n => {
      n.line = el("span.mv", { role: "button", tabIndex: -1 }, n.san);
      n.line.node = n;
      for (const x of n.nags || []) {
        const [sign, text] = MARKS[x] || ["$" + x, "Mark " + x + " of the PGN standard"];
        n.line.append(el("span.nag", { title: text }, sign));
      }
      if (n.eval) n.line.title = "Score in the file: " + n.eval;
      box.nodes.push(n);
      return n.line;
    };
    const note = (n, what = "comment") => {
      const e = el("span.note", {}, n[what]);
      if (what === "comment") { e.node = n; if (edit) e.title = "Edit comment"; }
      return e;
    };
    const no = (ply, dots) => { const { no, white } = this.number(ply); return el("span.no", {}, no + (white ? "." : dots ? "..." : ".")); };
    const falls = n => { const { no, white } = this.number(n.ply); return no === 12 && !white; };

    // a variation is running text; the variations in it are lines of their own
    const variation = first => {
      const v = el("div.var");
      let number = true;
      for (let n = first; n; n = n.kids[0]) {
        if (n.before) { v.append(note(n, "before"), " "); number = true; }
        if (number || this.number(n.ply).white) v.append(no(n.ply, true), "\u00A0");
        v.append(move(n), " ");
        number = false;
        if (n.comment) { v.append(note(n), " "); number = true; }
        if (falls(n)) { v.append(el("span.drop", {}, "the rim drops"), " "); number = true; }
        if (n !== first) for (const o of n.up.kids.slice(1)) { v.append(variation(o)); number = true; }
      }
      return v;
    };

    if (this.root.comment) box.append(note(this.root));
    let row = null;         // number, White, Black; a comment or a variation ends the row
    for (let n = this.root.kids[0]; n; n = n.kids[0]) {
      const { white } = this.number(n.ply);
      if (n.before) { box.append(note(n, "before")); row = null; }
      if (white || !row) {
        row = el("div.turn", {}, no(n.ply));
        if (!white) row.append(el("span.gap", {}, "..."));
        box.append(row);
      }
      row.append(el("span.half", {}, move(n), n.clk ? el("span.clk", { title: "Clock after the move" }, n.clk.replace(/^0+:(?=\d+:)/, "").replace(/^0(?=\d:)/, "")) : null));
      if (n.comment) { box.append(note(n)); row = null; }
      for (const o of n.up.kids.slice(1)) { box.append(variation(o)); row = null; }
      if (falls(n)) { box.append(el("div.drop", {}, "the rim drops")); row = null; }
    }

    if (edit) {
      box.more = el("button.more", { type: "button", tabIndex: -1, title: "Mark, comment, delete" }, "...");
      box.more.setAttribute("aria-label", "Change this move");
    }
    box.addEventListener("click", e => {
      if (e.target === box.more) return menu(this, box, box.cur.node, box.more);
      const m = e.target.closest(".mv, .note");
      if (!m || !m.node) return;
      if (m.classList.contains("mv")) box.go(m.node);
      else if (box.changed) menu(this, box, m.node, m, true);
    });
    box.addEventListener("contextmenu", e => {
      const m = e.target.closest(".mv");
      if (!m || !box.changed) return;
      e.preventDefault();
      menu(this, box, m.node, m);
    });
    // left and right step through the game as everywhere; up and down walk through the list,
    // also into the variations, and Enter goes there
    box.addEventListener("keydown", e => {
      const m = e.target.closest(".mv");
      if (!m || e.metaKey || e.ctrlKey || e.altKey) return;
      const i = box.nodes.indexOf(m.node), to = { ArrowDown: i + 1, ArrowUp: i - 1 }[e.key];
      if (e.key === "Enter" || e.key === " ") box.go(m.node);
      else if (e.key.toLowerCase() === "m" && box.changed) menu(this, box, m.node, m);
      else if (to === undefined) return;
      else if (box.nodes[to]) { stop(box, box.nodes[to].line); box.stop.focus(); }
      e.preventDefault();
      e.stopPropagation();
    });
    box.addEventListener("scroll", () => { box.top = box.scrollTop; }, { passive: true });
    return box;
  }
}

// Only a variation has a comment before its first move. When it becomes the line, that comment
// belongs to the move before it: a PGN file cannot say it in another way.
function first(up) {
  const k = up.kids[0];
  if (!k || !k.before) return;
  up.comment = up.comment ? up.comment + " " + k.before : k.before;
  delete k.before;
}

// one move of the list can be reached with Tab
function stop(box, line) {
  if (box.stop) box.stop.tabIndex = -1;
  box.stop = line;
  if (line) line.tabIndex = 0;
  if (box.more) box.more.tabIndex = line && line === box.cur ? 0 : -1;
}

// the menu of a move: marks, comment, order of the variations, delete
function menu(tree, box, node, by, comment = false) {
  // "manual": an auto popover that opens with the right button down closes when it goes up
  const m = el("div.movemenu", { popover: "manual", role: "dialog" });
  m.setAttribute("aria-label", "Change " + (node.san || "the start"));
  const done = change => guard(async () => { close(); change(); await box.changed(); });
  const outside = e => { if (!m.contains(e.target)) close(false); };
  function close(focus = true) {
    document.removeEventListener("pointerdown", outside, true);
    m.remove();
    if (focus && box.isConnected && box.stop) box.stop.focus({ preventScroll: true });
  }
  const button = (text, change, title = "") => el("button.quiet", { type: "button", title, onclick: done(change) }, text);

  const write = () => {
    const text = el("textarea", { value: node.comment || "", rows: 3 });
    text.setAttribute("aria-label", "Comment");
    const save = done(() => tree.comment(node, text.value));
    text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); save(); } });
    m.replaceChildren(text, el("div.row", {}, el("button.main", { type: "button", onclick: save }, "Save comment"),
      el("button.quiet", { type: "button", onclick: () => close() }, "Cancel")));
    place();
    text.focus();
  };
  const place = () => {       // under the move, or over it if there is no room
    const r = by.getBoundingClientRect(), w = m.offsetWidth, h = m.offsetHeight;
    m.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
    m.style.top = (r.bottom + 4 + h < innerHeight ? r.bottom + 4 : Math.max(8, r.top - h - 4)) + "px";
  };

  const branch = tree.branch(node), marks = el("div.marks");
  for (let k = 1; k <= 6; k++) {
    const b = button(MARKS[k][0], () => tree.mark(node, k), MARKS[k][1]), on = (node.nags || []).includes(k);
    b.setAttribute("aria-label", MARKS[k][1]);
    b.setAttribute("aria-pressed", on);
    b.classList.toggle("on", on);
    marks.append(b);
  }
  let after = 0;
  for (const todo = [node]; todo.length; after++) todo.push(...todo.pop().kids);
  m.append(marks, el("button.quiet", { type: "button", onclick: write }, node.comment ? "Edit comment" : "Add comment"));
  if (branch) {
    if (tree.branch(branch.up))         // a variation in a variation: one step is not all the way
      m.append(button("Move variation up", () => tree.promote(node), "It takes the place of the line it leaves"));
    m.append(button("Make main line", () => tree.promote(node, true)));
  }
  m.append(button(`Delete from here (${after} ${after === 1 ? "move" : "moves"})`, () => tree.remove(node), "Delete this move and all moves after it"));

  m.addEventListener("keydown", e => {
    e.stopPropagation();        // the arrows would step through the game
    if (e.key === "Escape") return close();
    const all = [...m.querySelectorAll("button")], i = all.indexOf(document.activeElement);
    const way = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (i >= 0 && way) { e.preventDefault(); all[(i + way + all.length) % all.length].focus(); }
  });
  m.addEventListener("focusout", e => { if (e.relatedTarget && !m.contains(e.relatedTarget)) close(false); });
  document.addEventListener("pointerdown", outside, true);
  document.body.append(m);
  m.showPopover();
  place();
  if (comment) write(); else m.querySelector("button").focus();
}

// Scrolls the list, and never the page, when the current move is another one than before. The
// list lost its place if the page put it in again, so that comes first.
export function keepInView(box) {
  if (box.top && !box.scrollTop) box.scrollTop = box.top;
  const cur = box.querySelector(".cur");
  if (cur === box.shown) return;
  box.shown = cur;
  const c = cur && cur.getBoundingClientRect(), b = box.getBoundingClientRect();
  if (!cur) box.scrollTop = 0;
  else if (c.top < b.top + 24 || c.bottom > b.bottom - 24) box.scrollTop += (c.top + c.bottom - b.top - b.bottom) / 2;
  box.top = box.scrollTop;
}

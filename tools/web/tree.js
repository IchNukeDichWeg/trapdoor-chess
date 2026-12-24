// tree.js -- a game with variations, and the list of its moves

import { api, el } from "./util.js";

export class Tree {
  constructor(start) {     // start: what /api/position says about the first position
    this.start = start;
    this.root = { uci: "", san: "", kids: [], up: null, ply: 0, pos: start };
    this.at = this.root;
  }

  static async of(fen, moves = []) {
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
    if (!k) { k = { uci, san, kids: [], up: node, ply: node.ply + 1, pos: null }; node.kids.push(k); }
    return k;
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

  remove(node) {
    if (!node.up) return;
    node.up.kids = node.up.kids.filter(k => k !== node);
    this.at = node.up;
  }

  // the move number and colour of a ply: 1 is the first move of this game
  number(ply) {
    const black = this.start.turn === "b" ? 1 : 0, k = ply - 1 + black;
    return { no: this.start.number + Math.floor(k / 2), white: k % 2 === 0 };
  }

  list(onClick, mark = () => null) {
    const box = el("div.moves");
    const move = (n, first) => {
      const { no, white } = this.number(n.ply), out = [];
      if (white || first) out.push(el("span.no", {}, no + (white ? "." : "...")), "\u00A0");
      out.push(el("span.mv" + (n === this.at ? ".cur" : ""), { onclick: () => onClick(n) }, n.san, mark(n)), " ");
      if (no === 12 && !white) out.push(el("span.drop", {}, "the floor drops"));
      return out;
    };
    const line = (node, into, first) => {      // node's main child and its brothers, then on
      for (let n = node; n.kids.length;) {
        const [k, ...others] = n.kids;
        into.append(...move(k, first));
        first = false;
        for (const o of others) {
          const v = el("span.var");
          v.append(...move(o, true));
          line(o, v, false);
          into.append(v);
          first = true;
        }
        n = k;
      }
    };
    line(this.root, box, true);
    return box;
  }
}

export function keepInView(box) {
  const c = box.querySelector(".cur");
  if (c) box.scrollTop = c.offsetTop - box.offsetTop - box.clientHeight / 2;
}

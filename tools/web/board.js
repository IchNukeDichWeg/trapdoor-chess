// board.js -- the board: shows a position, lets the user move or place pieces

import { $, el } from "./util.js";

const GLYPH = { k: "\u265A", q: "\u265B", r: "\u265C", b: "\u265D", n: "\u265E", p: "\u265F" };
const FILES = "abcdefgh";
const name = s => FILES[s % 8] + (Math.floor(s / 8) + 1);
const isRim = s => s % 8 === 0 || s % 8 === 7 || s < 8 || s >= 56;
const inPlace = u => u.slice(0, 2) === u.slice(2, 4);

export const pieceEl = p => el("span.pc." + (p === p.toUpperCase() ? "W" : "B"), {}, GLYPH[p.toLowerCase()] + "\uFE0E");

const S = { pos: null, flipped: false, movable: false, onMove: null, last: "", arrows: [], edit: null };
let sel = null, drag = null;
// a pawn left on the new last rank promotes where it stands, and the new piece moves: one
// move, "b2b2q" + "b2e2". prom holds the first part while the second is open
let prom = null;

export function show(change) {
  // the pages send the same position again and again while a clock runs: that must not take a
  // piece out of the user's hand
  const key = P => P && P.board.map(p => p || "-").join("") + P.turn + P.countdown;
  if ("pos" in change && (key(change.pos) !== key(S.pos) || S.movable !== change.movable)) { sel = prom = null; closePick(); if (drag) { drag.el.remove(); drag = null; } }
  Object.assign(S, change);
  render();
}
export const flipped = () => S.flipped;

const mine = () => !S.edit && S.movable && S.pos && !S.pos.result;
function legalNow() {
  return prom ? S.pos.legal.filter(u => inPlace(u) && u.slice(0, 5) === prom).map(u => u.slice(5)) : S.pos.legal.filter(u => !inPlace(u));
}
const targets = from => mine() ? legalNow().filter(u => u.slice(0, 2) === from).map(u => u.slice(2, 4)) : [];

function render() {
  const P = S.pos;
  if (!P) return;
  const rim = P.dropped ? 0 : (0.10 + 0.30 * (1 - (P.countdown - 1) / 23)).toFixed(2);
  const lm = S.last ? (inPlace(S.last) ? S.last.slice(5) : S.last) : "";
  const last = lm ? [lm.slice(0, 2), lm.slice(2, 4)] : [], tg = sel ? targets(sel) : [];
  const squares = [];
  for (let row = 0; row < 8; row++) for (let col = 0; col < 8; col++) {
    const rank = S.flipped ? row : 7 - row, file = S.flipped ? 7 - col : col, s = rank * 8 + file, n = name(s);
    const d = el("div.sq." + ((rank + file) % 2 ? "l" : "d"));
    d.dataset.sq = n;
    if (isRim(s)) d.classList.add(P.dropped ? "void" : "rim");
    d.style.setProperty("--rim", rim);
    d.classList.toggle("last", last.includes(n));
    d.classList.toggle("sel", sel === n);
    d.classList.toggle("check", P.check === n);
    if (col === 0) d.append(el("span.coord.r", {}, String(rank + 1)));
    if (row === 7) d.append(el("span.coord.f", {}, FILES[file]));
    const p = prom && prom.slice(0, 2) === n ? (P.turn === "w" ? prom[4].toUpperCase() : prom[4]) : P.board[s];
    if (p) {
      const e = pieceEl(p);
      if (S.edit || (mine() && canTouch(n))) e.classList.add("can");
      if (drag && drag.moved && drag.from === n) e.classList.add("ghost");
      d.append(e);
    }
    if (tg.includes(n)) d.append(el(p ? "span.ring" : "span.dot"));
    squares.push(d);
  }
  $("board").replaceChildren(...squares);
  drawArrows();
}

function drawArrows() {
  const at = n => {
    const f = FILES.indexOf(n[0]), r = Number(n[1]) - 1;
    return S.flipped ? [7.5 - f, r + 0.5] : [f + 0.5, 7.5 - r];
  };
  const NS = "http://www.w3.org/2000/svg";
  $("arrows").replaceChildren(...S.arrows.map(({ uci, strength }) => {
    const u = inPlace(uci) ? uci.slice(5) : uci, [x1, y1] = at(u.slice(0, 2)), [x2, y2] = at(u.slice(2, 4));
    const len = Math.hypot(x2 - x1, y2 - y1), dx = (x2 - x1) / len, dy = (y2 - y1) / len;
    const w = 0.08, head = 0.34, bx = x2 - dx * head, by = y2 - dy * head, p = document.createElementNS(NS, "path");
    const pt = (x, y, k) => `${(x - dy * k).toFixed(3)} ${(y + dx * k).toFixed(3)}`;
    p.setAttribute("d", `M${pt(x1, y1, w)}L${pt(bx, by, w)}L${pt(bx, by, w * 2.6)}L${x2} ${y2}L${pt(bx, by, -w * 2.6)}L${pt(bx, by, -w)}L${pt(x1, y1, -w)}Z`);
    p.setAttribute("fill", "#2f7d4f");
    p.setAttribute("opacity", strength);
    return p;
  }));
}

const canTouch = n => mine() && legalNow().some(u => u.slice(0, 2) === n);

function send(uci) { sel = prom = null; render(); S.onMove(uci); }

function tryMove(from, to) {
  const opts = targets(from).includes(to) ? legalNow().filter(u => u.slice(0, 4) === from + to) : [];
  const before = prom || "";
  if (!opts.length) return false;
  if (opts.length === 1) send(before + opts[0]);
  else pickPiece(opts, u => send(before + u));
  return true;
}

function pickPiece(opts, done) {
  $("pick").firstElementChild.replaceChildren(...opts.map(u =>
    el("button", { onclick: () => { closePick(); done(u); }, title: { q: "Queen", r: "Rook", b: "Bishop", n: "Knight" }[u[4]] },
      pieceEl(S.pos.turn === "w" ? u[4].toUpperCase() : u[4]))));
  $("pick").classList.add("on");
}
function closePick() { $("pick").classList.remove("on"); }

function promoteInPlace(n) {
  if (!mine()) return false;
  const opts = [...new Set(S.pos.legal.filter(u => inPlace(u) && u.slice(0, 2) === n).map(u => u.slice(0, 5)))];
  if (!opts.length) return false;
  sel = null;
  pickPiece(opts, u => { prom = u; sel = n; render(); });
  return true;
}

$("board").addEventListener("pointerdown", e => {
  const sq = e.target.closest(".sq");
  if (!sq || e.button > 0) return;
  const n = sq.dataset.sq;
  if (S.edit) { if (S.edit.down(n) === "drag") begin(e, sq, n); return; }
  if (sel && sel !== n && tryMove(sel, n)) return;
  if (canTouch(n)) { sel = n; begin(e, sq, n); render(); }
  else if (prom || !promoteInPlace(n)) { sel = prom = null; render(); }
});
function begin(e, sq, from) {
  const pc = sq.querySelector(".pc");
  if (!pc) return;
  drag = { from, el: pc.cloneNode(true), moved: false, x: e.clientX, y: e.clientY };
  drag.el.classList.add("drag");
}
window.addEventListener("pointermove", e => {
  if (!drag) return;
  if (!drag.moved) {
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 4) return;
    drag.moved = true;
    document.body.append(drag.el);
    render();
  }
  drag.el.style.left = e.clientX + "px";
  drag.el.style.top = e.clientY + "px";
});
window.addEventListener("pointerup", e => {
  if (!drag) return;
  const d = drag;
  drag = null;
  d.el.remove();
  const t = document.elementFromPoint(e.clientX, e.clientY), sq = d.moved && t && t.closest("#board .sq");
  if (S.edit) { if (d.moved) S.edit.drop(d.from, sq ? sq.dataset.sq : null); return; }
  if (sq && sq.dataset.sq !== d.from && tryMove(d.from, sq.dataset.sq)) return;
  render();
});
window.addEventListener("pointercancel", () => { if (drag) { drag.el.remove(); drag = null; sel = null; render(); } });
const cancelPick = () => { closePick(); sel = prom = null; render(); };
$("pick").addEventListener("click", e => { if (e.target === $("pick")) cancelPick(); });
window.addEventListener("keydown", e => { if (e.key === "Escape" && $("pick").classList.contains("on")) cancelPick(); });

export function showDoor(pos) {
  const d = $("door"), n = pos.countdown;
  d.classList.toggle("soon", !pos.dropped && n <= 4);
  d.firstElementChild.textContent = pos.dropped ? "The floor has dropped: b2 to g7 is left"
    : n === 1 ? "The floor drops after this move" : `The floor drops in ${n} plies`;
  d.querySelector(".meter div").style.width = (pos.dropped ? 100 : 100 * (24 - n) / 24) + "%";
}

export function showChance(x) {   // White's expected score, or null for no bar
  const b = $("evalbar");
  b.classList.toggle("off", x === null);
  b.classList.toggle("flip", S.flipped);
  if (x !== null) b.firstElementChild.style.height = 100 * x + "%";
}

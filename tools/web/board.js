// board.js -- the board: shows a position, lets the user move or place pieces and draw on it

import { $, el } from "./util.js";
import { pieceEl } from "./pieces.js";
import { prefs } from "./prefs.js";
export { pieceEl };

const FILES = "abcdefgh";
const NAMES = { k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn" };
const name = s => FILES[s % 8] + (Math.floor(s / 8) + 1);
export const index = n => FILES.indexOf(n[0]) + 8 * (Number(n[1]) - 1);
const isRim = s => s % 8 === 0 || s % 8 === 7 || s < 8 || s >= 56;
const inPlace = u => u.slice(0, 2) === u.slice(2, 4);
const isWhite = p => p === p.toUpperCase();
const word = p => (isWhite(p) ? "white " : "black ") + NAMES[p.toLowerCase()];
const asSide = (p, white) => white ? p.toUpperCase() : p.toLowerCase();

const S = { pos: null, flipped: false, movable: false, onMove: null, last: "", arrows: [], edit: null };
let board = [], key = "";          // the pieces of S.pos (a copy: the editor changes its array), and what it is known by
let sel = null, drag = null;       // the square of the piece that is picked up, and the piece in the hand
// a pawn left on the new last rank promotes where it stands, and the new piece moves: one
// move, "b2b2q" + "b2e2". prom holds the first part while the second is open
let prom = null;
// a move that the page has not answered yet: the board shows it at once
let pending = null;

const box = $("board"), frame = box.parentElement, pick = $("pick");
const NS = "http://www.w3.org/2000/svg";
const ink = document.createElementNS(NS, "svg");           // what the user draws, above the pieces
ink.id = "ink";
ink.setAttribute("viewBox", "0 0 8 8");
for (const s of [ink, $("arrows")]) s.setAttribute("aria-hidden", "true");
const voice = el("div.unseen", { role: "status" });
frame.append(ink, pick, voice);                            // the picker opens on the board, not over the page

export function show(change) {
  if ("pos" in change && change.pos) {
    // the pages send the same position again and again while a clock runs: that must not take a
    // piece out of the user's hand
    const P = change.pos, now = P.board.map(p => p || "-").join("") + P.turn + P.countdown + !!P.dropped;
    const other = now !== key, before = board, first = !key;
    if (other || !!S.movable !== !!change.movable || !S.edit !== !change.edit) letGo();
    Object.assign(S, change);
    if (other) {
      key = now;
      board = [...P.board];
      pending = null;
      shapes = [];
      stroke = null;
      drawInk();
      if (!first && !S.edit) say(before);
    }
  } else {
    if ("flipped" in change && change.flipped !== S.flipped) letGo();
    Object.assign(S, change);
  }
  render();
}
export const flipped = () => S.flipped;

function letGo() {
  sel = prom = null;
  closePick();
  if (drag) { drag.el.remove(); drag = null; }
}
const cancel = () => { letGo(); render(); };

// the moves -----------------------------------------------------------------------------------

const mine = () => !!(!S.edit && S.movable && S.pos && !S.pos.result && !pending);
function legalNow() {
  return prom ? S.pos.legal.filter(u => inPlace(u) && u.slice(0, 5) === prom).map(u => u.slice(5)) : S.pos.legal.filter(u => !inPlace(u));
}
const canTouch = n => mine() && legalNow().some(u => u.slice(0, 2) === n);
const canPromote = n => mine() && !prom && S.pos.legal.some(u => inPlace(u) && u.slice(0, 2) === n);

// the moves that bring the piece on `from` to `to`; the king on its own rook is castling
function options(from, to) {
  if (!mine()) return [];
  const own = legalNow().filter(u => u.slice(0, 2) === from), there = own.filter(u => u.slice(2, 4) === to);
  const k = board[index(from)], r = board[index(to)];
  if (there.length || !k || !r || k.toLowerCase() !== "k" || r !== asSide("r", isWhite(k)) || from[1] !== to[1]) return there;
  const way = to > from ? 2 : -2;
  return own.filter(u => FILES.indexOf(u[2]) - FILES.indexOf(from[0]) === way);
}

// the board after a legal move, without the drop
export function after(b, uci) {
  b = [...b];
  if (inPlace(uci)) {
    const s = index(uci);
    if (b[s]) b[s] = asSide(uci[4], isWhite(b[s]));
    uci = uci.slice(5);
  }
  const from = index(uci), to = index(uci.slice(2)), p = b[from], kind = p && p.toLowerCase();
  if (!p) return b;
  if (kind === "p" && from % 8 !== to % 8 && !b[to]) b[from - from % 8 + to % 8] = null;       // en passant
  if (kind === "k" && Math.abs(from - to) === 2) {
    const corner = to > from ? from - from % 8 + 7 : from - from % 8;
    b[(from + to) / 2] = b[corner];
    b[corner] = null;
  }
  b[to] = uci[4] ? asSide(uci[4], isWhite(p)) : p;
  b[from] = null;
  return b;
}

function send(uci, still) {
  const now = pending = { uci, board: after(board, uci) };
  sel = prom = null;
  render(still);
  // the page shows the new position before this ends; if it did not, the move was refused
  Promise.resolve(S.onMove(uci)).catch(() => {}).then(() => { if (pending === now) { pending = null; render(); } });
}

function tryMove(from, to, dragged) {
  const opts = options(from, to), before = prom || "", still = dragged ? from : null;
  if (!opts.length) return false;
  if (opts.length === 1) send(before + opts[0], still);
  else openPick(opts, to, u => send(before + u, still));
  return true;
}

function promoteInPlace(n) {
  if (!canPromote(n)) return false;
  const opts = [...new Set(S.pos.legal.filter(u => inPlace(u) && u.slice(0, 2) === n).map(u => u.slice(0, 5)))];
  sel = null;
  openPick(opts, n, u => { prom = u; sel = n; render(); });
  return true;
}

// the picker: a column that starts on the promotion square and goes to the middle of the board
let choose = null, back = null;
function openPick(opts, at, done) {
  const { row, col } = place(index(at)), up = row > 3, list = pick.firstElementChild;
  opts = [..."qrbn"].map(k => opts.find(u => u[4] === k)).filter(Boolean);
  let pressed = false;           // the end of the tap that opened the picker is no choice
  choose = u => { closePick(); done(u); };
  list.replaceChildren(...opts.map(u => {
    const what = NAMES[u[4]];
    const b = el("button", { type: "button", title: `${what[0].toUpperCase() + what.slice(1)} (${what === "knight" ? "N" : u[4].toUpperCase()})`,
      onpointerdown: () => { pressed = true; }, onclick: e => { if (pressed || !e.detail) choose(u); } }, pieceEl(asSide(u[4], S.pos.turn === "w")));
    b.setAttribute("aria-label", what);
    b.dataset.piece = u[4];
    return b;
  }));
  list.setAttribute("role", "dialog");
  list.setAttribute("aria-label", "Promote to");
  list.style.left = 12.5 * col + "%";
  list.style.top = 12.5 * (up ? row - opts.length + 1 : row) + "%";
  list.style.flexDirection = up ? "column-reverse" : "column";
  list.style.height = 12.5 * opts.length + "%";
  pick.classList.add("on");
  back = document.activeElement;
  list.firstElementChild.focus({ preventScroll: true });
}
function closePick() {
  if (!choose) return;
  choose = null;
  pick.classList.remove("on");
  if (back && back !== document.body) back.focus({ preventScroll: true });
}
pick.addEventListener("pointerdown", e => { if (e.target === pick) cancel(); });
window.addEventListener("keydown", e => {
  // Escape lets a piece go also when the mouse picked it up and the board has no focus
  if (!choose && e.key === "Escape" && (sel || prom) && !document.querySelector("dialog[open], [popover]")) { cancel(); return; }
  if (!choose || e.metaKey || e.ctrlKey || e.altKey || e.target.closest("input, textarea, select")) return;
  const all = [...pick.querySelectorAll("button")], b = all.find(x => x.dataset.piece === e.key.toLowerCase());
  const way = { ArrowDown: 1, ArrowUp: -1, Tab: e.shiftKey ? -1 : 1 }[e.key];
  if (b) b.click();
  else if (e.key === "Escape") cancel();
  else if (way) {
    const up = e.key !== "Tab" && pick.firstElementChild.style.flexDirection === "column-reverse";
    all[(all.indexOf(document.activeElement) + (up ? -way : way) + all.length) % all.length].focus();
  } else return;
  e.preventDefault();
  e.stopPropagation();
}, true);

// drawing the position ------------------------------------------------------------------------
// The 64 squares stay; only what changed is touched. `drawn` is what the page shows now.

const squares = Array.from({ length: 64 }, (_, s) => {
  const e = el("div.sq", { id: "sq-" + name(s), role: "gridcell" });
  e.dataset.sq = name(s);
  return { el: e, look: "", piece: "", mark: "", label: "" };
});
const drawn = { board: null, dropped: false, flipped: null, rim: "", box: "", arrows: "" };
let keys = false, cur = null;          // the board has the keyboard, and the square it is on
let fall = null, changed = 0, lastUci = "";      // changed: when a piece last moved

const place = s => {
  const file = s % 8, rank = Math.floor(s / 8);
  return S.flipped ? { row: rank, col: 7 - file } : { row: 7 - rank, col: file };
};

function layOut() {
  const rows = Array.from({ length: 8 }, () => el("div", { role: "row" }));
  for (const q of squares) q.el.querySelectorAll(".coord").forEach(c => c.remove());
  for (let row = 0; row < 8; row++) for (let col = 0; col < 8; col++) {
    const s = S.flipped ? row * 8 + 7 - col : (7 - row) * 8 + col, e = squares[s].el;
    if (row === 7) e.prepend(el("span.coord.f", { ariaHidden: "true" }, name(s)[0]));
    if (col === 0) e.prepend(el("span.coord.r", { ariaHidden: "true" }, name(s)[1]));
    rows[row].append(e);
  }
  box.replaceChildren(...rows);
  drawn.flipped = S.flipped;
}

// still: the square a piece was dragged from; it is in its place already and does not glide
function render(still = null) {
  const P = S.pos;
  if (!P) return;
  if (drawn.flipped !== S.flipped) { layOut(); endFall(); }
  const now = pending ? pending.board : prom ? after(board, prom) : board;
  const uci = pending ? pending.uci : S.last || "", lm = inPlace(uci) ? uci.slice(5) : uci;
  const last = [lm.slice(0, 2), lm.slice(2, 4)], free = mine();
  const legal = free ? legalNow() : [], from = new Set(legal.map(u => u.slice(0, 2)));
  const to = new Set(sel ? legal.filter(u => u.slice(0, 2) === sel).map(u => u.slice(2, 4)) : []);
  const over = drag && drag.moved ? drag.over : null;
  const old = drawn.board, moved = !old || now.some((p, s) => (p || null) !== (old[s] || null));
  const drops = P.dropped && !drawn.dropped && old && !S.edit;
  const pairs = old && (moved || drops) ? glides(old, now, uci, drops) : null;
  if (drops && pairs && lively()) startFall(S.last ? after(old, S.last) : old);
  if (!P.dropped) endFall();

  const rim = P.dropped ? "0" : (0.10 + 0.30 * (1 - (P.countdown - 1) / 23)).toFixed(2);
  if (rim !== drawn.rim) box.style.setProperty("--rim", drawn.rim = rim);
  const cls = "board" + (prefs.coords ? "" : " bare") + (S.edit || S.onMove ? "" : " view");
  if (cls !== drawn.box) box.className = drawn.box = cls;

  for (let s = 0; s < 64; s++) {
    const q = squares[s], n = name(s), p = now[s] || null;
    const look = "sq " + ((s + Math.floor(s / 8)) % 2 ? "l" : "d") + (isRim(s) ? P.dropped ? " void" : " rim" : "")
      + (last.includes(n) ? " last" : "") + (sel === n ? " sel" : "") + (P.check === n && !pending ? " check" : "")
      + (S.edit ? p ? " can" : "" : from.has(n) ? " can" : to.has(n) || (free && canPromote(n)) ? " go" : "")
      + (drag && drag.moved && drag.from === n ? " left" : "")
      + (over === n && over !== drag.from && (S.edit || options(drag.from, n).length) ? " over" : "")
      + (keys && cur === n ? " cur" : "");
    if (look !== q.look) q.el.className = q.look = look;
    const piece = p ? prefs.pieces + p : "";
    if (piece !== q.piece) {
      if (q.pc) q.pc.remove();
      q.pc = p ? pieceEl(p) : null;
      if (p) q.el.append(q.pc);
      q.piece = piece;
    }
    const mark = prefs.dots && to.has(n) ? p ? "ring" : "dot" : "";
    if (mark !== q.mark) {
      if (q.dot) q.dot.remove();
      q.dot = mark ? el("span." + mark) : null;
      if (mark) q.el.append(q.dot);
      q.mark = mark;
    }
    const label = `${n}, ${p ? word(p) : P.dropped && isRim(s) ? "fallen" : "empty"}`
      + (sel === n ? ", picked up" : to.has(n) ? ", possible move" : P.check === n && !pending ? ", in check" : "");
    if (label !== q.label) q.el.setAttribute("aria-label", q.label = label);
  }
  drawn.board = now;
  drawn.dropped = !!P.dropped;
  lastUci = uci;
  if (moved) {
    const t = performance.now(), quick = t - changed < 100 && !pending;     // a held arrow key: no glide could end
    changed = t;
    if (pairs && !quick && lively()) glide(pairs.filter(([a]) => name(a) !== still));
  }
  drawArrows(now);
}

// motion --------------------------------------------------------------------------------------

const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
const lively = () => prefs.animate && !calm.matches && !S.edit;

// which piece went where, [[from, to], ...]; null if this is another position and not a few moves
function glides(old, now, uci, drops) {
  const gone = [], came = [], pairs = [];
  for (let s = 0; s < 64; s++) {
    if ((old[s] || null) === (now[s] || null)) continue;
    if (old[s]) gone.push(s);
    if (now[s]) came.push(s);
  }
  if (came.length > 4 || (!drops && gone.length > 8)) return null;
  const pair = (a, b) => {
    if (!gone.includes(a) || !came.includes(b)) return;
    pairs.push([a, b]);
    gone.splice(gone.indexOf(a), 1);
    came.splice(came.indexOf(b), 1);
  };
  // the move itself and the one taken back first: with a promotion the piece changes on the way
  for (const [u, turned] of [[uci, false], [lastUci, true]]) {
    if (!u) continue;
    const m = inPlace(u) ? u.slice(5) : u, a = index(turned ? m.slice(2) : m), b = index(turned ? m : m.slice(2));
    if (old[a] && now[b] && isWhite(old[a]) === isWhite(now[b])) pair(a, b);
  }
  const far = (a, b) => Math.hypot(a % 8 - b % 8, (a >> 3) - (b >> 3));
  for (const b of [...came]) {
    const a = gone.filter(s => old[s] === now[b]).sort((x, y) => far(x, b) - far(y, b))[0];
    if (a !== undefined) pair(a, b);
  }
  return pairs;
}

function glide(pairs) {
  if (!pairs.length) return;
  const size = box.clientWidth / 8;
  for (const [a, b] of pairs) {
    const x = place(a), y = place(b), pc = squares[b].pc;
    pc.animate([{ transform: `translate(${(x.col - y.col) * size}px, ${(x.row - y.row) * size}px)`, zIndex: 4 },
      { transform: "none", zIndex: 4 }], { duration: 150, easing: "ease-out" });
  }
}

// the rim falls: pictures of its squares go down over the real ones, which are gone already
function startFall(b) {
  endFall();
  const tiles = squares.map((q, s) => {
    if (!isRim(s)) return null;
    const { row, col } = place(s), t = el("div.sq.rim." + ((s + (s >> 3)) % 2 ? "l" : "d"), {}, b[s] && pieceEl(b[s]));
    t.style.gridArea = `${row + 1} / ${col + 1}`;
    return t;
  }).filter(Boolean);
  const layer = fall = el("div.fall", { ariaHidden: "true" }, tiles);
  layer.style.setProperty("--rim", ".4");
  frame.append(layer);
  tiles.forEach((t, i) => t.animate([{ transform: "none", opacity: 1 }, { transform: "scale(.5)", opacity: 0 }],
    { duration: 380, delay: i * 5 % 7 * 20, easing: "ease-in", fill: "both" }));
  setTimeout(() => { if (fall === layer) endFall(); }, 520);
}
function endFall() { if (fall) { fall.remove(); fall = null; } }

// the last move for a screen reader; before: the pieces of the position shown until now
function say(before) {
  const P = S.pos;
  if (!S.last) { voice.textContent = P.result ? P.termination : ""; return; }
  const u = inPlace(S.last) ? S.last.slice(5) : S.last, from = index(u), to = index(u.slice(2));
  const p = before[from] || board[to], hit = before[from] && before[to], queen = (inPlace(S.last) ? S.last : u)[4];
  voice.textContent = (p ? word(p)[0].toUpperCase() + word(p).slice(1) + " " : "") + `${u.slice(0, 2)} to ${u.slice(2, 4)}`
    + (hit && p && isWhite(hit) !== isWhite(p) ? `, takes ${NAMES[hit.toLowerCase()]}` : "") + (queen ? `, promotes to ${NAMES[queen]}` : "")
    + (P.check ? ", check" : "") + (P.dropped && !drawn.dropped ? ". The rim has dropped" : "") + (P.result ? `. ${P.termination}` : "");
}

// arrows --------------------------------------------------------------------------------------

function svg(tag, at) {
  const e = document.createElementNS(NS, tag);
  for (const k in at) e.setAttribute(k, at[k]);
  return e;
}
const middle = n => { const { row, col } = place(index(n)); return [col + 0.5, row + 0.5]; };
const fix = x => x.toFixed(3);

// the engine's arrows lie under the pieces, go from edge to edge and get wider to the tip
function drawArrows(now) {
  const list = prefs.arrows ? (S.arrows || []).filter(a => a.uci) : [];
  const ends = list.map(({ uci, strength }) => {
    const u = inPlace(uci) ? uci.slice(5) : uci;
    return { a: u.slice(0, 2), b: u.slice(2, 4), hit: !!now[index(u.slice(2, 4))], strength };
  });
  const same = JSON.stringify([S.flipped, ends]);
  if (same === drawn.arrows) return;
  drawn.arrows = same;
  $("arrows").replaceChildren(...ends.reverse().map(({ a, b, hit, strength }) => {      // the best one is on top
    const [x1, y1] = middle(a), [x2, y2] = middle(b), len = Math.hypot(x2 - x1, y2 - y1), dx = (x2 - x1) / len, dy = (y2 - y1) / len;
    const w = 0.035 + 0.055 * strength, head = 0.18 + 0.17 * strength;
    const start = len < 1.2 ? 0.3 : 0.4, end = len - (hit ? len < 1.2 ? 0.28 : 0.38 : 0.1);
    const pt = (d, k) => `${fix(x1 + dx * d - dy * k)} ${fix(y1 + dy * d + dx * k)}`;
    return svg("path", { opacity: fix(0.4 + 0.6 * strength),
      d: `M${pt(start, w * 0.5)}L${pt(end - head, w)}L${pt(end - head, w * 2.7)}L${pt(end, 0)}L${pt(end - head, -w * 2.7)}L${pt(end - head, -w)}L${pt(start, -w * 0.5)}Z` });
  }));
}

// what the user draws with the right button: {a, b, colour}; a circle has a === b
let shapes = [], stroke = null;

function shape({ a, b, colour }, open) {
  const g = svg("g", { class: colour + (open ? " open" : "") }), [x1, y1] = middle(a), [x2, y2] = middle(b);
  if (a === b) { g.append(svg("circle", { cx: x1, cy: y1, r: 0.455 })); return g; }
  // a knight's arrow goes the long way first and then to the side
  const dx = x2 - x1, dy = y2 - y1, bent = Math.abs(dx * dy) === 2;
  const [cx, cy] = !bent ? [x1, y1] : Math.abs(dx) > Math.abs(dy) ? [x2, y1] : [x1, y2];
  const unit = (x, y) => { const l = Math.hypot(x, y); return [x / l, y / l]; };
  const [ox, oy] = bent ? unit(cx - x1, cy - y1) : unit(dx, dy), [ux, uy] = unit(x2 - cx, y2 - cy);
  const tip = [x2 - ux * 0.06, y2 - uy * 0.06], neck = [tip[0] - ux * 0.4, tip[1] - uy * 0.4];
  const pts = [[x1 + ox * 0.36, y1 + oy * 0.36], ...(bent ? [[cx, cy]] : []), [neck[0] + ux * 0.02, neck[1] + uy * 0.02]];
  g.append(svg("polyline", { points: pts.map(p => p.map(fix).join()).join(" ") }),
    svg("polygon", { points: [[neck[0] - uy * 0.25, neck[1] + ux * 0.25], tip, [neck[0] + uy * 0.25, neck[1] - ux * 0.25]].map(p => p.map(fix).join()).join(" ") }));
  return g;
}
function drawInk() {
  ink.replaceChildren(...shapes.map(s => shape(s)), ...(stroke && stroke.b ? [shape(stroke, true)] : []));
}
function endStroke() {
  const { a, b, colour, only } = stroke;
  stroke = null;
  if (b && !(only && a === b)) {
    const old = shapes.find(s => s.a === a && s.b === b);
    shapes = shapes.filter(s => s !== old);
    if (!old || old.colour !== colour) shapes.push({ a, b, colour });
  }
  drawInk();
}

// mouse and touch -----------------------------------------------------------------------------

function squareAt(x, y) {
  const r = box.getBoundingClientRect(), col = Math.floor(8 * (x - r.left) / r.width), row = Math.floor(8 * (y - r.top) / r.height);
  if (col < 0 || col > 7 || row < 0 || row > 7) return null;
  return name(S.flipped ? row * 8 + 7 - col : (7 - row) * 8 + col);
}
// a finger is not exact: beside a piece that can move means that piece
function nearby(x, y) {
  const r = box.getBoundingClientRect(), size = r.width / 8;
  const far = s => { const { row, col } = place(s); return Math.hypot((x - r.left) / size - col - 0.5, (y - r.top) / size - row - 0.5); };
  const s = squares.map((_, i) => i).filter(i => canTouch(name(i))).sort((a, b) => far(a) - far(b))[0];
  return s !== undefined && far(s) < 0.75 ? name(s) : null;
}

function begin(e, from) {
  const p = drawn.board[index(from)], again = sel === from;
  if (!p) return;
  drag = { from, id: e.pointerId, el: pieceEl(p), touch: e.pointerType === "touch", again, moved: false, over: from, x: e.clientX, y: e.clientY };
  drag.el.classList.add("drag");
  if (drag.touch) drag.el.classList.add("touch");
}

box.addEventListener("pointerdown", e => {
  let n = squareAt(e.clientX, e.clientY);
  if (!n || !S.pos || !e.isPrimary) return;
  if (e.button === 2 || (e.button === 0 && e.ctrlKey)) {          // Ctrl-click is the right click of a Mac
    const held = !!(sel || prom);
    if (held) cancel();
    const colour = e.shiftKey ? e.altKey ? "yellow" : "red" : e.altKey ? "blue" : "green";
    stroke = { a: n, b: held ? null : n, colour, id: e.pointerId, only: held };       // only: this click took back a selection
    drawInk();
    return;
  }
  if (e.button) return;
  if (shapes.length) { shapes = []; drawInk(); }
  if (S.edit) { if (S.edit.down(n) === "drag") begin(e, n); return; }
  if (sel && sel !== n && tryMove(sel, n)) return;
  if (e.pointerType === "touch" && !sel && !canTouch(n) && !canPromote(n) && !board[index(n)]) n = nearby(e.clientX, e.clientY) || n;
  if (canTouch(n)) { begin(e, n); sel = n; render(); }
  else if (prom || !promoteInPlace(n)) cancel();
});

window.addEventListener("pointermove", e => {
  if (stroke && e.pointerId === stroke.id) {
    // a second button while one is down is a move, not a pointerdown
    if ((e.buttons & 3) === 3) { stroke = null; drawInk(); return; }
    const n = squareAt(e.clientX, e.clientY), b = stroke.only && n === stroke.a ? null : n;
    if (b !== stroke.b) { stroke.b = b; drawInk(); }
    return;
  }
  if (!drag || e.pointerId !== drag.id) return;
  if (e.buttons & 2) { cancel(); return; }
  if (!drag.moved) {
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < (drag.touch ? 8 : 4)) return;
    drag.moved = true;
    drag.over = null;
    document.body.append(drag.el);
  }
  drag.el.style.left = e.clientX + "px";
  drag.el.style.top = e.clientY + "px";
  const n = squareAt(e.clientX, e.clientY);
  if (n !== drag.over || !squares[index(drag.from)].look.includes(" left")) { drag.over = n; render(); }
});

window.addEventListener("pointerup", e => {
  if (stroke && e.pointerId === stroke.id) { endStroke(); return; }
  if (!drag || e.pointerId !== drag.id) return;
  const d = drag, n = d.moved ? squareAt(e.clientX, e.clientY) : d.from;
  drag = null;
  d.el.remove();
  if (S.edit) { if (d.moved) S.edit.drop(d.from, n); render(); return; }
  if (n && n !== d.from && tryMove(d.from, n, true)) return;
  if (!n || (d.again && !d.moved)) sel = prom = null;        // beside the board, or a second click on it
  render();
});
window.addEventListener("pointercancel", e => {
  if (stroke && e.pointerId === stroke.id) { stroke = null; drawInk(); }
  if (drag && e.pointerId === drag.id) cancel();
});
frame.addEventListener("contextmenu", e => e.preventDefault());
// a click does not give the board the keyboard: the arrow keys go on stepping through the game,
// also after a click into a text field
box.addEventListener("mousedown", e => {
  e.preventDefault();
  if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
});

// keyboard: only after Tab has brought the user here -------------------------------------------

box.tabIndex = 0;
box.setAttribute("role", "grid");
box.setAttribute("aria-label", "Chess board. The arrow keys choose a square, Enter picks up a piece and puts it down, Escape lets it go.");
function goTo(n) {
  cur = n;
  box.setAttribute("aria-activedescendant", "sq-" + n);
  render();
}
box.addEventListener("focus", () => {
  keys = true;
  const u = S.last ? (inPlace(S.last) ? S.last.slice(5) : S.last).slice(2, 4) : "";
  goTo(cur || u || (S.flipped ? "e7" : "e2"));
});
box.addEventListener("blur", () => { keys = false; render(); });
box.addEventListener("keydown", e => {
  if (!S.pos || e.metaKey || e.ctrlKey || e.altKey || choose) return;
  const step = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[e.key];
  if (step) {
    const { row, col } = place(index(cur)), r = Math.min(7, Math.max(0, row + step[0])), c = Math.min(7, Math.max(0, col + step[1]));
    goTo(name(S.flipped ? r * 8 + 7 - c : (7 - r) * 8 + c));
  } else if (e.key === "Enter" || e.key === " ") {
    if (S.edit) {
      if (sel) { const a = sel; sel = null; S.edit.drop(a, cur); }
      else if (S.edit.down(cur) === "drag") sel = cur;
    } else if (sel && sel !== cur && tryMove(sel, cur)) { /* done */ }
    else if (canTouch(cur) && sel !== cur) sel = cur;
    else if (sel || prom || !promoteInPlace(cur)) sel = prom = null;
    render();
    if (sel) voice.textContent = `${word(drawn.board[index(sel)])[0].toUpperCase()}${word(drawn.board[index(sel)]).slice(1)} picked up`;
  } else if (S.edit && (e.key === "Delete" || e.key === "Backspace")) { sel = null; S.edit.drop(cur, null); }
  else if (e.key === "Escape" && (sel || prom)) cancel();
  else return;
  e.preventDefault();
  e.stopPropagation();
});

// beside the board ----------------------------------------------------------------------------

export function showDoor(pos) {
  const d = $("door"), n = pos.countdown;
  d.classList.toggle("soon", !pos.dropped && n <= 4);
  const text = pos.dropped ? "The rim has dropped. The board is now b2 to g7"
    : n === 1 ? "The rim drops after this move" : n === 2 ? "The rim drops after Black's next move" : `The hatched rim drops in ${Math.ceil(n / 2)} moves`;
  d.title = "The rim is files a and h and ranks 1 and 8. It drops right after Black's 12th move, with every piece on it";
  if (d.firstElementChild.textContent !== text) d.firstElementChild.textContent = text;
  d.querySelector(".meter").hidden = Boolean(pos.dropped);
  d.querySelector(".meter div").style.width = 100 * (24 - n) / 24 + "%";
}

export function showChance(x) {   // White's expected score, or null for no bar
  const b = $("evalbar");
  b.classList.toggle("off", x === null);
  b.classList.toggle("flip", S.flipped);
  if (x === null) return;
  b.firstElementChild.style.height = 100 * x + "%";
  b.setAttribute("aria-label", `White's chances: ${Math.round(100 * x)}%`);
}

// on a phone the page scrolls: bring the board back when something new is on it
export const inSight = () => frame.scrollIntoView({ block: "nearest" });

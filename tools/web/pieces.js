// pieces.js -- the piece sets

import { el } from "./util.js";
import { prefs } from "./prefs.js";
import { ART } from "./art.js";

const GLYPH = { k: "\u265A", q: "\u265B", r: "\u265C", b: "\u265D", n: "\u265E", p: "\u265F" };
const NAME = { k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn" };

export const SETS = [["classic", "Classic"], ["flat", "Flat"], ["geometric", "Geometric"],   // [value of prefs.pieces, name]
                     ["letters", "Letters"], ["symbols", "Symbols"]];

// The board is drawn again at every move, so each piece is built once and then copied. The font
// size of .pc sets the size; the drawing reaches a little over that box, as its own edge is empty.
const made = new Map();
function build(p, set) {
  const white = p === p.toUpperCase(), k = p.toLowerCase();
  const e = el("span.pc." + (white ? "W" : "B"), { role: "img", "aria-label": (white ? "white " : "black ") + NAME[k] });
  if (!ART[set]) { e.textContent = GLYPH[k] + "\uFE0E"; return e; }
  e.innerHTML = '<svg viewBox="0 0 100 100" width="1.200em" height="1.200em" style="display:block;margin:-.1em" aria-hidden="true"'
    + ' stroke-linejoin="round" stroke-linecap="round">' + ART[set](k, white) + "</svg>";
  return e;
}

export function pieceEl(p, set = prefs.pieces) {
  if (!SETS.some(s => s[0] === set)) set = SETS[0][0];     // a set that is gone
  const key = set + p;
  if (!made.has(key)) made.set(key, build(p, set));
  return made.get(key).cloneNode(true);
}

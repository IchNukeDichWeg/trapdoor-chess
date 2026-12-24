// pieces.js -- the piece sets

import { el } from "./util.js";
import { onPref, prefs } from "./prefs.js";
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
  const e = el("span.pc." + (white ? "W" : "B"));
  e.style.cssText = "display:inline-block;vertical-align:middle";     // in the middle of a button too
  e.setAttribute("role", "img");
  e.setAttribute("aria-label", (white ? "white " : "black ") + NAME[k]);
  if (ART[set]) {
    e.innerHTML = '<svg viewBox="0 0 100 100" width="1.2em" height="1.2em" aria-hidden="true"'
      + ' stroke-linejoin="round" stroke-linecap="round">' + ART[set](k, white) + "</svg>";
    e.firstChild.style.cssText = "display:block;margin:-.1em";       // style="" in the text is against the policy in play.py
  } else {
    e.append(el("span", {}, GLYPH[k] + "\uFE0E"));
    if (!white) e.firstChild.style.textShadow = "0 0 1px #fff, 0 0 2px #fffa";    // else it sinks into the dark boards
  }
  return e;
}

// set: only for a preview; without it the piece follows the settings
export function pieceEl(p, set) {
  const name = SETS.some(s => s[0] === (set || prefs.pieces)) ? set || prefs.pieces : SETS[0][0];     // a saved set can be gone
  if (!made.has(name + p)) made.set(name + p, build(p, name));
  const e = made.get(name + p).cloneNode(true);
  if (!set) e.dataset.piece = p;
  return e;
}

// a new set shows at once everywhere, also in lists that are built only one time
onPref(name => {
  if (name === "pieces") for (const e of document.querySelectorAll(".pc[data-piece]")) e.replaceChildren(...pieceEl(e.dataset.piece).childNodes);
});

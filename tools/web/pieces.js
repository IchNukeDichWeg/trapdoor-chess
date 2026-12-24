// pieces.js -- the piece sets

import { el } from "./util.js";

const GLYPH = { k: "\u265A", q: "\u265B", r: "\u265C", b: "\u265D", n: "\u265E", p: "\u265F" };

export const SETS = [["symbols", "Symbols"]];     // [value of prefs.pieces, name]

export const pieceEl = p => el("span.pc." + (p === p.toUpperCase() ? "W" : "B"), {}, GLYPH[p.toLowerCase()] + "\uFE0E");

// prefs.js -- how the page looks and behaves; kept in this browser

export const DEFAULTS = {
  theme: "auto",         // auto, light, dark
  board: "wood",         // a name in boards.js
  pieces: "classic",     // a name in pieces.js
  coords: true,          // letters and numbers on the board
  dots: true,            // show where a piece can go
  animate: true,         // pieces glide
  sound: true,           // move, capture, drop, end
  arrows: true,          // the engine's arrows on the board
};

export const prefs = { ...DEFAULTS };
try {
  const old = JSON.parse(localStorage.getItem("prefs")) || {};
  for (const k in DEFAULTS) if (typeof old[k] === typeof DEFAULTS[k]) prefs[k] = old[k];
} catch { /* a new browser */ }

const watchers = [];
export const onPref = f => { watchers.push(f); };      // f(name) after a change

export function setPref(name, value) {
  prefs[name] = value;
  try { localStorage.setItem("prefs", JSON.stringify(prefs)); } catch { /* private window */ }
  for (const f of watchers) f(name);
}

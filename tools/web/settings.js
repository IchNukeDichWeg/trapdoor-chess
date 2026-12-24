// settings.js -- the settings window; every change works at once

import { BOARDS, paintBoard } from "./boards.js";
import { SETS, pieceEl } from "./pieces.js";
import { DEFAULTS, onPref, prefs, setPref } from "./prefs.js";
import { sound } from "./sound.js";
import { el } from "./util.js";

const THEMES = [["auto", "System"], ["light", "Light"], ["dark", "Dark"]];
const SWITCHES = [
  ["coords", "Coordinates", "Letters and numbers on the board"],
  ["dots", "Move dots", "Show where a piece can go"],
  ["animate", "Animation", "Pieces glide to their square"],
  ["sound", "Sound", "Moves, captures and the drop in a game"],
  ["arrows", "Engine arrows", "The best moves in Analyse and Simulate"],
];

// one choice of many: real radio buttons, so the arrow keys work by themselves
function choice(pref, title, options, preview) {
  return el("fieldset.pick-" + pref, {}, el("legend", {}, title), el("div.options", {}, options.map(([value, name]) =>
    el("label", {},
      el("input", { type: "radio", name: "set-" + pref, value, onchange: () => setPref(pref, value) }),
      preview && preview(value), el("span.name", {}, name)))));
}

const squares = (n, ...inside) => el("span.squares", { ariaHidden: "true" },
  Array.from({ length: n }, (_, i) => el("span." + (i % 3 ? "d" : "l"), {}, inside[i])));
function boardPreview(name) {
  const e = squares(4);
  paintBoard(e, name);
  return e;
}
const piecePreview = set => squares(2, pieceEl("n", set), pieceEl("K", set));

let box = null;

function build() {
  const close = el("button", { type: "button", onclick: () => box.close() }, "Close");
  const reset = el("button", { type: "button", onclick: () => {
    for (const k in DEFAULTS) if (prefs[k] !== DEFAULTS[k]) setPref(k, DEFAULTS[k]);
  } }, "Reset to defaults");
  box = el("dialog", { id: "settings" },
    el("div.head", {}, el("h2", { id: "settings-title" }, "Settings"), close),
    el("div.body", {},
      choice("theme", "Theme", THEMES),
      choice("board", "Board", BOARDS, boardPreview),
      choice("pieces", "Pieces", SETS, piecePreview),
      el("div.switches", {}, SWITCHES.map(([k, name, hint]) => el("label", {},
        el("span", {}, el("span.name", {}, name), el("span.hint", {}, hint)),
        el("input", { type: "checkbox", role: "switch", name: k, onchange: e => {
          setPref(k, e.target.checked);
          if (k === "sound") sound("move");       // hear what was turned on
        } })))),
      reset));
  box.setAttribute("aria-labelledby", "settings-title");
  // the dialog itself is only hit outside its content; a drag that began inside is not a click outside
  let outside = false;
  box.addEventListener("pointerdown", e => { outside = e.target === box; });
  box.addEventListener("click", e => { if (outside && e.target === box) box.close(); });
  // the keys of the board (arrows, F) are not for this window; Escape still closes it
  box.addEventListener("keydown", e => e.stopPropagation());
  onPref(sync);
  document.body.append(box);
}

function sync() {
  for (const i of box.querySelectorAll("input"))
    i.checked = i.type === "radio" ? prefs[i.name.slice(4)] === i.value : prefs[i.name];
}

export function openSettings() {
  if (!box) build();
  sync();
  if (!box.open) box.showModal();
}

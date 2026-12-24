// boards.js -- the board colours

import { onPref, prefs } from "./prefs.js";

// What board.css reads. coordLight is the letter or number ON a light square, coordDark the one on a
// dark square; last and select are tints laid over the square; rim is the plain colour of the hatch
// (board.css adds the strength); void is a square that has fallen; dot marks where a piece can go.
// The dark squares stay light enough for a black piece, and every coordinate has 4.5:1.
const COLOURS = {
  wood: { light: "#e9dcc2", dark: "#b08b62", coordLight: "#3f2810", coordDark: "#1c1004",
    last: "rgba(214, 206, 70, .5)", select: "rgba(84, 150, 84, .6)", rim: "#b01818", void: "#1a1613", dot: "rgba(24, 16, 8, .42)", arrow: "#1f6b45" },
  walnut: { light: "#dcc3a0", dark: "#94674a", coordLight: "#180c02", coordDark: "#fff6e8",
    last: "rgba(158, 124, 10, .55)", select: "rgba(52, 122, 74, .7)", rim: "#a81414", void: "#17110e", dot: "rgba(20, 12, 6, .45)", arrow: "#17603c" },
  green: { light: "#e8ebd6", dark: "#7c9c6b", coordLight: "#243719", coordDark: "#0c1607",
    last: "rgba(232, 214, 60, .55)", select: "rgba(58, 138, 168, .55)", rim: "#b81c1c", void: "#121611", dot: "rgba(14, 24, 10, .42)", arrow: "#1d4f8c" },
  blue: { light: "#e0e7ed", dark: "#86a2ba", coordLight: "#16304a", coordDark: "#081624",
    last: "rgba(226, 208, 74, .5)", select: "rgba(70, 158, 108, .6)", rim: "#b81c2c", void: "#101418", dot: "rgba(10, 22, 34, .42)", arrow: "#1f6b45" },
  purple: { light: "#e8e2ee", dark: "#a08fb8", coordLight: "#35244c", coordDark: "#150a22",
    last: "rgba(222, 200, 78, .5)", select: "rgba(76, 160, 120, .6)", rim: "#b0152f", void: "#151218", dot: "rgba(24, 12, 36, .42)", arrow: "#1f6b45" },
  grey: { light: "#dededc", dark: "#9b9d9f", coordLight: "#2c2d2f", coordDark: "#111213",
    last: "rgba(212, 198, 70, .5)", select: "rgba(74, 146, 178, .55)", rim: "#b81c1c", void: "#131415", dot: "rgba(16, 16, 18, .42)", arrow: "#1f6b45" },
  contrast: { light: "#ffffff", dark: "#767676", coordLight: "#000000", coordDark: "#ffffff",
    last: "rgba(0, 112, 214, .5)", select: "rgba(0, 124, 52, .65)", rim: "#d00000", void: "#000000", dot: "rgba(0, 0, 0, .6)", arrow: "#004fb0" },
  dark: { light: "#959eab", dark: "#69727f", coordLight: "#080a0d", coordDark: "#ffffff",
    last: "rgba(150, 126, 10, .55)", select: "rgba(30, 128, 124, .7)", rim: "#8c0f14", void: "#0c0e11", dot: "rgba(8, 10, 14, .5)", arrow: "#0f4a34" },
};

export const BOARDS = [      // [value of prefs.board, name]
  ["wood", "Wood"], ["walnut", "Walnut"], ["green", "Green"], ["blue", "Blue"],
  ["purple", "Purple"], ["grey", "Grey"], ["dark", "Dark"], ["contrast", "Contrast"],
];

// put the colours of a board on an element: the whole page, or one preview in the settings
export function paintBoard(e, name) {
  const c = COLOURS[name] || COLOURS.wood;
  for (const [k, v] of [["light", c.light], ["dark", c.dark], ["coord-light", c.coordLight], ["coord-dark", c.coordDark],
    ["last", c.last], ["select", c.select], ["rim-color", c.rim], ["void", c.void], ["dot", c.dot], ["arrow", c.arrow]])
    e.style.setProperty("--" + k, v);
}

// app.js draws the first board only after this has run, so the old colours are never seen
const paint = () => { document.documentElement.dataset.board = prefs.board; paintBoard(document.documentElement, prefs.board); };
paint();
onPref(name => { if (name === "board") paint(); });

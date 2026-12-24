// app.js -- the tabs and what they share

import { $, api, el, field, guard, keyed, numberField, select, toast } from "./util.js";
import * as board from "./board.js";
import { openHelp } from "./help.js";
import { openSettings } from "./settings.js";
import { onPref, prefs } from "./prefs.js";
import { makePlay } from "./play.js";
import { makeAnalyse } from "./study.js";
import { makeSimulate } from "./simulate.js";

window.started = true;      // for theme.js: every file is here
const app = { info: null, tab: null, pages: {} };
const turned = {};       // every page keeps its own side of the board

// the settings of an engine; which: the ones a page wants
app.engineFields = (which, text = {}) => {
  const all = {
    net: () => ["Neural net", select(app.info.nets), "The part of the engine that judges a position. Without a net the engine uses a hand-written formula and is a lot weaker"],
    nodes: () => ["Positions per move", numberField({ placeholder: "no limit" }), "The engine looks at this many positions (nodes) for each move at most. Fewer make it weaker"],
    depth: () => ["Depth", numberField({ placeholder: "no limit" }), "The engine looks this many half-moves ahead at most. A half-move is one move by one side"],
    threads: () => ["Threads", numberField({ value: "1" }), `Processor cores for the engine, 1 to ${Math.min(128, app.info.cores)}`],
    hash: () => ["Memory (MB)", numberField({ value: "64" }), `For positions the engine has seen, 1 to ${app.info.max_hash}. Other chess programs call it hash`],
    engine: () => ["Version", select(app.info.engines), "This version, or an older release from the folder engines"],
    multipv: () => ["Lines", numberField({ value: "3" }), "How many of the best moves to show, 1 to 10"],
  };
  const inputs = {}, fields = [];
  for (const k of which) {
    const [name, input, title] = all[k]();
    inputs[k] = input;
    fields.push(field(text[k] || name, input, title));
  }
  return { inputs, fields };
};

// the left half: every page calls this with all it wants to show
app.stage = ({ pos, last = "", movable = false, onMove = null, arrows = [], chance = null, white = null, black = null, edit = null }) => {
  board.show({ pos, last, movable, onMove: onMove && guard(onMove), arrows, edit });
  board.showDoor(pos);
  board.showChance(chance);
  const [top, bottom] = board.flipped() ? [white, black] : [black, white];
  $("top").replaceChildren(...(top || []));
  $("bottom").replaceChildren(...(bottom || []));
};

app.go = name => {
  if (app.tab === name) return;
  if (app.tab) { app.pages[app.tab].leave(); turned[app.tab] = board.flipped(); }
  app.tab = name;
  board.show({ flipped: !!turned[name] });
  for (const s of document.querySelectorAll("[data-tab]")) {
    if (s.tagName === "SECTION") s.hidden = s.dataset.tab !== name;
    else if (s.dataset.tab === name) s.setAttribute("aria-current", "page");
    else s.removeAttribute("aria-current");
  }
  document.querySelector("aside").scrollTop = 0;
  window.scrollTo(0, 0);
  if (location.hash !== "#" + name) history[location.hash ? "pushState" : "replaceState"](null, "", "#" + name);
  document.title = `${document.querySelector(`#tabs [data-tab=${name}]`).textContent} - Trap Door Chess`;
  if (keyed()) document.querySelector(`#tabs [data-tab=${name}]`).focus();       // the button that led here is not shown now
  return enter(name);
};

// a page cannot begin without the server: say so, and try until it is there
let entering = 0;
async function enter(name) {
  const mine = ++entering;          // of the pages that wait only the last one goes on
  for (;;) {
    try { await app.pages[name].enter(); window.trouble(""); return; }
    catch (e) {
      if (!e.lost) throw e;
      if (mine !== entering) return;
      window.trouble(e.message);
      await new Promise(r => setTimeout(r, 2000));
      if (mine !== entering) return;
    }
  }
}

const page = () => app.pages[app.tab];
const step = guard(way => page().step(way));
for (const way of ["first", "prev", "next", "last"]) $(way).onclick = () => step(way);
const flip = () => { board.show({ flipped: !board.flipped() }); page().draw(); };
$("flip").onclick = flip;
$("open-settings").onclick = openSettings;
$("open-help").onclick = openHelp;
onPref(name => { if (name === "theme") window.applyTheme(prefs.theme); });
onPref(() => page() && page().draw());
// the bar of the browser gets the colour of the header, also when the theme changes
const barColour = () => requestAnimationFrame(() => { document.querySelector("meta[name=theme-color]").content = getComputedStyle(document.documentElement).getPropertyValue("--panel").trim(); });
barColour();
onPref(barColour);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", barColour);
window.addEventListener("keydown", e => {
  if (document.querySelector("dialog[open]")) return;      // the keys belong to the open window
  if (e.target.closest("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey) return;
  const way = { ArrowLeft: "prev", ArrowRight: "next", ArrowUp: "first", ArrowDown: "last" }[e.key];
  if (way) { e.preventDefault(); step(way); }
  else if (e.key === "?") openHelp();
  else if (e.key === "f" || e.key === "F") flip();
});

// theme.js shows this when a file of the page did not load; here the server did not answer
async function hello() {
  for (;;) {
    try { const info = await api("info"); window.trouble(""); return info; }
    catch (e) { window.trouble(e.message); await new Promise(r => setTimeout(r, 2000)); }
  }
}

guard(async () => {
  app.info = await hello();
  $("engine").textContent = app.info.name;
  const section = n => document.querySelector(`section[data-tab=${n}]`);
  app.pages = { play: makePlay(app, section("play")), analyse: makeAnalyse(app, section("analyse")), simulate: makeSimulate(app, section("simulate")) };
  const want = location.hash.slice(1);
  // the tabs are links: a click, the back button and a typed address all end here
  window.addEventListener("hashchange", guard(() => { const to = location.hash.slice(1); if (Object.hasOwn(app.pages, to)) return app.go(to); }));
  await app.go(Object.hasOwn(app.pages, want) ? want : "play");
})();
window.addEventListener("unhandledrejection", e => toast(e.reason && e.reason.message || "Something went wrong. Load the page again."));

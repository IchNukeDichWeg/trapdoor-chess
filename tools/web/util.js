// util.js -- small helpers for every page

export const $ = id => document.getElementById(id);

// el("div.card", {onclick}, child, "text", ...): text is never read as HTML
export function el(what, props = {}, ...kids) {
  const [tag, ...cls] = what.split(".");
  const e = document.createElement(tag || "div");
  if (cls.length) e.className = cls.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (k in e && k !== "list") e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  return e;
}

export async function api(path, body) {
  let r, j;
  try {
    r = await fetch("/api/" + path, body === undefined ? {} :
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    j = await r.json();
  } catch { throw Object.assign(new Error("No answer from the server. Start tools/play.py again, then try once more."), { lost: true }); }
  if (!r.ok) throw Object.assign(new Error(j.error || `The server answered with error ${r.status}.`), { problem: j.problem, lost: r.status >= 500 });
  return j;
}

// a message of the server as a sentence of its own
export const dot = text => /[.!?]$/.test(text) ? text : text + ".";

let timer = 0;
export function toast(text, fine = false) {
  $("toast").textContent = text;
  $("toast").className = "on" + (fine ? " fine" : "");
  clearTimeout(timer);
  timer = setTimeout(() => { $("toast").className = ""; }, fine ? 1800 : 6000);
}

export const hush = () => { $("toast").className = ""; };

// the last thing the user did was a key: then the focus must not get lost with a button that goes away
let byKey = false;
window.addEventListener("keydown", () => { byKey = true; }, true);
window.addEventListener("pointerdown", () => { byKey = false; }, true);
export const keyed = () => byKey;
export function refocus(e) {
  const now = document.activeElement;
  if (e && byKey && (now === document.body || !now.getClientRects().length)) e.focus({ preventScroll: true });
}

export const guard = f => async (...a) => { try { return await f(...a); } catch (e) { toast(e.message); } };

export async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); } catch { throw new Error("The browser did not allow copying."); }
  toast(what + " copied", true);
}

export function count(n) {
  return n >= 1e9 ? (n / 1e9).toFixed(1) + "G" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e4 ? Math.round(n / 1e3) + "k" : String(n);
}

export function span(sec) {
  sec = Math.round(sec);
  return sec < 60 ? sec + " s" : sec < 3600 ? Math.floor(sec / 60) + " min " + (sec % 60) + " s"
    : Math.floor(sec / 3600) + " h " + Math.floor(sec % 3600 / 60) + " min";
}

export function clockText(t) {
  t = Math.max(0, t);
  if (t < 20) return "0:" + (Math.floor(t * 10) / 10).toFixed(1).padStart(4, "0");
  const s = Math.floor(t), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = String(s % 60).padStart(2, "0");
  return h ? h + ":" + String(m).padStart(2, "0") + ":" + x : m + ":" + x;
}

export function scoreText(l) {   // White's view
  if (l.kind === "end") return "end";
  if (l.kind === "mate") return (l.score < 0 ? "-" : "") + "#" + Math.abs(l.score);
  return (l.score > 0 ? "+" : "") + (l.score / 100).toFixed(2);
}

export const share = l => l && l.wdl ? (l.wdl[0] + l.wdl[1] / 2) / 1000 : 0.5;

// form fields; settings stay in this browser
export function field(text, input, title) { return el("label", { title: title || "" }, text, input); }
export function numberField(props) { return el("input", { type: "text", inputMode: "decimal", autocomplete: "off", ...props }); }
export function select(options, value) {
  const s = el("select", {}, options.map(o => Array.isArray(o) ? el("option", { value: o[0] }, o[1]) : el("option", { value: o }, o)));
  if (value !== undefined) s.value = value;
  return s;
}
// one choice out of a few, all visible: radio buttons, so the arrow keys work. It has a value
// and a change event like a select, for remember()
export function choice(name, text, options, start, columns) {
  const box = el("fieldset.choice", {}, el("legend", {}, text), options.map(([v, label]) =>
    el("label", {}, el("input", { type: "radio", name, value: v, checked: v === start }), label)));
  box.style.setProperty("--columns", columns);
  const all = [...box.querySelectorAll("input")];
  Object.defineProperty(box, "value", {
    get: () => all.find(i => i.checked).value,
    set: v => { const i = all.find(i => i.value === v); if (i) i.checked = true; },
  });
  return box;
}
export function remember(name, inputs) {
  const read = () => {
    try { const x = JSON.parse(localStorage.getItem(name)); return x && typeof x === "object" ? x : {}; } catch { return {}; }     // a new browser
  };
  const old = read();
  for (const [k, i] of Object.entries(inputs)) {
    const p = i.type === "checkbox" ? "checked" : "value", before = i[p];
    if (k in old) { i[p] = old[k]; if (i.tagName === "SELECT" && i.selectedIndex < 0) i[p] = before; }
    i.addEventListener("change", () => {
      // read it again: another window may have changed another field
      try { localStorage.setItem(name, JSON.stringify({ ...read(), [k]: i[p] })); } catch { /* private window */ }
    });
  }
}
// "2,5" is a number too, and "36,000" is 36000: the pages write their limits that way
export const value = i => i.value.trim().replace(/^([1-9]\d{0,2})((?:,\d{3})+)(?=\.|$)/, (_, a, b) => a + b.replaceAll(",", "")).replace(",", ".");
// the text of a whole number: "20,000" is 20000, as the pages write it
export const whole = i => value(i).replace(/[\s.,'\u2019](?=\d{3}(\D|$))/g, "");

// the ways a game can end, for lists and titles; Play says it in a sentence of its own
const ENDS = { "King exploded": "King fell with the rim", "Kings exploded": "Both kings fell with the rim", "King captured": "King taken",
  "Threefold repetition": "Same position three times", "Time forfeit": "Out of time", "Time forfeit against a lone king": "Out of time against a lone king",
  "Insufficient material": "Too few pieces to win", "Stopped after 400 plies": "Stopped after 200 moves, a draw" };
export const why = x => ENDS[x] || x || "";

export function wdlBar(w, d, l, text) {
  const n = w + d + l || 1;
  return el("div.wdl", { title: text === "%" ? `White wins ${w / 10}%, draws ${d / 10}%, Black wins ${l / 10}%` : `White wins ${w}, draws ${d}, Black wins ${l}` },
    [["w", w], ["d", d], ["l", l]].map(([c, x]) => {
      const e = el("div." + c, {}, x / n > 0.12 ? typeof text === "function" ? text(x, n) : Math.round(100 * x / n) + "%" : "");
      e.style.width = 100 * x / n + "%";
      return e;
    }));
}

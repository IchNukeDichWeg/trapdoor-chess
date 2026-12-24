// play.js -- a game against the engine. The server has the game and the clocks.

import { api, choice, clockText, copy, count, dot, el, field, guard, keyed, numberField, remember, scoreText, share, value, whole } from "./util.js";
import * as board from "./board.js";
import { pieceEl } from "./pieces.js";
import { sound } from "./sound.js";
import { Tree, keepInView } from "./tree.js";

const SIDES = [["w", "White"], ["b", "Black"], ["r", "Random"]];
// minutes + seconds per move, as on chess sites; the server counts in seconds
const TIMES = [["60+0", "1 + 0"], ["60+1", "1 + 1"], ["180+0", "3 + 0"], ["180+2", "3 + 2"], ["300+0", "5 + 0"],
  ["300+3", "5 + 3"], ["600+5", "10 + 5"], ["900+10", "15 + 10"], ["own", "Custom"], ["none", "No clock"]];
// LEVELS in tools/play.py says what they are; docs/results.md, how far apart
const LEVELS = [..."123456789", "10"].map(n => ["L" + n, n]).concat([["", "Full"], ["own", "Custom"]]);
// the names of the levels until v1.3.3, by their limit of positions, as this browser kept them
const OLD = { 30: "L3", 200: "L5", 1000: "L6", 5000: "L8", 20000: "L9", 100000: "L10" };
const WORTH = { q: 9, r: 5, b: 3, n: 3, p: 1, k: 0 };
const grouped = n => Number(n).toLocaleString("en-US");
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const colour = p => p === p.toUpperCase() ? "w" : "b";
const other = c => c === "w" ? "b" : "w";

// what the moves did to the board: every lost piece, and what the last move was. The server
// only tells the position after them
function follow(start, moves) {
  let b = start.board, last = {};
  const lost = [];
  moves.forEach((uci, i) => {
    const next = board.after(b, uci), side = colour(b[board.index(uci)]);
    // the only piece of the other side that a move changes is the one it takes
    const hit = b.find((p, s) => p && colour(p) !== side && next[s] !== p);
    last = { promote: uci.length % 4 === 1, capture: Boolean(hit) };
    if (hit) lost.push({ p: hit, fell: false });
    b = next;
    if (!start.dropped && i + 1 === start.countdown) {
      last.drop = true;
      for (let s = 0; s < 64; s++) if (b[s] && (s % 8 === 0 || s % 8 === 7 || s < 8 || s > 55)) { lost.push({ p: b[s], fell: true }); b[s] = null; }
    }
  });
  const sum = c => b.reduce((n, p) => n + (p && colour(p) === c ? WORTH[p.toLowerCase()] : 0), 0);
  return { lost, last, ahead: sum("w") - sum("b") };
}

export function makePlay(app, root) {
  let G = null, tree = null, treeOf = "", got = 0, timer = 0, view = null, from = null;
  let asking = false, pausing = false, warned = true, gone = "", lostGame = null;

  // the form ------------------------------------------------------------------------------
  const color = choice("side", "You play", SIDES, "w", 3);
  const time = choice("time", "Time", TIMES, "180+2", 5);
  const level = choice("level", "Engine strength", LEVELS, "", 6);
  const base = numberField({ value: "5" }), inc = numberField({ value: "3" });
  const move = numberField({ value: "1" });
  const odds = el("input", { type: "checkbox" }), ebase = numberField({ value: "0.5" }), einc = numberField({ value: "0" });
  const E = app.engineFields(["nodes", "depth", "net", "threads", "hash"], { nodes: "Positions per move", depth: "Depth" });
  const showEval = el("input", { type: "checkbox" });
  const start = numberField({ inputMode: "text", placeholder: "Normal start" });
  try {
    const old = JSON.parse(localStorage.getItem("play"));
    if (old && OLD[old.level]) localStorage.setItem("play", JSON.stringify({ ...old, level: OLD[old.level] }));
  } catch { /* a new browser, or a private window */ }
  remember("play", { color, time, base, inc, move, odds, ebase, einc, level, showEval, ...E.inputs });

  const own = el("div.fields", {}, field("Minutes", base), field("Extra seconds per move", inc));
  const fixed = el("div.fields", {}, field("Engine seconds per move", move));
  const timeHint = el("p.hint"), levelHint = el("p.hint");
  const oddsRow = el("label.tick", {}, odds, "Different time for the engine");
  const oddsFields = el("div.fields", {}, field("Engine minutes", ebase), field("Engine extra seconds per move", einc));
  const limits = el("div.fields", {}, ...E.fields.slice(0, 2));
  const extras = el("span"), wrong = el("p.bad.small", { role: "alert" }), notice = el("p.notice");
  const more = el("details.inner", {}, el("summary", {}, "More settings", extras),
    oddsRow, oddsFields, el("div.fields.three", {}, ...E.fields.slice(2)),
    el("div.row", {}, field("Start position (FEN)", start)));
  const back = el("button", { type: "button", onclick: () => { form.hidden = true; draw(); } }, "Back to the game");
  const form = el("form.card.newgame", { noValidate: true, autocomplete: "off" },
    el("h2", {}, "New game"), notice, color,
    el("div", {}, time, timeHint, own, fixed), el("div", {}, level, levelHint, limits), more,
    el("div.go", {}, wrong, el("div.row", {}, el("button.main", { type: "submit" }, "Start game"), back)));
  form.addEventListener("submit", async e => {
    e.preventDefault();
    wrong.textContent = "";
    try { await begin(); } catch (x) {
      wrong.textContent = x.message;
      if (x.input) { if (more.contains(x.input)) more.open = true; x.input.focus(); }
    }
  });

  const shape = () => {
    const t = time.value, clock = t !== "none", n = level.value;
    own.hidden = t !== "own";
    fixed.hidden = clock || n[0] === "L";       // a level has its own limit
    oddsRow.hidden = !clock;
    oddsFields.hidden = !odds.checked || !clock;
    limits.hidden = n !== "own";
    const [b, i] = t.split("+");
    timeHint.textContent = !clock ? "Take all the time you want."
      : (t === "own" ? "" : `${plural(b / 60, "minute")} each${i === "0" ? "" : ", plus " + plural(i, "second") + " for every move"}. `)
      + (n === "" ? "The engine plans its own time: more in the opening, less after the drop." : "");
    const at = Number(n.slice(1)), nodes = app.info.levels[at];
    levelHint.textContent = n === "" ? "It thinks as long as its time allows."
      : n === "own" ? "Fewer positions or less depth make it weaker. Depth counts half-moves: one move by one side. Empty means no limit."
      : nodes ? `It looks at no more than ${grouped(nodes)} positions for each move, and more in its first moves, which are not always the same.`
      : ["For your first games. It makes many big mistakes.", "It makes big mistakes often.", "It makes a mistake now and then.", "It makes small mistakes."][at - 1] + " It looks only one move ahead and varies all its moves.";
    const set = [clock && odds.checked && "engine time", E.inputs.net.selectedIndex > 0 && "neural net",
      !["", "1"].includes(value(E.inputs.threads)) && "threads", !["", "64"].includes(value(E.inputs.hash)) && "memory",
      start.value.trim() && "start position"].filter(Boolean);
    extras.textContent = set.length ? " (changed: " + set.join(", ") + ")" : "";
  };
  form.addEventListener("change", () => { wrong.textContent = ""; shape(); });
  shape();
  form.hidden = true;

  // the game ------------------------------------------------------------------------------
  const status = el("div.status", { role: "status" }), why = el("div.why.muted.small"), list = el("div"), info = el("div.small.thought");
  const B = {
    retry: el("button.main", { onclick: act("retry") }, "Try again"),
    undo: el("button", { onclick: act("undo") }, "Take back"),
    pause: el("button", { onclick: guard(pause) }, "Pause"),
    resign: el("button", { onclick: () => ask(true) }, "Resign"),
    rematch: el("button.main", { onclick: guard(rematch), title: "The same settings, the other side" }, "Rematch"),
    fresh: el("button", { onclick: () => { form.hidden = false; draw(); form.querySelector("input:checked").focus(); } }, "New game"),
    analyse: el("button", { onclick: guard(() => analyse(G)), title: "Go through the game and find the mistakes" }, "Analyse"),
    again: el("button", { onclick: act("undo"), title: "Play on from before your last move" }, "Take back"),
  };
  const copyPgn = el("button.quiet", { onclick: guard(async () => copy((await api("pgn", { fen: G.start, moves: G.moves, headers: headers(G) })).pgn, "PGN")) }, "Copy PGN");
  const buttons = el("div.row", {}, ...Object.values(B));
  const stay = el("button", { onclick: () => ask(false) }, "Keep playing");
  const sure = el("div.row", { hidden: true, onkeydown: e => { if (e.key === "Escape") ask(false); } },
    el("span", {}, "Resign this game?"), el("button.resign", { onclick: act("resign") }, "Resign"), stay);
  const older = el("div.row.older", {}, el("span.muted.small", {}, "An earlier position is shown."),
    el("button", { onclick: () => { view = null; draw(); } }, "Back to the last move"));
  const game = el("div.card.game", {}, el("div", {}, el("h2.unseen", {}, "Game"), status, why), buttons, sure, list, older,      // older under the list: the moves stay under the pointer
    el("div.row.foot", {}, el("label.tick", {}, showEval, "Show what the engine thinks"), copyPgn), info);
  root.append(form, game);
  showEval.addEventListener("change", () => draw());

  function ask(on) {
    asking = on;
    draw();
    (on ? stay : B.resign).focus();
  }

  const started = () => Boolean(G && G.settings.color);     // a new server has a game that nobody asked for

  function headers(g) {
    const d = new Date(), two = x => String(x).padStart(2, "0"), me = "You", weak = handicap(g);
    const it = app.info.name + (weak ? ` (${weak})` : "");
    const tc = g.settings.clock;
    return { White: g.you === "w" ? me : it, Black: g.you === "w" ? it : me, Date: `${d.getFullYear()}.${two(d.getMonth() + 1)}.${two(d.getDate())}`,
      Result: g.result || "*", ...(g.termination ? { Termination: g.termination } : {}), ...(tc ? { TimeControl: `${tc.base}+${tc.inc}` } : {}) };
  }
  const analyse = g => app.pages.analyse.open({ fen: g.start, moves: g.moves, headers: headers(g), flipped: g.you === "b" });

  function bad(input, text) { return Object.assign(new Error(text), { input }); }

  function number(input, name, low, high, factor = 1) {
    const x = Number(value(input));
    if (value(input) === "" || Number.isNaN(x)) throw bad(input, name + ": enter a number.");
    if (x < low || x > high) throw bad(input, `${name}: enter a number from ${low} to ${high}.`);
    return x * factor;
  }

  function amount(input, name, high) {      // empty: the server's default
    const text = whole(input), x = Number(text);
    if (text === "") return "";
    if (!Number.isInteger(x) || x < 1 || x > high) throw bad(input, `${name}: enter a whole number from 1 to ${grouped(high)}.`);
    return x;
  }

  async function begin() {
    const t = time.value, req = { color: color.value === "r" ? (Math.random() < 0.5 ? "w" : "b") : color.value, net: E.inputs.net.value,
      threads: amount(E.inputs.threads, "Threads", Math.min(128, app.info.cores)), hash: amount(E.inputs.hash, "Memory", app.info.max_hash),
      fen: start.value.trim() };
    if (t === "none" && level.value[0] === "L") { /* its own limit */ }
    else if (t === "none") req.movetime = Math.round(number(move, "Engine seconds per move", 0.01, 600, 1000));
    else if (t === "own") req.clock = { base: number(base, "Minutes", 0.01, 600, 60), inc: number(inc, "Extra seconds per move", 0, 600) };
    else { const [b, i] = t.split("+"); req.clock = { base: Number(b), inc: Number(i) }; }
    if (req.clock && odds.checked) req.engine_clock = { base: number(ebase, "Engine minutes", 0.01, 600, 60), inc: number(einc, "Engine extra seconds per move", 0, 600) };
    if (level.value === "own") Object.assign(req, { nodes: amount(E.inputs.nodes, "Positions per move", 1e12), depth: amount(E.inputs.depth, "Depth", 100) });
    else if (level.value) req.level = level.value.slice(1);
    if (req.fen) {
      let p;
      try { p = await api("position", { fen: req.fen }); } catch (e) { throw bad(start, "Start position: " + dot(e.message)); }
      if (p.result) throw bad(start, `The game is already over in this start position: ${p.termination.toLowerCase()}.`);
      if (from && from.fen === req.fen) Object.assign(req, { fen: from.start, moves: from.moves });
    }
    await fresh(req);
    start.value = "";       // the next new game begins normally; a rematch keeps the position
    shape();
  }

  function rematch() { return fresh({ ...G.settings, color: other(G.you), fen: G.start, moves: G.moves.slice(0, G.first) }); }

  async function fresh(req) {
    const s = await api("play/new", req);
    form.hidden = true;
    lostGame = null;
    await take(s);
    board.inSight();
    if (keyed()) document.getElementById("board").focus({ preventScroll: true });      // its button is gone
  }

  function act(what) {
    return guard(async () => {
      const sured = asking;
      asking = false;
      try { await take(await api("play/" + what, { game: G.id })); if (sured && keyed() && G.result) B.rematch.focus(); }
      catch (e) { await again(true); if (!lostGame) throw e; }
    });
  }

  async function pause() {      // the server pauses only on your move, so while the engine thinks it has to wait
    if (!G.paused && G.turn !== G.you) { pausing = !pausing; draw(); }
    else await act("pause")();
  }

  // a new state from the server
  async function take(s, all = false) {
    const now = [s.start, ...s.moves].join(), late = () => G && s.at < G.at;       // an older answer
    if (late()) return;
    // asked for before anything changes: the page never stands between two games
    const first = treeOf === now ? null : tree && tree.start.start === s.start ? tree.start : s.moves.length ? await api("position", { fen: s.start }) : s;
    if (late()) return;
    const old = G, same = old && old.id === s.id, was = gone;
    if (old && started() && !s.settings.color) { lostGame = old; form.hidden = false; }
    G = s;
    got = performance.now();
    gone = "";
    if (!same) {
      asking = pausing = false;
      view = null;
      warned = !s.clocks || s.clocks[s.you] < lowTime();    // no warning again after a reload
      board.show({ flipped: s.you === "b" });
    }
    if (s.result) asking = pausing = false;
    if (first && treeOf !== now) {
      tree = new Tree(first);
      let n = tree.root;
      s.moves.forEach((uci, i) => { n = tree.add(n, uci, s.san[i]); });
      n.pos = s;
      treeOf = now;
      view = null;
    }
    if (same) hear(old, s);
    // nothing new but the clocks: leave the page alone, or buttons and lists lose focus and scroll
    const rest = ({ at, clocks, ...x }) => JSON.stringify(x);
    if (all || was || !same || rest(old) !== rest(s)) draw(); else tick();
    clearTimeout(timer);
    if (pausing && s.turn === s.you) { pausing = false; if (!s.paused) return act("pause")(); }
    poll();
  }

  // sounds only for what is new since the last state
  function hear(old, s) {
    const names = [];
    if (s.moves.length > old.moves.length && old.moves.every((u, i) => u === s.moves[i])) {
      for (let n = old.moves.length + 1; n <= s.moves.length; n++) {
        const { last } = follow(tree.start, s.moves.slice(0, n));
        names.push(last.drop ? "drop" : /[+#]$/.test(s.san[n - 1]) ? "check" : last.promote ? "promote" : last.capture ? "capture" : "move");
      }
    }
    if (s.result && !old.result) names.push("end");
    names.forEach((name, i) => i ? setTimeout(sound, 220 * i, name) : sound(name));
  }

  function poll() {
    clearTimeout(timer);
    if (!G || (app.tab !== "play" && !pausing)) return;      // a pause that was asked for comes from every page
    const engine = G.turn !== G.you;
    if (!gone && (G.result || G.paused || G.error || (!engine && !G.ticking))) return;
    const ms = gone ? 2000 : engine ? 150 : Math.min(700, Math.max(30, left(G.you) * 1000 + 20));
    timer = setTimeout(again, ms);
  }

  async function again(all) {
    try { await take(await api("play"), all === true); }
    catch (e) { const news = !gone; gone = e.message; if (news) draw(); poll(); }
  }

  // two tabs, or a page that slept: what it shows may be old
  const wake = () => { if (app.tab === "play" && G && !document.hidden) again(); };
  window.addEventListener("focus", wake);

  // the tab says whose move it is while another one is in front
  let title = document.title;
  function entitle() {
    if (!document.hidden) return;
    const on = app.tab === "play" && started();
    document.title = !on ? title : (G.result ? "Game over" : G.paused ? "Paused" : G.error ? "Engine stopped" : G.turn === G.you ? "Your move" : "Engine is thinking") + " - " + title;
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { title = document.title; entitle(); }
    else { document.title = title; wake(); }
  });

  async function mine(uci) {
    try { await take(await api("play/move", { uci, game: G.id, ply: G.moves.length })); }
    catch (e) { await again(true); if (!lostGame) throw e; }
  }

  // the lines above and below the board ----------------------------------------------------
  const strip = () => {
    const s = { dot: el("span.tomove", { title: "To move" }), name: el("b"), note: el("span.muted.small.note"), lost: el("span.lost"), clock: el("span.clock"), score: el("b.score") };
    return Object.assign(s, { all: [s.name, s.note, s.lost, s.dot, s.score, s.clock] });
  };
  const S = { w: strip(), b: strip() };

  function left(c) { return G.clocks[c] - (G.ticking === c && !gone ? (performance.now() - got) / 1000 : 0); }

  function lowTime() {      // 10 to 30 s, and less if the whole game is short
    const tc = G.settings.clock, b = tc ? tc.base : 0;
    return Math.min(b / 3, Math.max(10, Math.min(30, b / 8)));
  }

  function tick() {         // only the clocks; the server decides whose time is over
    if (!G.clocks) return;
    for (const c of "wb") {
      const t = left(c), low = c === G.you && t < lowTime() && !G.result;
      S[c].clock.textContent = clockText(t);
      S[c].clock.className = "clock" + (G.ticking !== c ? "" : low ? " low" : " on");
      if (low && G.ticking === c && !warned) { warned = true; sound("low"); }
    }
  }

  function strips(F) {
    for (const c of "wb") {
      const s = S[c], it = c !== G.you, enemy = other(c) === "w" ? "White" : "Black", ahead = c === "w" ? F.ahead : -F.ahead;
      s.name.textContent = !started() ? "" : it ? "Engine" : "You";     // before the first game the form decides the sides
      s.note.textContent = it ? handicap() : "";
      s.dot.classList.toggle("on", started() && !G.result && G.turn === c);
      s.clock.hidden = !G.clocks;
      s.score.hidden = !G.result;
      s.score.textContent = G.result === "1/2-1/2" ? "½" : (G.result === "1-0") === (c === "w") ? "1" : "0";
      const group = fell => F.lost.filter(x => x.fell === fell && colour(x.p) !== c).map(x => x.p)
        .sort((a, b) => "kqrbnp".indexOf(a.toLowerCase()) - "kqrbnp".indexOf(b.toLowerCase()));
      const row = (all, title, ...lead) => all.length ? el("span.pieces", { title }, ...lead,
        el("span.tray", {}, all.map((p, i) => el("span.small-piece" + (p === all[i - 1] ? ".again" : ""), {}, pieceEl(p))))) : null;
      s.lost.replaceChildren(...[row(group(false), `${enemy} pieces taken`),
        row(group(true), `${enemy} pieces that fell with the rim`, el("span.muted.small", {}, "fell")),
        ahead > 0 ? el("span.muted.small", { title: "More material on the board (pawn 1, knight and bishop 3, rook 5, queen 9)" }, "+" + ahead) : null].filter(Boolean));
    }
    tick();
    return { white: S.w.all, black: S.b.all };
  }

  // the king stands on the rim, and the rim drops in at most three moves
  function kingFalls() {
    if (G.dropped || G.countdown > 6) return "";
    const s = G.board.indexOf(G.you === "w" ? "K" : "k");
    if (s % 8 && s % 8 !== 7 && s > 7 && s < 56) return "";
    return `Your king is on the rim. It falls ${G.countdown === 1 ? "after this move" : "with the rim after Black's 12th move"} if it stays there.`;
  }

  function handicap(g = G) {
    const s = g.settings, out = [];
    if (s.level) out.push(`level ${s.level} of ${LEVELS.length - 2}`);
    if (s.nodes) out.push(grouped(s.nodes) + " positions per move");
    if (s.depth) out.push("depth " + s.depth);
    if (s.net && s.net !== "built-in net") out.push(s.net === "no net" ? "no neural net" : s.net);
    if (!g.clocks && s.movetime) out.push(s.movetime / 1000 + " s per move");
    return out.join(", ");
  }

  function ending() {
    const lost = (G.result === "1-0") === (G.you === "b");
    const whose = lost ? "Your" : "The engine's";
    return { "King exploded": whose + " king fell with the rim.", "Kings exploded": "Both kings fell with the rim.",
      "King captured": whose + " king was taken.", "Time forfeit": whose + " time ran out.", Resigned: "You resigned.",
      "Time forfeit against a lone king": (G.turn === G.you ? "Your" : "The engine's") + " time ran out, but a lone king cannot win.",
      Checkmate: "Checkmate.", Stalemate: "Stalemate: there is no legal move.", "Threefold repetition": "The same position came up three times.",
      "50-move rule": "50 moves without a capture or a pawn move.", "Insufficient material": "Too few pieces are left to win." }[G.termination] || G.termination;
  }

  function draw() {
    if (!G || !tree || app.tab !== "play") return;
    const live = view === null, pos = live ? G : view.pos, my = G.turn === G.you, over = Boolean(G.result);
    const upto = live ? G.moves : tree.moves(view);
    app.stage({ pos: live ? G : { ...pos, legal: [] }, last: upto.at(-1) || "",
      movable: live && my && started() && !over && !G.paused,
      onMove: started() && !over ? mine : null,       // without it a finger on the board scrolls the page
      chance: showEval.checked && live ? share(G.score) : null, ...strips(follow(tree.start, upto)) });
    game.hidden = !form.hidden;
    back.hidden = !started();
    notice.hidden = !lostGame && !(started() && !over);
    notice.replaceChildren(...(!lostGame ? ["A new game ends the one you are playing."] : ["The server was started again, so your last game ended.",
      lostGame.moves.length ? el("button", { type: "button", onclick: guard(() => analyse(lostGame)) }, "Analyse it") : ""]));

    let head, text = "";
    if (over) { head = G.result === "1/2-1/2" ? "Draw" : (G.result === "1-0") === (G.you === "w") ? "You won" : "You lost"; text = ending(); }
    else if (gone) { head = "No connection"; text = gone[0].toUpperCase() + gone.slice(1); }
    else if (G.error) { head = "The engine stopped"; text = `The game and the clocks are kept. Reason: ${G.error}.`; }
    else if (G.paused) { head = "Paused"; }
    else {
      head = my ? "Your move" : "The engine is thinking";
      text = pausing ? "The game pauses after its move." : G.check ? (my ? "You are in check." : "The engine is in check.")
        : G.clocks && !G.ticking ? "The clocks start after the first move of each side." : "";
      text = [text, kingFalls()].filter(Boolean).join(" ");
    }
    if (status.textContent !== head) status.textContent = head;      // a screen reader says it once
    status.classList.toggle("over", over);
    why.textContent = text;
    why.className = !over && (gone || G.error) ? "why bad small" : "why muted small";
    older.hidden = live;

    const n = G.moves.length - G.first;     // your moves: every second one, back from now
    buttons.hidden = asking;
    sure.hidden = !asking;
    B.retry.hidden = !G.error || over;
    B.rematch.hidden = !over;
    B.undo.hidden = over;
    B.again.hidden = !over;
    B.undo.disabled = B.again.disabled = n < (my ? 2 : 1);
    B.pause.hidden = !G.clocks || over || Boolean(G.error);
    B.pause.textContent = G.paused ? "Continue" : pausing ? "Do not pause" : "Pause";
    B.resign.hidden = over || G.paused;      // Analyse has its place, or the row would need two lines
    B.analyse.hidden = copyPgn.hidden = !over && !G.paused;
    B.analyse.disabled = copyPgn.disabled = !G.moves.length;

    const at = view || tree.main().at(-1) || tree.root, had = list.dataset.of, key = treeOf + "|" + at.ply;
    if (had !== key) {
      list.dataset.of = key;
      tree.at = at;
      const moves = tree.list(guard(look));
      list.replaceChildren(G.moves.length ? moves : el("span.muted.small", {}, "No moves yet."));
      keepInView(moves);
    }
    thought();
    entitle();
  }

  // the engine's last search, from White's side; its line in chess notation comes from the server
  let thoughtOf = "";
  async function thought() {
    const s = showEval.checked ? G.score : null, key = JSON.stringify([showEval.checked, G.id, s]);
    if (key === thoughtOf) return;
    thoughtOf = key;
    if (!s) { info.replaceChildren(showEval.checked ? el("span.muted", {}, "The engine has not moved yet.") : ""); return; }
    const line = el("div.muted");
    info.replaceChildren(el("div", { title: "From White's side; 1.00 is about one pawn" }, el("b", {}, scoreText(s)),
      ` for White, depth ${s.depth}, ${count(s.nodes)} positions, ${(s.ms / 1000).toFixed(1)} s`), line);
    const before = G.moves.slice(0, G.moves.length - (G.turn === G.you ? 1 : 2)), pv = s.pv.slice(0, 8);
    try { line.textContent = (await api("position", { fen: G.start, moves: [...before, ...pv] })).san.slice(before.length).join(" "); }
    catch { line.textContent = pv.join(" "); }      // the line goes on after the end of the game
  }

  async function look(n) {
    const end = tree.main().at(-1) || tree.root;
    if (n === end) view = null;
    else { const t = tree; await t.position(n); if (t !== tree) return; view = n; }
    draw();
  }

  setInterval(() => { if (app.tab === "play" && G && G.ticking && !document.hidden) tick(); }, 100);

  return {
    async enter() {
      const s = await api("play");
      if (!G) form.hidden = Boolean(s.settings.color);
      await take(s, true);
    },
    leave() { if (!pausing) clearTimeout(timer); },
    draw,
    async step(way) {
      const all = [tree.root, ...tree.main()], i = view ? all.indexOf(view) : all.length - 1;
      await look(all[{ first: 0, prev: Math.max(0, i - 1), next: Math.min(all.length - 1, i + 1), last: all.length - 1 }[way]]);
    },
    async from(game) {     // {start, moves, fen}: play on from an analysed position
      from = game;
      start.value = game.fen;
      shape();
      await app.go("play");
      form.hidden = false;
      draw();
    },
  };
}

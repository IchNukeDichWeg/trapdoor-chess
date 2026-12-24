// play.js -- a game against the engine. The server has the game and the clocks.

import { api, clockText, copy, el, field, guard, numberField, remember, scoreText, count, select, share, value } from "./util.js";
import * as board from "./board.js";
import { Tree, keepInView } from "./tree.js";

const TIMES = [["60+0", "1 min"], ["60+1", "1 min + 1 s"], ["180+0", "3 min"], ["180+2", "3 min + 2 s"], ["300+0", "5 min"],
  ["300+3", "5 min + 3 s"], ["600+5", "10 min + 5 s"], ["own", "Own time"], ["none", "No clock"]];
const LEVELS = [["", "Full strength"], ["100000", "100,000 nodes"], ["20000", "20,000 nodes"], ["5000", "5,000 nodes"],
  ["1000", "1,000 nodes"], ["200", "200 nodes"], ["30", "30 nodes"], ["own", "Own limits"]];

export function makePlay(app, root) {
  let G = null, tree = null, got = 0, timer = 0, view = null, from = null;

  // the form ------------------------------------------------------------------------------
  const color = select([["w", "White"], ["b", "Black"], ["r", "Random"]]);
  const time = select(TIMES, "180+2");
  const base = numberField({ value: "5" }), inc = numberField({ value: "3" });
  const move = numberField({ value: "1" });
  const odds = el("input", { type: "checkbox" }), ebase = numberField({ value: "0.5" }), einc = numberField({ value: "0" });
  const level = select(LEVELS);
  const E = app.engineFields(["nodes", "depth", "net", "threads", "hash"]);
  const showEval = el("input", { type: "checkbox" });
  const start = numberField({ inputMode: "text", placeholder: "FEN (empty: the normal start)" });
  remember("play", { color, time, base, inc, move, odds, ebase, einc, level, showEval, ...E.inputs });

  const own = el("div.fields", {}, field("Minutes", base), field("Seconds per move", inc));
  const fixed = el("div.fields", {}, field("Engine seconds per move", move));
  const oddsRow = el("label.tick", {}, odds, "The engine gets another time");
  const oddsFields = el("div.fields", {}, field("Engine minutes", ebase), field("Engine seconds per move", einc));
  const limits = el("div.fields", {}, ...E.fields.slice(0, 2));
  const form = el("div.card", {},
    el("h2", {}, "New game"),
    el("div.fields", {}, field("You play", color), field("Time", time)), own, fixed,
    el("div.fields", {}, field("Engine strength", level, "Fewer nodes make it weaker"), E.fields[2]), limits,
    el("details.inner", {}, el("summary", {}, "More settings"),
      oddsRow, oddsFields, el("div.fields", {}, ...E.fields.slice(3)),
      el("div.row", {}, field("Start from", start))),
    el("div.row", {}, el("button.main", { onclick: guard(begin) }, "Start game"), el("button", { onclick: () => { form.hidden = true; draw(); } }, "Cancel")));
  const shape = () => {
    own.hidden = time.value !== "own";
    fixed.hidden = time.value !== "none";
    oddsRow.hidden = time.value === "none";
    oddsFields.hidden = !odds.checked || time.value === "none";
    limits.hidden = level.value !== "own";
  };
  form.addEventListener("change", shape);
  shape();
  form.hidden = true;

  // the game ------------------------------------------------------------------------------
  const status = el("div.status"), why = el("div.muted.small"), list = el("div"), info = el("div.small");
  const B = {
    fresh: el("button.main", { onclick: () => { form.hidden = false; draw(); } }, "New game"),
    undo: el("button", { onclick: act("undo") }, "Take back"),
    pause: el("button", { onclick: act("pause") }, "Pause"),
    resign: el("button", { onclick: act("resign") }, "Resign"),
    retry: el("button.main", { onclick: act("retry") }, "Try again"),
    analyse: el("button", { onclick: guard(() => app.pages.analyse.open({ fen: G.start, moves: G.moves, headers: headers() })) }, "Analyse"),
    pgn: el("button", { onclick: guard(async () => copy((await api("pgn", { fen: G.start, moves: G.moves, headers: headers() })).pgn, "PGN")) }, "Copy PGN"),
  };
  const game = el("div.card", {}, status, why, el("div.row", {}, B.retry, B.fresh, B.undo, B.pause, B.resign, B.analyse, B.pgn));
  root.append(form, game, el("div.card", {}, list, el("details.inner", { open: true }, el("summary", {}, "Engine"),
    el("label.tick", {}, showEval, "Show what the engine thinks"), info)));
  showEval.addEventListener("change", () => draw());

  function headers() {
    const d = new Date(), two = x => String(x).padStart(2, "0"), me = "You", it = app.info.name;
    const tc = G.settings.clock;
    return { White: G.you === "w" ? me : it, Black: G.you === "w" ? it : me, Date: `${d.getFullYear()}.${two(d.getMonth() + 1)}.${two(d.getDate())}`,
      Result: G.result || "*", ...(G.termination ? { Termination: G.termination } : {}), ...(tc ? { TimeControl: `${tc.base}+${tc.inc}` } : {}) };
  }

  function number(input, name, factor = 1) {
    const x = Number(value(input));
    if (value(input) === "" || Number.isNaN(x)) throw new Error(name + " needs a number");
    return x * factor;
  }

  async function begin() {
    const req = { color: color.value === "r" ? (Math.random() < 0.5 ? "w" : "b") : color.value, net: E.inputs.net.value,
      threads: value(E.inputs.threads), hash: value(E.inputs.hash), fen: start.value.trim() };
    if (from && from.fen === req.fen) Object.assign(req, { fen: from.start, moves: from.moves });
    if (time.value === "none") req.movetime = Math.round(number(move, "The time per move", 1000));
    else if (time.value === "own") req.clock = { base: number(base, "Minutes", 60), inc: number(inc, "Seconds per move") };
    else { const [b, i] = time.value.split("+"); req.clock = { base: Number(b), inc: Number(i) }; }
    if (req.clock && odds.checked) req.engine_clock = { base: number(ebase, "Engine minutes", 60), inc: number(einc, "Engine seconds per move") };
    if (level.value === "own") Object.assign(req, { nodes: value(E.inputs.nodes), depth: value(E.inputs.depth) });
    else req.nodes = level.value;
    const s = await api("play/new", req);
    form.hidden = true;
    board.show({ flipped: s.you === "b" });
    await take(s);
  }

  function act(what) { return guard(async () => take(await api("play/" + what, {}))); }

  // a new state from the server: the move list is built again only if the moves changed
  async function take(s) {
    if (G && s.at < G.at) return;       // an older answer that came late
    const old = G && [G.start, ...G.moves].join(), now = [s.start, ...s.moves].join();
    G = s;
    got = performance.now();
    if (old !== now) { const t = await Tree.of(s.start, s.moves); if (G !== s) return; tree = t; view = null; }
    draw();
    clearTimeout(timer);
    if (app.tab === "play") poll();
  }

  function poll() {
    if (G.result || G.paused || G.error) return;
    const engine = G.turn !== G.you;
    if (!engine && !G.ticking) return;
    timer = setTimeout(async () => {
      try { await take(await api("play")); } catch (e) { why.textContent = e.message; why.className = "bad small"; clearTimeout(timer); timer = setTimeout(poll, 2000); }
    }, engine ? 150 : 700);
  }

  async function mine(uci) {
    try { await take(await api("play/move", { uci })); }
    catch (e) { await take(await api("play")); throw e; }
  }

  function left(c) { return G.clocks[c] - (G.ticking === c ? (performance.now() - got) / 1000 : 0); }

  function strips() {
    const one = c => {
      const it = c !== G.you, out = [el("b", {}, it ? "Engine" : "You")];
      if (it) out.push(el("span.muted.small", {}, handicap()));
      if (G.clocks) {
        const t = left(c);
        out.push(el("span.clock" + (G.ticking !== c ? "" : t < 10 ? ".low" : ".on"), {}, clockText(t)));
      }
      return out;
    };
    return { white: one("w"), black: one("b") };
  }

  function handicap() {
    const s = G.settings, out = [];
    if (s.nodes) out.push(count(Number(s.nodes)) + " nodes");
    if (s.depth) out.push("depth " + s.depth);
    if (s.net && s.net !== "built-in net") out.push(s.net);
    if (!G.clocks && s.movetime) out.push(s.movetime / 1000 + " s per move");
    return out.join(", ");
  }

  function draw() {
    if (!G || app.tab !== "play") return;
    const live = view === null, pos = live ? G : view.pos, my = G.turn === G.you;
    app.stage({ pos: live ? G : { ...pos, legal: [] }, last: live ? G.moves[G.moves.length - 1] : view.uci,
      movable: live && my && !G.result && !G.paused, onMove: mine,
      chance: showEval.checked ? share(G.score) : null, ...strips() });
    status.className = "status" + (G.result || G.error ? " over" : "");
    why.className = "muted small";
    if (G.error) { status.textContent = "Engine error"; why.textContent = G.error; }
    else if (G.result) {
      const won = (G.result === "1-0") === (G.you === "w");
      status.textContent = G.result === "1/2-1/2" ? "Draw" : won ? "You win" : "The engine wins";
      why.textContent = `${G.result}, ${G.termination}`;
    } else {
      status.textContent = G.paused ? "Paused" : my ? "Your move" : "The engine thinks";
      why.textContent = !live ? "You look at an older position. Press the down arrow to go back to the game."
        : G.clocks && !G.ticking && !G.paused ? "The clocks start after the first move of each side." : G.check ? "Check" : "";
    }
    game.hidden = !form.hidden;
    B.retry.hidden = !G.error;
    B.undo.disabled = G.moves.length <= G.first;
    B.pause.hidden = !G.clocks || !!G.result;
    B.pause.textContent = G.paused ? "Go on" : "Pause";
    B.pause.disabled = !G.paused && !my;
    B.resign.hidden = !!G.result;
    B.analyse.disabled = B.pgn.disabled = !G.moves.length;
    if (view) tree.at = view; else if (tree) tree.at = tree.main().at(-1) || tree.root;
    const moves = tree.list(guard(look));
    list.replaceChildren(G.moves.length ? moves : el("span.muted.small", {}, "No moves yet."));
    keepInView(moves);
    const s = G.score;
    info.replaceChildren(!showEval.checked ? "" : s ? el("div", {}, el("b", {}, scoreText(s)), ` for White, depth ${s.depth}, ${count(s.nodes)} nodes, ${(s.ms / 1000).toFixed(1)} s`,
      el("div.mono.muted", {}, s.pv.slice(0, 8).join(" "))) : el("span.muted", {}, "It has not moved yet."));
  }

  async function look(n) {
    const end = tree.main().at(-1) || tree.root;
    if (n === end) view = null;
    else { await tree.position(n); view = n; }
    draw();
  }

  setInterval(() => {      // only the clocks; the server decides whose time is over
    if (app.tab !== "play" || !G || !G.ticking) return;
    const { white, black } = strips(), [a, b] = board.flipped() ? [white, black] : [black, white];
    document.getElementById("top").replaceChildren(...a);
    document.getElementById("bottom").replaceChildren(...b);
  }, 100);

  return {
    async enter() {
      const s = await api("play");
      if (!G) { board.show({ flipped: s.you === "b" }); form.hidden = s.moves.length > 0 && !s.result; }
      await take(s);
    },
    leave() { clearTimeout(timer); },
    draw,
    async step(way) {
      const all = [tree.root, ...tree.main()], i = view ? all.indexOf(view) : all.length - 1;
      await look(all[{ first: 0, prev: Math.max(0, i - 1), next: Math.min(all.length - 1, i + 1), last: all.length - 1 }[way]]);
    },
    async from(game) {     // {start, moves, fen}: play on from an analysed position
      from = game;
      start.value = game.fen;
      await app.go("play");
      form.hidden = false;
      form.querySelector("details").open = true;
      draw();
    },
  };
}

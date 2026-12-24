// simulate.js -- many quick games from one position, and what came out of them

import { api, el, field, guard, numberField, remember, select, span, value, wdlBar, toast } from "./util.js";
import { Tree } from "./tree.js";

const TIMES = [["clock:1+0.01", "1 s + 0.01 s"], ["clock:3+0.03", "3 s + 0.03 s"], ["clock:10+0.1", "10 s + 0.1 s"], ["clock:60+0.6", "1 min + 0.6 s"],
  ["move:20", "20 ms per move"], ["move:100", "100 ms per move"], ["own", "Own clock"], ["none", "Only nodes or depth"]];
const WHY = { "King exploded": "King fell with the rim", "Kings exploded": "Both kings fell" };

export function makeSimulate(app, root) {
  let tree = null, S = null, X = null, timer = 0, seen = "";
  const mine = () => S && S.total && tree && tree.start.start === S.fen;    // S is about the position shown

  const fen = numberField({ inputMode: "text", placeholder: "FEN (empty: the normal start)" });
  const games = numberField({ value: "200" }), time = select(TIMES, "clock:1+0.01");
  const base = numberField({ value: "5" }), inc = numberField({ value: "0.05" });
  const vary = numberField({ value: "4" }), within = numberField({ value: "40" }), workers = numberField({ value: String(Math.max(1, Math.floor(app.info.cores / 2))) });
  const A = app.engineFields(["engine", "net", "nodes", "depth"]), B = app.engineFields(["engine", "net", "nodes", "depth"]);
  remember("simulate", { games, time, base, inc, vary, within, workers });
  for (const [n, F] of [["simA", A], ["simB", B]]) remember(n, F.inputs);
  const own = el("div.fields", {}, field("Seconds per game", base), field("Seconds per move", inc));
  const go = el("button.main", { onclick: guard(start) }, "Start"), stop = el("button", { onclick: guard(async () => { await api("sim/stop", {}); poll(0); }) }, "Stop");
  const form = el("div.card", {}, el("h2", {}, "Play many games from a position"),
    field("Position", fen), el("div.fields", {}, field("Games", games), field("Time for each engine", time)), own,
    el("details.inner", {}, el("summary", {}, "Different engines or handicaps"),
      el("div.small.muted", {}, "If the two engines differ, they change colours after every game."),
      el("div.small", {}, "Engine A"), el("div.fields", {}, ...A.fields), el("div.small", {}, "Engine B"), el("div.fields", {}, ...B.fields)),
    el("details.inner", {}, el("summary", {}, "Variety and speed"),
      el("div.small.muted", {}, "The engine would often repeat itself. In the first plies it therefore picks at random among the moves that score close to the best one."),
      el("div.fields.three", {}, field("Varied plies", vary), field("Within centipawns", within), field("Games at once", workers, `1 to ${app.info.cores}. With a clock, more than half of the cores makes the engines slower.`))),
    el("div.row", {}, go, stop));
  form.children[2].style.marginTop = "10px";
  for (const d of form.querySelectorAll(".small")) d.style.margin = "6px 0";
  const shape = () => { own.hidden = time.value !== "own"; };
  form.addEventListener("change", shape);
  shape();
  fen.addEventListener("change", guard(() => look(fen.value.trim())));
  async function look(text) { tree = await Tree.of(text); await take(await api("sim")); }

  const head = el("div"), table = el("div"), list = el("div.scroll"), crumbs = el("div.small.muted");
  const result = el("div.card", { hidden: true }, el("h2", {}, "Result"), head);
  const next = el("div.card", { hidden: true }, el("h2", {}, "What was played, and how it went"), crumbs, table);
  const all = el("div.card", { hidden: true }, el("div.row", {}, el("h2", {}, "Games"), el("a", { href: "/api/sim.pgn", download: "simulation.pgn" }, "Download all as PGN")), list);
  all.querySelector("a").style.cssText = "margin-left:auto;color:var(--accent);font-size:13px";
  const other = el("div.card", {}, el("div.row", {}, el("span.small.muted", {}, "The last simulation began in another position."),
    el("button", { onclick: guard(async () => { fen.value = S.fen; await look(S.fen); }) }, "Show it")));
  root.append(form, other, result, next, all);

  async function start() {
    const req = { fen: fen.value.trim(), games: value(games), vary: value(vary), window: value(within), workers: value(workers), a: {}, b: {} };
    const [kind, x] = time.value.split(":");
    if (kind === "clock") { const [b, i] = x.split("+"); req.clock = { base: b, inc: i }; }
    if (kind === "own") req.clock = { base: value(base), inc: value(inc) };
    if (kind === "move") req.movetime = x;
    for (const [k, F] of [["a", A], ["b", B]]) for (const f in F.inputs) req[k][f] = F.inputs[f].tagName === "SELECT" ? F.inputs[f].value : value(F.inputs[f]);
    const s = await api("sim/start", req);
    tree = await Tree.of(s.fen);
    seen = "";
    await take(s);
  }

  // the explorer asks again when games were added or the position changed
  async function take(s) {
    S = s;
    const t = tree, at = t.at, now = [s.id, s.done, s.fen, ...t.moves()].join();
    if (mine() && now !== seen) {
      const x = await api("sim/explore", { moves: t.moves() });
      if (tree === t && t.at === at && S === s) { X = x; seen = now; }
    }
    if (S !== s) return;
    draw();
    if (s.error && mine()) toast(s.error);
    if (s.running) poll(700);
  }
  function poll(ms) {
    clearTimeout(timer);
    timer = setTimeout(guard(async () => { if (app.tab === "simulate") await take(await api("sim")); }), ms);
  }
  async function moved() { await tree.position(); if (mine()) await take(await api("sim")); else draw(); }

  const pct = x => (100 * x).toFixed(1) + " %";
  const scored = (w, d, l, m) => `${pct((w + d / 2) / (w + d + l || 1))}${m === null ? "" : " \u00b1 " + (100 * m).toFixed(1)}`;

  function draw() {
    if (app.tab !== "simulate" || !tree || !tree.at.pos) return;
    const has = mine() && X, n = has ? X.next.reduce((s, r) => [s[0] + r.wdl[0], s[1] + r.wdl[1], s[2] + r.wdl[2]], [0, 0, 0]) : [0, 0, 0];
    const sum = n[0] + n[1] + n[2];
    app.stage({ pos: tree.at.pos, last: tree.at.uci, chance: sum ? (n[0] + n[1] / 2) / sum : null, movable: true,
      onMove: async uci => { await tree.play(uci); await moved(); },
      arrows: has ? X.next.slice(0, 3).map(r => ({ uci: r.uci, strength: 0.2 + 0.6 * r.wdl.reduce((a, b) => a + b) / (sum || 1) })) : [] });
    go.disabled = !!(S && S.running);
    stop.hidden = !(S && S.running);
    other.hidden = !S || !S.total || !!mine();
    result.hidden = next.hidden = all.hidden = !has;
    if (!has) return;
    const [w, d, l] = S.white, rows = [["White's score", scored(w, d, l, S.white_margin)], ["White wins, draws, Black wins", `${w}, ${d}, ${l}`]];
    if (!S.same) rows.push(["Engine A's score", scored(...S.a, S.a_margin)], ["A wins, draws, B wins", S.a.join(", ")], ["A", S.names[0]], ["B", S.names[1]]);
    if (S.done) rows.push(["Average length", S.plies.toFixed(0) + " plies"], ["Different games", `${S.distinct} of ${S.done}`]);
    for (const [k, c] of S.why) rows.push([WHY[k] || k, `${c} (${Math.round(100 * c / S.done)} %)`]);
    const time = S.running ? `${S.done} of ${S.total} games, ${span(S.seconds)}` + (S.eta === null ? "" : `, about ${span(S.eta)} left, ${(S.done / S.seconds).toFixed(1)} games/s`)
      : `${S.done} of ${S.total} games in ${span(S.seconds)}`;
    const bar = el("div.meter", {}, el("div"));
    bar.firstElementChild.style.width = 100 * S.done / S.total + "%";
    bar.style.margin = "6px 0 12px";
    head.replaceChildren(el("div.small.muted", {}, time), bar, S.done ? wdlBar(w, d, l) : "",
      el("table", {}, rows.map(([a, b]) => el("tr", {}, el("td.muted", {}, a), el("td.num", {}, b)))),
      ...(S.done && S.distinct < 0.7 * S.done ? [el("div.small.bad", {}, "Many games are the same. Raise the varied plies for a better picture.")] : []));

    crumbs.textContent = (tree.at === tree.root ? "Start of the games" : "After " + tree.path().map(m => m.san).join(" ")) + `: ${X.n} game${X.n === 1 ? "" : "s"}. Click a move to go on, or step back with the left arrow.`;
    table.replaceChildren(X.next.length ? el("table", {}, el("tr", {}, el("th", {}, "Move"), el("th.num", {}, "Games"), el("th.num", {}, "White"), el("th", {}, "")),
      X.next.map(r => { const c = r.wdl.reduce((a, b) => a + b), bar = el("td", {}, wdlBar(...r.wdl)); bar.style.cssText = "width:45%;padding-left:12px";
        return el("tr.go", { onclick: guard(async () => { await tree.play(r.uci); await moved(); }) }, el("td", {}, r.san), el("td.num", {}, String(c)), el("td.num", {}, pct((r.wdl[0] + r.wdl[1] / 2) / c)), bar); })) : "");
    list.replaceChildren(el("table", {}, X.games.map(g => el("tr.go", { title: "Open in Analyse", onclick: guard(async () => app.pages.analyse.open(await api("sim/game", { id: g.id }))) },
      el("td", {}, `${g.id + 1}.`), el("td", {}, g.result), el("td", {}, WHY[g.why] || g.why), el("td.num", {}, `${g.plies} plies`)))));
  }

  return {
    async enter() {
      const s = await api("sim");
      if (!tree) { if (s.total) fen.value = s.fen; tree = await Tree.of(s.total ? s.fen : fen.value.trim()); }
      await take(s);
    },
    leave() { clearTimeout(timer); },
    draw,
    async step(way) {
      const to = { first: tree.root, prev: tree.at.up || tree.root, next: tree.at.kids[0] || tree.at, last: tree.end() }[way];
      if (to !== tree.at) { tree.at = to; await moved(); }
    },
    async from(text) {
      fen.value = text;
      tree = await Tree.of(text);
      await app.go("simulate");
    },
  };
}

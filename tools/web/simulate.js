// simulate.js -- many quick games from one position, and what came out of them.
// Two views: the form (the board shows the position the games will start from) and the results
// of one simulation (the board steps through the moves that were played). The server keeps the
// last simulations; run is the one on show, or null for the form.

import { api, choice, el, field, guard, hush, numberField, refocus, remember, select, span, value, wdlBar, whole, why, toast } from "./util.js";
import { Tree } from "./tree.js";
import { prefs } from "./prefs.js";

const TIMES = [["clock:1+0.01", "1 s per side + 0.01 s a move"], ["clock:3+0.03", "3 s per side + 0.03 s a move"], ["clock:10+0.1", "10 s per side + 0.1 s a move"],
  ["clock:60+0.6", "1 min per side + 0.6 s a move"], ["move:20", "0.02 s for every move"], ["move:100", "0.1 s for every move"],
  ["own", "Custom"], ["none", "No clock, limits below"]];
const RESULTS = [["", "Every result"], ["1-0", "White won"], ["1/2-1/2", "Draw"], ["0-1", "Black won"]];
const FEW = 20;         // fewer different games than this: the score of a move is mostly luck
const ENOUGH = 30;      // from so many different games on there is a verdict
const PAGE = 50;        // games in the list at once

const many = (n, what) => `${n.toLocaleString("en-GB")} ${what}${n === 1 ? "" : "s"}`;
const sum = a => a.reduce((x, y) => x + y, 0);
const mean = w => (w[0] + w[1] / 2) / (sum(w) || 1);
const pct = x => (100 * x).toFixed(1);
const scored = (w, m) => `${pct(mean(w))}%` + (m === null ? "" : ` \u00b1\u00a0${pct(m)}`);
const range = (w, m) => [Math.max(0, mean(w) - m), Math.min(1, mean(w) + m)];
// an estimate does not know the seconds after the first minutes
const about = s => s < 90 || s >= 3600 ? span(Math.max(1, s)) : Math.round(s / 60) + " min";
const note = (...kids) => el("p.sim-note", {}, ...kids);

// the 95% range on a line from 0 to 100%, with a mark at 50 %
function rangeBar(w, m) {
  const [lo, hi] = range(w, m), bar = el("i"), dot = el("b");
  bar.style.cssText = `left:${100 * lo}%;width:${100 * (hi - lo)}%`;
  dot.style.left = 100 * mean(w) + "%";
  return el("div.sim-range", { title: `${Math.round(100 * lo)} to ${Math.round(100 * hi)}%` }, bar, dot);
}

export function makeSimulate(app, root) {
  let tree = null, run = null, S = null, X = null, timer = 0, asked = 0, seen = "", drawn = "", skip = 0, order = "games", lost = false;
  let tries = [], from = "";              // the moves to compare, {uci, san}, and the position they belong to
  let begun = false;                      // the page was open before, or another page sent a position
  let shown = "";                         // the FEN in the field that the board shows
  const running = () => S && S.runs.find(r => r.running);

  // new content for a box, but the keyboard stays where it was
  function fill(box, ...kids) {
    const key = box.contains(document.activeElement) && document.activeElement.dataset.key;
    box.replaceChildren(...kids.flat().filter(Boolean));
    const again = key && [...box.querySelectorAll("[data-key]")].find(e => e.dataset.key === key);
    if (again) again.focus({ preventScroll: true });
  }

  // the form ------------------------------------------------------------------------------
  const cores = app.info.cores, few = Math.max(1, Math.floor(cores / 4));
  const fen = numberField({ inputMode: "text", spellcheck: false });
  const games = numberField({ value: "200", inputMode: "numeric" }), time = select(TIMES, "clock:1+0.01");
  const base = numberField({ value: "5" }), inc = numberField({ value: "0.05" });
  const vary = numberField({ value: "4" }), within = numberField({ value: "40" }), workers = numberField({ value: String(few), inputMode: "numeric" });
  const A = app.engineFields(["engine", "net", "nodes", "depth"]), B = app.engineFields(["engine", "net", "nodes", "depth"]);
  remember("simulate", { games, time, base, inc, vary, within, workers });
  for (const [n, F] of [["simA", A], ["simB", B]]) remember(n, F.inputs);
  const own = el("div.fields", {}, field("Seconds per side", base), field("Extra seconds per move", inc));
  const go = el("button.main", { onclick: guard(start) }, "Start simulation"), guess = el("span.small.muted"), busy = el("div.row");
  const goal = choice("goal", "What do you want to know?", [["who", "Who is better"], ["which", "Which move is best"]], "who", 2);
  const comparing = () => goal.value === "which", chosen = el("div.sim-tries", { translate: false }), pickHint = note(), picks = el("div", { hidden: true }, chosen, pickHint);
  goal.addEventListener("change", () => draw());
  const perMove = field("Games", games, "1 to 20,000");
  const over = el("div.small.bad"), crowded = el("div.small.bad");
  const handicaps = el("details.inner", {}, el("summary", {}, "Different engines or handicaps"),
    note("Give one side fewer positions or less depth, another version or another neural net. If A and B differ, they swap colours after every game."),
    el("h3.side", {}, "Engine A"), el("div.fields", {}, ...A.fields), el("h3.side", {}, "Engine B"), el("div.fields", {}, ...B.fields));
  // the browser kept them from the last visit: nobody should play with a handicap and not see it
  const sides = [A.inputs, B.inputs];
  handicaps.open = sides.some(f => f.nodes.value || f.depth.value || f.engine.selectedIndex || f.net.selectedIndex);
  time.addEventListener("change", () => { if (time.value === "none") handicaps.open = true; });
  const form = el("div.card.sim-form", {}, el("h2", {}, "Play many games from one position"),
    note("The engine plays both sides. The results show who does better from here, and with which moves. To compare two openings, simulate each one: the results stay in a list."),
    goal,
    field("Position (FEN), or make moves on the board", fen),
    el("div.row", {}, el("button", { onclick: guard(() => setUp("")) }, "Start position"),
      el("button", { onclick: guard(() => app.pages.analyse.setUp(tree.at.pos, async f => { if (f) await setUp(f); await app.go("simulate"); })) }, "Set up a position")),
    over, picks,
    el("div.fields.sim-main", {}, perMove, field("Speed", time)), own,
    el("div.row", {}, go, guess), busy,
    handicaps,
    el("details.inner", {}, el("summary", {}, "Variety and games at once"),
      note("Without variety the engine would repeat the same game. So in the first half-moves (a half-move is one move by one side) it picks at random among the moves it finds almost as good as the best one, at most six in each position. A move that is missing in the results was not tried."),
      el("div.fields", {}, field("Random half-moves", vary, "0 to 40. With 0 most games are the same."),
        field("At most this much worse (hundredths of a pawn)", within, "40 means that a move may cost up to 0.4 pawns")),
      el("div.fields", {}, field(`Games at once (1 to ${cores})`, workers)),
      note(`One game keeps one core busy. This computer has ${cores}; a quarter of them, ${few}, leaves it free for other work. More is faster, but with a clock the engines then disturb each other and get less out of their time.`), crowded));

  // the first field with a value that cannot be used, and what belongs in it; the server checks again
  const TWO = "Choose at least two moves to compare: make them on the board.";
  function wrong() {
    if (comparing() && tries.length < 2) return [goal.querySelector("input:checked"), TWO];
    const own = time.value === "own", list = [[games, comparing() ? "Games for each move" : "Games", 1, comparing() ? Math.floor(20000 / tries.length) : 20000], own && [base, "Seconds per side", 0.1, 36000, true], own && [inc, "Extra seconds per move", 0, 600, true]];
    for (const f of sides) {
      const who = f === A.inputs ? "Engine A, " : "Engine B, ";
      if (f.nodes.value.trim()) list.push([f.nodes, who + "positions per move", 1, 1e12]);
      if (f.depth.value.trim()) list.push([f.depth, who + "depth", 1, 100]);
      if (time.value === "none" && !f.nodes.value.trim() && !f.depth.value.trim()) return [f.nodes, "Without a clock both engines need a limit: set the positions per move or the depth."];
    }
    list.push([vary, "Random half-moves", 0, 40], [within, "At most this much worse", 0, 1000], [workers, "Games at once", 1, cores]);
    for (const [i, name, low, high, part] of list.filter(Boolean)) {
      const x = part ? value(i) : whole(i);
      if (!(part ? /^(\d+\.?\d*|\.\d+)$/ : /^\d+$/).test(x) || Number(x) < low || Number(x) > high)
        return [i, `${name}: enter a ${part ? "" : "whole "}number from ${low} to ${high.toLocaleString("en-GB")}.`];
    }
    return null;
  }

  const num = i => Number(whole(i));
  function settings() {
    const req = { games: whole(games), vary: whole(vary), window: whole(within), workers: whole(workers), a: {}, b: {} };
    const [kind, x] = time.value.split(":");
    if (kind === "clock") { const [b, i] = x.split("+"); req.clock = { base: b, inc: i }; }
    if (comparing()) req.tries = tries.map(m => m.uci);
    if (kind === "own") req.clock = { base: value(base), inc: value(inc) };
    if (kind === "move") req.movetime = x;
    for (const [k, F] of [["a", A], ["b", B]]) for (const f in F.inputs) req[k][f] = F.inputs[f].tagName === "SELECT" ? F.inputs[f].value : whole(F.inputs[f]);
    return req;
  }

  // how long one game takes at one speed, measured here before; the page keeps it
  // few pieces make short games, so their number counts too
  const speed = req => JSON.stringify([req.clock || req.movetime || "", req.a, req.b, Math.round(tree.at.pos.board.filter(Boolean).length / 4), !!tree.at.pos.dropped]);
  // the search for the first moves: up to 500,000 positions for each position, up to 100,000 for each game, about 2 million a second
  function choosing(n, w) {
    let all = 0;
    const most = sides.reduce((s, f) => s + Math.min(5e5, 6 * num(f.nodes) || 5e5), 0) / 2;      // a limit counts for each of the six lines
    const first = comparing() ? tries.length : 1;
    for (let k = 0; k < num(vary) && k < 40; k++) all += Math.min(most * first * 3 ** k, 1e5 * Math.max(n, 20));
    return all / 2e6 / w;
  }
  let rates = {};
  try { rates = JSON.parse(localStorage.getItem("simrates")) || {}; } catch { /* a new browser */ }
  let mine = null;                        // the speed of the simulation that this page started
  function learn(r) {
    if (!mine || r.id !== mine.id || r.running || r.done < 5) return;
    delete rates[mine.key];
    rates[mine.key] = r.played * r.workers / r.done;       // without the search for the first moves
    for (const k of Object.keys(rates).slice(0, -30)) delete rates[k];
    try { localStorage.setItem("simrates", JSON.stringify(rates)); } catch { /* private window */ }
    mine = null;
  }

  function shape() {
    own.hidden = time.value !== "own";
    const req = settings(), n = num(games) * (comparing() ? tries.length : 1), w = Math.min(num(workers), n), rate = rates[speed(req)], first = choosing(n, w);
    // measured: 2.4 s a game at 1+0.01, 5.2 s at 3+0.03, 1.3 s at 20 ms a move; games of 60 to 100 plies
    const rough = req.clock ? 0.75 * (2 * Number(req.clock.base) + 80 * Number(req.clock.inc)) : req.movetime ? 80 * req.movetime / 1000 : 0, limited = sides.some(f => f.nodes.value.trim() || f.depth.value.trim());
    crowded.textContent = req.clock && num(workers) > cores / 2 ? "With a clock, more than half of the cores is too much for a fair result." : "";
    guess.textContent = !(n > 0 && w > 0) ? "" : rate ? `About ${about(rate * n / w + first)}, measured in your last games at this speed`
      : rough && !limited ? `Roughly ${about(rough * n / w + first)}. The first games will tell more exactly.` : "The time left shows after the first games";
  }
  form.addEventListener("input", shape);
  form.addEventListener("change", shape);
  fen.addEventListener("change", guard(readFen));
  fen.addEventListener("keydown", e => { if (e.key === "Enter") guard(readFen)(); });
  async function readFen() { if (fen.value.trim() !== shown) await setUp(fen.value.trim()); }

  async function setUp(text) {            // the form, with this position on the board
    shown = "";                           // the field may hold something that cannot be read
    showForm(await fresh(text));
  }
  // before: the moves that led to the first position of this tree, when a simulation began after some
  async function fresh(text, before) {
    const t = await Tree.of(text);
    t.before = before || { fen: t.start.start, moves: [] };
    return t;
  }
  function showForm(t = tree) {
    tree = t;
    run = X = null;
    seen = "";
    asked++;                              // the answer on its way is for the results
    draw();
    if (running()) guard(refresh)();
  }

  async function start() {
    const bad = wrong();
    if (bad) {
      const box = bad[0].closest("details");
      if (box) box.open = true;
      bad[0].focus();
      bad[0].scrollIntoView({ block: "center" });     // the message is at the bottom
      throw new Error(bad[1]);
    }
    go.disabled = true;
    try {
      await readFen();
      if (comparing() && tries.length < 2) throw new Error(TWO);       // a new position has no moves yet
      const req = settings();
      let s;
      try { s = await api("sim/start", { ...req, fen: tree.before.fen, moves: [...tree.before.moves, ...tree.moves()] }); }
      catch (e) { await refresh(); throw e; }       // another window may have started one: then show it
      hush();
      mine = { id: s.id, key: speed(req) };
      await open(s.id, s);
    } finally { go.disabled = false; }
  }

  // the results ---------------------------------------------------------------------------
  const top = el("div"), stop = el("button", { onclick: guard(async () => { await api("sim/stop", { run }); await refresh(); }) }, "Stop");
  const state = el("div.small.muted"), meter = el("div.meter", { role: "progressbar", ariaLabel: "Simulation" }, el("div")), head = el("div");
  const again = el("button.main", { onclick: guard(() => { tree.at = tree.root; showForm(); toTop(form); refocus(go); }) }, "New simulation");
  const result = el("div.card.sim-result", {}, top, state, meter, head, el("div.row", {}, stop, again));

  const crumbs = el("div.sim-crumbs", { translate: false }), table = el("div", { translate: false }), hint = note();
  const sorts = ["games", "score"].map(k => el("button", { onclick: () => { order = k; drawn = ""; draw(); } }));
  const next = el("div.card", {}, el("div.row", {}, el("h2", {}, "Moves"), el("div.sim-sort", {}, ...sorts)), crumbs, table, hint);

  const ends = el("div"), facts = el("div");
  const how = el("div.card", {}, el("h2", {}, "How the games ended"), ends, facts);

  const byResult = select(RESULTS, ""), byWhy = select([["", "Every ending"]], "");
  for (const s of [byResult, byWhy]) s.addEventListener("change", guard(() => { skip = 0; return refresh(); }));
  byResult.setAttribute("aria-label", "Result");
  byWhy.setAttribute("aria-label", "How the game ended");
  const all = el("a", { download: "simulation.pgn" }, "Download all as PGN"), list = el("div.scroll");
  const less = el("button", { onclick: guard(() => turn(-PAGE)) }, "Previous"), more = el("button", { onclick: guard(() => turn(PAGE)) }, "Next"), where = el("span.small.muted");
  const pages = el("div.row", {}, less, more, where);
  const listed = el("div.card.sim-games", {}, el("div.row", {}, el("h2", {}, "Games"), all), el("div.fields", {}, byResult, byWhy), list, pages);
  const turn = by => { skip += by; list.scrollTop = 0; return refresh(); };

  const runs = el("div"), compare = el("div.card", {}, el("h2", {}, "Recent simulations"), runs);
  for (const c of [form, result, next, how, listed, compare]) c.hidden = true;        // until the server has answered
  root.append(form, result, next, how, listed, compare);
  // for a screen reader: only the start and the end. At the top, because lower down it makes the window scroll
  const told = el("div.unseen", { role: "status" });
  result.prepend(told);
  // a click far down in the page opens something at its top
  function toTop(card) {
    root.closest("aside").scrollTop = 0;
    if (card.getBoundingClientRect().top < 0) card.scrollIntoView();
  }

  // a list that changes between press and release would swallow the click
  let pressed = 0, late = false;          // late: an answer came in between and is not drawn yet
  const release = () => { clearTimeout(pressed); pressed = 0; if (late) { late = false; draw(); } };
  // the menu of a select takes the release away, so a press ends by itself too
  root.addEventListener("pointerdown", () => { clearTimeout(pressed); pressed = setTimeout(release, 2000); });
  for (const e of ["pointerup", "pointercancel"]) window.addEventListener(e, () => { if (pressed) setTimeout(release); });     // the click comes first

  async function open(id, s = S) {
    const r = s.runs.find(x => x.id === id), t = await fresh(r.fen, { fen: r.root, moves: r.moves });
    S = s;
    run = id;
    tree = t;
    X = null;
    goal.value = r.tries.length ? "which" : "who";
    tries = r.tries.map(({ uci, san }) => ({ uci, san }));
    from = t.root.pos.fen;
    seen = drawn = byResult.value = byWhy.value = "";
    skip = 0;
    await refresh();
    toTop(result);
    refocus(stop.hidden ? again : stop);
  }

  // ask the server and draw; an answer to an older question is not used
  async function refresh() {
    clearTimeout(timer);
    const mark = ++asked;
    try {
      const s = await api("sim");
      if (mark !== asked) return;
      lost = false;
      S = s;
      const r = run && s.runs.find(x => x.id === run);
      if (run && !r) { showForm(); toast("This simulation is gone: the server was started again, or newer ones took its place."); }
      if (r) {
        learn(r);
        const t = tree, q = { run, moves: t.moves(), result: byResult.value, why: byWhy.value, skip }, now = JSON.stringify([q, r.done]);
        if (now !== seen) {
          const x = await api("sim/explore", q);
          if (mark !== asked) return;
          X = x;
          seen = now;
        }
      }
    } catch (e) {
      if (mark !== asked) return;
      if (!lost) toast(e.message);
      lost = true;
    }
    draw();
    if (app.tab === "simulate" && (lost || running())) timer = setTimeout(guard(refresh), lost ? 3000 : 700);
  }

  window.addEventListener("focus", () => { if (app.tab === "simulate" && tree && S) guard(refresh)(); });      // another window may have begun one

  async function moved() {
    await tree.position();
    skip = 0;
    if (run) await refresh(); else draw();
  }
  const play = async uci => { await tree.play(uci); await moved(); };
  // in the form of a comparison a move on the board is one more candidate; the position stays
  async function add(uci) {
    const node = tree.at, fen = node.pos.fen;
    if (tries.some(m => m.uci === uci)) return;
    if (tries.length >= 6) throw new Error("Six moves are the most. Take one out first.");
    const p = await api("position", { fen: tree.before.fen, moves: [...tree.before.moves, ...tree.moves(), uci] }), san = p.san.at(-1);
    if (p.result) throw new Error(`${san} ends the game at once, so there is nothing to simulate.`);
    if (tree.at !== node || from !== fen || tries.length >= 6 || tries.some(m => m.uci === uci)) return;      // meanwhile
    tries.push({ uci, san });
    draw();
  }

  // drawing -------------------------------------------------------------------------------
  function draw() {
    if (app.tab !== "simulate" || !tree || !tree.at.pos || !S) return;
    const pos = tree.at.pos, r = run && S.runs.find(x => x.id === run), rows = r && X ? sorted(X.next, pos.turn, r.same) : [];
    if (!r && from !== pos.fen) { from = pos.fen; tries = []; }
    const pick = !r && comparing(), versus = r && r.tries.length && tree.at === tree.root;
    const wdl = rows.reduce((s, m) => s.map((v, i) => v + m.wdl[i]), [0, 0, 0]), n = sum(wdl);
    const sure = rows.filter(m => m.effective >= FEW), best = pick ? tries : versus ? r.tries.filter(m => m.judged && !m.behind).slice(0, 3) : (sure.length ? sure : order === "games" ? rows : []).slice(0, 3);
    app.stage({ pos, last: tree.at.uci, chance: n && !versus ? mean(wdl) : null, movable: true, onMove: pick ? add : play,
      arrows: pick || prefs.arrows && (!r || r.same || versus) ? best.map((m, i) => ({ uci: m.uci, strength: pick ? 0.6 : [0.8, 0.45, 0.25][i] })) : [] });
    form.hidden = !!r;
    for (const c of [result, next, how, listed]) c.hidden = !r;
    if (r) { result.hidden = false; next.hidden = how.hidden = listed.hidden = !X || !r.done; if (versus) next.hidden = true; }     // its moves are in the result
    if (pressed) { late = true; return; }
    drawRuns();
    if (!r) return drawForm();
    drawResult(r);
    const now = seen + order + r.running;
    if (X && r.done && now !== drawn) { drawn = now; drawMoves(rows, n, r.same); drawEnds(r); drawGames(r); }
  }

  function drawForm() {
    const pos = tree.at.pos, active = running();
    if (shown !== pos.fen) fen.value = shown = pos.fen;
    over.textContent = pos.result ? `The game is over in this position (${why(pos.termination)}). Choose another one.` : "";
    go.disabled = !!(pos.result || active);
    picks.hidden = !comparing();
    perMove.firstChild.textContent = comparing() ? "Games for each move" : "Games";
    perMove.title = comparing() ? `1 to ${Math.floor(20000 / (tries.length || 1)).toLocaleString("en-GB")}` : "1 to 20,000";
    fill(chosen, tries.map(m => el("button", { "data-key": "t" + m.uci, title: "Take it out", ariaLabel: `Take ${m.san} out`, onclick: () => { tries = tries.filter(x => x !== m); draw(); refocus(chosen.querySelector("button") || go); } }, m.san + " \u00d7")));
    pickHint.textContent = (tries.length ? "" : "Make the moves on the board that you want to compare, two to six. ")
      + (tries.length === 1 ? "Make at least one more move on the board." : tries.length > 1 && tries.length < 6 ? "Make another move on the board to add it. " : "")
      + (tries.length ? "" : "To compare moves in a later position, go there first with \u201cWho is better\u201d.");
    fill(busy, active && el("span.small.muted", {}, "A simulation is running."), active && el("button", { "data-key": "busy", onclick: guard(() => open(active.id)) }, "Show it"));
    busy.hidden = !active;
    shape();
  }

  // which of the compared moves is best, in words; the server says which ones are behind
  function choiceOf(r) {
    const now = r.running ? ", so far" : "", judged = r.tries.filter(m => m.judged), thin = r.tries.filter(m => !m.judged);
    const names = l => l.map(m => m.san).reduce((s, x, i) => s + (i ? i === l.length - 1 ? " and " : ", " : "") + x, "");
    const few = thin.length ? ` ${names(thin)}: fewer than ${FEW} different games, too few to judge.` : "";
    if (judged.length < 2) return ["Too few different games to say" + now, `A move needs ${FEW} different games.` + (r.running ? "" : " Play more games for each move, or raise the random half-moves.")];
    const equal = judged.filter(m => !m.behind), worse = judged.filter(m => m.behind);
    if (equal.length === 1) return [(thin.length ? `${equal[0].san} is better than ${names(worse)}` : `${equal[0].san} is the best of these moves`) + now, "The difference is too large for luck (95% certainty)." + few];
    return [(worse.length ? `${names(equal)} are ahead` : "No clear difference") + now,
      (worse.length ? `${names(worse)} ${worse.length === 1 ? "is" : "are"} clearly worse. ` : "") + `Between ${names(equal)} the difference can be luck. Four times as many games halve the margins.` + few];
  }

  // the one move that is better than all others, or nothing
  function bestOf(r) {
    const front = r.tries.filter(m => !m.behind);
    return front.length === 1 && r.tries.every(m => m.judged) ? front[0] : null;
  }

  function versusTable(r) {
    const black = r.fen.split(" ")[1] === "b", own = w => black ? [w[2], w[1], w[0]] : w, best = bestOf(r);
    return el("table.sim-versus", { translate: false }, el("tr", {}, el("th", {}, "Move"), el("th.num", {}, "Games"), el("th.num", { title: "With its 95% margin" }, `${black ? "Black" : "White"}'s score`), el("th", {}, ""), el("th", {}, "")),
      r.tries.map(m => { const w = own(m.wdl), n = sum(w);
        return el("tr.go" + (m.judged ? "" : ".sim-few"), { title: `White wins ${m.wdl[0]}, draws ${m.wdl[1]}, Black wins ${m.wdl[2]}`, onclick: guard(async () => { tree.at = tree.root; await play(m.uci); refocus(crumbs.querySelector("button")); }) },
          el("td", {}, el("button.sim-link", { "data-key": "v" + m.uci }, m.san)), el("td.num", {}, String(n)),
          el("td.num", {}, !n ? "" : m.distinct === 1 && n > 1 ? `${pct(mean(w))}%` : scored(w, m.margin)), el("td.sim-bar", {}, n && m.distinct > 1 ? rangeBar(w, m.margin) : ""),
          el("td.small", {}, !n ? "" : m.distinct === 1 && n > 1 ? "always the same game" : !m.judged ? "too few" : m.behind ? "worse" : best && m === best ? "best" : "")); }));
  }

  // White's part of the points in words, or A's if the engines differ: that is the first question then
  function verdict(r) {
    if (r.tries.length) return choiceOf(r);
    const [w, m, who, x, y, better] = r.same ? [r.white, r.white_margin, "White's", "White", "Black", "better"] : [r.a, r.a_margin, "A's", "A", "B", "stronger"];
    const [lo, hi] = range(w, m), worth = Math.min(r.distinct, r.effective), text = `between ${Math.round(100 * lo)} and ${Math.round(100 * hi)}%.`, ahead = lo > 0.5 ? x : hi < 0.5 ? y : "";
    const won = r.same ? "" : `A won ${w[0]}, drew ${w[1]} and lost ${w[2]}. `, now = r.running ? ", so far" : "";
    if (r.done > 1 && r.distinct === 1) return ["The same game every time" + now, `The engine played one game ${r.done} times. It says little about the position.`];
    if (worth < ENOUGH) return [ahead ? `${ahead} looks ${better}${now}` : "Too few different games to say" + now,
      won + (r.distinct < ENOUGH ? `Only ${many(r.distinct, "different game")}` : `A few games came again and again, so all of them say as much as ${many(Math.round(worth), "different game")}`)
        + `: too few for a verdict, which needs ${ENOUGH}. ${who} true score can be anywhere ${text}`];
    if (ahead) return [`${ahead} is ${better} here${now}`, won + `With 95% certainty ${who} true score is ${text}`];
    if (m <= 0.05 && (lo < 0.45 || hi > 0.55)) return [`${mean(w) > 0.5 ? x : y} may be slightly ${better}${now}`, won + `${who} true score is ${text}`];
    if (m <= 0.05) return [(r.same ? "About equal" : "A and B are about equal") + now, won + `${who} true score is ${text}`];
    return ["Too few games to say" + now, won + `${who} true score can be anywhere ${text} Four times as many different games halve the margin.`];
  }

  const place = r => r.line.length ? numbered(r) : r.root === app.info.start ? "Start position" : r.fen;
  function numbered(r) {                  // the moves that led to the position
    const black = r.root.split(" ")[1] === "b" ? 1 : 0, first = Number(r.root.split(" ")[5]);
    return (r.root === app.info.start ? "" : "Own position, ") + r.line.map((s, i) => { const k = i + black; return (k % 2 ? i ? "" : `${first}... ` : `${first + k / 2}. `) + s; }).join(" ");
  }
  const tempo = r => r.clock ? `${r.clock[0]} s + ${r.clock[1]} s` : r.movetime ? `${r.movetime / 1000} s a move` : "no clock";

  function drawResult(r) {
    fill(top, el("h2.sim-place", { title: r.fen }, place(r)),
      r.same ? r.names[0] !== "this version" && el("div.small.muted", {}, "Both sides: " + r.names[0]) : el("div.small.muted", {}, `A: ${r.names[0]}. B: ${r.names[1]}.`));
    const rate = r.done / r.played, speed = rate >= 1 ? `${rate.toFixed(1)} games/s` : `${span(1 / rate)} per game`;
    state.textContent = lost ? "The server does not answer. Trying again."
      : r.running && !r.playing && r.ply ? `Choosing the first moves: half-move ${r.ply} of ${r.vary}`
        : r.running ? `${r.done} of ${many(r.total, "game")}, ${tempo(r)}` + (r.eta === null ? ", measuring the speed" : `, about ${about(r.eta)} left (${speed})`)
          : r.done + r.faults < r.total ? `Stopped after ${r.done} of ${many(r.total, "game")}, ${tempo(r)}` : `${many(r.done, "game")} in ${span(Math.max(1, r.seconds))}, ${tempo(r)}`;
    meter.hidden = !r.running || !r.playing;
    meter.firstElementChild.style.width = 100 * (r.done + r.faults) / r.total + "%";
    meter.setAttribute("aria-valuenow", Math.round(100 * (r.done + r.faults) / r.total));
    const news = r.running ? "The simulation is running." : r.done ? `The simulation has ended. ${verdict(r)[0]}.` : "The simulation has ended.";
    if (told.textContent !== news) told.textContent = news;
    stop.hidden = !r.running;
    again.classList.toggle("main", !r.running);
    const out = [];
    if (r.error) out.push(el("p.sim-note.bad", {}, "The simulation ended early: " + r.error));
    else if (r.faults) out.push(el("p.sim-note.bad", {}, `${many(r.faults, "game")} ended with an engine error and ${r.faults === 1 ? "does" : "do"} not count: ${r.fault}`));
    if (!r.done) { fill(head, out, !r.running && !r.error && note("No game was finished.")); return; }
    const [x, y] = r.same ? ["White", "Black"] : ["A", "B"], [w, d, l] = r.same ? r.white : r.a, [title, text] = verdict(r);
    const white = line("White's score", r.white, r.white_margin, "Wins count 1, draws a half"), bar = wdlBar(w, d, l);
    bar.title = `${x} wins ${w}, draws ${d}, ${y} wins ${l}`;
    if (r.tries.length) {
      out.push(el("div.status", {}, title), note(text), versusTable(r), note("Click a move to see how its games went on."));
      if (!r.same) out.push(line("A's score against B", r.a, r.a_margin, "A had White in every second game of each move"));
    } else out.push(el("div.status", {}, title), note(text), bar,
      el("div.sim-three", {}, el("span", {}, `${x} wins ${w}`), el("span", {}, `Draws ${d}`), el("span", {}, `${y} wins ${l}`)));
    if (r.tries.length) { /* the scores are in the table */ }
    else if (r.same) out.push(white);
    else out.push(line("A's score against B", r.a, r.a_margin, "A had White in every second game"), white, note("To find out who is better here, White or Black, simulate with two equal engines."));
    const late = r.why.find(([k]) => k === "Time forfeit");
    // with a clock the games part later by chance, although all of them begin in the same way
    if (r.vary && r.done >= 10 && r.starts < 5 * (r.tries.length || 1) && r.distinct >= 0.7 * r.done) out.push(note(`The random half-moves led to only ${r.starts === 1 ? "one position" : r.starts + " different positions"}, so these games are alike. `
      + "To see more openings, raise the random half-moves or allow worse moves."));
    if (r.distinct < 0.7 * r.done) out.push(note((r.distinct === 1 ? "" : `Only ${r.distinct} of the ${r.done} games are different. `) + `Equal games count once for the margin. To get more different games, raise the random half-moves or allow worse moves. If you limit the positions per move, raise that limit too.`));
    if (late && sum(late[1]) > 0.05 * r.done) out.push(el("p.sim-note.bad", {}, "Many games were lost on time: the computer is too busy for this clock. Play fewer games at once or give more time."));
    fill(head, out);
  }
  const line = (name, w, m, title) => el("div.sim-score", { title }, el("span", {}, name), el("b", {}, scored(w, m)), rangeBar(w, m));

  // for the side to move: its best move first; moves with few games go last
  function sorted(rows, turn, same) {
    if (order === "games" || !same) return rows;
    const s = m => (turn === "w" ? 1 : -1) * mean(m.wdl);
    return [...rows].sort((a, b) => (b.effective >= FEW) - (a.effective >= FEW) || s(b) - s(a) || sum(b.wdl) - sum(a.wdl));
  }

  function drawMoves(rows, n, same) {
    sorts[0].parentNode.hidden = !same;
    const white = tree.at.pos.turn === "w", back = node => guard(() => { tree.at = node; return moved(); });
    sorts.forEach((b, i) => { b.textContent = ["Most played", `Best for ${white ? "White" : "Black"}`][i]; b.classList.toggle("on", order === ["games", "score"][i]); b.setAttribute("aria-pressed", order === ["games", "score"][i]); });
    const path = tree.path(), step = (node, text) => node === tree.at ? el("b", {}, text) : el("button.sim-link", { "data-key": "at" + node.ply, onclick: back(node) }, text);
    fill(crumbs, step(tree.root, "Start"), path.map(m => { const { no, white } = tree.number(m.ply); return step(m, `${white ? no + ". " : m.ply === 1 ? no + "... " : ""}${m.san}`); }),
      el("span.muted", {}, many(X.n, "game")));
    fill(table, rows.length ? el("table", {}, el("tr", {}, el("th", {}, "Move"), el("th.num", {}, "Games"), el("th.num", { title: "White's score with its 95% margin" }, "White's score"), el("th", {}, "")),
      rows.map(m => el("tr.go" + (m.effective < FEW ? ".sim-few" : ""), { onclick: guard(async () => { await play(m.uci); refocus(table.querySelector("button") || crumbs.querySelector("button")); }) },
        el("td", {}, el("button.sim-link", { "data-key": m.uci }, m.san)), el("td.num", {}, String(sum(m.wdl))), el("td.num", {}, scored(m.wdl, m.margin)), el("td.sim-bar", {}, wdlBar(...m.wdl, () => ""))))) : "");
    hint.textContent = !X.n ? "No game went this way. You can simulate from here."
      : !rows.length ? "The games ended here."
        : (same ? "" : "A and B are not equally strong and do not play the same first moves, so these scores say more about the engine than about the move. ")
          + (rows.some(m => m.effective < FEW) ? `Grey: fewer than ${FEW} different games, too few to judge the move.` : "");
    if (tree.at !== tree.root && !tree.at.pos.result) hint.append(" ", el("button", { "data-key": "from", onclick: guard(() => showForm()) }, "Simulate from here"));
  }

  function drawEnds(r) {
    fill(ends, el("table", {}, el("tr", {}, el("th", {}, ""), ...["Games", "White won", "Black won"].map(t => el("th.num", {}, t))),
      r.why.map(([k, w]) => el("tr", {}, el("td", {}, why(k)), el("td.num", {}, `${sum(w)} (${Math.round(100 * sum(w) / r.done)}%)`), ...(w[1] ? ["", ""] : [w[0], w[2]]).map(x => el("td.num", {}, String(x)))))));
    fill(facts, note(`A game lasted ${many(Math.round(r.plies / 2), "move")} on average. ${r.done === 1 ? "" : r.distinct === 1 ? "All games are the same." : r.distinct === r.done ? "All games are different." : `${r.distinct} of ${r.done} games are different.`}`));
    const known = [...byWhy.options].map(o => o.value).join("|"), want = ["", ...r.why.map(([k]) => k)];
    if (want.join("|") !== known && document.activeElement !== byWhy) {     // not under an open menu
      const old = byWhy.value;
      byWhy.replaceChildren(...want.map(k => el("option", { value: k }, k ? why(k) : "Every ending")));
      byWhy.value = old;
    }
  }

  function drawGames(r) {
    all.href = "/api/sim.pgn?run=" + r.id;
    fill(list, X.games.length ? el("table", {}, X.games.map(g => el("tr.go", { title: "Open in Analyse", onclick: guard(async () => app.pages.analyse.open(await api("sim/game", { run: r.id, id: g.id }))) },
      el("td.num.muted", {}, el("button.sim-link", { "data-key": "g" + g.id, ariaLabel: `Game ${g.id + 1}, ${RESULTS.find(x => x[0] === g.result)[1]}, open in Analyse` }, String(g.id + 1))), el("td", {}, g.result),
      el("td.sim-line", {}, why(g.why) + (r.same ? "" : g.a_white ? ", A was White" : ", A was Black"), el("div.small.muted", {}, g.line.join(" "))),
      el("td.num", {}, many(Math.ceil(g.plies / 2), "move"))))) : note("No such game."));
    less.disabled = !X.skip;
    more.disabled = X.skip + PAGE >= X.found;
    less.hidden = more.hidden = X.found <= PAGE;
    where.textContent = X.found ? (X.found > PAGE ? `${X.skip + 1} to ${Math.min(X.found, X.skip + PAGE)} of ` : "") + many(X.found, "game") + ". Click one to open it in Analyse." : "";
  }

  function drawRuns() {
    // the score that answers the question of this run: A's if the engines differ
    const of = r => r.same ? [r.white, r.white_margin] : [r.a, r.a_margin];
    const winner = r => bestOf(r) ? "Best: " + bestOf(r).san : "Not clear";
    compare.hidden = S.runs.length < 2 && !!run || !S.runs.length;
    fill(runs, S.runs.map(r => el("div.sim-run" + (r.id === run ? ".sim-now" : ""), { title: r.fen, onclick: guard(() => open(r.id)) },
      el("button.sim-link", { "data-key": "r" + r.id }, place(r)), el("span", {}, r.tries.length ? winner(r) : r.done ? (r.same ? "" : "A ") + scored(...of(r)) : ""),
      r.done && !r.tries.length ? rangeBar(...of(r)) : el("span"),
      r.running ? el("span") : el("button.sim-link", { "data-key": "x" + r.id, title: "Remove from the list", ariaLabel: "Remove " + place(r), onclick: guard(async e => { e.stopPropagation(); await api("sim/forget", { run: r.id }); if (r.id === run) showForm(); await refresh(); }) }, "Remove"),
      el("div.small.muted", {}, (r.tries.length ? r.tries.map(m => m.san).join(" or ") + ", " : "") + `${r.running ? `${r.done} of ${r.total}` : many(r.done, "game")}, ${tempo(r)}, ` + (r.same ? r.names[0] : `A ${r.names[0]}, B ${r.names[1]}`)))),
    S.runs.length > 1 && note("White's score, or A's if two engines played, with its 95% range; the line in the middle is 50%. If two ranges do not touch, the difference is very likely real. The list is empty again when the server stops."));
  }

  return {
    async enter() {
      const first = !begun;
      if (!tree) tree = await fresh("");
      S = await api("sim");
      begun = true;
      if (first && S.runs.length) await open(S.runs[0].id);     // the page was loaded again
      else { await refresh(); }
    },
    leave() { clearTimeout(timer); asked++; },
    draw() { drawn = ""; draw(); },
    async step(way) {
      if (way === "next" && !tree.at.kids.length && run && X && X.next.length) return play(X.next[0].uci);
      const to = { first: tree.root, prev: tree.at.up || tree.root, next: tree.at.kids[0] || tree.at, last: tree.end() }[way];
      if (to !== tree.at) { tree.at = to; await moved(); }
    },
    async from(text, before) {          // before: { fen, moves }, the way to this position
      begun = true;
      showForm(await fresh(text, before));
      await app.go("simulate");
    },
  };
}

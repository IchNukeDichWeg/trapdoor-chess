// study.js -- the page Analyse: replay a game or a position with the engine beside it.
// Not analyse.js: ad blockers take that name for a tracker, and then no page starts

import { $, api, copy, count, dot, el, field, guard, numberField, refocus, remember, scoreText, select, share, span, toast, value, wdlBar, whole, why } from "./util.js";
import { flipped, inSight, pieceEl, show as board } from "./board.js";
import { prefs } from "./prefs.js";
import { Tree, keepInView } from "./tree.js";

// how much of the expected score (win 1, draw 0.5) a move gave away
const GRADES = [[0.30, "blunder", "??"], [0.20, "mistake", "?"], [0.10, "inaccuracy", "?!"]];
const grade = loss => GRADES.find(g => loss >= g[0]);
const MANY = { blunder: "Blunders", mistake: "Mistakes", inaccuracy: "Inaccuracies" };
const SHARE = { "1-0": 1, "0-1": 0, "1/2-1/2": 0.5 };
const WON = { "1-0": "White won", "0-1": "Black won", "1/2-1/2": "Draw" };
const MAX_LINES = 10, SHOWN = 200;      // a file can hold thousands of games: the list shows so many
const FILES = "abcdefgh", at = n => FILES.indexOf(n[0]) + 8 * (Number(n[1]) - 1);
const isRim = s => s % 8 === 0 || s % 8 === 7 || s < 8 || s >= 56;
const day = d => (d || "").replace(/^(\d{4})\.(\d\d)\.(\d\d)$/, "$3.$2.$1");
const percent = x => (100 * x).toFixed(1) + "%";

function ending(pos) {
  const how = why(pos.termination);
  return WON[pos.result] + (how ? ": " + how[0].toLowerCase() + how.slice(1) : "");
}

export function makeAnalyse(app, root) {
  let tree = null, headers = {}, on = false, A = null, timer = 0, R = null, games = [], game = 0, edit = null, wait = 0;
  let after = null;       // { pos, done(fen or null) } while another page uses the editor
  let line = [];          // the main line the review belongs to
  // the number of the last question; an answer to an older one is not drawn. It begins with the
  // time: two windows, or a page that was loaded again, then never use the same number
  let asked = Date.now(), liveId = 0, reviewId = 0, opened = 0, before = null;
  let staged = "";        // what is on the board
  let fault = "";         // a setting that the engine cannot use
  let silent = false;     // the server does not answer
  let era = 0;            // the engine settings changed so many times: older results do not count

  // the engine ----------------------------------------------------------------------------
  const E = app.engineFields(["multipv", "threads", "hash", "net", "depth", "nodes"]);
  const secs = numberField({ placeholder: "no limit" });
  remember("analyse", { ...E.inputs, secs });
  const wanted = () => Math.min(MAX_LINES, Math.max(1, Math.floor(Number(whole(E.inputs.multipv))) || 1));
  const toggle = el("button", { onclick: guard(() => { on = !on; draw(); return restart(); }) });
  const score = el("div.score"), state = el("div.muted.small.state"), chances = el("div.chances"), lines = el("div");
  const more = el("button", { title: "Show one line more", "aria-label": "Show one line more", onclick: guard(() => setLines(1)) }, "+");
  const fewer = el("button", { title: "Show one line less", "aria-label": "Show one line less", onclick: guard(() => setLines(-1)) }, "\u2212");
  const howMany = el("span");
  const changed = el("span");
  const settings = el("details.inner", {}, el("summary", {}, "Engine settings", changed),
    el("div.fields.three", {}, ...E.fields.slice(1), field("Seconds", secs, "The engine stops after this time")));
  const engine = el("div.card.engine", {}, el("div.row", {}, el("h2.unseen", {}, "Engine"), score, state, toggle), chances, lines,
    el("div.row.stepper", {}, el("span.small.muted", { title: "How many of the best moves to show" }, "Lines"), fewer, howMany, more), settings);
  // a net or a limit from the last visit must not weaken the engine unseen
  function handicaps() {
    const on = [E.inputs.net.selectedIndex > 0 && "neural net", E.inputs.depth.value.trim() && "depth", E.inputs.nodes.value.trim() && "positions per move"].filter(Boolean);
    changed.textContent = on.length ? ` (changed: ${on.join(", ")})` : "";
  }
  handicaps();
  settings.addEventListener("change", guard(() => { era++; handicaps(); draw(); return restart(); }));
  // the first field that cannot be used, in the words of the other pages; the server checks again
  function wrong(keys = ["threads", "hash", "depth", "nodes"]) {
    const most = { threads: ["Threads", Math.min(128, app.info.cores)], hash: ["Memory (MB)", app.info.max_hash], depth: ["Depth", 100], nodes: ["Positions per move", 1e12] };
    for (const k of keys) {
      const [name, high] = most[k], x = whole(E.inputs[k]);
      if (x && !(/^\d+$/.test(x) && x >= 1 && x <= high)) return `${name}: enter a whole number from 1 to ${high.toLocaleString("en-GB")}.`;
    }
    const s = keys.includes("depth") ? value(secs) : "";        // the review has its own time
    return s && !(s >= 0.01 && s <= 86400) ? "Seconds: enter a number from 0.01 to 86,400, or nothing for no limit." : "";
  }
  function setLines(by) {
    E.inputs.multipv.value = Math.min(MAX_LINES, Math.max(1, wanted() + by));
    E.inputs.multipv.dispatchEvent(new Event("change"));      // remember() listens to this
    draw();
    return restart();
  }

  // the moves and the review ---------------------------------------------------------------
  const title = el("div.small.muted"), list = el("div");
  const per = numberField({ value: "0.2" });
  remember("review", { per });
  per.addEventListener("input", () => drawReview());
  const review = el("button", { onclick: guard(startReview), title: "The engine checks every move and marks the mistakes" });
  const del = el("button", { onclick: guard(() => { tree.remove(tree.at); return moved(); }), title: "Delete this move and all moves after it" }, "Delete move");
  const plan = el("span.small.muted");
  const bar = el("div"), progress = el("div.progress", { role: "progressbar", "aria-label": "Review" }, bar);
  const graph = el("div.graphbox"), said = el("div.said"), table = el("div.table");
  const prevBad = el("button", { onclick: guard(() => jump(-1)) }, "Previous mistake");
  const nextBad = el("button", { onclick: guard(() => jump(1)) }, "Next mistake");
  const report = el("div.report", {}, graph, said, el("div.row", {}, prevBad, nextBad), table);
  const waiting = el("div.row.aside", { hidden: true }, el("span.small", {}, "The game you had here is put aside."), el("button", { onclick: guard(back) }, "Back to it"),
    el("button.quiet", { title: "Do not keep that game", onclick: () => { aside.shift(); keepAside(); draw(); } }, "Forget it"));
  const moves = el("div.card.game", {}, waiting, el("h2.unseen", {}, "Moves"), title, list, report, progress,
    el("div.row", {}, review, el("label.tick.per", {}, per, "seconds per move"), plan));

  // position and files ---------------------------------------------------------------------
  const fen = el("input.mono", { type: "text", readOnly: true, "aria-label": "FEN of this position", onclick: e => e.target.select() });
  const pgnText = async () => (await api("pgn", { tree: tree.data(), headers })).pgn;
  const playFrom = el("button", { onclick: guard(() => app.pages.play.from({ start: tree.start.start, moves: tree.moves(), fen: fen.value })) }, "Play from here");
  const simFrom = el("button", { onclick: guard(() => app.pages.simulate.from(fen.value, { fen: tree.start.start, moves: tree.moves() })) }, "Simulate from here");
  const out = el("div.card", {}, el("div.row", {}, playFrom, simFrom, del),
    el("details.inner", {}, el("summary", {}, "Copy or save"), field("FEN of this position", fen), el("div.row", {},
      el("button", { onclick: guard(() => copy(fen.value, "FEN")) }, "Copy FEN"),
      el("button", { onclick: guard(async () => copy(await pgnText(), "PGN")) }, "Copy PGN"),
      el("button", { onclick: guard(save) }, "Download PGN"))));
  async function save() {
    const url = URL.createObjectURL(new Blob([await pgnText()], { type: "application/x-chess-pgn" }));
    const who = [headers.White, headers.Black].filter(x => x && x !== "?").join("-").replace(/[^\p{L}\p{N}.-]+/gu, "_");
    el("a", { href: url, download: (who || "trap-door-chess") + ".pgn" }).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  const text = el("textarea", { placeholder: "Paste a game (PGN) or a position (FEN)", "aria-label": "FEN or PGN", spellcheck: false });
  text.addEventListener("keydown", e => {       // Enter opens a FEN; a PGN has many lines, so Ctrl or Cmd too
    if (e.key !== "Enter" || e.shiftKey || !(e.ctrlKey || e.metaKey || !text.value.trim().includes("\n") && text.value.includes("/"))) return;
    e.preventDefault();
    open.click();
  });
  const file = el("input", { type: "file", accept: ".pgn,.txt,.fen", hidden: true, onchange: () => { const f = file.files[0]; file.value = ""; if (f) read(f); } });
  const open = el("button", { onclick: () => take(text.value) }, "Open");
  const input = el("details.card.open", { open: true }, el("summary", {}, "Open a game or a position"), text, file, el("div.row", {},
    open, el("button", { onclick: () => file.click(), title: "Or drop a file anywhere on this page" }, "Open file"),
    el("button", { onclick: startEdit }, "Set up a position"),
    el("button", { onclick: guard(() => load({ headers: {}, fen: "", moves: [], flipped: false })) }, "Start position")));

  const filter = el("input", { type: "text", placeholder: "Filter by name, event, date or result", "aria-label": "Filter the games", oninput: () => drawPicker() });
  const picked = el("div.scroll.games"), pickHead = el("h2");
  const picker = el("div.card", { hidden: true }, pickHead, filter, picked);

  const notice = el("div.card.notice", { hidden: true, role: "alert" }), editor = el("div.card.editor", { hidden: true });
  root.append(notice, editor, engine, moves, picker, out, input);

  // a file may be dropped anywhere, on every page: without this the browser would leave the site
  const hint = el("div.dropfile", { hidden: true }, "Drop the file to open it");
  let hintTimer = 0;
  document.body.append(hint);
  const hasFile = e => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  window.addEventListener("dragover", e => {
    if (!hasFile(e)) return;
    e.preventDefault();
    hint.hidden = false;
    clearTimeout(hintTimer);
    hintTimer = setTimeout(() => { hint.hidden = true; }, 400);      // dragover comes all the time while a file is held
  });
  window.addEventListener("drop", guard(async e => {
    if (!hasFile(e)) return;
    e.preventDefault();
    hint.hidden = true;
    const f = e.dataTransfer.files[0];
    if (!f) return;
    await app.go("analyse");
    await read(f);
  }));
  window.addEventListener("paste", e => {
    if (app.tab !== "analyse" || edit || e.target.closest && e.target.closest("input, textarea, select, dialog")) return;
    const t = e.clipboardData.getData("text");
    if (t.trim()) take(t);
  });

  async function read(f) {
    if (f.size > 7e6) return complain("The file is larger than 7 MB. Open a smaller one.");
    const t = await f.text();
    if (!t.trim()) return complain("The file is empty.");
    await take(t);
  }

  // what went wrong stays on the page, with its place in the text: problem.at characters after
  // shift. The server counts an emoji as one, the browser as two
  function complain(message, source = "", problem = null, shift = 0) {
    const from = problem && shift + [...source.slice(shift)].slice(0, problem.at).join("").length;
    const p = problem && { from, size: problem.token.length }, kids = [el("div", {}, message)];
    if (source && source.length < 200000) text.value = source;
    if (p) {
      const end = p.from + p.size, cut = s => s.replace(/\s+/g, " ");
      kids.push(el("div.mono", {}, "\u2026" + cut(source.slice(Math.max(0, p.from - 24), p.from)), el("b.bad", {}, source.slice(p.from, end)), cut(source.slice(end, end + 24)) + "\u2026"));
      if (text.value.length === source.length) kids.push(el("button", { onclick: () => {
        input.open = true;
        text.focus();
        text.setSelectionRange(p.from, end);
        text.scrollTop = text.scrollHeight * p.from / source.length - text.clientHeight / 2;
      } }, `Show it in the text (line ${source.slice(0, p.from).split("\n").length})`));
    }
    kids.push(el("button", { onclick: () => { notice.hidden = true; } }, "Close"));
    const buttons = kids.filter(k => k.tagName === "BUTTON");
    notice.replaceChildren(...kids.filter(k => k.tagName !== "BUTTON"), el("div.row", {}, buttons));
    notice.hidden = false;
    notice.scrollIntoView({ block: "nearest" });
  }

  async function take(t) {
    t = t.replace(/\r\n?/g, "\n");        // as the field has it, or the places in the text would differ
    if (!t.trim()) return complain("Paste a FEN or a PGN into the field first.");
    const mine = ++opened;
    let r;
    try { r = await api("import", { text: t }); }
    catch (e) { if (mine === opened) { input.open = true; complain("This could not be opened. " + dot(e.message), t, e.problem); } return; }
    if (mine !== opened) return;
    games = r.games;
    games[0].whole = t;       // the places of its problems count from the start of the whole text
    game = -1;
    filter.value = "";
    text.value = "";
    board({ flipped: false });
    await show(0);
  }

  async function choose(i) {        // the server reads a game only when it is wanted
    const mine = ++opened, g = games[i];
    if (i === game) return;
    if (!g.moves) {
      const full = (await api("import", { game: g })).games[0];
      if (mine !== opened) return;
      games[i] = { ...full, text: g.text || "" };
    }
    if (games[game]) games[game] = { ...games[game], tree: tree.data() };       // with what was changed in it
    await show(i);
  }

  async function show(i) {
    const g = games[i];
    const heads = "whole" in g ? "" : Object.entries(g.headers).map(([k, v]) => `[${k} "${v.replace(/["\\]/g, "\\$&")}"]\n`).join("") + "\n";
    const source = "whole" in g ? g.whole : heads + g.text, shift = heads.length;
    if (!await load(g, true)) return;
    game = i;
    drawPicker();
    const all = g.problems || [], n = all.length;
    if (g.error) complain(g.moves.length ? `The game was read up to an error. ${dot(g.error)}` : `This game could not be read. ${dot(g.error)}`, source, all.find(p => p.text === g.error && !p.variation), shift);
    else if (n) complain(`${dot(all[0].text)} ${n > 1 ? `${n - 1} more ${n > 2 ? "places" : "place"} could not be read. ` : ""}The rest of the game was read.`, source, all[0], shift);
  }

  function drawPicker() {
    picker.hidden = games.length < 2 || !!edit;
    if (games.length < 2) return;
    const words = filter.value.toLowerCase().split(/\s+/).filter(Boolean), hits = [];
    games.forEach((g, i) => {
      const h = g.headers, all = `${h.White} ${h.Black} ${h.Event} ${day(h.Date)} ${h.Result}`.toLowerCase();
      if (words.every(w => all.includes(w))) hits.push(i);
    });
    const focus = picked.contains(document.activeElement);
    pickHead.textContent = words.length ? `${hits.length} of ${games.length} games` : `${games.length} games in this file`;
    picked.replaceChildren(...hits.slice(0, SHOWN).map(i => {
      const h = games[i].headers;
      return el("button.gamerow" + (i === game ? ".cur" : ""), { onclick: guard(() => choose(i)) }, el("span.muted", {}, `${i + 1}.`),
        el("span.who", {}, `${h.White || "?"} \u2013 ${h.Black || "?"}`), el("span.muted", {}, /\?/.test(h.Date || "?") ? "" : day(h.Date)), el("span", {}, h.Result || ""));
    }), hits.length > SHOWN ? el("div.small.muted", {}, `${hits.length - SHOWN} more: type a name to find them.`) : hits.length ? "" : el("div.small.muted", {}, "No game has all these words."));
    const cur = focus && picked.querySelector(".cur");
    if (cur) cur.focus();
  }

  // Play and Simulate open their games here. What the user had on this page is put aside, the last
  // one on top; the browser keeps it like the game itself. lent: the game that came from there
  let aside = [], lent = "";
  const now = () => JSON.stringify(tree.data()), borrowed = () => lent === now();
  try { aside = JSON.parse(localStorage.getItem("aside")) || []; } catch { /* a new browser */ }
  function keepAside() {
    // the other games of a file stay with this page only: a file can be large
    try { localStorage.setItem("aside", JSON.stringify(aside.map(({ g, at }) => ({ g, at })))); } catch { /* full, or a private window */ }
  }
  async function lend(g) {
    const old = tree.root.kids.length && !borrowed()
      && { g: { headers, tree: tree.data(), moves: tree.main().map(n => n.uci), flipped: side }, at: tree.moves(), games, game };
    if (!await load({ flipped: false, ...g })) return;
    lent = now();
    if (old) aside = [old, ...aside].slice(0, 5);
    keepAside();
    keep();
    draw();
  }
  async function back() {
    const { g, at, games: list = [], game: i } = aside[0];
    ++opened;
    if (!await load(g, true)) return;
    aside.shift();
    keepAside();
    games = list;
    if (list.length) game = i;
    for (const uci of at) tree.at = tree.at.kids.find(k => k.uci === uci) || tree.at;
    await moved();
    drawPicker();
  }

  async function load(g, fromFile = false) {
    const mine = fromFile ? opened : ++opened;
    const t = await Tree.of(g.tree || g.fen, g.moves);
    if (mine !== opened) return false;           // another game was opened meanwhile
    if (g.moves.length) t.at = t.root;
    clearTimeout(timer);
    if (R && R.running) api("analysis/stop", {}).catch(() => {});
    liveId = reviewId = 0;
    A = before = R = edit = after = null;
    tree = t;
    headers = { ...g.headers };
    if (g.result && g.result !== "*" && !headers.Result) headers.Result = g.result;      // only behind the moves
    if ("flipped" in g) board({ flipped: g.flipped });
    line = [];
    notice.hidden = true;
    if (!fromFile) games = [];
    picker.hidden = games.length < 2;
    input.open = !g.moves.length && !g.fen;
    await moved();
    inSight();
    refocus($("board"));
    return true;
  }

  // the game stays in this browser, so a reload does not lose it ----------------------------
  let keeping = 0, side = false;
  function keep() { if (!keeping) keeping = setTimeout(store, 1000); }
  function store() {
    if (!keeping) return;
    clearTimeout(keeping);
    keeping = 0;
    try {
      const text = JSON.stringify({ headers, tree: tree.data(), at: tree.moves(), flipped: side, lent: borrowed() });
      if (text.length < 1e6) localStorage.setItem("game", text); else localStorage.removeItem("game");
    } catch { /* full, or a private window */ }
  }
  window.addEventListener("pagehide", store);

  // the first game of this page: the one from the last time, if it can still be read
  async function begin() {
    try {
      const old = JSON.parse(localStorage.getItem("game"));
      if (old) {
        await api("pgn", old);          // the server knows whether every move is legal
        if (!await load({ headers: old.headers, tree: old.tree, moves: old.tree.line, flipped: !!old.flipped })) return;
        if (old.lent) lent = now();
        for (const uci of old.at) tree.at = tree.at.kids.find(k => k.uci === uci) || tree.at;
        return await moved();
      }
    } catch (e) {
      if (e.lost) throw e;          // app.go tries again; an empty board must not replace the stored game
    }                               // else it is broken: begin with the start position
    await load({ headers: {}, fen: "", moves: [] });
  }

  // the live analysis ---------------------------------------------------------------------
  async function moved() { liveId = 0; keep(); await tree.position(); draw(); restart(); }
  function go(node) { tree.at = node; return moved(); }

  function restart() {
    clearTimeout(wait);
    if (R && R.running) { draw(); return; }          // the engine is busy with the review
    wait = setTimeout(guard(send), 60);
  }

  async function send() {
    clearTimeout(timer);
    liveId = 0;
    if (!on || app.tab !== "analyse" || edit) {
      if (A && A.running) A = await api("analysis/stop", {});
      return draw();
    }
    fault = wrong();
    if (fault) {        // the engine stays switched on and goes on when the field is right
      if (A && A.running) await api("analysis/stop", {});
      A = null;
      return draw();
    }
    const v = Object.fromEntries(Object.entries(E.inputs).map(([k, i]) => [k, k === "net" ? i.value : whole(i)]));
    const mine = liveId = ++asked;
    try {
      const a = await api("analysis/live", { ...v, multipv: wanted(), movetime: secs.value.trim() ? Math.round(value(secs) * 1000) : "",
        fen: tree.start.start, moves: tree.moves(), id: mine });
      if (liveId !== mine) return;
      A = a;
    } catch (e) { if (liveId !== mine) return; on = false; draw(); throw e; }
    if (app.tab !== "analyse") return api("analysis/stop", {});      // the page was left while the question was on its way
    drawLive();
    poll(80);
  }

  function poll(ms = 200) {
    clearTimeout(timer);
    timer = setTimeout(guard(async () => {
      if (app.tab !== "analyse") return;
      const live = liveId, rev = reviewId, was = R && R.running;
      let a;
      try { a = await api("analysis"); } catch (e) {        // it may be there again soon
        if (!silent) toast(e.message);
        silent = true;
        return poll(2000);
      }
      silent = false;
      if (!a.kind && live === liveId && rev === reviewId && (live || rev && was)) {        // a new server knows nothing of it
        if (was) { R = { ...R, running: false }; A = null; toast("The server was started again, so the review ended"); draw(); }
        return restart();
      }
      if (a.id !== (a.kind === "review" ? reviewId : liveId)) {
        // nothing was asked here meanwhile, so the question came from elsewhere
        if (live === liveId && rev === reviewId && (live || rev && was)) {
          on = false;
          if (was) R = { ...R, running: false };
          A = null;
          draw();
          toast("Another window uses the engine now");
        }
        return;
      }
      const n = R && R.points ? R.points.length : 0;
      A = a;
      if (a.kind === "review") R = a;
      if (a.error) { on = false; if (R) R.running = false; draw(); toast(a.error); return; }
      if (edit) { /* the editor has the page */ }
      else if (a.kind === "review") { if (a.points.length !== n || !a.running) draw(); else drawReview(); } else drawLive();
      if (a.running) poll();
      else if (was) restart();
    }), ms);
  }

  async function startReview() {
    if (R && R.running) {
      reviewId = 0;
      clearTimeout(timer);
      R = { ...R, ...await api("analysis/stop", {}), running: false };
      draw();
      return restart();
    }
    const now = tree.main();
    if (!now.length) throw new Error("Open a game or play some moves, then start the review.");
    const bad = wrong(["threads", "hash"]);
    if (bad) throw new Error(bad);
    clearTimeout(wait);
    const s = Number(value(per));
    if (!(s >= 0.01 && s <= 600)) throw new Error("Enter 0.01 to 600 seconds per move for the review.");
    liveId = 0;
    const mine = reviewId = ++asked;
    let a;
    try {
      a = await api("analysis/review", { fen: tree.start.start, moves: now.map(n => n.uci), movetime: Math.round(s * 1000),
        net: E.inputs.net.value, threads: whole(E.inputs.threads), hash: whole(E.inputs.hash), id: mine });
    } catch (e) { if (reviewId === mine) { reviewId = 0; restart(); } throw e; }
    if (reviewId !== mine) {        // another game was opened meanwhile: nobody waits for this one
      if (!reviewId) { A = a; restart(); }
      return;
    }
    line = now;
    A = R = a;
    draw();
    poll();
  }

  // the results of the review --------------------------------------------------------------
  // ply i was played in position i-1; the points are White's chances in each position
  function loss(i) {
    const a = R && R.points[i - 1], b = R && R.points[i];
    if (!a || !b || a.best === line[i - 1].uci) return 0;
    return Math.max(0, tree.number(i).white ? a.share - b.share : b.share - a.share);
  }
  const pointOf = node => { const i = node === tree.root ? 0 : line.indexOf(node) + 1; return R && R.points && (i || node === tree.root) ? R.points[i] : null; };

  // a move of the reviewed line can be deleted: its results go with it, and a review that has
  // nothing more to look at ends
  function fit() {
    const cut = line.findIndex(n => !n.up.kids.includes(n));
    if (cut >= 0) line = line.slice(0, cut);
    const n = line.length + 1, over = R.running && R.total > n && (n === 1 || R.points.length >= n);
    if (over) reviewId = 0;
    R = n === 1 ? null : { ...R, points: R.points.slice(0, n), running: R.running && !over };
    if (over) restart();
  }

  // the result belongs to the last move that the game came with. When that one was deleted, or is
  // in a variation now, the result is not true any more
  let last = null, lastOf = null;
  function ended() {
    if (lastOf !== tree) { lastOf = tree; last = tree.main().at(-1) || tree.root; }
    if (!tree.branch(last)) return;
    last = tree.root;
    delete headers.Result;
    delete headers.Termination;
    if (games[game]) Object.assign(games[game], { headers: { ...headers }, result: null });
    keep();
  }

  function marked(way) {      // the next move with a mark, seen from here or from where a variation began
    let n = tree.at;
    while (n.up && !line.includes(n)) n = n.up;
    const here = line.indexOf(n) + 1;
    for (let i = here + (way > 0 ? 1 : n === tree.at ? -1 : 0); i >= 1 && i <= line.length; i += way) if (grade(loss(i))) return line[i - 1];
    return null;
  }
  async function jump(way) { const n = marked(way); if (n) await go(n); }

  // the names of the moves are known, so nothing has to be asked: two quick clicks cannot mix up
  function add(from, pv, san, stop) {
    let n = from, here = null;
    pv.forEach((u, k) => { n = tree.add(n, u, san[k]); if (k + 1 === stop) here = n; });
    return go(here || n);
  }

  // drawing -------------------------------------------------------------------------------
  // the move list is not built again between press and release: the click would be lost
  let held = false, late = false, listAt = null;
  root.addEventListener("pointerdown", () => { held = true; });
  for (const what of ["pointerup", "pointercancel"]) window.addEventListener(what, () => setTimeout(() => { held = false; if (late) { late = false; draw(); } }));

  const numbered = (ply, first) => { const { no, white } = tree.number(ply); return white ? no + ". " : first ? no + "... " : ""; };

  function draw() {
    if (app.tab !== "analyse" || !tree || !tree.at.pos) return;
    editor.hidden = !edit;
    for (const c of [engine, moves, out, input]) c.hidden = !!edit;
    if (edit) { picker.hidden = true; notice.hidden = true; return drawEdit(); }
    if (side !== flipped()) { side = flipped(); keep(); }
    picker.hidden = games.length < 2;
    if (R) fit();
    ended();
    staged = "";
    drawLive();
    const pos = tree.at.pos, any = tree.root.kids.length > 0;
    title.textContent = [headers.Event, day(headers.Date), headers.Result, why(headers.Termination)].filter(x => x && x !== "*" && !/\?/.test(x)).join(", ");
    title.hidden = !title.textContent;
    waiting.hidden = !aside.length;
    if (held && listAt) late = true; else drawList(any);
    drawReview();
    del.disabled = tree.at === tree.root;
    playFrom.disabled = simFrom.disabled = !!pos.result;
    fen.value = pos.fen;
  }

  function drawList(any) {
    const old = list.firstElementChild, top = old ? old.scrollTop : 0, focus = list.contains(document.activeElement);
    const box = tree.list(guard(go), n => {
      const k = line.indexOf(n), g = k >= 0 && !(n.nags || []).some(x => x < 7) && grade(loss(k + 1));     // a mark of the file or the user stays
      return g ? el("span." + g[1], { title: `${g[1]}: gave away ${percent(loss(k + 1))} of the expected score` }, g[2]) : null;
    }, guard(() => { if (tree.at !== listAt) return moved(); keep(); draw(); }));       // a mark or a comment does not disturb the engine
    const shown = any ? box : el("div.small.muted", {}, "Move a piece on the board, or open a game below.");
    if (list.firstChild !== shown) list.replaceChildren(shown);
    if (tree.at === listAt) box.scrollTop = top;
    keepInView(box);
    listAt = tree.at;
    if (focus) { const c = box.querySelector(".cur"); if (c && c.tabIndex >= 0) c.focus({ preventScroll: true }); }
  }

  // the part that changes five times a second while the engine thinks
  function results() {
    const live = on && A && A.kind === "live" && A.id === liveId ? A.lines : [], node = tree.at, s = node.seen;
    // a search that begins again does not replace a deeper one of the same position
    if (live.length && (!s || s.era !== era || live.length > s.lines.length || live[0].depth >= s.lines[0].depth)) node.seen = { era, lines: live };
    return node.seen && node.seen.era === era ? node.seen.lines.slice(0, wanted()) : [];
  }

  function drawLive() {
    const node = tree.at, pos = node.pos, busy = !!(R && R.running);
    if (!pos || edit) return;
    const now = pos.result ? [] : results(), top = now[0], known = pointOf(node);
    const chance = pos.result ? SHARE[pos.result] : top ? share(top) : known ? known.share : on ? before : null;
    before = chance;       // the bar waits here until the engine has looked at the next position
    const arrows = on && prefs.arrows ? now.slice(0, 3).map((l, k) => ({ uci: l.pv[0], strength: [0.8, 0.45, 0.25][k] })) : [];
    const key = JSON.stringify([chance, arrows]);
    if (key !== staged) {
      staged = key;
      const name = (c, elo) => headers[c] && headers[c] !== "?" ? [el("b", {}, headers[c]), el("span.muted.small", {}, headers[elo] || "")] : null;
      app.stage({ pos, last: node.uci, movable: true, chance, white: name("White", "WhiteElo"), black: name("Black", "BlackElo"), arrows,
        onMove: async uci => { await tree.play(uci); await moved(); } });
    }
    toggle.textContent = on ? "Stop engine" : "Start engine";
    toggle.disabled = busy;
    const best = top || known;
    score.textContent = pos.result || (best ? scoreText(best) : "\u2013");
    score.hidden = !on && !pos.result && !best;
    score.title = pos.result ? "" : "In pawns, from White's side. #3 means mate in 3 moves, -#3 that Black mates.";
    const fast = A && A.kind === "live" && A.lines && A.lines[0];
    state.textContent = pos.result ? ending(pos)
      : busy ? "The engine is busy with the review"
      : top ? `Depth ${top.depth}` + (!on ? "" : A && A.running && fast ? `, ${count(fast.nps)} positions/s` : ", finished")
      : on ? fault || "Starting" : known ? `Depth ${known.depth}, from the review` : "The engine is off";
    chances.hidden = !(top && top.wdl) && !on;
    chances.replaceChildren(top && top.wdl ? wdlBar(...top.wdl, "%") : "");
    howMany.textContent = wanted();
    fewer.disabled = wanted() <= 1;
    more.disabled = wanted() >= MAX_LINES;
    drawLines(now, pos);
  }

  // the lines of the engine: each has its fixed place, and holds still while the pointer is on it
  let rows = [], under = null, rowsOf = null;
  function drawLines(now, pos) {
    const n = pos.result ? 0 : on || now.length ? Math.min(wanted(), pos.legal.length) : 0;
    if (rowsOf !== tree.at) { rowsOf = tree.at; under = null; hidePreview(); }
    while (rows.length > n) rows.pop().box.remove();
    while (rows.length < n) {
      const row = { box: el("div.pvline", { translate: false }), score: el("b"), san: el("div.pv"), l: null };
      row.box.append(row.score, row.san);
      row.box.addEventListener("pointerenter", () => { under = row; });
      row.box.addEventListener("pointerleave", () => { if (under === row) under = null; hidePreview(); });
      rows.push(row);
      lines.append(row.box);
    }
    lines.classList.toggle("tight", n > 3);
    rows.forEach((row, i) => {
      const l = now[i];
      if (row === under && row.l && l) return;
      row.score.textContent = l ? scoreText(l) : "";
      const key = l ? tree.at.ply + " " + l.pv.join(" ") : "";
      if (row.key === key) { row.l = l; return; }
      const focus = row.san.contains(document.activeElement) ? [...row.san.children].indexOf(document.activeElement) : -1;
      row.key = key;
      row.l = l;
      row.san.replaceChildren(...(l ? l.san.map((s, k) => pvMove(row, s, k)) : []));
      if (focus >= 0 && row.san.children[focus]) row.san.children[focus].focus();
    });
  }
  function pvMove(row, s, k) {
    const b = el("button", { tabIndex: k ? -1 : 0, onclick: guard(async () => { hidePreview(); await add(tree.at, row.l.pv.slice(0, k + 1), row.l.san); refocus(tree.at.line); }) }, numbered(tree.at.ply + k + 1, k === 0) + s);
    const look = () => preview(row, k, b);
    // after a click other moves appear under the pointer: a preview only when the pointer itself moved
    b.addEventListener("pointerdown", e => { rest = e.clientX + "," + e.clientY; });
    b.addEventListener("pointermove", e => {
      if (e.pointerType === "touch" || rest === e.clientX + "," + e.clientY || shownFor === b) return;
      rest = "";
      shownFor = b;
      look();
    });
    b.addEventListener("focus", () => { if (b.matches(":focus-visible")) look(); });
    b.addEventListener("blur", hidePreview);
    b.addEventListener("keydown", e => {       // inside a line the arrows go along the line
      const to = e.key === "ArrowRight" ? b.nextElementSibling : e.key === "ArrowLeft" ? b.previousElementSibling : null;
      if (!to) return;
      e.preventDefault();
      e.stopPropagation();
      to.focus();
    });
    return b;
  }

  // a small board with the position after a move of a line
  const mini = el("div.mini", { hidden: true, "aria-hidden": "true" });
  let looked = 0, rest = "", shownFor = null;
  document.body.append(mini);
  function hidePreview() { looked++; shownFor = null; mini.hidden = true; }
  async function preview(row, k, b) {
    const mine = ++looked, pv = row.l.pv.slice(0, k + 1);
    let p;
    try { p = await api("position", { fen: tree.start.start, moves: [...tree.moves(), ...pv] }); } catch { return; }
    if (mine !== looked || !b.isConnected) return;
    const u = pv[k].length > 5 ? pv[k].slice(5) : pv[k],     // a promotion in place: the move after it
       last = [u.slice(0, 2), u.slice(2, 4)];
    mini.replaceChildren(...Array.from({ length: 64 }, (_, i) => {
      const s = flipped() ? (i >> 3) * 8 + 7 - i % 8 : (7 - (i >> 3)) * 8 + i % 8, n = FILES[s % 8] + ((s >> 3) + 1);
      return el("div.sq." + (((s >> 3) + s % 8) % 2 ? "l" : "d") + (p.dropped && isRim(s) ? ".void" : "") + (last.includes(n) ? ".last" : ""), {}, p.board[s] ? pieceEl(p.board[s]) : "");
    }));
    mini.hidden = false;
    const r = b.getBoundingClientRect(), size = mini.offsetWidth, below = r.bottom + 8;
    mini.style.left = Math.max(8, Math.min(r.left, innerWidth - size - 8)) + "px";
    mini.style.top = (below + size < innerHeight ? below : Math.max(8, r.top - size - 8)) + "px";
  }

  // the graph and the table ---------------------------------------------------------------
  function drawReview() {
    const running = !!(R && R.running), n = line.length, pts = R && R.points ? R.points.slice(0, n + 1) : [], total = tree.main().length;
    const all = running ? Math.min(R.total, n + 1) : 0, eta = running && R.eta && R.eta * (all - pts.length) / (R.total - pts.length || 1);
    review.textContent = running ? "Stop the review" : R ? "Review again" : "Review the game";
    review.disabled = !running && !total;
    review.classList.toggle("main", !running && !R && total > 0);
    open.classList.toggle("main", !total);
    per.disabled = running;
    const s = Number(value(per));
    plan.textContent = running ? `${pts.length} of ${all} positions${eta ? ", " + span(eta) + " left" : ""}`
      : R && pts.length <= n && pts.length && pts[pts.length - 1].kind !== "end" ? `Stopped after ${pts.length} of ${n + 1} positions`
      : R && n && tree.branch(line[n - 1]) ? "This review is of the earlier main line" : total && s > 0 ? "about " + span(Math.max(1, (total + 1) * s)) : "";
    progress.hidden = !running;
    if (running) { bar.style.width = 100 * pts.length / all + "%"; progress.setAttribute("aria-valuenow", Math.round(100 * pts.length / all)); }
    report.hidden = !pts.length || !n;
    if (report.hidden) return;
    drawGraph(pts, n);
    drawSaid();
    prevBad.disabled = !marked(-1);
    nextBad.disabled = !marked(1);
    const sides = [true, false].map(w => {
      const mine = line.map((_, k) => k + 1).filter(i => i < pts.length && tree.number(i).white === w);
      return { n: mine.length, best: mine.filter(i => pts[i - 1].best === line[i - 1].uci).length,
        lost: mine.reduce((a, i) => a + loss(i), 0) / (mine.length || 1), of: g => mine.filter(i => grade(loss(i)) === g).length };
    });
    const row = (name, hint, f) => el("tr", { title: hint }, el("td", {}, name), ...sides.map(x => el("td.num", {}, f(x))));
    table.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, el("th"), el("th.num", {}, "White"), el("th.num", {}, "Black"))), el("tbody", {},
      ...GRADES.map(g => row(MANY[g[1]], `Moves that gave away ${100 * g[0]}% or more of the expected score`, x => x.of(g))),
      row("Best move found", "The move that the engine would have played", x => `${x.best} of ${x.n}`),
      row("Average loss", "Expected score that a move gave away, on average. Expected score = chance to win + half the chance to draw, as the engine sees it. 0% is perfect.", x => x.n ? percent(x.lost) : "\u2013"))));
  }

  const NS = "http://www.w3.org/2000/svg";
  function drawGraph(pts, n) {
    if (held && graph.matches(":active")) return;
    const W = 400, H = 100, x = i => W * i / n, y = s => 5 + (H - 10) * (1 - s),      // room for the dots at 0 and 100%
      svg = document.createElementNS(NS, "svg");
    const put = (cls, d) => { const e = document.createElementNS(NS, "path"); e.setAttribute("class", cls); e.setAttribute("d", d); svg.append(e); return e; };
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("class", "graph");
    svg.setAttribute("aria-hidden", "true");         // the list of the moves has the same
    put("area", `M0 ${H}` + pts.map((p, i) => `L${x(i).toFixed(2)} ${y(p.share).toFixed(1)}`).join("") + `L${x(pts.length - 1)} ${H}Z`);
    put("half", `M0 ${H / 2}H${W}`);
    let fall = 0;
    for (let i = 1; i <= n && !tree.start.dropped; i++) { const { no, white } = tree.number(i); if (no === 12 && !white) fall = i; }
    if (fall) put("fall", `M${x(fall)} 0V${H}`);
    const cur = tree.at === tree.root ? 0 : line.indexOf(tree.at) + 1;
    if (cur || tree.at === tree.root) put("cur", `M${x(cur)} 0V${H}`);
    // a line without length and with round ends: a dot that stays round when the picture is stretched
    for (let i = 1; i < pts.length; i++) { const g = grade(loss(i)); if (g) { const d = `M${x(i)} ${Math.max(5, Math.min(H - 5, y(pts[i].share)))}h.001`; put("rimdot", d); put("dot " + g[1], d); } }
    const cross = put("cross", ""), tip = el("div.tip", { hidden: true });
    const ply = e => { const r = svg.getBoundingClientRect(); return Math.max(0, Math.min(n, Math.round(n * (e.clientX - r.left) / r.width))); };
    const hover = e => {
      const i = ply(e), p = pts[i], g = i && grade(loss(i));
      cross.setAttribute("d", `M${x(i)} 0V${H}`);
      tip.replaceChildren(el("b", {}, i ? numbered(i, true) + line[i - 1].san : "Start"),
        p ? "  " + (p.kind === "end" ? WON[{ 1: "1-0", 0: "0-1" }[p.share] || "1/2-1/2"] : `${scoreText(p)}, White ${Math.round(100 * p.share)}%`) + (g ? `, ${g[1]} (lost ${Math.round(100 * loss(i))}%)` : "") : "  not reviewed");
      tip.hidden = false;
      const w = graph.clientWidth;
      tip.style.left = Math.max(0, Math.min(w - tip.offsetWidth, w * i / n - tip.offsetWidth / 2)) + "px";
    };
    svg.addEventListener("pointermove", hover);
    svg.addEventListener("pointerleave", () => { tip.hidden = true; cross.setAttribute("d", ""); pointer = null; });
    svg.addEventListener("pointermove", e => { pointer = e; });
    svg.addEventListener("click", guard(e => { const i = ply(e); return go(i ? line[i - 1] : tree.root); }));
    const name = fall ? el("span.fallname", {}, "drop") : "";
    if (fall) { name.style.left = 100 * fall / n + "%"; name.classList.toggle("before", fall > 0.85 * n); }
    graph.replaceChildren(svg, name, tip, el("div.small.muted", {}, "White's chances. Click to go to a move."));
    if (pointer) hover(pointer);        // the review goes on under a resting pointer
  }
  let pointer = null;

  // one sentence about the move on the board
  function drawSaid() {
    const i = line.indexOf(tree.at) + 1, a = i && R.points[i - 1], b = i && R.points[i];
    said.className = "said";
    if (!a || !b) { said.replaceChildren(el("span.muted", {}, i ? "Not reviewed yet." : tree.at === tree.root ? "Go to a move to see what was better." : "This move is not part of the reviewed game.")); return; }
    const mine = line[i - 1], lost = loss(i), g = grade(lost), who = tree.number(i).white ? 1 : -1;
    if (a.best === mine.uci) { said.replaceChildren(`${mine.san} is the engine's first choice.`); return; }
    if (lost < 0.02) { said.replaceChildren(`${mine.san} is as good as the engine's choice, ${a.san[0]}.`); return; }
    // pawns and chances can disagree, above all near the drop; then the chances are the ones that count here
    const val = p => p.kind === "mate" ? Math.sign(p.score) * (1e6 - Math.abs(p.score)) : p.score;
    const agree = b.kind === "end" || who * (val(a) - val(b)) > 0;
    const than = b.kind === "end" ? `${scoreText(a)} instead of ${b.share === 0.5 ? "a draw" : "a loss"}`
      : agree ? `${scoreText(a)} instead of ${scoreText(b)}` : `${Math.round(100 * (who > 0 ? a.share : 1 - a.share))}% instead of ${Math.round(100 * (who > 0 ? b.share : 1 - b.share))}% of the expected score`;
    if (g) said.classList.add(g[1]);
    said.replaceChildren(el("span", {}, g ? el("b", {}, `${g[1][0].toUpperCase()}${g[1].slice(1)}. `) : "", `${a.san[0]} was ${g ? "" : "a little "}better: ${than}.`),
      el("button", { title: numbered(i, true) + a.san.join(" "), onclick: guard(() => add(mine.up, a.pv, a.san, 1)) }, "Show the better line"));
  }

  // the position editor -------------------------------------------------------------------
  const turn = select([["w", "White"], ["b", "Black"]]), no = numberField({ inputMode: "numeric", maxLength: 4 }), fall = el("select");
  const rights = Object.fromEntries([..."KQkq"].map(c => [c, el("input", { type: "checkbox", onchange: () => drawEdit() })]));
  const NEEDS = { K: [4, "K", 7, "R"], Q: [4, "K", 0, "R"], k: [60, "k", 63, "r"], q: [60, "k", 56, "r"] };
  const NAMES = { k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn" };
  const palette = el("div.palette", {}, [..."KQRBNPkqrbnp"].map(p => {
    const name = (p === p.toUpperCase() ? "White " : "Black ") + NAMES[p.toLowerCase()];
    const b = el("button", { title: name, "aria-label": name, onclick: () => pickTool(p) }, pieceEl(p));
    b.dataset.p = p;
    b.addEventListener("pointerdown", e => { if (!e.button) carry = { p, el: null, x: e.clientX, y: e.clientY }; });
    return b;
  }));
  const erase = el("button", { onclick: () => pickTool("x") }, "Erase");
  const verdict = el("div.verdict", { role: "status" }), use = el("button.main", { onclick: guard(endEdit) }, "Use this position");
  editor.append(el("h2", {}, "Set up a position"), palette,
    el("div.row", {}, erase, el("button", { onclick: () => { edit.board.fill(null); drawEdit(); } }, "Clear board"),
      el("button", { onclick: () => { edit.board = [..."RNBQKBNRPPPPPPPP", ...Array(32).fill(null), ..."pppppppprnbqkbnr"]; turn.value = "w"; no.value = 1; for (const c in rights) rights[c].checked = true; drawEdit(); } }, "Start position")),
    el("div.small.muted", {}, "Drag pieces onto the board, or choose one and click squares. Drop a piece beside the board to remove it."),
    el("div.fields.three", {}, field("To move", turn), field("Move number", no, "The rim drops after Black's 12th move"), field("The rim drops", fall, "The same as the move number, counted in half-moves. A half-move is one move by one side")),
    el("div.fields", {}, ...[["White may castle", "KQ"], ["Black may castle", "kq"]].map(([t, both]) => el("div.row", {}, el("span.small.muted", {}, t),
      ...[...both].map((c, i) => el("label.tick", { title: i ? "Queenside" : "Kingside" }, rights[c], i ? "O-O-O" : "O-O"))))),
    verdict, el("div.row", {}, use, el("button", { onclick: () => { edit = null; if (after) return leaveEdit(null); restart(); draw(); refocus($("board")); } }, "Cancel")));
  no.addEventListener("input", () => drawEdit());
  turn.addEventListener("change", () => drawEdit());
  fall.addEventListener("change", () => { no.value = fall.value; drawEdit(); });

  // a piece on its way from the palette to the board
  let carry = null;
  window.addEventListener("pointermove", e => {
    if (!carry) return;
    if (!carry.el) {
      if (Math.hypot(e.clientX - carry.x, e.clientY - carry.y) < 4) return;
      carry.el = pieceEl(carry.p);
      carry.el.classList.add("drag");
      document.body.append(carry.el);
    }
    carry.el.style.left = e.clientX + "px";
    carry.el.style.top = e.clientY + "px";
  });
  for (const what of ["pointerup", "pointercancel"]) window.addEventListener(what, e => {
    const c = carry;
    carry = null;
    if (!c || !c.el) return;
    c.el.remove();
    const t = document.elementFromPoint(e.clientX, e.clientY), sq = what === "pointerup" && t && t.closest("#board .sq");
    if (sq && edit) setSquare(sq.dataset.sq, c.p);
  });

  function pickTool(p) { edit.piece = edit.piece === p ? null : p; drawEdit(); }
  function setSquare(n, p) { if (!(dropped() && isRim(at(n)))) edit.board[at(n)] = p; drawEdit(); }
  const dropped = () => Number(no.value) > 12;
  // pieces on a rim that has dropped are kept aside: they are back if the user takes the drop back
  const placed = () => edit.board.map((p, s) => dropped() && isRim(s) ? null : p);

  function startEdit() {
    const p = after ? after.pos : tree.at.pos, f = p.fen.split(" ");
    edit = { board: [...p.board], piece: null, asked: 0, fen: "", from: p.fen };
    turn.value = p.turn;
    no.value = p.number;
    for (const c in rights) rights[c].checked = f[2].includes(c);
    restart();
    draw();
    editor.scrollIntoView({ block: "nearest" });
    inSight();
    palette.firstElementChild.focus({ preventScroll: true });
  }

  function editFen() {
    const b = placed(), out = [];
    for (let r = 7; r >= 0; r--) {
      let s = "", gap = 0;
      for (let f = 0; f < 8; f++) {
        const p = b[r * 8 + f];
        if (p) { s += (gap || "") + p; gap = 0; } else gap++;
      }
      out.push(s + (gap || ""));
    }
    const cr = [..."KQkq"].filter(c => rights[c].checked && !rights[c].disabled).join("") || "-";
    const now = [out.join("/"), turn.value, cr, "-", "0", no.value.trim()], was = edit.from.split(" ");
    // nothing changed: the en passant square and the half-move clock count too
    return [0, 1, 2, 5].every(i => now[i] === was[i]) ? edit.from : now.join(" ");
  }

  function drawEdit() {
    const b = placed(), n = Math.min(12, Math.max(1, Number(no.value) || 1)), left = k => (12 - k) * 2 + (turn.value === "w" ? 2 : 1);
    for (const x of [...palette.children, erase]) { const is = (x.dataset.p || "x") === edit.piece; x.classList.toggle("on", is); x.setAttribute("aria-pressed", is); }
    for (const c in rights) { const [k, K, r, Q] = NEEDS[c]; rights[c].disabled = dropped() || b[k] !== K || b[r] !== Q; }
    if (fall.dataset.turn !== turn.value) fall.replaceChildren(...Array.from({ length: 12 }, (_, i) => el("option", { value: i + 1 }, left(i + 1) === 1 ? "after this move" : `in ${left(i + 1)} half-moves`)), el("option", { value: 13 }, "has dropped"));
    fall.dataset.turn = turn.value;
    fall.value = dropped() ? 13 : n;
    app.stage({ pos: { board: b, legal: [], dropped: dropped(), check: null, result: null, turn: turn.value, countdown: dropped() ? 0 : left(n) }, edit: {
      down(s) {
        if (!edit.piece) return b[at(s)] ? "drag" : null;
        setSquare(s, edit.piece === "x" || b[at(s)] === edit.piece ? null : edit.piece);
      },
      drop(from, to) { const p = edit.board[at(from)]; edit.board[at(from)] = null; if (to) setSquare(to, p); else drawEdit(); },
    } });
    judge(b);
  }

  // why the position cannot be used, in the words of the page
  function reason(error, b) {
    const kings = c => b.filter(p => p === c).length, side = turn.value === "w" ? ["White", "Black"] : ["Black", "White"];
    for (const [c, name] of [["K", "White"], ["k", "Black"]]) if (kings(c) !== 1)
      return kings(c) ? `${name} has ${kings(c)} kings. Each side needs one.` : edit.board.includes(c) ? `${name}'s king stands on the rim, which has dropped.` : `${name} has no king.`;
    if (!error) return "";
    if (/not to move is in check/.test(error)) return `${side[1]}'s king is in check, but it is ${side[0]}'s turn.`;
    return error;
  }

  async function judge(b) {
    const mine = edit, f = editFen();
    if (f === mine.fen) return;
    mine.fen = f;
    const n = ++mine.asked;
    let bad = "", p = null;
    if (!/^[1-9]\d*$/.test(no.value.trim())) bad = "The move number must be 1 or more.";
    else if (!(bad = reason("", b))) try { p = await api("position", { fen: f }); } catch (e) { bad = reason(e.message, b); }
    if (edit !== mine || n !== mine.asked) return;       // the position changed meanwhile
    use.disabled = !!bad;
    verdict.classList.toggle("bad", !!bad);
    verdict.textContent = bad || (p.result ? `This position is legal, and the game is over: ${ending(p)}.` : "This position is legal.");
  }

  async function endEdit() {
    const g = { headers: {}, fen: editFen(), moves: [] };
    await api("position", { fen: g.fen });          // an impossible position stays in the editor
    if (after) { edit = null; return leaveEdit(g.fen); }
    await load(g);
  }
  function leaveEdit(fen) { const { done } = after; after = null; return done(fen); }

  return {
    async enter() {
      if (!tree) await begin();
      else { draw(); if (R && R.running) poll(); else restart(); }
    },
    leave() { clearTimeout(timer); clearTimeout(wait); hidePreview(); if (after) edit = after = null; if (on && !(R && R.running)) api("analysis/stop", {}).catch(() => {}); },
    draw,
    async step(way) {
      if (edit) return;
      const to = { first: tree.root, prev: tree.at.up || tree.root, next: tree.at.kids[0] || tree.at, last: tree.end() }[way];
      if (to !== tree.at) await go(to);
    },
    async setUp(pos, done) {        // the editor for another page; the game here stays
      if (!tree) await begin();
      await app.go("analyse");
      after = { pos, done };
      startEdit();
    },
    async open(g) {
      edit = null;
      await app.go("analyse");
      await lend(g);
    },
  };
}

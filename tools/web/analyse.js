// analyse.js -- replay a game or a position with the engine beside it

import { $, api, copy, count, el, field, guard, numberField, remember, scoreText, select, share, span, toast, value, wdlBar } from "./util.js";
import { pieceEl } from "./board.js";
import { Tree, keepInView } from "./tree.js";

// how much of the expected score (win 1, draw 0.5) a move gave away
const GRADES = [[0.30, "blunder", "??"], [0.20, "mistake", "?"], [0.10, "inaccuracy", "?!"]];
const grade = loss => GRADES.find(g => loss >= g[0]);

export function makeAnalyse(app, root) {
  let tree = null, headers = {}, on = false, A = null, timer = 0, R = null, games = [], edit = null, wait = 0;
  let after = null;       // { pos, done(fen or null) } while another page uses the editor
  let line = [];          // the main line the review belongs to
  // the number of the last question; an answer to an older one is not drawn
  let asked = 0, liveId = 0, reviewId = 0, before = null;

  // the engine ----------------------------------------------------------------------------
  const E = app.engineFields(["multipv", "threads", "hash", "net", "depth", "nodes"]);
  const secs = numberField({ placeholder: "no limit" });
  remember("analyse", { ...E.inputs, secs });
  const toggle = el("button.main", { onclick: guard(() => { on = !on; return restart(); }) });
  const state = el("span.muted.small"), chances = el("div"), lines = el("div");
  const engine = el("div.card", {}, el("div.row", {}, toggle, state), chances, lines,
    el("details.inner", {}, el("summary", {}, "Engine settings"), el("div.fields.three", {}, ...E.fields, field("Seconds", secs))));
  engine.querySelector("details").addEventListener("change", guard(() => restart()));
  chances.style.margin = "10px 0 4px";

  // the moves and the review ---------------------------------------------------------------
  const title = el("div.small.muted"), list = el("div"), graph = el("div"), counts = el("div.small.muted");
  const per = numberField({ value: "0.2" });
  remember("review", { per });
  per.style.width = "64px";
  const review = el("button", { onclick: guard(startReview) }, "Review the game");
  const del = el("button", { onclick: guard(() => { tree.remove(tree.at); return moved(); }) }, "Delete move");
  const moves = el("div.card", {}, title, list, graph, counts,
    el("div.row", {}, review, el("label.tick", {}, per, "s per move"), del));
  moves.querySelector(".row").style.marginTop = "10px";

  // position and files ---------------------------------------------------------------------
  const fen = el("input", { type: "text", readOnly: true, onclick: e => e.target.select() });
  const out = el("div.card", {}, field("FEN of this position", fen), el("div.row", {},
    el("button", { onclick: guard(() => copy(fen.value, "FEN")) }, "Copy FEN"),
    el("button", { onclick: guard(async () => copy((await api("pgn", { fen: tree.start.start, moves: tree.main().map(n => n.uci), headers })).pgn, "PGN")) }, "Copy PGN"),
    el("button", { onclick: guard(() => app.pages.play.from({ start: tree.start.start, moves: tree.moves(), fen: fen.value })) }, "Play from here"),
    el("button", { onclick: guard(() => app.pages.simulate.from(fen.value)) }, "Simulate from here")));
  const text = el("textarea", { placeholder: "Paste a FEN or a PGN, or drop a .pgn file here", spellcheck: false });
  const file = el("input", { type: "file", accept: ".pgn,.txt,.fen", hidden: true, onchange: guard(async () => { const f = file.files[0]; file.value = ""; if (f) await read(f); }) });
  const pick = el("select", { hidden: true, onchange: guard(async () => {
    const g = games[pick.value];         // the server reads a game only when it is wanted
    await load(g.moves ? g : (await api("import", { game: g })).games[0]);
  }) });
  const input = el("div.card", {}, el("h2", {}, "Open"), text, pick, file, el("div.row", {},
    el("button.main", { onclick: guard(() => take(text.value)) }, "Open"), el("button", { onclick: () => file.click() }, "PGN file"),
    el("button", { onclick: guard(() => load({ headers: {}, fen: "", moves: [] })) }, "Start position"), el("button", { onclick: startEdit }, "Set up a position")));
  pick.style.marginTop = "10px";
  input.addEventListener("dragover", e => e.preventDefault());
  input.addEventListener("drop", guard(async e => { const f = e.dataTransfer.files[0]; if (f) { e.preventDefault(); await read(f); } }));
  async function read(f) {
    if (f.size > 7e6) throw new Error("the file is larger than 7 MB");
    await take(await f.text());
  }

  const editor = el("div.card", { hidden: true });
  root.append(editor, engine, moves, out, input);

  async function take(t) {
    const r = await api("import", { text: t });
    games = r.games;
    pick.hidden = games.length < 2;
    pick.replaceChildren(...games.map((g, i) => el("option", { value: i }, `${i + 1}. ${g.headers.White || "?"} - ${g.headers.Black || "?"}  ${g.result || g.headers.Result || ""}`)));
    text.value = games.length < 2 ? t : "";
    await load(games[0]);
  }

  async function load(g) {
    const t = await Tree.of(g.fen, g.moves);
    if (g.moves.length) t.at = t.root;
    clearTimeout(timer);
    if (R && R.running) await api("analysis/stop", {});
    reviewId = 0;
    A = before = null;
    tree = t;
    headers = Object.fromEntries(Object.entries(g.headers || {}));
    R = null;
    line = [];
    if (g.error) toast(g.moves.length ? `Read up to an error: ${g.error}` : g.error);
    await moved();
  }

  // the live analysis ---------------------------------------------------------------------
  async function moved() { liveId = 0; await tree.position(); draw(); restart(); }

  function restart() {
    clearTimeout(wait);
    if (R && R.running) { draw(); return; }          // the engine is busy with the review
    wait = setTimeout(guard(send), 60);
  }

  async function send() {
    clearTimeout(timer);
    liveId = 0;
    if (!on || app.tab !== "analyse" || edit) {
      if (A && A.running && A.kind === "live") A = await api("analysis/stop", {});
      return draw();
    }
    const v = Object.fromEntries(Object.entries(E.inputs).map(([k, i]) => [k, value(i)]));
    const mine = liveId = ++asked;
    try {
      const a = await api("analysis/live", { ...v, movetime: secs.value.trim() ? Math.round(Number(value(secs)) * 1000) : "",
        fen: tree.start.start, moves: tree.moves(), id: mine });
      if (liveId !== mine) return;
      A = a;
    } catch (e) { on = false; draw(); throw e; }
    draw();
    poll();
  }

  function poll() {
    clearTimeout(timer);
    timer = setTimeout(guard(async () => {
      if (app.tab !== "analyse") return;
      const a = await api("analysis"), was = R && R.running;
      if (a.id !== (a.kind === "review" ? reviewId : liveId)) return;
      A = a;
      if (a.kind === "review") R = a;
      if (a.error) { on = false; draw(); toast(a.error); return; }
      draw();
      if (a.running) poll();
      else if (was) restart();
    }), 200);
  }

  async function startReview() {
    if (R && R.running) {
      reviewId = 0;
      clearTimeout(timer);
      R = { ...R, ...await api("analysis/stop", {}), running: false };
      return restart();
    }
    const now = tree.main();
    if (!now.length) throw new Error("open a game first");
    clearTimeout(wait);
    const s = Number(value(per));
    if (!(s >= 0.01)) throw new Error("the review needs at least 0.01 s per move");
    line = now;
    liveId = 0;
    const mine = reviewId = ++asked;
    const a = await api("analysis/review", { fen: tree.start.start, moves: now.map(n => n.uci), movetime: Math.round(s * 1000),
      net: E.inputs.net.value, threads: value(E.inputs.threads), hash: value(E.inputs.hash), id: mine });
    if (reviewId !== mine) return;
    A = R = a;
    draw();
    poll();
  }

  // ply i was played in position i-1; the points are White's chances in each position
  function loss(i) {
    const a = R && R.points[i - 1], b = R && R.points[i];
    if (!a || !b || a.best === line[i - 1].uci) return 0;
    return Math.max(0, tree.number(i).white ? a.share - b.share : b.share - a.share);
  }

  // drawing -------------------------------------------------------------------------------
  function draw() {
    if (app.tab !== "analyse" || !tree || !tree.at.pos) return;
    editor.hidden = !edit;
    for (const c of [engine, moves, out, input]) c.hidden = !!edit;
    if (edit) return drawEdit();
    const pos = tree.at.pos, live = on && A && A.kind === "live" && A.id === liveId ? A.lines : [];
    const i = line.indexOf(tree.at), known = R && R.points[tree.at === tree.root ? 0 : i >= 0 ? i + 1 : -1];
    const chance = pos.result ? { "1-0": 1, "0-1": 0, "1/2-1/2": 0.5 }[pos.result] : live.length ? share(live[0]) : known ? known.share : on ? before : null;
    before = chance;       // the bar waits here until the engine has looked at the next position
    const name = (c, elo) => headers[c] ? [el("b", {}, headers[c]), el("span.muted.small", {}, headers[elo] || "")] : null;
    app.stage({ pos, last: tree.at.uci, movable: true, chance, white: name("White", "WhiteElo"), black: name("Black", "BlackElo"),
      onMove: async uci => { await tree.play(uci); await moved(); },
      arrows: live.slice(0, 3).map((l, k) => ({ uci: l.pv[0], strength: [0.8, 0.45, 0.25][k] })) });

    toggle.textContent = on ? "Stop" : "Start engine";
    toggle.disabled = !!(R && R.running);
    const top = live[0];
    state.textContent = pos.result ? `${pos.result}, ${pos.termination}` : top ? `depth ${top.depth}, ${count(top.nodes)} nodes, ${count(top.nps)} nodes/s${A.running ? "" : ", done"}` : on ? "starting" : "";
    chances.replaceChildren(top && top.wdl ? wdlBar(...top.wdl) : "");
    lines.replaceChildren(...live.map(l => el("div.pvline", {}, el("b", {}, scoreText(l)), el("div", {}, l.san.map((s, k) =>
      el("span", { onclick: guard(() => follow(l.pv.slice(0, k + 1))) }, numbered(tree.at.ply + k + 1, k === 0) + s))))));
    if (!on && known && known.best) lines.replaceChildren(el("div.pvline", {}, el("b", {}, scoreText(known)), el("div", {}, "Best in the review: " + known.san.slice(0, 5).join(" "))));

    title.textContent = [headers.Event, headers.Date && headers.Date.replace(/^(\d{4})\.(\d\d)\.(\d\d)$/, "$3.$2.$1"), headers.Result, headers.Termination].filter(x => x && x !== "*" && !/\?/.test(x)).join(", ");
    const box = tree.list(guard(n => { tree.at = n; return moved(); }), n => {
      const k = line.indexOf(n), g = k >= 0 && grade(loss(k + 1));
      return g ? el("span." + g[1], { title: `${g[1]}: gave away ${Math.round(100 * loss(k + 1))} % of the expected score` }, g[2]) : null;
    });
    list.replaceChildren(tree.root.kids.length ? box : el("span.muted.small", {}, "Move a piece, or open a game below."));
    keepInView(box);
    drawReview();
    review.disabled = !tree.root.kids.length;
    review.textContent = R && R.running ? "Stop the review" : "Review the game";
    del.disabled = tree.at === tree.root || !!(R && R.running);
    fen.value = pos.fen;
  }

  const numbered = (ply, first) => { const { no, white } = tree.number(ply); return white ? no + ". " : first ? no + "... " : ""; };

  async function follow(pv) { for (const u of pv) await tree.play(u); await moved(); }

  function drawReview() {
    if (!R || !R.points || !R.points.length) { graph.replaceChildren(); counts.textContent = ""; return; }
    const n = line.length, W = 400, H = 110, x = i => W * i / n, y = s => H * (1 - s), pts = R.points;
    const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg");
    const add = (tag, at) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); svg.append(e); };
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("class", "graph");
    add("path", { d: `M0 ${H}` + pts.map((p, i) => `L${x(i).toFixed(1)} ${y(p.share).toFixed(1)}`).join("") + `L${x(pts.length - 1)} ${H}Z`, fill: "#e9e6df" });
    add("line", { x1: 0, x2: W, y1: H / 2, y2: H / 2, stroke: "#8888", "stroke-width": 1 });
    for (let i = 1; i <= n; i++) { const { no, white } = tree.number(i); if (no === 12 && !white) add("line", { x1: x(i), x2: x(i), y1: 0, y2: H, stroke: "#e0655f", "stroke-width": 2, "stroke-dasharray": "4 3" }); }
    const cur = tree.at === tree.root ? 0 : line.indexOf(tree.at) + 1;
    if (cur || tree.at === tree.root) add("line", { x1: x(cur), x2: x(cur), y1: 0, y2: H, stroke: "#e0a64a", "stroke-width": 3 });
    svg.onclick = guard(e => {
      const r = svg.getBoundingClientRect(), i = Math.round(n * (e.clientX - r.left) / r.width);
      tree.at = i <= 0 ? tree.root : line[Math.min(i, n) - 1];
      return moved();
    });
    graph.replaceChildren(svg);
    if (R.running) counts.textContent = `${pts.length} of ${R.total} positions${R.eta ? ", about " + span(R.eta) + " left" : ""}`;
    else {
      const last = tree.number(n), door = last.no > 12 || (last.no === 12 && !last.white);
      const side = w => GRADES.map(g => { const c = line.filter((_, k) => tree.number(k + 1).white === w && grade(loss(k + 1)) === g).length; return `${c} ${g[1]}${c === 1 ? "" : g[1] === "inaccuracy" ? "" : "s"}`.replace("inaccuracy", c === 1 ? "inaccuracy" : "inaccuracies"); }).join(", ");
      counts.replaceChildren(el("div", {}, "White: " + side(true)), el("div", {}, "Black: " + side(false)),
        el("div", {}, "The graph shows White's chances." + (door && !tree.start.dropped ? " The red line is the drop." : "")));
    }
  }

  // the position editor -------------------------------------------------------------------
  const FILES = "abcdefgh", at = n => FILES.indexOf(n[0]) + 8 * (Number(n[1]) - 1);
  const turn = select([["w", "White"], ["b", "Black"]]), no = numberField({ inputMode: "numeric" });
  const rights = Object.fromEntries([..."KQkq"].map(c => [c, el("input", { type: "checkbox" })]));
  const palette = el("div.palette", {}, [..."KQRBNPkqrbnp"].map(p => { const b = el("button", { onclick: () => { edit.piece = edit.piece === p ? null : p; drawEdit(); } }, pieceEl(p)); b.dataset.p = p; return b; }));
  editor.append(el("h2", {}, "Set up a position"), palette,
    el("div.small.muted", {}, "Choose a piece and click squares. Click the same piece again to remove it. Without a chosen piece, drag pieces; drop one beside the board to remove it."),
    el("div.fields", {}, field("To move", turn), field("Move number", no, "Up to 12 the whole board is there. From 13 on the floor has dropped.")),
    el("div.row", {}, el("span.small.muted", {}, "Castling"), ...[["K", "White O-O"], ["Q", "White O-O-O"], ["k", "Black O-O"], ["q", "Black O-O-O"]].map(([c, t]) => el("label.tick", {}, rights[c], t))),
    el("div.row", {}, el("button.main", { onclick: guard(endEdit) }, "Done"), el("button", { onclick: () => { edit.board.fill(null); drawEdit(); } }, "Empty board"),
      el("button", { onclick: () => { edit = null; if (after) return leaveEdit(null); restart(); draw(); } }, "Cancel")));
  editor.children[2].style.margin = "8px 0 10px";
  no.addEventListener("input", () => drawEdit());
  turn.addEventListener("change", () => drawEdit());

  function startEdit() {
    const p = after ? after.pos : tree.at.pos, f = p.fen.split(" ");
    edit = { board: [...p.board], piece: null };
    turn.value = p.turn;
    no.value = p.number;
    for (const c in rights) rights[c].checked = f[2].includes(c);
    restart();
    draw();
  }
  const dropped = () => Number(no.value) > 12;
  function drawEdit() {
    for (const b of palette.children) b.classList.toggle("on", b.dataset.p === edit.piece);
    const n = Math.min(12, Math.max(1, Number(no.value) || 1));
    const pos = { board: edit.board, legal: [], dropped: dropped(), check: null, result: null, turn: turn.value, countdown: dropped() ? 0 : (12 - n) * 2 + (turn.value === "w" ? 2 : 1) };
    app.stage({ pos, edit: {
      down(s) {
        if (!edit.piece) return edit.board[at(s)] ? "drag" : null;
        edit.board[at(s)] = edit.board[at(s)] === edit.piece ? null : edit.piece;
        drawEdit();
      },
      drop(a, b) { const p = edit.board[at(a)]; edit.board[at(a)] = null; if (b) edit.board[at(b)] = p; drawEdit(); },
    } });
  }
  async function endEdit() {
    const rows = [];
    for (let r = 7; r >= 0; r--) {
      let s = "", gap = 0;
      for (let f = 0; f < 8; f++) {
        const p = edit.board[r * 8 + f];
        if (p) { s += (gap || "") + p; gap = 0; } else gap++;
      }
      rows.push(s + (gap || ""));
    }
    const cr = dropped() ? "-" : [..."KQkq"].filter(c => rights[c].checked).join("") || "-";
    const g = { headers: {}, fen: `${rows.join("/")} ${turn.value} ${cr} - 0 ${no.value.trim() || 1}`, moves: [] };
    await api("position", { fen: g.fen });          // an impossible position stays in the editor
    edit = null;
    if (after) return leaveEdit(g.fen);
    await load(g);
  }
  function leaveEdit(fen) { const { done } = after; after = null; return done(fen); }

  return {
    async enter() {
      if (!tree) await load({ headers: {}, fen: "", moves: [] });
      else { draw(); if (R && R.running) poll(); else restart(); }
    },
    leave() { clearTimeout(timer); if (after) edit = after = null; if (on && !(R && R.running)) api("analysis/stop", {}).catch(() => {}); },
    draw,
    async step(way) {
      if (edit) return;
      const to = { first: tree.root, prev: tree.at.up || tree.root, next: tree.at.kids[0] || tree.at, last: tree.end() }[way];
      if (to !== tree.at) { tree.at = to; await moved(); }
    },
    async setUp(pos, done) {        // the editor for another page; the game here stays
      tree = tree || await Tree.of("");
      await app.go("analyse");
      after = { pos, done };
      startEdit();
    },
    async open(g) {
      edit = null;
      tree = tree || await Tree.of("");
      await app.go("analyse");
      await load(g);
    },
  };
}

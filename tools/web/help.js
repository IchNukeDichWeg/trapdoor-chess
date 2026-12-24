// help.js -- the help window: the rules, the keys and what each page does

import { el } from "./util.js";
import { pieceEl } from "./pieces.js";

const p = (...kids) => el("p", {}, ...kids);
const h = text => el("h3", {}, text);
const list = (...items) => el("ul", {}, items.map(i => el("li", {}, i)));
const table = rows => el("table", {}, rows.map(([keys, what]) => el("tr", {},
  el("th", { scope: "row" }, keys.split(" / ").flatMap((k, i) => [i ? " or " : "", el("kbd", {}, k)])), el("td", {}, what))));
const words = rows => el("dl", {}, rows.flatMap(([word, what]) => [el("dt", {}, word), el("dd", {}, what)]));

// a small board in the colours and pieces the user chose; ranks: the first part of a FEN
function diagram(ranks, text, { dropped = false, last = [] } = {}) {
  const board = el("div.board", { role: "img", ariaLabel: text });
  ranks.split("/").forEach((row, r) => [...row.replace(/\d/g, n => " ".repeat(n))].forEach((c, f) => {
    const rim = r % 7 === 0 || f % 7 === 0, sq = el("div.sq." + ((r + f) % 2 ? "d" : "l"));
    if (rim) sq.classList.add(dropped ? "void" : "rim");
    if (last.includes("abcdefgh"[f] + (8 - r))) sq.classList.add("last");
    sq.style.setProperty("--rim", 0.4);
    if (c !== " ") sq.append(pieceEl(c));
    board.append(sq);
  }));
  return el("figure", {}, board, el("figcaption", {}, text));
}

// built when the window opens, so the diagrams follow the settings. docs/rules.md is the specification
const PARTS = [
  ["rules", "Rules", () => [
    p("The game is normal chess until Black's 12th move. Right after that move the rim drops: files a and h and ranks 1 and 8, "
      + "with every piece on them. The game goes on with what is left on b2 to g7."),
    el("div.pair", {},
      diagram("rn5r/pp3kpp/3qpn2/3p4/3P4/3Q1N2/PP1BKPPP/R6R", "Black is about to play move 12. The hatched squares will drop."),
      diagram("8/1p3kp1/2nqpn2/3p4/3P4/3Q1N2/1P1BKPP1/8", "Black moved the knight to c6 and saved it. All rooks and the pawns on files a and h fell.", { dropped: true, last: ["c6"] })),
    h("The kings"),
    list("A king that falls loses the game, even if its own side made the last move. If both kings fall, the game is a draw.",
      "This comes before mate: if Black gives mate on move 12 with the black king on the rim, Black loses.",
      "Mate and stalemate on move 12 are judged on the small board, after the drop.",
      "Until the drop every check counts, also one from a piece that is about to fall."),
    h("After the drop"),
    list("White promotes on rank 7 and Black on rank 2, to a queen, rook, bishop or knight.",
      "A pawn that is on that rank already promotes where it stands. See Promotion.",
      "Pawns may still go two squares from rank 2 (White) or rank 7 (Black), and en passant is still allowed.",
      "There is no castling."),
    h("Draws"),
    p("Stalemate, the same position three times, 50 moves by each side without a capture or a pawn move, "
      + "and, after the drop, a king against a king alone or with one bishop or knight."),
  ]],
  ["promotion", "Promotion", () => [
    p("When the rim drops, a pawn may already stand on the new last rank: rank 7 for White, rank 2 for Black. "
      + "It has no square to go to, but it can promote where it stands. The new piece then makes the move of that turn."),
    el("div.pair", {},
      diagram("8/2P5/5kp1/8/1r6/5P2/5K2/8", "White to move. The pawn on c7 cannot go forward.", { dropped: true }),
      diagram("8/8/5kp1/8/1r6/2Q2P2/5K2/8", "The pawn became a queen on c7, and the queen moved to c3. That was one move.", { dropped: true, last: ["c7", "c3"] })),
    h("On the board"),
    p("Click the pawn, choose a piece, then move that piece. Esc or a click beside the choice cancels it."),
    h("Details"),
    list("Only the new piece may make the move, and only one pawn can promote in this way in a turn.",
      "The pawn may wait and promote on a later turn.",
      "If the new piece attacks the enemy king, it may take the king at once. That wins the game.",
      "Your own king may not be in check after the move. If you are in check, you can promote in this way only if the move of the new piece ends the check."),
  ]],
  ["pages", "Pages", () => [
    h("Play"),
    p("A game against the engine, with or without a clock. The engine has ten levels, 1 is the easiest, and its full strength. You can also give it less time than you. "
      + "The clocks start after the first move of each side."),
    h("Analyse"),
    p("Open a game or a position, or move the pieces for both sides. The engine shows its best moves and who stands better. "
      + "Another move at an earlier point starts a variation. A review checks every move of the game and marks the ones that gave away the most."),
    p("Right-click a move in the list, or use the three dots beside it, to add a mark or a comment or to delete it."),
    h("Simulate"),
    p("The engine plays many quick games against itself from one position. You see how often each side won and which moves were played. "
      + "Click a game to open it in Analyse. The last simulations stay in a list, so you can compare two openings."),
    p("To find the best of a few moves, choose \u201cWhich move is best\u201d and make two to six moves on the board. Each one gets the same number of games, and the page says which difference is more than luck."),
  ]],
  ["keys", "Keys and mouse", () => [
    table([["\u2190 / \u2192", "One move back or on"], ["\u2191 / \u2193", "First or last position"], ["F", "Turn the board"], ["?", "Open this help"],
      ["Q / R / B / N", "Choose the piece when a pawn promotes"], ["Esc", "Cancel the choice, or close a window"]]),
    h("Moving"),
    p("Drag a piece, or click it and then click the square."),
    p("With the keyboard: press Tab until the board has the focus, choose a square with the arrow keys, pick the piece up with Enter and put it down with Enter."),
    p("In the list of moves the up and down arrows choose a move and Enter goes to it. In Analyse, M opens its menu: marks, comment, delete. "
      + "The button with three dots beside the current move opens it too."),
    h("Arrows and circles"),
    table([["Right-drag", "Draw an arrow"], ["Right-click", "Draw a circle"], ["Shift", "Hold it for red"], ["Alt", "Hold it for blue (Option on a Mac)"], ["Shift + Alt", "Hold both for yellow"]]),
    p("Draw the same arrow or circle again to remove it. A click on the board removes all of them."),
  ]],
  ["words", "Words", () => [words([
    ["Rim", "The 28 squares at the edge of the board: files a and h, ranks 1 and 8."],
    ["FEN", "One line of text that describes a position."],
    ["PGN", "The usual text format for whole games. Most chess programs can read it."],
    ["Score", "How good the position is for White, in pawns: +1.00 is about one pawn better, -1.00 one pawn worse. #3 means that White mates in 3 moves, -#3 that Black does."],
    ["White's score in Simulate", "The share of the points that White won: a win counts 1, a draw a half. 50% is equal. The number after \u00b1 is the 95% margin."],
    ["Depth", "How far the engine looks ahead, in half-moves. A half-move is one move by one side."],
    ["Positions (nodes)", "How many positions the engine looks at while it thinks. Fewer make it weaker."],
    ["Lines", "How many of the best moves the engine shows, each with the moves it expects next."],
    ["Neural net", "The part of the engine that judges a position. Without a net the engine uses a hand-written formula, which is a lot weaker."],
    ["Threads", "How many processor cores one engine uses. More is faster."],
    ["Memory (hash)", "The table in which the engine keeps positions it has seen. More helps in long searches."],
  ])]],
  ["data", "Your data", () => [
    p("The page and the engine run on this computer. Nothing goes to the internet, and there is no account."),
    list("The game you play, the analysis by the engine and the last simulations are in the memory of the program that shows this page (tools/play.py). They are gone when you stop it.",
      "To keep a game, open it in Analyse and choose Copy or save. Simulated games can be downloaded as one PGN file.",
      "The game on the Analyse page stays in this browser with its variations and comments, until you open another one. The review of a game is not kept when you load the page again.",
      "Your settings stay in this browser too. If you delete the browser data of this page, they go back to normal."),
  ]],
];

let part = "rules";
const nav = el("nav", { ariaLabel: "Help topics" }), body = el("div.text", { tabIndex: 0 });
const close = el("button", { type: "button", onclick: () => dialog.close() }, "Close");
// a click on the dialog itself is a click beside the window: its content covers all of it
const dialog = el("dialog", { id: "help", onclick: e => { if (e.target === dialog) dialog.close(); } },
  el("div.window", {}, el("div.top", {}, el("h2", { id: "help-title" }, "Help"), close), nav, body));
dialog.setAttribute("aria-labelledby", "help-title");

function show(name) {
  part = name;
  nav.replaceChildren(...PARTS.map(([n, title]) => {
    const b = el("button" + (n === name ? ".on" : ""), { type: "button", onclick: () => { show(n); nav.querySelector(".on").focus(); } }, title);
    if (n === name) b.setAttribute("aria-current", "true");
    return b;
  }));
  const [, title, make] = PARTS.find(x => x[0] === name);
  body.replaceChildren(...make());
  body.setAttribute("aria-label", title);
  body.scrollTop = 0;
}

export function openHelp(name) {      // a part of PARTS; without one, the part that was open last
  if (!dialog.isConnected) document.body.append(dialog);
  show(PARTS.some(x => x[0] === name) ? name : part);
  if (!dialog.open) dialog.showModal();
  nav.querySelector(".on").focus();
  seen();
}

// one quiet line for people who do not know the game, until they read or hide it
let hint = null;
function seen() {
  if (hint) hint.remove();
  hint = null;
  try { localStorage.setItem("helpSeen", "1"); } catch { /* private window */ }
}
let known = false;
try { known = !!localStorage.getItem("helpSeen"); } catch { /* private window */ }
if (!known) {
  hint = el("p.newcomer", {}, "New to Trap Door Chess? ", el("button", { type: "button", onclick: () => openHelp("rules") }, "Read the rules"),
    el("button", { type: "button", onclick: seen }, "Hide"));
  document.querySelector("aside").prepend(hint);
}

// art.js -- the drawn piece sets. All shapes were drawn for this project, none is copied from
// another set, so they are under the licence of the repository.
//
// A piece stands in a box of 100 x 100, centre line x = 50, base line y = 88. Pieces that are the
// same on both sides are given as their right half, from the top of the centre line to its foot.

function both(half) {     // the whole outline of a right half ("50 20 L 60 30 C ..., L 50 88")
  const steps = [], n = half.split(/[LC]/).map(s => s.trim().split(/\s+/).map(Number)), kind = half.match(/[LC]/g);
  let at = n[0];
  kind.forEach((k, i) => { steps.push([k, at, n[i + 1]]); at = n[i + 1].slice(-2); });
  const m = x => +(100 - x).toFixed(2);
  const back = steps.reverse().map(([k, from, to]) => k === "L" ? `L${m(from[0])} ${from[1]}`
    : `C${m(to[2])} ${to[3]} ${m(to[0])} ${to[1]} ${m(from[0])} ${from[1]}`);
  return "M" + half + back.join("") + "Z";
}
const ball = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 1 ${2 * r} 0a${r} ${r} 0 1 1 ${-2 * r} 0Z`;
const path = (d, more) => `<path d="${d}" ${more}/>`;

// classic: turned wood, a line around it and lines at the joints
const FOOT = "L 73 77 C 76 79 77 81 77 84 L 77 88 L 50 88";
const CLASSIC = {
  p: { body: both("50 21 C 56.6 21 61.5 26 61.5 32.2 C 61.5 36 59.8 39.2 57 41.2 L 62.5 42.5 C 65 44 65 47.5 62 48.8 L 57.5 49.5 C 58.5 60 62 67 68 72 C 72.5 75.5 74 79 74 83 L 74 88 L 50 88"),
       lines: "M42.5 49.5H57.5M29 79.5H71" },
  r: { body: both("50 20 L 55.5 20 L 55.5 26 L 63.5 26 L 63.5 20 L 73 20 L 73 34 L 65.5 41 L 67 66 L 73 72 " + FOOT),
       lines: "M27 34H73M34.5 41H65.5M33 66H67M27 77H73" },
  n: { body: "M27 77C27 64 43 60 45.5 48C40 53 35 53 31 57C28 61.5 24 62.5 20.5 60C16.5 57.5 16 53 18 49C22 42 26 37 28 30C29 26 31 23.5 33.5 21L33 11.5L42 17C44 15 46 12.5 48 10.5L51.5 17.5C68 22 77 40 73 77C76 79 77 81 77 84L77 88H23V84C23 81 24 79 27 77Z",
       lines: "M52 27C63 34 67 50 64.5 69M27 77H73M22.5 57.5L27.5 53.5", dots: ball(35.5, 31.5, 2.5) + ball(22, 51.5, 1.4) },
  b: { body: both("50 19 C 58 25 66 34 66 43 C 66 49 63 53.5 59 56 L 63 58 C 65 60 64.5 63 62 64 L 58 65 C 59 69 64 71 69 73 " + FOOT) + ball(50, 14, 4.6),
       lines: "M41 56H59M42 65H58M27 77H73M52 41L59.5 31" },
  q: { body: both("50 20 L 58.5 45 L 67.5 22.5 L 70 47 L 83 30 C 80 41 74 49 71 58 L 69 63 C 67 66 68 69 73 72 " + FOOT)
         + ball(50, 15, 4.4) + ball(68, 18, 4.4) + ball(32, 18, 4.4) + ball(84, 26, 4.4) + ball(16, 26, 4.4),
       lines: "M29 58C42 54.5 58 54.5 71 58M31.5 65C43 62.5 57 62.5 68.5 65M27 77H73" },
  k: { body: both("50 7 L 53.2 7 L 53.2 12 L 58.5 12 L 58.5 18 L 53.2 18 L 53.2 23.5 C 58 24.5 61 27 62 31 C 70 28 80 32 80 42 C 80 50 73 54 70 60 L 69 63 C 67 66 68 69 73 72 " + FOOT),
       lines: "M50 57C50 47 53 37 62 31M50 57C50 47 47 37 38 31M30 60C42 56 58 56 70 60M31.5 66.500C43 63.5 57 63.5 68.5 66.500M27 77H73" },
};
function classic(p, white) {
  const s = CLASSIC[p], ink = white ? "#1c1c1f" : "#f2efe8";
  return (white ? "" : path(s.body, 'fill="none" stroke="#fff" stroke-opacity=".4" stroke-width="6.5"'))
    + path(s.body, `fill="${white ? "#fff" : "#2b2b2f"}" stroke="${white ? "#1c1c1f" : "#0d0d0f"}" stroke-width="3.4"`)
    + path(s.lines, `fill="none" stroke="${ink}" stroke-width="${white ? 2.8 : 2.4}"`)
    + (s.dots ? path(s.dots, `fill="${ink}"`) : "");
}

// flat: broad shapes without lines, the right side in shade
const BAR = "50 76 L 74 76 C 77 76 79 78 79 81 L 79 88 L 50 88";
const FLAT = {
  p: ["50 24 C 58 24 64 30 64 38 C 64 43 61.5 47 58 49.5 C 59 58 63 65 70 71 L 50 71", "50 76 L 70 76 C 73 76 75 78 75 81 L 75 88 L 50 88"],
  r: ["50 20 L 56 20 L 56 27 L 64 27 L 64 20 L 75 20 L 75 38 L 67 44 L 69 71 L 50 71", BAR],
  b: ["50 11 C 62 21 70 32 70 44 C 70 54 64 60 62 62 L 67 71 L 50 71", BAR],
  q: ["50 13 L 60 40 L 73 19 L 73 42 L 87 30 L 74 71 L 50 71", BAR],
  k: ["50 8 L 54.5 8 L 54.5 14 L 60.5 14 L 60.5 22 L 54.5 22 L 54.5 30 C 72 27 84 33 82 46 C 81 55 75 61 73 71 L 50 71", BAR],
};
const HORSE = "M31 71C31 60 44 58 47 49C41 54 36 54 32 59C28 64 22 63 18 59C14 55 15 50 18 46C23 39 26 34 28 27L31 11L42 18C64 18 76 38 72 71Z";
const HORSE_SHADE = "M42 18C64 18 76 38 72 71H56C64 50 58 30 42 18Z";
function flat(p, white) {
  const parts = p === "n" ? [HORSE, both(BAR)] : FLAT[p].map(both), whole = parts.join("");
  const shade = p === "n" ? HORSE_SHADE + "M" + BAR + "Z" : FLAT[p].map(h => "M" + h + "Z").join("");
  return path(whole, `fill="none" stroke="${white ? "#2a2a2e" : "#fff"}" stroke-opacity="${white ? 1 : .55}" stroke-width="5"`)
    + path(whole, `fill="${white ? "#fdfcf9" : "#46464d"}"`) + path(shade, `fill="${white ? "#d5d1c8" : "#26262a"}"`)
    + (p === "n" ? path(ball(35, 33, 3), `fill="${white ? "#2a2a2e" : "#fff"}"`) : "")
    + (p === "b" ? path("M53 42L62 30", `fill="none" stroke="${white ? "#2a2a2e" : "#fff"}" stroke-width="4"`) : "");
}

// geometric: straight edges and circles only
const GEOMETRIC = {
  p: ball(50, 42, 13) + "M50 60L73 88H27Z",
  r: "M24 24H38V34H43V24H57V34H62V24H76V48H69V88H31V48H24Z",
  n: "M30 88L48 54L30 62L18 50L34 26V12L48 22L74 46V88Z",
  b: "M50 12L72 46L60 66L72 88H28L40 66L28 46Z",
  q: "M16 24L34 46L50 16L66 46L84 24L74 88H26Z",
  k: "M45 8H55V17H64V27H55V36H80L72 88H28L20 36H45V27H36V17H45Z",
};
const CUT = { n: ball(41, 35, 3.5), b: "M47 47L59 30L63 36L52 52Z", q: "M30 72H70V78H30Z", k: "M30 72H70V78H30Z", r: "M31 72H69V78H31Z" };
function geometric(p, white) {
  return path(GEOMETRIC[p], `fill="${white ? "#fff" : "#1f1f23"}" stroke="${white ? "#1f1f23" : "#e9e6df"}" stroke-width="3.6"`)
    + (CUT[p] ? path(CUT[p], `fill="${white ? "#1f1f23" : "#e9e6df"}"`) : "");
}

// letters: White is round, Black is square, so that the sides differ in shape too
const LETTER = {
  k: "M38 30V70M62 30L38 53M46 46L63 70", q: "M50 30C38 30 32 38 32 50C32 62 38 70 50 70C62 70 68 62 68 50C68 38 62 30 50 30ZM55 58L68 73",
  r: "M38 70V30H51C59 30 63 34 63 41C63 48 59 52 51 52H38M51 52L64 70", b: "M38 30V70H52C60 70 64 66 64 60C64 53 60 49.5 52 49.500H38H50C57 49.5 61 46 61 40C61 34 57 30 50 30Z",
  n: "M36 70V30L64 70V30", p: "M41 66V35H51C58 35 62 39 62 44.500C62 50 58 54 51 54H41",
};
function letters(p, white) {
  const r = p === "p" ? 28 : 38, a = 50 - r;
  return (white ? path(ball(50, 50, r), 'fill="#fff" stroke="#1f1f23" stroke-width="4"')
    : `<rect x="${a + 2}" y="${a + 2}" width="${2 * r - 4}" height="${2 * r - 4}" rx="7" fill="#1f1f23" stroke="#fff" stroke-width="3"/>`)
    + path(LETTER[p], `fill="none" stroke="${white ? "#1f1f23" : "#fff"}" stroke-width="${p === "p" ? 6 : 7}"`);
}

export const ART = { classic, flat, geometric, letters };

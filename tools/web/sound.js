// sound.js -- short sounds, made in the browser

import { prefs } from "./prefs.js";

// a note that starts at once and dies away; f1: the pitch it slides to
function note(ctx, out, t, len, gain, f0, f1 = f0, type = "sine") {
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.type = type;
  o.frequency.setValueAtTime(f0, t);
  o.frequency.exponentialRampToValueAtTime(f1, t + len);
  fade(g, t, len, gain);
  o.connect(g).connect(out);
  o.start(t); o.stop(t + len);
}
// a short rush of noise around one pitch: wood on wood, or rubble
function knock(ctx, out, t, len, gain, f0, f1 = f0, q = 1) {
  const n = Math.ceil(len * ctx.sampleRate), b = ctx.createBuffer(1, n, ctx.sampleRate), d = b.getChannelData(0);
  for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
  const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
  s.buffer = b;
  f.type = "bandpass"; f.Q.value = q;
  f.frequency.setValueAtTime(f0, t);
  f.frequency.exponentialRampToValueAtTime(f1, t + len);
  fade(g, t, len, gain);
  s.connect(f).connect(g).connect(out);
  s.start(t); s.stop(t + len);
}
function fade(g, t, len, gain) {      // 3 ms up, so that nothing clicks, and down to silence
  g.gain.setValueAtTime(0, t);
  g.gain.linearRampToValueAtTime(gain, t + 0.003);
  g.gain.exponentialRampToValueAtTime(0.0005, t + len);
}

// rank: a sound cuts off one of a lower rank; hold: for this long (s) an equal or lower one is left
// out, so quick moves stay single knocks and a move cannot cut off the falling floor
export const SOUNDS = {
  move: { rank: 1, hold: 0.09, make: (c, o, t) => {
    knock(c, o, t, 0.035, 0.32, 1700);
    note(c, o, t, 0.08, 0.2, 300, 170);
  } },
  capture: { rank: 2, hold: 0.09, make: (c, o, t) => {
    knock(c, o, t, 0.05, 0.42, 1100);
    note(c, o, t, 0.12, 0.24, 230, 110);
    knock(c, o, t + 0.045, 0.04, 0.24, 2100);
  } },
  check: { rank: 3, hold: 0.12, make: (c, o, t) => {
    knock(c, o, t, 0.035, 0.26, 1700);
    note(c, o, t, 0.09, 0.11, 587);
    note(c, o, t + 0.07, 0.15, 0.12, 784);
  } },
  promote: { rank: 4, hold: 0.16, make: (c, o, t) => {
    [523, 659, 784].forEach((f, i) => note(c, o, t + 0.06 * i, 0.12, 0.13, f));
  } },
  low: { rank: 4, hold: 0.2, make: (c, o, t) => {
    note(c, o, t, 0.08, 0.13, 880);
    note(c, o, t + 0.12, 0.09, 0.13, 880);
  } },
  drop: { rank: 5, hold: 0.5, make: (c, o, t) => {
    note(c, o, t, 0.55, 0.26, 190, 52);
    knock(c, o, t, 0.6, 0.34, 900, 140, 0.8);
    [0.09, 0.17, 0.28, 0.4].forEach((d, i) => knock(c, o, t + d, 0.07, 0.2 - 0.035 * i, 620 - 90 * i));
  } },
  end: { rank: 6, hold: 0.25, make: (c, o, t) => {
    note(c, o, t, 0.24, 0.13, 392);
    note(c, o, t + 0.05, 0.19, 0.13, 523);
  } },
};

let ctx = null, now = null;       // now: the sound that plays, { rank, start, free, gain }

function play(what) {
  const s = SOUNDS[what];
  let t = ctx.currentTime + 0.005;
  if (now && t < now.free) {
    // the end waits for the move or the drop that made it; the others replace a lesser sound
    if (what === "end" && now.rank < s.rank) { t = now.free; now.start = 0; }
    else if (s.rank <= now.rank) return;
  }
  if (now && now.start > ctx.currentTime) now.gain.disconnect();      // asked for in the same moment
  else if (now) now.gain.gain.setTargetAtTime(0, t, 0.006);
  const gain = ctx.createGain();
  gain.connect(ctx.destination);
  s.make(ctx, gain, t);
  now = { rank: s.rank, start: t, free: t + s.hold, gain };
}

// what: move, capture, check, drop, promote, end, low
export function sound(what) {
  // browsers allow no sound before the first click or key, and complain about a try
  if (!prefs.sound || !SOUNDS[what] || navigator.userActivation && !navigator.userActivation.hasBeenActive) return;
  try {
    ctx = ctx || new AudioContext();
    if (ctx.state === "running") return play(what);
    const asked = performance.now();       // a sound that would come late is left out
    ctx.resume().then(() => { if (performance.now() - asked < 400) play(what); }, () => {});
  } catch { /* no sound device: the game goes on without */ }
}

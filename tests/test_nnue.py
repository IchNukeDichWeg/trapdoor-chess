"""tests/test_nnue.py -- the neural net evaluation (PROMPT 6.1, 6.3).

    python3 tests/test_nnue.py build/trapdoor [more builds ...]

Writes three small nets with random weights (no trained net is needed) and
checks, on every build:

  reference  the engine's `eval` equals a second implementation in this file,
             which has its own feature numbering and its own arithmetic, on
             about 640 positions on both sides of the drop. A net with weights
             of the size training gives stays within FLOAT_CP of the same
             net in floating point without any rounding. (Trained nets are
             checked by tools/train.py when it writes them.)
  symtest    random games inside the engine: the kept sums, the table of
             scores and the vector code give what plain C gives from scratch,
             the colour-flipped position has the same eval, and the search
             stays symmetric.
  bench      every build searches the same tree with the net.
  doomed     a king that cannot leave the rim in time scores as by hand.
  files      a damaged, cut or foreign file is refused, and the engine goes
             back to the hand-written eval.
"""

import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile

from engine import HAND, ROOT

KING_BUCKET = {   # (dropped, rank from the king's side, file a-d) -> bucket
    **{(0, r, f): 0 if r == 0 and f < 3 else 1 if r == 0 else 2 if r == 1 and f < 3 else 3
       for r in range(8) for f in range(4)},
    **{(1, r, f): (4 if f < 3 else 5) if r < 2 else (6 if f < 3 else 7) if r == 2
       else 8 if r == 3 else 9 if r == 4 else 10 for r in range(8) for f in range(4)}}
INPUTS, COUNTS, STACKS, L1, L2, SCALE = 8448, 25, 8, 16, 32, 400
FLOAT_CP = 8.0


class Net:
    def __init__(self, h, seed, full=1.0):
        """full: how much of the range the small layers use"""
        r = random.Random(seed)
        ints = lambda n, a: [r.randint(-a, a) for _ in range(n)]
        small = lambda n, a: ints(n, int(a * full))
        self.h = h
        self.ft = [ints(h, 90) for _ in range(INPUTS)]
        self.bias = ints(h, 300)
        self.count = [ints(h, 120) for _ in range(COUNTS)]
        self.stacks = [{"w1": [small(2 * h, 127) for _ in range(L1)], "b1": ints(L1, 9000),
                        "w2": [small(L1, 900) for _ in range(L2)], "b2": ints(L2, 4000000),
                        "w3": small(L2, 1500), "b3": r.randint(-2000000, 2000000)}
                       for _ in range(STACKS)]
        if h == 96:   # the largest biases a file can hold must not wrap around
            for s in self.stacks:
                s["b1"][:2] = 2 ** 31 - 1, -2 ** 31

    def body(self):
        out = [struct.pack(f"<{self.h}h", *row) for row in self.ft + [self.bias] + self.count]
        for s in self.stacks:
            out += [struct.pack(f"<{2 * self.h}b", *row) for row in s["w1"]]
            out.append(struct.pack(f"<{L1}i", *s["b1"]))
            out += [struct.pack(f"<{L1}h", *row) for row in s["w2"]]
            out.append(struct.pack(f"<{L2}i{L2}hi", *s["b2"], *s["w3"], s["b3"]))
        return b"".join(out)

    def evaluate(self, fen, exact):
        """side to move's view; exact = the engine's rounding, else floats"""
        pieces, white, count = parse(fen)
        acts = []
        for me in ((white, not white)):
            king = next(s for s, c in pieces if c == ("K" if me else "k"))
            rank = king // 8 if me else 7 - king // 8
            mirror = king % 8 > 3
            bucket = KING_BUCKET[count == 0, rank, 7 - king % 8 if mirror else king % 8]
            total = [a + b for a, b in zip(self.bias, self.count[count])]
            for s, c in pieces:
                r, f = s // 8 if me else 7 - s // 8, 7 - s % 8 if mirror else s % 8
                kind = "pnbrqk".index(c.lower()) + (0 if c.isupper() == me else 6)
                row = self.ft[bucket * 768 + kind * 64 + r * 8 + f]
                total = [a + b for a, b in zip(total, row)]
            for a in total:
                a = min(max(a, 0), 255)
                acts.append(a * a // 512 if exact else a * a / 512)
        n = len(pieces)
        s = self.stacks[(0 if count > 16 else 1 if count > 8 else 2 if count > 4 else 3) if count
                        else 4 if n > 15 else 5 if n > 10 else 6 if n > 6 else 7]
        clamp = lambda v: min(max(v, 0), 8128)
        cut = (lambda a, b: int(a / b) if abs(a) < 2 ** 50 else a // b) if exact else lambda a, b: a / b
        h1 = [clamp(b + sum(x * w for x, w in zip(acts, row))) for row, b in zip(s["w1"], s["b1"])]
        h2 = [clamp(cut(b + sum(x * w for x, w in zip(h1, row)), 512))
              for row, b in zip(s["w2"], s["b2"])]
        v = s["b3"] + sum(x * w for x, w in zip(h2, s["w3"]))
        v = cut(v * SCALE, 8128 * 512)
        return min(max(v, -14000), 14000)


def parse(fen):
    """[(square, letter)], White to move, countdown"""
    board, side, _, _, _, full = fen.split()
    pieces = []
    for r, row in enumerate(board.split("/")):
        f = 0
        for c in row:
            if c.isdigit():
                f += int(c)
            else:
                pieces.append(((7 - r) * 8 + f, c))
                f += 1
    count = max(0, (12 - int(full)) * 2 + (2 if side == "w" else 1))
    if not count:      # a pawn that can promote where it stands counts as a queen
        pieces = [(s, "Q" if c == "P" and s // 8 == 6 else "q" if c == "p" and s // 8 == 1 else c)
                  for s, c in pieces]
    return pieces, side == "w", count


def doomable(fen):
    """eval() may answer for a rim king at countdown 1-3 without the net"""
    pieces, _, count = parse(fen)
    return 0 < count <= 3 and any(c in "Kk" and (s % 8 in (0, 7) or s // 8 in (0, 7))
                                  for s, c in pieces)


def write(path, body, h, magic=b"TDNNUE1\0", feature_set=1, digest=None):
    if digest is None:
        digest = 0xCBF29CE484222325
        for b in body:
            digest = (digest ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    with open(path, "wb") as f:
        f.write(struct.pack("<8s6IiIQ", magic, feature_set, h, INPUTS, STACKS, L1, L2, SCALE, 0,
                            digest) + body)


def ask(engine, lines):
    # no quit at the end: it would stop the last search
    r = subprocess.run([engine], input="\n".join(lines + [""]), capture_output=True,
                       text=True, timeout=600)
    return r.stdout.splitlines() if not r.returncode else [f"exit {r.returncode} {r.stderr[-300:]}"]


def evals(engine, net, fens):
    out = ask(engine, [f"setoption name EvalFile value {net}"]
              + [x for f in fens for x in (f"position fen {f}", "eval")])
    if len(out) != len(fens) or not all(l.startswith("eval ") for l in out):
        return next((l for l in out if not l.startswith("eval ")), f"{len(out)} replies")
    return [int(l.split()[1]) for l in out]


def main():
    engines, fails = sys.argv[1:], 0

    def check(ok, what):
        nonlocal fails
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {what}", flush=True)

    fixtures = os.path.join(ROOT, "tests", "fixtures")
    fens = open(os.path.join(fixtures, "small.fens")).read().split("\n")[:-1]
    text = open(os.path.join(fixtures, "divide.json")).read()
    fens += [f for f in re.findall(r'"([^" ]+/[^"]+ [wb] [^"]+)"', text)]
    fens = [f for f in dict.fromkeys(fens) if not doomable(f)]
    # games start with all pieces: the first two stacks
    fens += ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
             "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
             "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 b kq - 0 6"]
    # the same board at several countdowns: each has its own score
    fens += [f"r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 b kq - 0 {n}"
             for n in range(7, 11)]
    with tempfile.TemporaryDirectory() as tmp:
        nets = []
        for h, seed, full in ((32, 1, 1.0), (96, 2, 1.0), (64, 3, 0.2)):
            net, path = Net(h, seed, full), os.path.join(tmp, f"h{h}.nnue")
            body = net.body()
            write(path, body, h)
            nets.append((net, path, body))
        for net, path, _ in nets:
            some = fens if net.h == 32 else fens[::4] + fens[-3:]
            want = [net.evaluate(f, True) for f in some]
            off = max(abs(w - net.evaluate(f, False)) for w, f in zip(want, some))
            stacks = {min(parse(f)[2], 1) for f in some}
            check((off <= FLOAT_CP or net.h != 64) and len(set(want)) > len(want) // 2 and stacks == {0, 1},
                  f"H {net.h}: integers within {off:.1f} cp of floats, "
                  f"{len(set(want))} different scores")
            for e in engines:
                got = evals(e, path, some)
                bad = got if isinstance(got, str) else \
                    [(f, w, g) for f, w, g in zip(some, want, got) if w != g][:1]
                check(not bad, f"{os.path.basename(e)} H {net.h}: {len(some)} evals"
                               + (f": {bad}" if bad else " equal the reference"))
        # AVX2 adds two groups of the first small layer in 16 bits if their weights allow it:
        # the largest sum that fits (258) and the smallest that does not, with the inputs at 127
        for i, eight in enumerate(([64, 65, 65, 64] * 2, [65, 65, 64, 64, 65, 64, 65, 64])):
            net, path = Net(32, 5), os.path.join(tmp, f"two{i}.nnue")
            net.bias, net.ft = [700] * 32, [[v // 8 for v in row] for row in net.ft]
            for s in net.stacks:
                s["w1"] = [eight * 8 for _ in range(L1)]
                s["b1"] = [500 * k - 127 * sum(eight * 8) for k in range(L1)]
            write(path, net.body(), 32)
            some = fens[::8] + fens[-3:]
            want = [net.evaluate(f, True) for f in some]
            for e in engines:
                check(evals(e, path, some) == want, f"{os.path.basename(e)}: pairs of groups that sum to {258 + i}")
        path = nets[1][1]
        benches = set()
        for e in engines:
            name = os.path.basename(e)
            games = 1500 if name == "trapdoor" else 150
            out = ask(e, [f"setoption name EvalFile value {path}", f"symtest {games} 1", "bench"])
            line = next((l for l in out if "symtest" in l), str(out[-1:]))
            check(line.startswith("symtest") and line.endswith(" 0 failures"), f"{name}: {line}")
            benches.add(next((l for l in out if l.startswith("Nodes searched")), str(out[-1:])))
        check(len(benches) == 1 and benches != {"Nodes searched: 0"},
              f"bench with the net: {', '.join(sorted(benches))}")

        # a second net in the same process: nothing of the first may stay
        other = os.path.join(tmp, "other.nnue")
        write(other, Net(32, 4).body(), 32)
        first, some = nets[0][1], fens[-3:]
        show = [x for f in some for x in (f"position fen {f}", "eval")] + ["go depth 7"]
        strip = lambda out: [re.sub(r"( nps \d+)? time \d+", "", l) for l in out]
        e = engines[0]
        fresh = [strip(ask(e, [f"setoption name EvalFile value {p}"] + show)) for p in (first, other)]
        both = strip(ask(e, [l for p in (first, other) for l in [f"setoption name EvalFile value {p}"]
                             + show]))
        check(both == fresh[0] + fresh[1] and fresh[0] != fresh[1],
              "a second net scores and searches as in a fresh engine")
        hand = ask(e, [HAND] + [x for f in some for x in (f"position fen {f}", "eval")])
        check(strip(ask(e, [f"setoption name evalfile value {first}"] + show)) == fresh[0],
              "the option name in small letters")
        check(ask(e, [f"setoption name EvalFile value {first}", "setoption name EvalFile value"]
                  + show[:-1]) == hand, "an empty value unloads the net")

        # White's king on e1 is walled in by its own pieces with one move left
        doomed = "8/5pk1/8/8/8/8/3PPP2/3QKB2 w - - 0 12"
        start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        hand = ask(e, [HAND, f"position fen {start}", "eval"])
        check(evals(e, path, [doomed]) == [-15000], "a doomed king is lost with a net too")
        body, h = nets[0][2], 32
        flipped = bytearray(body)
        flipped[1000] ^= 1
        huge = struct.pack("<h", 1100) + body[2:]
        # the first row of w2 in the first stack, then w3 of the last one
        at = 2 * h * (INPUTS + 1 + COUNTS) + L1 * (2 * h + 4)
        big = struct.pack(f"<{L2}h", *[32767] * L2)
        wide, wide3 = body[:at] + big[:2 * L1] + body[at + 2 * L1:], body[:-4 - 2 * L2] + big + body[-4:]
        edge = struct.pack("<i", 2 ** 31 - 1)
        b2 = at + 2 * L1 * L2
        bias2 = body[:b2] + edge + body[b2 + 4:]

        def column(weight, bias, count):
            """the body with other weights into the first value of H"""
            new = bytearray(body)
            rows = [weight] * INPUTS + [bias, count] + [0] * (COUNTS - 1)
            for i, v in enumerate(rows):
                struct.pack_into("<h", new, 2 * h * i, v)
            return bytes(new)

        edges = {"the largest sums that fit": (column(1010, 0, 447), None),
                 "the lowest sums that fit": (column(-1010, 0, -447), None),
                 "a score above the cap": (body[:-4] + struct.pack("<i", 1500000000), [14000]),
                 "a score below the cap": (body[:-4] + struct.pack("<i", -1500000000), [-14000])}
        queens = "8/3qk3/8/8/8/8/3QK3/8 w - - 0 20"   # uses the last stack
        for i, (what, (new, want)) in enumerate(edges.items()):
            p = os.path.join(tmp, f"edge{i}")
            write(p, new, h)
            got = evals(e, p, [queens])
            check(isinstance(got, list) and want in (None, got), f"{what}: {got}")
        bad = {"a flipped bit": lambda p: open(p, "wb").write(
                   open(nets[0][1], "rb").read()[:48] + flipped),
               "a cut file": lambda p: write(p, body[:-1], h),
               "one byte too many": lambda p: write(p, body + b"\0", h),
               "another magic": lambda p: write(p, body, h, magic=b"PYGINNUE"),
               "another feature set": lambda p: write(p, body, h, feature_set=2),
               "H 48": lambda p: write(p, body, 48),
               "H 0": lambda p: write(p, body, 0),
               "sums that overflow 16 bits": lambda p: write(p, huge, h),
               "second-layer sums that overflow 32 bits": lambda p: write(p, wide, h),
               "last-layer sums that overflow 32 bits": lambda p: write(p, wide3, h),
               "a second-layer bias near 2^31": lambda p: write(p, bias2, h),
               "a last-layer bias near 2^31": lambda p: write(p, body[:-4] + edge, h),
               "a piece sum one above 32767": lambda p: write(p, column(1010, 0, 448), h),
               "a piece sum one below -32767": lambda p: write(p, column(-1010, 0, -448), h),
               "a bias and a countdown row that wrap around": lambda p: write(
                   p, column(0, 32767, 32767), h),
               "an empty file": lambda p: open(p, "wb").close(),
               "no file": lambda p: None}
        for i, (what, make) in enumerate(bad.items()):
            p = os.path.join(tmp, f"bad{i}")
            make(p)
            out = ask(e, [f"setoption name EvalFile value {nets[0][1]}",
                          f"setoption name EvalFile value {p}", f"position fen {start}", "eval"])
            check(len(out) == 2 and out[0].startswith("info string error EvalFile")
                  and out[1:] == hand, f"refused: {what}" + ("" if len(out) == 2 else f" {out}"))
        out = ask(e, [f"setoption name EvalFile value {nets[0][1]}",
                      "setoption name EvalFile value <empty>", f"position fen {start}", "eval",
                      "bench"])
        sig = open(os.path.join(ROOT, "tests", "bench_hand_signature.txt")).read().split()[0]
        check(out[:1] == hand and f"Nodes searched: {sig}" in out, "<empty> is the hand-written eval again")

        # the net in the engine is the file in nets/, and what it starts with
        net = re.search(r"^NET\s*:=\s*(\S+)", open(os.path.join(ROOT, "Makefile")).read(), re.M)[1]
        see = [f"position fen {start}", "eval", "bench"]
        no_speed = lambda out: [l for l in out if not l.startswith(("nps", "time"))]
        want = no_speed(ask(e, [f"setoption name EvalFile value {os.path.join(ROOT, net)}"] + see))
        check(len(want) == 2 and want[:1] != hand, f"{net} loads: {want}")
        for b in engines:
            check(no_speed(ask(b, see)) == want, f"{os.path.basename(b)} starts with {net}")
        check(no_speed(ask(e, [f"setoption name EvalFile value {first}",
                               "setoption name EvalFile value <builtin>"] + see)) == want,
              "<builtin> is the built-in net again")
        check("option name EvalFile type string default <builtin>" in ask(e, ["uci"]),
              "uci names <builtin> as the default")
    print(f"nnue: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

"""tests/test_exact.py -- the search against plain minimax.

    python3 tests/test_exact.py build/trapdoor [more builds ...]

`exact DEPTH` turns off everything that may change a score (null move,
reductions, futility and SEE pruning, extensions) and compares a normal search
of the current position (alpha-beta, hash table, aspiration window, stages of
the move list) with plain minimax over the same quiescence search. Both must
give the same score. The roots stand before the drop: there every ply has its
own countdown, so an entry of another ply can never be read. The game may go on
one ply past the drop. The boards with a pawn that can promote in place stand after it,
at depth 2, where no position comes twice.
"""

import os
import random
import re
import subprocess
import sys

from engine import HAND, ROOT
import trapdoor as td

FIXTURES = os.path.join(ROOT, "tests", "fixtures")


def positions():
    small = open(os.path.join(FIXTURES, "small.fens")).read().split("\n")[:-1]
    out = []
    for i, fen in enumerate(small[::3]):    # 3-8 pieces: many transpositions
        f = fen.split()
        f[5] = "10" if i % 2 else "11"      # the drop comes 3 to 6 plies later
        count = (12 - int(f[5])) * 2 + (2 if f[1] == "w" else 1)
        few = len(re.findall("[a-zA-Z]", f[0])) <= 5
        # two plies after the drop can hold the same key, so not deeper than this
        out.append((" ".join(f), min(count + 1, 5 if few else 4)))
    text = open(os.path.join(FIXTURES, "divide.json")).read()
    full = [f for f in re.findall(r'"([^" ]+/[^"]+ [wb] [^"]+)"', text) if int(f.split()[5]) < 13]
    out += [(f, 3 if int(f.split()[5]) < 12 else 2) for f in random.Random(1).sample(full, 60)]
    # pawns that can promote in place: a king in reach of one is searched like a check
    out += [(f, 2) for f in in_place_positions(300)]
    return [(f, d) for f, d in out if td.Position(f).legal_moves()]


def in_place_positions(n):
    """Random boards after the drop with one to three such pawns, no other pawns."""
    rng, out = random.Random(2), ["8/2P5/4K3/8/8/2b5/3kp3/8 w - - 3 21",
                                  "8/1K1P2P1/8/8/8/2k5/3pp3/8 b - - 0 30"]
    inner = [s for s in range(64) if 1 <= s % 8 <= 6 and 1 <= s // 8 <= 6]
    while len(out) < n:
        men = ["K", "k"] + rng.choices("QRBNqrbn", k=rng.randint(0, 3))
        at = dict(zip(rng.sample([s for s in inner if 16 <= s < 48], len(men)), men))
        for _ in range(rng.randint(1, 3)):
            s, p = rng.choice([(49, "P"), (9, "p")])
            at[s + rng.randrange(6)] = p
        rows = []
        for r in range(7, -1, -1):
            row = "".join(at.get(r * 8 + f, ".") for f in range(8))
            rows.append(re.sub(r"\.+", lambda m: str(len(m[0])), row))
        fen = f"{'/'.join(rows)} {rng.choice('wb')} - - 0 20"
        p = td.Position(fen)
        if not p.attacked(p.king_sq(1 - p.turn), p.turn):
            out.append(fen)
    return out


def main():
    fails = 0
    work = positions()
    script = f"{HAND}\nsetoption name Hash value 1\n" + "".join(
        f"position fen {f}\nexact {d}\n" for f, d in work)
    for path in sys.argv[1:]:
        out = subprocess.run([path], input=script, capture_output=True, text=True, timeout=600)
        got = [l.split()[1:] for l in out.stdout.splitlines() if l.startswith("exact ")]
        bad = [(w, g) for w, g in zip(work, got) if g[0] != g[1]]
        ok = not bad and len(got) == len(work) and not out.returncode
        fails += not ok
        for (fen, d), (s, want) in bad[:3]:
            print(f"     {fen} depth {d}: search {s}, minimax {want}")
        print(f"  {'ok  ' if ok else 'FAIL'} {os.path.basename(path)}: {len(got)} of {len(work)} "
              f"positions searched, {len(bad)} differ")
    print(f"exact: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

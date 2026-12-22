"""tests/test_exact.py -- the search against plain minimax.

    python3 tests/test_exact.py build/trapdoor [more builds ...]

`exact DEPTH` turns off everything that may change a score (null move,
reductions, futility and SEE pruning, extensions) and compares a normal search
of the current position (alpha-beta, hash table, aspiration window, stages of
the move list) with plain minimax over the same quiescence search. Both must
give the same score. The roots stand before the drop: there every ply has its
own countdown, so an entry of another ply can never be read. The game may go on
one ply past the drop.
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
    return [(f, d) for f, d in out if td.Position(f).legal_moves()]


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

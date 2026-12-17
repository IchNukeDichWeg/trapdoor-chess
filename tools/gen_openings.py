"""tools/gen_openings.py -- opening EPD for match campaigns.

    python3 tools/gen_openings.py OUT.epd --count 2000 --seed 1   # ~2 s

The start position plus 2-6 random plies (seeded, legal per the oracle),
duplicates removed. Each line is a FEN with the fullmove number, which
carries the countdown to the drop. One file per campaign: runs on different
opening files are different instruments.
"""

import argparse
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oracle"))
import trapdoor as td  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--count", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-plies", type=int, default=2)
    ap.add_argument("--max-plies", type=int, default=6)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    seen, out = set(), []
    tries = 0
    while len(out) < a.count:
        tries += 1
        if tries > a.count * 100:
            sys.exit(f"only {len(out)} distinct openings found")
        p = td.Position(td.START_FEN)
        for _ in range(rng.randint(a.min_plies, a.max_plies)):
            moves = p.legal_moves()
            p = p.push(rng.choice(moves))
        if p.status() is not None:
            continue
        fen = p.fen()
        if fen not in seen:
            seen.add(fen)
            out.append(fen)
    with open(a.out, "w") as f:
        f.write("\n".join(out) + "\n")
    print(f"wrote {len(out)} openings to {a.out}")


if __name__ == "__main__":
    main()

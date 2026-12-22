"""tools/gen_openings.py -- opening EPD for match campaigns.

    python3 tools/gen_openings.py OUT.epd --count 2000 --seed 1   # ~2 s, 20,000 ~17 s

The start position plus 2-6 random plies (seeded, legal per the oracle),
duplicates removed. Each line is a FEN with the fullmove number, which
carries the countdown to the drop. One file per campaign: runs on different
opening files are different instruments, so an existing file is kept unless
--force is given.
"""

import argparse
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oracle"))
import trapdoor as td  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--count", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-plies", type=int, default=2)
    ap.add_argument("--max-plies", type=int, default=6)
    ap.add_argument("--force", action="store_true", help="overwrite OUT.epd")
    a = ap.parse_args()
    if os.path.exists(a.out) and not a.force:
        sys.exit(f"{a.out} exists; matches may depend on it (--force overwrites it)")
    rng = random.Random(a.seed)
    seen, out = set(), []
    tries = 0
    t0 = time.time()
    tty = sys.stderr.isatty()
    while len(out) < a.count:
        tries += 1
        if tries > a.count * 100:
            sys.exit(f"only {len(out)} distinct openings found")
        p = td.Position(td.START_FEN)
        for _ in range(rng.randint(a.min_plies, a.max_plies)):
            moves = p.legal_moves()
            if not moves:   # a random line can mate in 4 plies: drop it below
                break
            p = p.push(rng.choice(moves))
        if p.status() is not None:
            continue
        fen = p.fen()
        if fen not in seen:
            seen.add(fen)
            out.append(fen)
            if len(out) % 1000 == 0 or len(out) == a.count:
                el = time.time() - t0
                eta = el / len(out) * (a.count - len(out))
                msg = (f"{len(out):,}/{a.count:,} openings ({100 * len(out) / a.count:.0f}%), "
                       f"{len(out) / el:.0f}/s, {el:.0f} s, ETA {eta:.0f} s")
                print(("\r" + msg) if tty else msg, end="" if tty else "\n", file=sys.stderr, flush=True)
    if tty:
        print(file=sys.stderr)
    with open(a.out, "w" if a.force else "x") as f:
        f.write("\n".join(out) + "\n")
    print(f"wrote {len(out)} openings to {a.out}")


if __name__ == "__main__":
    main()

"""tests/test_endings.py -- the drawn ending of the option WrongBishop.

    python3 tests/test_endings.py build/trapdoor [more builds ...]

King, bishop and pawn against a bare king: with the pawn on the b- or g-file and a bishop of the
other colour than the promotion square it is a draw once the bare king is there. Each position is
also played with the colours changed and with the files mirrored, and near misses must not score 0.
Move 40: the rule holds only after the rim has fallen.
"""

import subprocess
import sys

DRAWN = ["8/2k5/8/1K4B1/1P6/8/8/8 b - - 0 40", "8/8/1k3B2/8/8/1K6/1P6/8 b - - 0 40",
         "8/1k6/1P6/1P1K4/8/2B5/8/8 w - - 0 40"]
WON = ["8/2k5/8/1K3B2/1P6/8/8/8 b - - 0 40",      # the bishop guards b7
       "8/2k5/8/2K3B1/2P5/8/8/8 b - - 0 40",      # not an edge file
       "8/8/1PK5/8/5k2/6B1/8/8 b - - 0 40",      # the king is too far away
       "8/1P6/8/1k6/8/8/1BK5/8 b - - 0 40"]      # the pawn promotes in place


def flip(fen):
    b, side = fen.split()[:2]
    return f"{'/'.join(reversed(b.split('/'))).swapcase()} {'wb'[side == 'w']} - - 0 40"


def mirror(fen):
    """the g-file for the b-file; the bishop then stands on a square of the other colour, as g7 does"""
    b, side = fen.split()[:2]
    return f"{'/'.join(r[::-1] for r in b.split('/'))} {side} - - 0 40"


def score(engine, fen):
    script = f"setoption name WrongBishop value true\nucinewgame\nposition fen {fen}\ngo depth 14\n"
    out = subprocess.run([engine], input=script, capture_output=True, text=True, timeout=120).stdout
    w = [line for line in out.splitlines() if " score " in line][-1].split()
    i = w.index("score")
    return w[i + 1], int(w[i + 2])


def main():
    fails = 0
    for engine in sys.argv[1:]:
        for name, fens, ok in (("drawn", DRAWN, lambda s: s == ("cp", 0)),
                               ("won", WON, lambda s: s[0] == "mate" or abs(s[1]) >= 150)):
            for fen in fens:
                for f in (fen, flip(fen), mirror(fen), flip(mirror(fen))):
                    s = score(engine, f)
                    if not ok(s):
                        fails += 1
                        print(f"  FAIL {engine} {name}: {f}: {s}")
        print(f"  {engine.split('/')[-1]}: {4 * (len(DRAWN) + len(WON))} positions")
    print("endings:", "FAILED" if fails else "all passed")
    sys.exit(bool(fails))


if __name__ == "__main__":
    main()

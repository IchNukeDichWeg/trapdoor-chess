"""tests/test_perft.py -- standard perft numbers before the drop (gate 4.1).

    python3 tests/test_perft.py build/trapdoor            # release depths
    python3 tests/test_perft.py build/trapdoor-debug --quick

Every position here is at least depth+1 plies away from the drop, so the
counts are plain chess and must equal the published numbers. --quick uses
shallower depths for the debug and sanitize builds, where every leaf is made
and checked.
"""

import sys
import time

from engine import Engine

# (name, fen, {depth: nodes}) -- published values (chessprogramming.org)
POSITIONS = [
    ("start", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
     {4: 197281, 5: 4865609, 6: 119060324}),
    ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
     {3: 97862, 4: 4085603, 5: 193690690}),
    ("pos3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
     {5: 674624, 6: 11030083, 7: 178633661}),
    ("pos4", "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
     {3: 9467, 4: 422333, 5: 15833292}),
    ("pos4 mirrored", "r2q1rk1/pP1p2pp/Q4n2/bbp1p3/Np6/1B3NBn/pPPP1PPP/R3K2R b KQ - 0 1",
     {3: 9467, 4: 422333, 5: 15833292}),
    ("pos5", "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
     {3: 62379, 4: 2103487, 5: 89941194}),
    ("pos6", "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
     {3: 89890, 4: 3894594}),
]


def main():
    path = sys.argv[1]
    quick = "--quick" in sys.argv
    eng = Engine(path)
    fails = 0
    t0 = time.time()
    for name, fen, counts in POSITIONS:
        depths = sorted(counts)
        for d in (depths[:1] if quick else depths[-2:]):
            try:
                eng.position(fen)
                got = eng.perft(d)
            except RuntimeError as e:
                got = str(e)
                if "exited" in str(e) or "hung" in str(e):
                    eng = Engine(path)
            ok = got == counts[d]
            fails += not ok
            print(f"  {'ok  ' if ok else 'FAIL'} {name} d{d}: {got}"
                  + ("" if ok else f" (want {counts[d]})"))
    eng.close()
    print(f"perft: {'FAILED ' + str(fails) if fails else 'all passed'} "
          f"({time.time() - t0:.1f} s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

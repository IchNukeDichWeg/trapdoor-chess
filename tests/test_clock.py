"""tests/test_clock.py -- how much of the clock a move gets, both ways.

    python3 tests/test_clock.py build/trapdoor

test_go.py only checks that a move does not take too long. Here the clock
counts nodes (NodesTime), so nothing depends on the machine: with TimeNext 100,
TimeHard 2, TimeEarly 50 and the scaling options off, a move uses at least its plan
(clock / moves to go + 3/4 increment) and at most twice that.
"""
import subprocess
import sys

from engine import HAND

MID = "r1bqkb1r/pppp1ppp/2n2n2/4p3/4P3/2N2N2/PPPP1PPP/R1BQKB1R {} KQkq - 4 {}"
LATE = "8/1pk2pp1/2p1p3/3pP3/1P1P4/2P2KP1/5P2/8 {} - - 4 {}"
FENS = [(MID.format(s, 4), s, 1.5) for s in "wb"] + \
       [(MID.format("w", 7), "w", 1.5), (MID.format("b", 7), "b", 1.0)] + [(MID.format(s, 10), s, 1.3) for s in "wb"] + \
       [(LATE.format(s, 30), s, 1.0) for s in "wb"]
PER_MS, STEP = 20, 1024        # nodes per ms; the engine looks at the clock every 1024 nodes
CLOCKS = [  # wtime, btime, winc, binc, movestogo
    (60000, 60000, 0, 0, 0), (60000, 20000, 0, 0, 0), (20000, 60000, 0, 0, 0),
    (20000, 20000, 3000, 0, 0), (20000, 20000, 0, 3000, 0), (30000, 30000, 0, 0, 5),
    (30000, 30000, 1000, 1000, 60)]


def main():
    script = HAND + "\n" + "".join(f"setoption name {o}\n" for o in (
        f"NodesTime value {PER_MS}", "TimeNodes value false", "TimeStable value false",
        "TimeScore value false", "TimeDrop value 30", "TimeEarly value 50",
        "TimeMoves value 22", "TimeHard value 2", "TimeNext value 100"))
    plans = []
    for fen, side, drop in FENS:
        for wt, bt, wi, bi, mtg in CLOCKS:
            t, inc = (wt, wi) if side == "w" else (bt, bi)
            plan = (t / (mtg or 22) + 0.75 * inc) * drop
            plans.append((f"{fen}: {wt} {bt} {wi} {bi} {mtg}", plan * PER_MS))
            script += f"ucinewgame\nposition fen {fen}\ngo wtime {wt} btime {bt} winc {wi} binc {bi}" + \
                (f" movestogo {mtg}" if mtg else "") + "\n"
    out = subprocess.run([sys.argv[1]], input=script, capture_output=True, text=True, timeout=300).stdout
    used = [int(l.split()[2]) for l in out.splitlines() if l.startswith("info nodes")]
    bad = [(w, round(p), u) for (w, p), u in zip(plans, used) if not p - STEP <= u <= 2 * p + STEP]
    for b in bad[:4]:
        print("  FAIL", *b)
    ok = not bad and len(used) == len(plans)
    print(f"clock: {len(used)} of {len(plans)} moves, {len(bad)} outside their plan: {'ok' if ok else 'FAILED'}")
    sys.exit(not ok)


if __name__ == "__main__":
    main()

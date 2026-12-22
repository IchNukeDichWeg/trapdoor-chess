"""tests/test_runner.py -- the parts of match.py and sprt.py no game shows.

    python3 tests/test_runner.py build/trapdoor
"""
import json
import math
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "oracle"), os.path.join(ROOT, "tools")]
import match  # noqa: E402
import sprt  # noqa: E402

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
fails = 0


def check(ok, what):
    global fails
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")


class Stub:
    """plays the given moves, each for the given number of nodes"""
    def __init__(self, moves, nodes):
        self.moves, self.nodes, self.seen = iter(moves), nodes, []

    def new_game(self):
        pass

    def bestmove(self, opening, moves, go, seconds=0):
        self.seen.append(go)
        return next(self.moves), self.nodes


# worker 0 answers first with a long delay: the results must keep the opening order
SLOW = """#!{py}
import sys, time
late = 0
for line in sys.stdin:
    w = line.split()
    if not w: continue
    if w[0] == "uci": print("uciok", flush=True)
    elif w[0] == "isready": print("readyok", flush=True)
    elif w[0] == "position": late = line.split(" moves")[0].strip().endswith(" 1")
    elif w[0] == "go":
        time.sleep(1.0 if late else 0)
        print("bestmove 0000", flush=True)
    elif w[0] == "quit": break
"""


def main():
    # clock: each side hears its own time first, and gets its increment
    w = Stub(["g1f3", "f3g1", "g1f3"], 1000)
    b = Stub(["g8f6", "f6g8"], 3000)
    _, term, moves, ms = match.play_game((w, b), START, None, 4, (10, 0.5), 10)
    check(w.seen[1] == "go wtime 10400 btime 10200 winc 500 binc 500" and
          b.seen[1] == "go wtime 10800 btime 10200 winc 500 binc 500" and ms == [100, 300, 100, 300],
          f"clock: White hears {w.seen[1]!r}, Black {b.seen[1]!r}")
    check(match.play_game((Stub(["g1f3", "f3g1"], 1), Stub(["g8f6", "f6g8"], 1)), START, "go", 4)[0]
          == "1/2-1/2", "a game cut at --max-plies is a draw")

    # Elo margin: the spread of the estimate over many drawn samples
    p, rng = [0.05, 0.15, 0.5, 0.2, 0.1], random.Random(1)
    est = []
    for _ in range(2000):
        c = [0] * 5
        for x in rng.choices(range(5), p, k=500):
            c[x] += 1
        est.append(match.elo_from_pairs(c))
    mean = sum(e for e, _ in est) / len(est)
    sd = math.sqrt(sum((e - mean) ** 2 for e, _ in est) / len(est))
    margin = sum(m for _, m in est) / len(est)
    check(abs(margin / sd / 1.96 - 1) < 0.07, f"Elo margin {margin:.2f} is 1.96 x the spread {sd:.2f}")

    # SPRT error rates on simulated matches: a change worth elo1 is accepted in
    # about 95 %, one worth elo0 in about 5 %
    def simulate(nelo, runs=200):
        """accepted share; pairs with a mean that is nelo normalized Elo"""
        base = [0.08, 0.17, 0.5, 0.17, 0.08]
        v = [0, .25, .5, .75, 1]
        var = sum(q * (x - .5) ** 2 for q, x in zip(base, v))
        shift = nelo * math.log(10) / 800 * math.sqrt(2 * var)
        q = [base[0] - shift, base[1], base[2], base[3], base[4] + shift]
        yes = 0
        for _ in range(runs):
            c = [0] * 5
            while sum(c) < 100_000:     # it ends near 1,000; a stuck test counts as no
                for x in rng.choices(range(5), q, k=25):
                    c[x] += 1
                d = sprt.evaluate(c, 0, 30)["decision"]
                if d != "continue":
                    yes += d == "H1"
                    break
        return yes / runs
    hi, mid, lo = simulate(30), simulate(15), simulate(0)
    check(hi > 0.9 and lo < 0.1 and 0.35 < mid < 0.65,
          f"SPRT [0, 30] accepts {hi:.0%} at 30, {mid:.0%} at 15 and {lo:.0%} at 0 normalized Elo")

    # the runner: stops at the bound on the right side, in the order of the openings
    with tempfile.TemporaryDirectory() as tmp:
        slow, epd, out = (os.path.join(tmp, n) for n in ("slow", "o.epd", "o.json"))
        with open(slow, "w") as f:
            f.write(SLOW.format(py=sys.executable))
        os.chmod(slow, 0o755)
        engine = os.path.abspath(sys.argv[1])
        names = [START] + [START[:-1] + str(2 + i % 9) for i in range(39)]
        with open(epd, "w") as f:
            f.write("\n".join(names) + "\n")
        def play(*args):
            r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "match.py"), *args,
                                "--openings", epd, "--workers", "4", "--json", out],
                               capture_output=True, text=True, timeout=120)
            return r.stdout, json.load(open(out))
        _, d = play(slow, engine, "--pairs", "8", "--go", "go depth 1")
        check([g["opening"] for g in d["games"][::2]] == names[:8], "pairs count in the order of the openings")
        # greedy against random is one-sided but fast; a match won 20-0 is in the
        # self-test of sprt.py
        for weak, strong, want in (("a", "b", "H0"), ("b", "a", "H1")):
            text, d = play(engine, engine, f"--{weak}-opt", "Player=random", f"--{strong}-opt",
                           "Player=greedy", "--pairs", "40", "--go", "go", "--sprt", "0", "50")
            check(f"ACCEPT {want}" in text and "stopped early" in text and sum(d["ptnml"]) < 40,
                  f"random as {weak} against greedy: {want} after {d['ptnml']}")
    print(f"runner: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

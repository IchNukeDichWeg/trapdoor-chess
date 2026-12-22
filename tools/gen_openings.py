"""tools/gen_openings.py -- opening EPD for match campaigns.

    python3 tools/gen_openings.py OUT.epd --count 2000 --seed 1   # ~2 s, 20,000 ~17 s
    python3 tools/gen_openings.py OUT.epd --count 20000 --seed 3 \\
        --engine build/trapdoor --net NET --max-cp 200

The start position plus 2-6 random plies (seeded, legal per the oracle), each
position once, also if the lines differ in the halfmove clock. With --engine an
opening is dropped when a search of --nodes nodes sees a mate or more than --max-cp
for one side: both games of such a pair are won by the same colour (94 % of the
pairs above 200 cp ended 1-1, 61 % of the others, 21.12.2026). Each line is a FEN with the fullmove number, which
carries the countdown to the drop. One file per campaign: runs on different
opening files are different instruments, so an existing file is kept unless
--force is given.
"""

import argparse
import concurrent.futures
import os
import random
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oracle"))
import trapdoor as td  # noqa: E402


class Judge:
    """the score of a position, from one engine process per thread; each search
    starts from an empty hash table, so the file does not depend on their number"""

    def __init__(self, engine, net, nodes, workers):
        self.engine, self.net, self.nodes = engine, net, nodes
        self.own, self.procs = threading.local(), []
        self.pool = concurrent.futures.ThreadPoolExecutor(workers)

    def ask(self, fen):
        p = getattr(self.own, "p", None)
        if p is None:
            p = self.own.p = subprocess.Popen([self.engine], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              text=True, bufsize=1)
            self.procs.append(p)
            p.stdin.write("setoption name Hash value 1\n"
                          + f"setoption name EvalFile value {self.net or '<empty>'}\n")
        p.stdin.write(f"ucinewgame\nposition fen {fen}\ngo nodes {self.nodes}\n")
        score = None
        for line in p.stdout:
            if line.startswith("info string error"):
                raise ValueError(line.strip())
            if line.startswith("info depth"):
                w = line.split()
                score = int(w[w.index("score") + 2]) if "cp" in w else 10 ** 6
            if line.startswith("bestmove"):
                return abs(score)
        raise ValueError(f"{self.engine} ended")

    def close(self):
        self.pool.shutdown()
        for p in self.procs:
            p.stdin.close()
            p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--count", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-plies", type=int, default=2)
    ap.add_argument("--max-plies", type=int, default=6)
    ap.add_argument("--engine", help="judge the openings with this engine")
    ap.add_argument("--net", help="its EvalFile (default: the hand-written eval)")
    ap.add_argument("--nodes", type=int, default=20000)
    ap.add_argument("--max-cp", type=int, default=200)
    ap.add_argument("--workers", type=int, default=0, help="engines at a time, 0 = half the cores")
    ap.add_argument("--force", action="store_true", help="overwrite OUT.epd")
    a = ap.parse_args()
    if os.path.exists(a.out) and not a.force:
        sys.exit(f"{a.out} exists; matches may depend on it (--force overwrites it)")
    rng = random.Random(a.seed)
    judge = a.engine and Judge(a.engine, a.net, a.nodes, a.workers or max(1, os.cpu_count() // 2))
    seen, out = set(), []
    tries = lopsided = 0
    t0 = time.time()
    tty = sys.stderr.isatty()

    def candidates(n):
        """the next n new openings"""
        nonlocal tries
        new = []
        while len(new) < n:
            tries += 1
            if tries > max(a.count, 500) * 100:
                sys.exit(f"only {len(out)} distinct openings found")
            p = td.Position(td.START_FEN)
            for _ in range(rng.randint(a.min_plies, a.max_plies)):
                moves = p.legal_moves()
                if not moves:   # a random line can mate in 4 plies: drop it below
                    break
                p = p.push(rng.choice(moves))
            if p.status() is None and p.tt_key() not in seen:
                seen.add(p.tt_key())
                new.append(p.fen())
        return new

    while len(out) < a.count:
        new = candidates(min(500, a.count - len(out)) if not judge else 500)
        if judge:
            scores = list(judge.pool.map(judge.ask, new))
            lopsided += sum(s > a.max_cp for s in scores)
            new = [f for f, s in zip(new, scores) if s <= a.max_cp]
        out += new[:a.count - len(out)]
        el = time.time() - t0
        eta = el / max(1, len(out)) * (a.count - len(out))
        msg = (f"{len(out):,}/{a.count:,} openings ({100 * len(out) / a.count:.0f}%), "
               f"{len(out) / el:.0f}/s, {el:.0f} s, ETA {eta:.0f} s"
               + (f", {lopsided:,} dropped" if judge else ""))
        print(("\r" + msg) if tty else msg, end="" if tty else "\n", file=sys.stderr, flush=True)
    if judge:
        judge.close()
    if tty:
        print(file=sys.stderr)
    with open(a.out, "w" if a.force else "x") as f:
        f.write("\n".join(out) + "\n")
    print(f"wrote {len(out)} openings to {a.out}")


if __name__ == "__main__":
    main()

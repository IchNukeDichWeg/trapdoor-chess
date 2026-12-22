"""tools/speed.py -- is engine B faster than engine A? Same searches, CPU time.

    python3 tools/speed.py ENGINE_A ENGINE_B [--depth 13] [--rounds 12] [--opt Name=Value ...]
    python3 tools/speed.py ENGINE_A ENGINE_B --fens tests/fixtures/speed_fens.txt --nodes 50000

One run of an engine searches the bench positions of src/uci.c (all but the
start position) to a fixed depth over UCI, from a clean hash each, so frozen
engines can be measured too. Nearly all of these nodes are full boards before the
drop. For a change to the net or to the part of the game after the drop use the
second form: 60 positions from self-play games, the same nodes for each. The runs alternate A B B A, one at a time. The
speed is nodes per CPU second (user time of the process, so waiting for a
core does not count), and the result is the median of the per-round ratios
with a 95 % interval from a bootstrap over the rounds.

For a change that must not alter the search the node counts have to match;
the tool says when they do not, and then the ratio compares nodes per second
of different trees. On macOS it also prints instructions per node, which
barely move between runs.

Run it on an idle machine: other load changes the clock speed and the
caches. A result holds for the machine it was measured on only.
"""

import argparse
import os
import platform
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bench_fens():
    src = open(os.path.join(ROOT, "src", "uci.c")).read()
    body = re.search(r"SEARCH_BENCH\[\] = \{(.*?)\};", src, re.S)[1]
    return re.findall(r'"([^"]+)"', body)


def run(engine, script):
    """(nodes, user seconds, instructions or None)"""
    timed = platform.system() == "Darwin"
    cmd = ["/usr/bin/time", "-l", engine] if timed else [engine]
    with tempfile.TemporaryFile("w+") as inp, tempfile.TemporaryFile("w+") as out, \
            tempfile.TemporaryFile("w+") as err:
        inp.write(script)
        inp.seek(0)
        p = subprocess.Popen(cmd, stdin=inp, stdout=out, stderr=err)
        _, status, usage = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(status)
        out.seek(0)
        err.seek(0)
        text, report = out.read(), err.read()
    if p.returncode or "info string error" in text:
        bad = [l for l in text.splitlines() if "error" in l]
        sys.exit(f"speed: {engine} failed (exit {p.returncode}) {bad[:1]} {report[-300:]}")
    nodes = last = 0
    for line in text.splitlines():
        if line.startswith("info depth"):
            last = int(re.search(r" nodes (\d+)", line)[1])
        elif line.startswith("bestmove"):
            nodes += last
    ins = re.search(r"(\d+)\s+instructions retired", report)
    return nodes, usage.ru_utime, int(ins[1]) if ins else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine_a")
    ap.add_argument("engine_b")
    ap.add_argument("--depth", type=int, default=13)
    ap.add_argument("--nodes", type=int, help="this many nodes per position instead of --depth")
    ap.add_argument("--fens", help="a file with one FEN per line instead of the bench positions")
    ap.add_argument("--rounds", type=int, default=12)
    ap.add_argument("--opt", action="append", default=[], help="Name=Value for both engines")
    a = ap.parse_args()
    script = "setoption name Hash value 16\n"
    for o in a.opt:
        name, _, value = o.partition("=")
        script += f"setoption name {name} value {value}\n"
    fens = [l.strip() for l in open(a.fens) if l.strip()] if a.fens else bench_fens()
    limit = f"nodes {a.nodes}" if a.nodes else f"depth {a.depth}"
    for fen in fens:
        script += f"ucinewgame\nposition fen {fen}\ngo {limit}\n"
    # no quit: it would stop the last search

    runs = {"A": [], "B": []}
    t0 = time.time()
    for side, eng in (("A", a.engine_a), ("B", a.engine_b)):
        run(eng, script)   # warm-up, not counted
    for k in range(a.rounds):
        for side in "AB" if k % 2 == 0 else "BA":
            runs[side].append(run(a.engine_a if side == "A" else a.engine_b, script))
        if sys.stderr.isatty():
            el = time.time() - t0
            print(f"\r  round {k + 1}/{a.rounds}, {el:.0f} s, ETA {el / (k + 2) * (a.rounds - k - 1):.0f} s ",
                  end="", file=sys.stderr, flush=True)
    if sys.stderr.isatty():
        print(file=sys.stderr)

    nps = {s: [n / t for n, t, _ in runs[s]] for s in runs}
    ratios = [b / x for x, b in zip(nps["A"], nps["B"])]
    rng = random.Random(1)
    boot = sorted(statistics.median(rng.choices(ratios, k=len(ratios))) for _ in range(4000))
    for s in "AB":
        n, _, ins = runs[s][0]
        print(f"{s}: {n:,} nodes, {statistics.median(nps[s]) / 1e6:.3f}M nodes per CPU second"
              + (f", {statistics.median(r[2] for r in runs[s]) / n:,.0f} instructions per node" if ins else ""))
    same = {r[0] for r in runs["A"]} == {r[0] for r in runs["B"]}
    print("node counts: " + ("identical" if same else "DIFFERENT, not the same search"))
    print(f"B / A speed: {(statistics.median(ratios) - 1) * 100:+.2f} % "
          f"(95 %: {(boot[100] - 1) * 100:+.2f} to {(boot[3899] - 1) * 100:+.2f}), "
          f"{a.rounds} rounds, {len(fens)} positions, {limit}, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()

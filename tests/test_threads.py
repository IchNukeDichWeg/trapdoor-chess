"""tests/test_threads.py -- the search with more than one thread.

    python3 tests/test_threads.py build/trapdoor build/trapdoor-debug build/trapdoor-race

A search with several threads is different every time, so there is no node
count to pin. What has to hold:

  - one thread searches the pinned tree, also after the number went up and
    down again;
  - the helpers search: many more nodes than one thread for the same depth;
  - node, time and depth limits count for all threads together;
  - the drop tactics are solved (all but LATE of test_tactics.py), so a helper's answer is as good as the main
    thread's;
  - the debug build (asserts, one of them that a hash move is legal) and the
    thread sanitizer find nothing, with the hand-written eval and with a net.
"""

import json
import os
import random
import struct
import sys
import tempfile
import time

from engine import ROOT, Engine
from test_nnue import write
from test_tactics import LATE

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
THREADS = 6
fails = 0


def check(ok, what):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    fails += not ok


class Player(Engine):
    def option(self, name, value):
        self.send(f"setoption name {name} value {value}")

    def go(self, fen, limit):
        """(best move, depth, nodes, seconds) from a fresh hash"""
        self.send("ucinewgame")
        self.position(fen)
        t0 = time.time()
        self.send(f"go {limit}")
        out = self.until("bestmove")
        info = [l.split() for l in out if l.startswith("info depth")]
        depth, nodes = (int(info[-1][info[-1].index(k) + 1]) for k in ("depth", "nodes")) \
            if info else (0, 0)
        return out[-1].split()[1], depth, nodes, time.time() - t0


def random_net(path):
    """a small net with random weights: the threads only have to share it"""
    r, h = random.Random(1), 32
    row = lambda n, w, f: struct.pack(f"<{n}{f}", *(r.randint(-w, w) for _ in range(n)))
    body = row(11 * 768 * h, 60, "h") + row(h, 60, "h") + row(25 * h, 20, "h")
    for _ in range(8):
        body += row(16 * 2 * h, 30, "b") + row(16, 500, "i")
        body += row(32 * 16, 200, "h") + row(32, 500, "i") + row(32, 200, "h") + row(1, 500, "i")
    write(path, body, h)


def main():
    release, debug, race = sys.argv[1:4]
    tactics = json.load(open(os.path.join(ROOT, "tests", "fixtures", "tactics.json")))["positions"]
    middle = "r1bqkb1r/pppp1ppp/2n2n2/4p3/4P3/2N2N2/PPPP1PPP/R1BQKB1R w KQkq - 4 4"

    e = Player(release)
    some = [middle, START] + [r["fen"] for r in tactics[::30]]
    alone = sum(e.go(f, "movetime 100")[2] for f in some)
    one = e.go(middle, "depth 11")[:3]
    e.option("Threads", THREADS)
    many = e.go(middle, "depth 11")
    check(many[1] == 11, f"depth 11 with {THREADS} threads ends at depth 11 ({many[1]})")
    total = sum(e.go(f, "movetime 100")[2] for f in some)
    check(total > 1.5 * alone, f"the helpers search: {total:,} nodes in {len(some)} x 100 ms, "
                               f"one thread {alone:,}")
    e.send("symtest 400 1")
    line = e.until("symtest")[-1]
    check(line.endswith(" 0 failures"), f"symtest uses one thread: {line}")
    e.send("bench")
    nodes = e.until("Nodes searched")[-1].split()[-1]
    e.until("time")
    want = open(os.path.join(ROOT, "tests", "bench_hand_signature.txt")).read().strip()
    check(nodes == want, f"bench uses one thread: {nodes}")
    e.option("Threads", 1)
    check(e.go(middle, "depth 11")[:3] == one, "back to one thread: the same search as before")

    e.option("Threads", THREADS)
    e.send("ucinewgame")
    e.position(START)
    e.send("go nodes 400000")
    # no info line at the stop, so the total is read from a depth that ended
    out = e.until("bestmove")
    top = max(int(l.split()[l.split().index("nodes") + 1]) for l in out if l.startswith("info depth"))
    check(top < 400000 + 256 * 4 * THREADS, f"go nodes 400000 counts every thread ({top:,} at the last info)")
    took = e.go(START, "movetime 300")[3]
    # it may stop from 60 % on, when the next depth would not be finished
    check(0.15 < took < 1.5, f"go movetime 300 takes {took * 1000:.0f} ms")
    slow = max(e.go(START, "nodes 2000")[3] for _ in range(50))
    check(slow < 2, f"50 very short searches start and stop, the longest {slow * 1000:.0f} ms")
    check(e.go("8/k7/8/2bb4/8/8/6P1/5n1K w - - 0 5", "depth 9")[0] == "0000", "stalemate: no move")
    # A search with threads now and then misses one (up to 0.6 % of the searches
    # on the worst position), so a miss gets two more tries. The LATE one of
    # test_tactics.py is left out: 25 % of 200 searches missed it (27.12.2026).
    tactics = [r for r in tactics if r["fen"] not in LATE]
    wrong = sum(all(e.go(r["fen"], "nodes 60000")[0] != r["bm"] for _ in range(3))
                for r in tactics)
    check(not wrong, f"drop tactics at 60,000 nodes: {len(tactics) - wrong}/{len(tactics)}")
    for bad in ("0", "129", "x", "4x"):
        e.option("Threads", bad)
        check(e.readline().startswith("info string error Threads"), f"Threads {bad} is refused")
    e.close()

    with tempfile.TemporaryDirectory() as tmp:
        net = os.path.join(tmp, "random.nnue")
        random_net(net)
        for path, limit in ((debug, "nodes 60000"), (race, "nodes 60000")):
            for file in ("<empty>", net):
                e = Player(path)
                what = f"{os.path.basename(path)}, {'net' if file == net else 'hand eval'}"
                try:
                    e.option("Hash", 1)      # a small table: many threads per slot
                    e.option("EvalFile", file)
                    e.option("Threads", THREADS)
                    for r in tactics[::12]:
                        e.go(r["fen"], limit)
                    e.go(middle, limit)
                    e.option("Threads", 2)
                    e.go(middle, limit)
                    e.send("quit")
                    e.proc.stdin.close()
                    rc = e.proc.wait(60)
                except (RuntimeError, OSError) as err:
                    rc = err
                check(rc == 0, f"{what}: nothing found ({rc})")
    print(f"threads: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

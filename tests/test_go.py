"""tests/test_go.py -- go, stop and the clock.

    python3 tests/test_go.py build/trapdoor [more builds ...]

The search runs in a thread of its own, so these check the order of the
answers as well as the limits: stop, isready and quit act during a search,
every other command waits for it, go infinite answers only after stop, and
the engine never uses more than its clock.
"""

import os
import subprocess
import sys
import time

from engine import HAND, Engine

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
MATED = "8/8/8/8/2k5/1q6/1K6/8 w - - 0 20"
MATERIAL = "8/8/2k5/8/8/3K4/8/8 w - - 0 20"
fails = 0


def check(ok, what):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {what}", flush=True)
    fails += not ok


def feed(path, text):
    """stdout of the engine for this input, with the hand-written eval; "" if it is not done in 120 s

    The thread-checked build needs 12 s for the slowest input on a busy Mac, and 20 s
    were once too few beside a match.
    """
    try:
        return subprocess.run([path], input=f"{HAND}\n{text}", capture_output=True, text=True, timeout=120).stdout
    except subprocess.TimeoutExpired:
        print(f"  {os.path.basename(path)}: no end after 120 s")
        return ""


def score(path, fen, depth):
    """the score of the last depth, such as "cp 0" or "mate 1\""""
    lines = [l.split() for l in feed(path, f"position fen {fen}\ngo depth {depth}\n").splitlines()
             if l.startswith("info depth")]
    return " ".join(lines[-1][4:6]) if lines else "none"


def rules(path, name):
    """scores at the edge of the rules"""
    s = score(path, "8/8/3k4/8/8/2QK4/8/8 w - - 98 80", 2)
    check(s == "cp 0", f"{name}: the 50-move draw counts at the last ply ({s})")
    s = score(path, "8/8/3k4/8/8/2QK4/8/8 w - - 90 80", 2)
    check(s != "cp 0", f"{name}: clock 90 is no draw yet ({s})")
    for depth in (1, 2, 4):
        s = score(path, "8/1k6/3K4/8/8/8/2Q5/8 w - - 99 80", depth)
        check(s == "mate 1", f"{name}: mate beats the 50-move rule, depth {depth} ({s})")
    s = score(path, "7k/8/8/8/2p5/8/1K6/6Q1 b - - 0 12", 3)
    check(s == "mate -1", f"{name}: the own king falls with the next move ({s})")
    # another eval starts with an empty hash table
    ends = []
    for new in ("", "ucinewgame\n"):
        out = feed(path, f"go depth 6\nsetoption name TunedEval value false\n{new}go depth 7\n")
        ends.append([l.split()[2 if "nodes" in l else 1] for l in out.splitlines()
                     if l.startswith(("info nodes", "bestmove"))][-2:])
    check(len(ends[0]) == 2 and ends[0] == ends[1], f"{name}: TunedEval clears the hash table {ends}")


def main():
    for path in sys.argv[1:]:
        name = os.path.basename(path)
        rules(path, name)
        e = Engine(path)

        def timed(go, fen=START):
            e.position(fen)
            t0 = time.time()
            e.send(go)
            best = e.until("bestmove")[-1].split()[1]
            return best, time.time() - t0

        # an endless search: isready is answered, then stop ends it
        e.position(START)
        e.send("go infinite")
        time.sleep(0.3)
        e.send("isready")
        e.until("readyok")
        t0 = time.time()
        e.send("stop")
        best = e.until("bestmove")[-1].split()[1]
        check(best != "0000" and time.time() - t0 < 1, f"{name}: stop ends go infinite ({best})")

        # nothing left to search: the answer still waits for stop
        for fen, what in ((MATED, "no legal move"), (MATERIAL, "bare kings")):
            e.position(fen)
            e.send("go infinite depth 3")
            time.sleep(0.2)
            e.send("isready")
            out = e.until("readyok")
            check(not any(l.startswith("bestmove") for l in out), f"{name}: {what}: go infinite waits")
            e.send("stop")
            e.until("bestmove")

        e.send("stop")      # without a search: no answer
        e.send("isready")
        check(e.until("readyok") == ["readyok"], f"{name}: stop without a search is ignored")

        # other commands wait for a search that ends by itself
        e.position(START)
        e.send("go depth 5")
        e.send("position startpos moves e2e4")
        e.send("state")
        out = e.until("state")
        check(out[-2].startswith("bestmove") and " b KQkq " in out[-1],
              f"{name}: position waits for the search before it")
        # and end one that does not
        e.send("go infinite")
        e.send("eval")
        check(e.until("eval")[-2].startswith("bestmove"), f"{name}: eval ends an infinite search")

        _, took = timed("go movetime 200")
        check(0.1 < took < 1, f"{name}: movetime 200 takes {took * 1000:.0f} ms")
        e.position(START)
        e.send("go movetime 60000")
        e.send("stop")
        t0 = time.time()
        e.until("bestmove")
        check(time.time() - t0 < 1, f"{name}: stop ends a timed search, also right after go")
        for go, limit in (("go wtime 100 btime 100", 0.1), ("go wtime 1 btime 60000", 0.1),
                          ("go wtime 1000 btime 1 winc 10", 0.6),
                          ("go wtime 2000 movestogo 1", 2), ("go wtime 1000 winc 60000", 1)):
            slack = 0.1     # for a busy machine
            best, took = timed(go)
            check(best != "0000" and took < limit + slack,
                  f"{name}: {go[3:]}: {took * 1000:.0f} ms")
        best, took = timed("go wtime 600000", "8/1k6/8/1K6/8/8/6R1/8 b - - 0 20")
        check(took < 0.5, f"{name}: the only move is played at once ({best}, {took * 1000:.0f} ms)")
        e.send("go infinite")
        e.send("quit")
        try:
            check(e.proc.wait(5) == 0, f"{name}: quit ends an infinite search")
        except subprocess.TimeoutExpired:
            e.proc.kill()
            check(False, f"{name}: quit ends an infinite search")

        # the time options at their extremes never spend more than the hard
        # limit, half of the clock less 50 ms: on the node clock that is exact
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/4P3/2N2N2/PPPP1PPP/R1BQKB1R w KQkq - 4 4"
        opts = ["NodesTime 200", "TimeNodes true", "TimeStable true", "TimeScore true",
                "TimeDrop 200", "TimeMoves 5", "TimeHard 10", "TimeNext 200"]
        script = "".join(f"setoption name {o.split()[0]} value {o.split()[1]}\n" for o in opts)
        clocks = (300, 1000, 5000)
        script += "".join(f"position fen {fen}\ngo wtime {c} btime {c} winc 10\n" for c in clocks)
        totals = [int(l.split()[2]) for l in feed(path, script).splitlines() if l.startswith("info nodes")]
        check(len(totals) == 3 and all(n <= (c - 50) / 2 * 200 + 1024 for n, c in zip(totals, clocks)),
              f"{name}: extreme time options stay inside the clock ({totals} nodes)")
        # the end of the input: a search with a limit finishes
        out = feed(path, "go depth 6\n")
        check("info depth 6" in out and "bestmove" in out, f"{name}: go as the last line finishes")
        out = feed(path, "go infinite\n")
        check("bestmove" in out, f"{name}: the end of the input ends go infinite")
        out = feed(path, "go\tinfinite\n")
        check("bestmove" in out, f"{name}: also go<tab>infinite")
        # the stop of an infinite search does not reach a go read after it
        out = feed(path, "go infinite\nstop\ngo depth 8\n")
        check("info depth 8 " in out and out.count("bestmove") == 2,
              f"{name}: go depth 8 after go infinite and stop reaches depth 8")
        # readyok after the commands before it, but not after a go
        out = feed(path, "perft 4\ngo depth 30\nisready\nstop\n")
        order = [l.split()[0] for l in out.splitlines() if l.split()[0] in ("Nodes", "readyok", "bestmove")]
        check(order == ["Nodes", "readyok", "bestmove"], f"{name}: readyok after perft, before the search ends {order}")
        out = feed(path, "perft 3\n" + "x" * 70000 + "\nisready\n")
        order = [l.split()[0] for l in out.splitlines() if l.split()[0] in ("Nodes", "info", "readyok")]
        check(order == ["Nodes", "info", "readyok"], f"{name}: a line too long gets its error in turn {order}")
    print(f"go: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

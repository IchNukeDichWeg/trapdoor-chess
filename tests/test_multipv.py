"""tests/test_multipv.py -- the lines of MultiPV.

    python3 tests/test_multipv.py build/trapdoor [more builds ...]

With 1, the default, the output is the one of an engine without the option. With
more, every depth lists the best root moves in order, each once, and the answer is
the first of them. The strongest check needs no second search: with the pruning
off, a list of all moves must give each move the score it gets alone, one ply
less deep, from the other side.
"""
import os
import re
import sys

from engine import Engine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPENINGS = os.path.join(ROOT, "openings", "trapdoor_2-6_seed3_bal200.epd")
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
MIDDLE = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
CHECK = "rnb1kbnr/pppp1ppp/8/4p3/4P2q/5P2/PPPP2PP/RNBQKBNR w KQkq - 1 3"
AFTER = "8/2r2k2/2p1p3/3pP3/2nP2K1/2P1N3/3R4/8 w - - 0 20"
# whatever can cut a move or change its depth or its eval by the path to it
PLAIN = ["NullMove", "RFP", "Futility", "LMP", "LMR", "SEEPrune", "HistPrune", "IIR",
         "Singular", "Delta", "QsSEE", "CorrHist", "QsTT"]
fails = 0


def check(ok, what):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {what}", flush=True)
    fails += not ok


def option(e, name, value):
    e.send(f"setoption name {name} value {value}")


def go(e, limit, fen, moves=()):
    """([lines of each depth in turn], bestmove); a line is (number, depth, score, pv)"""
    e.position(fen, moves)
    e.send(limit)
    return parse(e.until("bestmove"))


def parse(out):
    blocks = []
    for l in out:
        m = re.match(r"info depth (\d+) multipv (\d+) score (cp|mate) (-?\d+) .* pv (.+)", l)
        if m:
            n = int(m[4])
            # one scale for both kinds; a shorter mate is better, a longer loss too
            score = n if m[3] == "cp" else (100000 - n if n > 0 else -100000 - n)
            if m[2] == "1":
                blocks.append([])
            blocks[-1].append((int(m[2]), int(m[1]), score, m[5].split()))
    return blocks, out[-1].split()[1]


def legal(e, fen, moves=()):
    e.position(fen, moves)
    return e.state()[5]


def main():
    for path in sys.argv[1:]:
        name = os.path.basename(path)
        e = Engine(path)

        # 1 is the engine without the option
        runs = []
        for value in (None, 5, 1):
            if value:
                option(e, "MultiPV", value)
            e.send("ucinewgame")
            e.position(MIDDLE)
            e.send("go depth 7")
            runs.append([re.sub(r" (nps|time) \d+", "", l) for l in e.until("bestmove")])
        check(runs[0] == runs[2] and not any("multipv" in l for l in runs[0]),
              f"{name}: MultiPV 1 prints and searches as before")
        check(any("multipv 5" in l for l in runs[1]), f"{name}: MultiPV 5 prints five lines")

        # the list at every depth
        for fen in (START, MIDDLE, CHECK, AFTER):
            can = legal(e, fen)
            for want in (2, 5, 256):
                option(e, "MultiPV", want)
                blocks, best = go(e, "go depth 5", fen)
                size = min(want, len(can))
                ok = [b[0][1] for b in blocks] == [1, 2, 3, 4, 5] or size == 1
                for b in blocks:
                    first = [x[3][0] for x in b]
                    ok &= [x[0] for x in b] == list(range(1, size + 1))
                    ok &= len(set(first)) == size and set(first) <= set(can)
                    ok &= all(x[2] >= y[2] for x, y in zip(b, b[1:]))
                ok &= best == blocks[-1][0][3][0]
                if want == 5:   # position() raises on an illegal move
                    for x in blocks[-1]:
                        e.position(fen, x[3])
                check(ok, f"{name}: {size} of {len(can)} moves, in order, each once ({fen.split()[0][:16]})")

        # every line against a search of its own; before the drop no position can
        # come up at two depths, so the hash table cannot add depth to a score
        for o in PLAIN:
            option(e, o, "false")
        for fen in (START, MIDDLE, CHECK):
            wrong = []
            option(e, "MultiPV", 256)
            e.send("ucinewgame")
            lines = go(e, "go depth 3", fen)[0][-1]
            option(e, "MultiPV", 2)   # to have the same output format
            for _, _, score, pv in lines:
                e.send("ucinewgame")
                alone = -go(e, "go depth 2", fen, pv[:1])[0][-1][0][2]
                if abs(score) < 90000 and alone != score:
                    wrong.append((pv[0], score, alone))
            check(not wrong, f"{name}: {len(lines)} lines have the score of the move alone {wrong[:3]}")

        # The hash table keeps the score of the best line, not of the last one: lists for
        # the positions two moves on must not change this search. A wrong score there
        # shows only where the best move is a new one at the last depth, because the
        # search repeats the first move, and all that look good, without the table.
        wrong, seen = [], 0
        for a in legal(e, MIDDLE):
            ends = []
            for lists in (0, 1):
                e.send("ucinewgame")
                if lists:
                    option(e, "MultiPV", 256)
                    for b in legal(e, MIDDLE, [a, new]):
                        go(e, "go depth 1", MIDDLE, [a, new, b])
                option(e, "MultiPV", 1)
                e.position(MIDDLE, [a])
                e.send("go depth 3")
                ends.append([l.split() for l in e.until("bestmove") if l.startswith("info depth")])
                was, new = (x[x.index("pv") + 1] for x in ends[0][-2:])
                if was == new:
                    break
            if len(ends) == 2:
                seen += 1
                wrong += [a] if ends[0][-1][4:6] != ends[1][-1][4:6] else []
        check(seen > 3 and not wrong, f"{name}: lists leave the right scores behind, {seen} searches {wrong}")
        for o in PLAIN:
            option(e, o, "true")

        # stopped early: the answer is still the first line, no line is missing
        option(e, "MultiPV", 6)
        bad = []
        for nodes in range(2000, 40000, 1900):
            e.send("ucinewgame")
            blocks, best = go(e, f"go nodes {nodes}", MIDDLE)
            b = blocks[-1]
            if best != b[0][3][0] or len({x[3][0] for x in b}) != 6 or \
                    any(x[1] < y[1] for x, y in zip(b, b[1:])):
                bad.append(nodes)
        check(not bad, f"{name}: a search cut short keeps its lines {bad}")
        option(e, "Threads", 3)
        for i in range(40):
            blocks, best = go(e, f"go nodes {30000 + 1500 * i}", MIDDLE)
            depths = [[x[1] for x in b] for b in blocks]
            # the last list can come from a helper; it must not go back to an older depth
            if best != blocks[-1][0][3][0] or len(blocks[-1]) != 6 or \
                    min(depths[-1]) < min(depths[-2]):
                bad.append(depths[-2:])
        check(not bad, f"{name}: the same with 3 threads {bad[:2]}")
        option(e, "Threads", 1)

        # On a clock the lines share the time of one. Six positions were too few: LMRDeep
        # moved their ratio from 1.06 to 1.90 without a bug. Over these 80 openings 2 and 4
        # lines took 1.32 (LMRDeep off) and 1.37 times (on) the nodes of one line, and 1.72
        # and 1.66 when the plan counted all lines (hand-written eval, 23.12.2026).
        # The node counts are the same in every build, so the slow ones skip this.
        if not name.endswith(("sanitize", "race")):
            option(e, "NodesTime", 1000)
            fens = [l.split(";")[0].strip() for l in open(OPENINGS)][:6400:80]
            used = []
            for lines in (1, 2, 4):
                option(e, "MultiPV", lines)
                used.append(0)
                for fen in fens:
                    e.send("ucinewgame")
                    e.position(fen, [])
                    e.send("go wtime 5000 btime 5000")
                    used[-1] += int([l for l in e.until("bestmove") if l.startswith("info nodes")][-1].split()[2])
            option(e, "NodesTime", 0)
            ratio = sum(used[1:]) / 2 / used[0]
            check(ratio < 1.55, f"{name}: 2 and 4 lines use {ratio:.2f} times the nodes of one line on a clock")

        # out of range
        for value in (0, 257):
            option(e, "MultiPV", value)
            e.send("isready")
            try:
                e.until("readyok")
                check(False, f"{name}: MultiPV {value} accepted")
            except RuntimeError as x:
                check("MultiPV" in str(x), f"{name}: MultiPV {value} refused")
        e.close()
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

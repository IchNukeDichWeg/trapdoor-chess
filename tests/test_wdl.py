"""tests/test_wdl.py -- the win, draw and loss chances of UCI_ShowWDL.

    python3 tests/test_wdl.py build/trapdoor [more builds ...]

They are off by default and change no search. With the option on every line with a score
has three numbers that add up to 1000, a mate counts as a sure win or loss, a better
score never has a lower chance to win or a higher one to lose, and the colour flip
of a position after the drop gives the same numbers.
"""
import subprocess
import sys

FENS = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "rn2k1nr/p3qp2/bpp4p/3pP3/1P3B2/2P5/P2NPPPP/R2QKBNR w KQkq - 1 12",
        "8/2p2pp1/2b5/1p1Ppkn1/1PP2P2/8/2K3P1/8 w - - 1 22",
        "8/8/3k4/8/8/2QK4/8/8 w - - 0 30"]


def flip(fen):
    b, side, castling, ep, half, full = fen.split()
    return " ".join(["/".join(r.swapcase() for r in b.split("/")[::-1]), "b" if side == "w" else "w",
                     "".join(sorted(castling.swapcase())), ep, half, full])


def search(path, fen, on, multi):
    out = subprocess.run([path], capture_output=True, text=True, timeout=300, input="\n".join(
        [f"setoption name UCI_ShowWDL value {on}", f"setoption name MultiPV value {multi}",
         f"position fen {fen}", "go depth 7", ""])).stdout
    return [l.split() for l in out.splitlines() if " score " in l or l.startswith("bestmove")]


def main():
    fails = 0
    for path in sys.argv[1:]:
        bad, lines, mates = [], 0, 0
        for fen in FENS:
            for multi in (1, 20):
                off, on = search(path, fen, "false", multi), search(path, fen, "true", multi)
                if any("wdl" in w for w in off):
                    bad.append("shown without the option")
                points = {}
                for w in on:
                    if "wdl" not in w:
                        bad += [] if w[0] == "bestmove" else [f"no wdl in {' '.join(w)}"]
                        continue
                    i = w.index("wdl")
                    kind, score, win, draw, loss = w[i - 2], int(w[i - 1]), *map(int, w[i + 1:i + 4])
                    lines += 1
                    if w[i - 3] != "score" or win + draw + loss != 1000 or min(win, draw, loss) < 0:
                        bad.append(" ".join(w[:12]))
                    if kind == "mate":
                        mates += 1
                        bad += [] if (win, draw, loss) == ((1000, 0, 0) if score > 0 else (0, 0, 1000)) \
                            else [f"mate {score} is {win} {draw} {loss}"]
                    else:
                        points[score] = win, -loss
                    del w[i:i + 4]
                row = [points[s] for s in sorted(points)]
                if any(a[0] > b[0] or a[1] > b[1] for a, b in zip(row, row[1:])):
                    bad.append(f"a better score with worse chances at {fen}")
                cut = lambda ls: [[x for k, x in enumerate(w) if not {"nps", "time"} & {x, w[k - 1]}] for w in ls]
                if cut(off) != cut(on):
                    bad.append(f"another search at {fen}")
        # white and black see the same chances; before the drop the side to move is part of the countdown
        side = [[w[w.index("wdl") + 1:][:3] for w in search(path, f, "true", 1) if "wdl" in w]
                for f in (FENS[2], flip(FENS[2]))]
        if side[0] != side[1] or not side[0]:
            bad.append("the colour flip has other numbers")
        ok = not bad and mates and lines > 100
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {path}: {lines} lines, {mates} mates; {bad[:3]}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

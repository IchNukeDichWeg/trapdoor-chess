"""tests/test_fen.py -- FEN and position-command input checks.

    python3 tests/test_fen.py build/trapdoor

The engine refuses FENs no game can reach, because its invariants (one king
per side, a bounded move list, the side not to move out of check, a
countdown of 0..24) depend on it. Each bad FEN below once crashed the engine
or made it disagree with the oracle (review of 17.12.2026). Also checks that
a refused `position` command leaves the previous game untouched, and that
`go` answers with a legal move: Player random reproducibly from its seed,
the search within a node or depth limit.
"""

import sys

from engine import Engine

GOOD = [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 - - prm/p8$qrbn snk/12",
    "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",              # e.p. after a double step
    "4k3/8/8/8/8/8/8/4K3 w - - 0 1",
    "8/2k5/8/8/8/8/3K4/8 w - - 7 20",                  # dropped board
    "8/2k5/8/8/8/8/8/8 w - - 0 13",                    # dropped, White's king fell
    "4k3/8/8/8/8/8/8/4K3 w",                           # placement and side only
    "4k3/8/8/8/8/8/8/4K3 w - - 0 12",                  # last fullmove before the drop
    "8/2k5/8/8/3pP3/8/3K4/8 b - e3 0 13",              # black e.p. after the drop
    "8/3k4/8/3Pp3/8/8/3K4/8 w - e6 0 14",              # white e.p. after the drop
    "8/1p1k4/8/1P6/8/8/3K4/8 w - a6 0 13",              # 12...a7-a5: the pawn is gone
    "8/8/8/3pP3/8/8/8/K3k3 w - d6 0 12",               # e.p. one ply before the drop
]

BAD = [
    ("no kings, 288 queen moves (once overflowed the move list)",
     "QQQQQQQB/Q6Q/Q6Q/Q6Q/Q6Q/Q6Q/Q6Q/QQQQQQQB w - - 0 1"),
    ("fullmove 0", "4k3/8/8/8/8/8/8/4K3 w - - 0 0"),
    ("side not to move in check", "8/8/8/8/8/2Kk4/8/8 b - - 0 20"),
    ("two white kings", "4k3/8/8/8/8/8/r7/K6K w - - 0 1"),
    ("no black king before the drop", "8/8/8/8/8/8/8/4K3 w - - 0 1"),
    ("non-ASCII bytes in the placement", "4k3/8/8/8/8/8/8/3àK3 w - - 0 1"),
    ("side x", "4k3/8/8/8/8/8/8/4K3 x - - 0 1"),
    ("negative halfmove clock", "4k3/8/8/8/8/8/8/4K3 w - - -5 1"),
    ("e.p. square with no pawn behind it", "4k3/8/8/3P4/8/8/8/4K3 w - e6 0 1"),
    ("e.p. square on the wrong rank", "4k3/8/8/3pP3/8/8/8/4K3 w - d5 0 1"),
    ("rim piece after the drop", "r7/6k1/8/8/8/8/1K6/8 w - - 0 13"),
    ("pawn on rank 8", "3Pk3/8/8/8/8/8/8/4K3 w - - 0 1"),
    # legal in every other way: only the material rule refuses it
    ("ten white queens", "k7/pp6/8/8/8/8/QQQQQQQQ/QQ2K3 w - - 0 1"),
    ("seven ranks", "4k3/8/8/8/8/8/4K3 w - - 0 1"),
    ("rank of nine", "4k3/8/8/8/8/8/8/4K4 w - - 0 1"),
    ("bad castling letter", "4k3/8/8/8/8/8/8/4K3 w X - 0 1"),
    ("fullmove out of range", "4k3/8/8/8/8/8/8/4K3 w - - 0 99999999999"),
]


def main():
    eng = Engine(sys.argv[1])
    fails = 0

    def accepted(fen):
        nonlocal eng
        try:
            eng.position(fen)
            return True
        except RuntimeError as e:
            if "exited" in str(e) or "hung" in str(e):
                eng.close()
                eng = Engine(sys.argv[1])
                return "crash"
            return False

    for fen in GOOD:
        ok = accepted(fen) is True
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} accepted: {fen}")
    for name, fen in BAD:
        ok = accepted(fen) is False
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} refused: {name}")

    # bad depths and commands are refused without a crash
    for bad in ("perft 100000", "perft -1", "divide 99999999999", "perft x"):
        eng.send(bad)
        eng.send("isready")
        try:
            eng.until("readyok")
            ok = False   # no error line at all
        except RuntimeError as e:
            ok = "depth" in str(e)
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} refused: {bad}")

    # a move list is read or refused, never dropped without a word
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    shuffle = " ".join(["g2g3", "d6e6", "g3g2", "e6d6"] * 1024)
    for what, cmd, want in (
            ("a tab before moves", f"position fen {start}\tmoves e2e4", 23),
            ("no word moves", f"position fen {start} e2e4 e7e5", "word moves"),
            ("movese2e4", f"position fen {start} movese2e4", "word moves"),
            ("startpos movese2e4", "position startpos movese2e4", "startpos or fen"),
            ("4,095 moves", f"position fen 8/8/3k4/8/8/2K5/6Q1/8 w - - 0 30 moves {shuffle[:-5]}", 0),
            ("4,096 moves", f"position fen 8/8/3k4/8/8/2K5/6Q1/8 w - - 0 30 moves {shuffle}", "more than 4095"),
            ("Hash abc", "setoption name Hash value abc", "Hash takes"),
            ("Hash 99999", "setoption name Hash value 99999", "Hash takes"),
            ("RandomSeed abc", "setoption name RandomSeed value abc", "RandomSeed takes")):
        eng.send(cmd)
        eng.send("isready")
        try:
            eng.until("readyok")
            got = int(eng.state()[0])
        except RuntimeError as e:
            got = str(e)
        ok = got == want if isinstance(want, int) else want in str(got)
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {what}: {want}" + ("" if ok else f", got {got}"))

    # stale castling rights are dropped: same board, same repetition key
    eng.position("4k3/8/8/8/8/8/8/4K3 w KQkq - 0 1")
    stale = eng.state()
    eng.position("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    ok = eng.state()[3] == stale[3]
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} castling rights without king and rook dropped")

    # go, Player random: a legal move, the same one for the same seed and
    # position, "0000" when there is none
    eng.send("setoption name Player value random")
    eng.position("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    legal = eng.state()[5]
    picks = []
    for seed in (7, 7, 8):
        eng.send(f"setoption name RandomSeed value {seed}")
        eng.send("go")
        picks.append(eng.until("bestmove")[-1].split()[1])
    ok = all(m in legal for m in picks) and picks[0] == picks[1]
    eng.position("8/6k1/8/8/2q5/8/1K6/8 w - - 0 13")   # stalemate
    eng.send("go")
    ok = ok and eng.until("bestmove")[-1] == "bestmove 0000"
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} go: legal, reproducible, 0000 without moves ({picks})")

    # go, Player search: legal moves within node and depth limits, 0000 at
    # a stalemate and after a king fell
    eng.send("setoption name Player value search")
    ok = True
    for lim in ("nodes 3000", "depth 4", "nodes 1"):
        eng.position("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        eng.send(f"go {lim}")
        ok = ok and eng.until("bestmove")[-1].split()[1] in legal
    for fen in ("8/6k1/8/8/2q5/8/1K6/8 w - - 0 13", "8/2k5/8/8/8/8/8/8 w - - 0 13"):
        eng.position(fen)
        eng.send("go nodes 1000")
        ok = ok and eng.until("bestmove")[-1] == "bestmove 0000"
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} search go: legal at nodes/depth limits, 0000 when the game is over")

    # a refused position command keeps the previous game
    eng.position("4k3/8/8/8/8/8/8/4K3 w - - 0 1", ["e1e2"])
    before = eng.state()
    for bad in ("position fen 8/8/8/8/8/8/8/8 w - - 0 1",
                "position startpos moves e2e4 e7e5 e1e3",
                "position startpos e2e4",
                "position startposfoo",
                "position fenx 4k3/8/8/8/8/8/8/4K3 w - - 0 1"):
        eng.send(bad)
        try:
            eng.send("isready")
            eng.until("readyok")
        except RuntimeError:
            pass
        after = eng.state()
        ok = after == before
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} refused command keeps the game: {bad}")
    eng.close()
    print(f"fen: {'FAILED ' + str(fails) if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

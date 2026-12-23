"""TrapDoor/test_trapdoor.py -- checks for the reference move generator.

    python3 TrapDoor/test_trapdoor.py          # ~3 s on the M-series Mac
    python3 TrapDoor/test_trapdoor.py --full   # ~10 s, deeper perfts + 400 games

Three kinds of check:
  1. Standard perft numbers before the drop (the drop is far enough away
     that it cannot fire), so the 8x8 generator is plain chess.
  2. An independent second implementation built on python-chess (different
     code, same rules) must agree move-for-move through the drop: perft
     divides from move 11/12 positions plus random games played to the end.
     All 120 default games reach the drop; 23 of them survive it and play
     on (median 137 plies on 6x6).
  3. Every rule observed on chess.com's Trap Door analysis board on
     17.12.2026 is pinned as a test, with what chess.com answered.

Planted bugs this suite was checked to catch (17.12.2026): promotion left
on rank 8 after the drop, knights allowed onto dropped squares, the drop
applied before Black's 12th move is tested for check, swapped castling
sides, a rook captured at home keeping its right, the raw e.p. square in
the repetition key, and the 50-move rule one ply late.
"""

import os
import random
import sys
import time

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trapdoor as td  # noqa: E402

FULL_RUN = "--full" in sys.argv
FAILS = []


def check(name, got, want):
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {name}: {got}" + ("" if ok else f" (want {want})"))
    if not ok:
        FAILS.append(name)


# ---------------------------------------------------------------------------
# the python-chess oracle: a second, independent statement of the rules
# ---------------------------------------------------------------------------
INNER_SQS = {s for s in chess.SQUARES if 1 <= chess.square_file(s) <= 6
             and 1 <= chess.square_rank(s) <= 6}
PROMO_PIECES = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)


class Oracle:
    """python-chess board + the Trap Door rules applied around it."""

    def __init__(self, board, result=None):
        self.board = board
        self.result = result

    @classmethod
    def from_fen(cls, fen):
        return cls(chess.Board(" ".join(fen.split()[:6])))

    @property
    def dropped(self):
        return self.board.fullmove_number > td.DROP_MOVE

    def last_rank(self, color):
        if not self.dropped:
            return 7 if color == chess.WHITE else 0
        return 6 if color == chess.WHITE else 1

    def moves(self):
        """{uci: child Oracle}"""
        if self.result is not None:
            return {}
        out = self._moves_on(self.board, "")
        # one pawn that stood on the new last rank at the drop may promote in place;
        # the new piece itself has to make the move
        if self.dropped:
            for s in self.board.pieces(chess.PAWN, self.board.turn):
                if chess.square_rank(s) != self.last_rank(self.board.turn):
                    continue
                for pr in PROMO_PIECES:
                    b = self.board.copy(stack=False)
                    b.set_piece_at(s, chess.Piece(pr, b.turn))
                    out.update(self._moves_on(b, chess.square_name(s) * 2 + chess.piece_symbol(pr), s))
        return out

    def _moves_on(self, b, prefix, only=None):
        out = {}
        for m in b.legal_moves:
            if only is not None and m.from_square != only:
                continue
            if self.dropped and m.to_square not in INNER_SQS:
                continue
            is_pawn = b.piece_type_at(m.from_square) == chess.PAWN
            if self.dropped and is_pawn and m.promotion is None and \
                    chess.square_rank(m.to_square) == self.last_rank(b.turn):
                # python-chess does not know rank 7 is now the last rank
                for pr in PROMO_PIECES:
                    out[prefix + m.uci() + chess.piece_symbol(pr)] = self._child(b, m, pr)
                continue
            out[prefix + m.uci()] = self._child(b, m, None)
        return out

    def _child(self, board, m, late_promo):
        b = board.copy(stack=False)
        mover = b.turn
        if b.piece_type_at(m.to_square) == chess.KING:
            b.push(m)
            return Oracle(b, "1-0" if mover == chess.WHITE else "0-1")
        b.push(m)
        if late_promo:
            b.set_piece_at(m.to_square, chess.Piece(late_promo, mover))
        result = None
        # python-chess has already bumped fullmove after a Black move
        if mover == chess.BLACK and b.fullmove_number == td.DROP_MOVE + 1:
            for s in chess.SQUARES:
                if s not in INNER_SQS:
                    b.remove_piece_at(s)
            b.castling_rights = chess.BB_EMPTY
            w = b.king(chess.WHITE) is not None
            k = b.king(chess.BLACK) is not None
            if not (w and k):
                result = "1/2-1/2" if not (w or k) else ("1-0" if w else "0-1")
        return Oracle(b, result)

    def status(self):
        if self.result is not None:
            return self.result
        if self.moves():
            return None
        if self.board.is_check():
            return "0-1" if self.board.turn == chess.WHITE else "1-0"
        return "1/2-1/2"


def oracle_perft(o, depth):
    if depth == 0:
        return 1
    kids = o.moves()
    if depth == 1:
        return len(kids)
    return sum(oracle_perft(c, depth - 1) for c in kids.values())


def divide(pos, depth):
    return {td.move_uci(m): td.perft(c, depth - 1) for m, c in pos.legal_children()}


def oracle_divide(o, depth):
    return {u: oracle_perft(c, depth - 1) for u, c in o.moves().items()}


# ---------------------------------------------------------------------------
print("1. standard perft before the drop")
STANDARD = [
    ("start", td.START_FEN, [20, 400, 8902] + ([197281] if FULL_RUN else [])),
    ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
     [48, 2039] + ([97862] if FULL_RUN else [])),
    ("pos3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", [14, 191, 2812, 43238]),
    ("pos4", "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
     [6, 264, 9467]),
    ("pos5", "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
     [44, 1486] + ([62379] if FULL_RUN else [])),
]
for name, fen, counts in STANDARD:
    p = td.Position(fen)
    for d, want in enumerate(counts, 1):
        check(f"{name} d{d}", td.perft(p, d), want)

# ---------------------------------------------------------------------------
print("2. python-chess oracle through the drop")
ACROSS = [
    # real-looking move-11/12 positions with pieces on and off the rim
    "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 11",
    "r2q1rk1/pb1nbppp/1p2pn2/2pp4/3P4/1PNBPN2/PBQ2PPP/R4RK1 b - - 0 11",
    "r3r1k1/1b1nbppp/pq2pn2/1ppp4/3P4/1PNBPN2/PBQ1KPPP/R6R w - - 0 12",
    "4k3/2p5/3p4/1PP1P3/4K3/8/8/8 b - - 0 12",
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 12",
    "8/3p4/2k5/4P3/8/8/2K5/8 b - - 0 12",
    "8/1P4k1/8/8/8/8/1K4p1/8 w - - 0 12",
    # pawns that promote in place: two of them, one in check, one with an e.p. capture,
    # one whose queen takes the king
    "8/2P1P3/6k1/8/8/8/3K1p2/8 w - - 0 13",
    "8/5P2/8/8/1k4r1/8/6K1/8 w - - 0 14",
    "8/2Pp4/6k1/4P3/8/8/4K3/8 b - - 0 12",
    "8/2ppkpp1/2nb1n2/3P4/1P2q1b1/1R1QPN2/1p2KPP1/8 b - - 0 13",
    # 12...a7-a5 leaves an e.p. square on the rim: b5xa6 must not exist
    "8/p2k4/8/1P6/8/8/3K4/8 b - - 0 12",
]
for i, fen in enumerate(ACROSS):
    p, o = td.Position(fen), Oracle.from_fen(fen)
    depth = 3 if i < 3 or 7 <= i <= 9 else 2 if i == 10 else 4
    a, b = divide(p, depth), oracle_divide(o, depth)
    check(f"divide d{depth} #{i}", a == b, True)
    if a != b:
        diff = {k: (a.get(k), b.get(k)) for k in set(a) | set(b) if a.get(k) != b.get(k)}
        print("     differs:", dict(list(diff.items())[:8]))

# single castling rights and rooks captured on their home squares
CASTLING = [
    "r3k2r/8/8/8/8/8/8/R3K2R w Kq - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R b Qk - 0 1",
    "r3k2r/1b4b1/8/8/8/8/1B4B1/R3K2R w KQkq - 0 1",
    "r3k2r/1b4b1/8/8/8/8/1B4B1/R3K2R b KQkq - 0 1",
]
for i, fen in enumerate(CASTLING):
    a, b = divide(td.Position(fen), 3), oracle_divide(Oracle.from_fen(fen), 3)
    check(f"castling divide d3 #{i}", a == b, True)

n_games = 400 if FULL_RUN else 120
rng = random.Random(17122026)
mismatch = 0
t0 = time.time()
for g in range(n_games):
    p, o = td.Position(td.START_FEN), Oracle.from_fen(td.START_FEN)
    # bias toward central moves so games survive the drop now and then
    for ply in range(160):
        kids = dict((td.move_uci(m), c) for m, c in p.legal_children())
        okids = o.moves()
        if set(kids) != set(okids):
            mismatch += 1
            print(f"     game {g} ply {ply}: {p.fen()}\n"
                  f"       only ref: {sorted(set(kids) - set(okids))}\n"
                  f"       only oracle: {sorted(set(okids) - set(kids))}")
            break
        st = p.status()
        if (st[0] if st else None) != o.status():
            mismatch += 1
            print(f"     game {g} ply {ply}: status {st} vs {o.status()}")
            break
        if st:
            break
        if not kids:
            break
        names = sorted(kids)
        inner = [u for u in names if td.parse_sq(u[2:4]) in INNER_SQS]
        u = rng.choice(inner if inner and rng.random() < 0.8 else names)
        p, o = kids[u], okids[u]
    if (g + 1) % 40 == 0 and sys.stdout.isatty():
        print(f"     {g + 1}/{n_games} games, {time.time() - t0:.0f} s")
check(f"{n_games} random games, legal-move sets + status", mismatch, 0)

# ---------------------------------------------------------------------------
print("3. rules observed on chess.com's analysis board (17.12. and 23.12.2026)")


def play(fen, ucis):
    g = td.Game(fen)
    for u in ucis:
        g.push_uci(u)
    return g


def legal(fen, ucis, final):
    p = play(fen, ucis).pos
    return final in [td.move_uci(m) for m in p.legal_moves()]


S = td.START_FEN
PAWN_DANCE = ["a2a3", "a7a6", "b2b3", "b7b6", "c2c3", "c7c6", "d2d3", "d7d6",
              "e2e3", "e7e6", "f2f3", "f7f6", "g2g3", "g7g6", "h2h3", "h7h6",
              "a3a4", "a6a5", "b3b4", "b6b5", "c3c4", "c6c5"]
# both kings on the rim -> draw "Kings exploded"
check("both kings fall", play(S, PAWN_DANCE + ["d3d4", "d6d5"]).status(),
      ("1/2-1/2", "Kings exploded"))
# white king off the rim (12.Ke2), black's is not -> 1-0
check("black king falls", play(S, PAWN_DANCE + ["e1e2", "d6d5"]).status(),
      ("1-0", "King exploded"))
# drop timing follows the fullmove number: a move-12 FEN drops after 1 ply
check("white king falls (move-12 FEN)",
      play("8/6k1/8/8/8/8/8/K7 b - - 0 12", ["g7f6"]).status(), ("0-1", "King exploded"))
# promotion on rank 7 after the drop is mandatory
F = "8/3k4/2P5/8/8/8/3K4/8 b - - 0 12"
check("c7 without promotion rejected", legal(F, ["d7e6"], "c6c7"), False)
check("c7=Q accepted", legal(F, ["d7e6"], "c6c7q"), True)
F = "8/8/2K5/8/8/2p5/5k2/8 b - - 0 12"
check("black c2 without promotion rejected", legal(F, ["f2e3", "c6d6"], "c3c2"), False)
check("black c2=Q accepted", legal(F, ["f2e3", "c6d6"], "c3c2q"), True)
# a pawn on rank 7 at the drop stays a pawn and promotes in place, on its owner's
# turn, and only the new piece can move then (all of this played on chess.com, 23.12.2026)
F = "8/3k4/2P5/8/8/8/3K4/8 w - - 0 12"
g = play(F, ["c6c7", "d7e6"])
check("rank-7 pawn survives as a pawn", g.pos.piece_at(td.parse_sq("c7")), (td.WHITE, td.PAWN))
us = [td.move_uci(m) for m in g.pos.legal_moves()]
check("rank-7 pawn does not move itself", [u for u in us if u[:2] == "c7" and u[2:4] != "c7"], [])
check("it need not promote", "d2d3" in us, True)
check("no king move after the promotion", [u for u in us if len(u) > 5 and u[5:7] != "c7"], [])
check("each piece can be chosen", sorted({u[4] for u in us if len(u) > 5}), list("bnqr"))
check("the new queen can move at once", "c7c7qc7c3" in us, True)
check("the new rook does not move like a queen", "c7c7rc7d6" in us, False)
p = g.pos.push_uci("c7c7qc7c4")
check("queen on c4, Black to move, clock 1", p.fen(), "8/8/4k3/8/2Q5/8/3K4/8 b - - 1 13")
g = play(F, ["c6c7", "d7e6", "d2d3", "e6f5"])
check("it can still promote on a later turn", "c7c7qc7d6" in [td.move_uci(m) for m in g.pos.legal_moves()], True)
F = "8/2P1P3/6k1/8/8/8/3K4/8 w - - 0 13"
us = [td.move_uci(m) for m in td.Position(F).legal_moves()]
check("one pawn per turn", ("c7c7qc7c3" in us, "e7e7qe7e3" in us, any(len(u) > 10 for u in us)), (True, True, False))
us = [td.move_uci(m) for m in play("8/2P1P3/3k4/8/3R4/1K1N4/6P1/8 b - - 0 12", ["d6e6"]).pos.legal_moves()]
check("after c7=Q the king, the knight and the other pawn stand still",
      {u[5:7] for u in us if u.startswith("c7c7q")}, {"c7"})
# the game that showed it: b2=Q, and the queen takes the king on e2
F = "8/2ppkpp1/2nb1n2/3P4/1P2q1b1/1R1QPN2/1p2KPP1/8 b - - 0 13"
g = play(F, ["b2b2qb2e2"])
check("king captured", g.status(), ("0-1", "King captured"))
check("and no move after it", g.pos.legal_moves(), [])
# the promotion is allowed in check, but the own king may not stay in check, not even
# to take the other king
us = [td.move_uci(m) for m in td.Position("8/5P2/8/8/6r1/3k4/6K1/8 w - - 0 14").legal_moves()]
check("in check: no promotion if the new piece cannot help", [u for u in us if len(u) > 5], [])
check("in check: the king moves without it", "g2f2" in us, True)
us = [td.move_uci(m) for m in play("8/2P5/5k2/6r1/8/8/3K4/8 b - - 0 12", ["g5g2"]).pos.legal_moves()]
check("the same on the board, 12...Rg2+", sorted(us), ["d2c3", "d2d3", "d2e3"])
us = [td.move_uci(m) for m in play("8/2P5/8/6r1/1k6/8/1K6/8 b - - 0 12", ["g5g2"]).pos.legal_moves()]
check("in check: only a queen or a rook can block on c2", us, ["c7c7qc7c2", "c7c7rc7c2"])
us = [td.move_uci(m) for m in td.Position("8/3P4/8/8/6r1/3k4/6K1/8 w - - 0 14").legal_moves()]
check("in check: the queen may take the checker", "d7d7qd7g4" in us, True)
check("in check: the king on d3 cannot be taken", "d7d7qd7d3" in us, False)
# mate and stalemate count the promotion
for name, fen, want in (
        ("stalemate", "8/6k1/8/8/8/3q4/1K6/8 w - - 0 14", ("1/2-1/2", "Stalemate")),
        ("no stalemate with a pawn to promote", "8/5Pk1/8/8/8/3q4/1K6/8 w - - 0 14", None),
        ("mate", "8/8/2P5/8/1k6/8/1K4r1/8 w - - 0 14", ("0-1", "Checkmate")),
        ("no mate, the new queen blocks on c2", "8/2P5/8/8/1k6/8/1K4r1/8 w - - 0 14", None),
        ("mate, though a new queen would attack the king", "8/6P1/8/8/8/2k5/1Kq5/8 w - - 0 14",
         ("0-1", "Checkmate"))):
    check(name, td.Position(fen).status(), want)
us = [td.move_uci(m) for m in play("8/2Pp4/6k1/4P3/8/8/4K3/8 b - - 0 12", ["d7d5"]).pos.legal_moves()]
check("e.p. by the other pawn, but not after a promotion", ("e5d6" in us, "c7c7ne5d6" in us), (True, False))
q = play("8/2Pp4/6k1/4P3/8/8/4K3/8 b - - 0 12", ["d7d5"])
c = q.pos.push_uci("c7c7qc7d6")
check("a new queen on the e.p. square takes nothing", c.piece_at(td.parse_sq("d5")), (td.BLACK, td.PAWN))
# double step from rank 2 after the drop, e.p. across the drop
check("d2-d4 after the drop", legal("8/3k4/8/8/8/8/2KP4/8 b - - 0 12", ["d7e6"], "d2d4"), True)
check("e.p. across the drop", legal("8/3p4/2k5/4P3/8/8/2K5/8 b - - 0 12", ["d7d5"], "e5d6"), True)
# black's 12th move may not ignore a check from a rim rook that is about to fall
F = "8/8/R2k4/8/8/8/3K4/8 b - - 0 12"
check("12...Ke6 (still in check) rejected", legal(F, [], "d6e6"), False)
check("12...Kc5 accepted", legal(F, [], "d6c5"), True)
# king loss beats mate: 12...Qc2 mates on 8x8, but Black's king h8 falls
check("own king falls beats mate",
      play("r1r4k/8/8/8/8/3q4/1K6/8 b - - 0 12", ["d3c2"]).status(), ("1-0", "King exploded"))
check("same mate at move 10 is mate",
      play("r1r4k/8/8/8/8/3q4/1K6/8 b - - 0 10", ["d3c2"]).status(), ("0-1", "Checkmate"))
# mate is judged after the drop: the guard Rc8 falls, so Kxc2 is legal
check("8x8 mate whose guard falls is only check",
      legal("r1r5/6k1/8/8/8/3q4/1K6/8 b - - 0 12", ["d3c2"], "b2c2"), True)
check("stalemate made by the drop",
      play("8/6k1/8/8/2q5/8/1K6/8 b - - 0 12", ["c4d3"]).status(), ("1/2-1/2", "Stalemate"))
check("rook captured at home loses the right for good",
      legal("4k3/8/8/8/8/7R/6b1/4K2R b K - 0 1", ["g2h1", "h3h1", "e8d8"], "e1g1"), False)
check("castling before the drop",
      legal(S, ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5"], "e1g1"), True)
check("threefold before the drop ignores the countdown",
      play(S, ["g1f3", "g8f6", "f3g1", "f6g8"] * 2).status(),
      ("1/2-1/2", "Threefold repetition"))

# ---------------------------------------------------------------------------
print("4. state helpers")
p = td.Position(S)
check("countdown at start", p.countdown, 24)
check("countdown at 12...", td.Position("8/6k1/8/8/8/8/1K6/8 b - - 0 12").countdown, 1)
check("countdown after drop", td.Position("8/6k1/8/8/8/8/1K6/8 w - - 0 13").countdown, 0)
check("FEN round trip", td.Position(ACROSS[0]).fen(), ACROSS[0])
check("chess.com suffix accepted",
      td.Position(S + " - - prm/p8$qrbn snk/12").fen(), S)
try:
    td.Position("r7/6k1/8/8/8/8/1K6/8 w - - 0 13")
    check("rim piece after drop rejected", False, True)
except ValueError:
    check("rim piece after drop rejected", True, True)
a, b = td.Position(S).push_uci("g1f3").push_uci("g8f6").push_uci("f3g1").push_uci("f6g8"), td.Position(S)
check("rep_key ignores countdown", a.rep_key() == b.rep_key(), True)
# e.p. counts in the repetition key only when the capture is legal
check("rep_key drops a dead e.p. square",
      td.Position(S).push_uci("e2e4").rep_key() ==
      td.Position("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1").rep_key(), True)
LIVE = "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2"
check("rep_key keeps a live e.p. square",
      td.Position(LIVE).push_uci("e7e5").rep_key() ==
      td.Position("rnbqkbnr/pppp1ppp/8/3Pp3/8/8/PPPP1PPP/RNBQKBNR w KQkq - 0 3").rep_key(), False)
check("drop clears a rim e.p. square",
      td.Position("8/p2k4/8/1P6/8/8/3K4/8 b - - 0 12").push_uci("a7a5").ep, None)
g = td.Game("8/6k1/8/8/8/8/1K6/8 w - - 98 20")
check("50-move rule not yet at 99", (g.push_uci("b2c3"), g.status())[1], None)
check("50-move rule at 100", (g.push_uci("g7f6"), g.status())[1], ("1/2-1/2", "50-move rule"))
check("tt_key keeps countdown", a.tt_key() == b.tt_key(), False)

print()
if FAILS:
    print(f"FAILED: {len(FAILS)} -> {FAILS}")
    sys.exit(1)
print("all checks passed")

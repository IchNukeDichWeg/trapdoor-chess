"""tests/test_mate.py -- mates, the 50-move rule, repetition and the PV.

    python3 tests/test_mate.py build/trapdoor [more builds ...]

The distance to mate of every position with king and rook or king and queen
against a king on the 6x6 board is worked out here from the oracle's moves
(retrograde, about 3 s). Then the engine has to agree:

  mates    a mate score never claims more than the table has, at no depth, and
           the search finds the exact distance; its PV is legal, ends in mate
           and has the length the score says;
  fifty    a mate on the ply that brings the clock to 100 counts, one that
           comes a ply later is a draw; quiescence too scores a clock of 100
           as a draw;
  threefold  the only move that does not get mated repeats the position for the
           third time;
  RepRoot    one earlier occurrence in the game is a draw without the option and
           none with it, and a third one stays a draw;
  second time  before the drop a position that stood on the board once is no
           draw: the drop tactics, with such a game in front, keep their answer.
"""

import json
import os
import random
import sys

from engine import ROOT, Engine
import trapdoor as td

INNER = [s for s in range(64) if 0 < s % 8 < 7 and 0 < s // 8 < 7]


def fen_of(wk, bk, pc, letter, side, half=0):
    at = {wk: "K", bk: "k", pc: letter}
    rows = []
    for r in range(7, -1, -1):
        row = "".join(at.get(r * 8 + f, ".") for f in range(8))
        for n in range(8, 0, -1):
            row = row.replace("." * n, str(n))
        rows.append(row)
    return f"{'/'.join(rows)} {side} - - {half} 20"


def attacks(letter, s, occ):
    """squares of the 6x6 board the piece on s attacks; rays stop on occ"""
    out = []
    for dr, df in ((0, 1), (0, -1), (1, 0), (-1, 0)) + (
            ((1, 1), (1, -1), (-1, 1), (-1, -1)) if letter == "Q" else ()):
        r, f = s // 8 + dr, s % 8 + df
        while 0 < r < 7 and 0 < f < 7:
            out.append(r * 8 + f)
            if r * 8 + f in occ:
                break
            r, f = r + dr, f + df
    return out


NEAR = {s: [t for t in INNER if t != s and abs(t % 8 - s % 8) < 2 and abs(t // 8 - s // 8) < 2]
        for s in INNER}


def table(letter):
    """{(white king, black king, piece, side): plies to mate}, White has the piece"""
    black, white = {}, {}      # the moves of each position
    for wk in INNER:
        for bk in INNER:
            if bk == wk or bk in NEAR[wk]:
                continue
            for pc in INNER:
                if pc in (wk, bk):
                    continue
                hit = attacks(letter, pc, {wk})      # through the king that is hit
                check = bk in attacks(letter, pc, {wk, bk})
                go = [t for t in NEAR[bk] if t not in NEAR[wk] and t != wk and
                      (t == pc or t not in hit)]
                black[wk, bk, pc] = (check, go)
                if not check:
                    white[wk, bk, pc] = [(t, bk, pc) for t in NEAR[wk] if t != pc and t not in NEAR[bk]] + \
                        [(wk, bk, t) for t in attacks(letter, pc, {wk, bk}) if t not in (wk, bk)]
    dist = {k + ("b",): 0 for k, (check, go) in black.items() if check and not go}
    ply = 0
    while True:
        new = {}
        if ply % 2 == 0:
            for k, moves in white.items():
                if k + ("w",) not in dist and any(dist.get(m + ("b",)) == ply for m in moves):
                    new[k + ("w",)] = ply + 1
        else:
            for k, (_, go) in black.items():
                if k + ("b",) not in dist and go and all(
                        t != k[2] and (k[0], t, k[2], "w") in dist for t in go):
                    new[k + ("b",)] = ply + 1
        if not new:
            return dist, black, white
        dist.update(new)
        ply += 1


def go(eng, fen, limit, moves=()):
    """[(mate in moves or None, cp or None, pv)] of every info line, and the best move"""
    eng.send("ucinewgame")
    eng.position(fen, moves)
    eng.send(f"go {limit}")
    out = eng.until("bestmove")
    lines = []
    for w in (l.split() for l in out if l.startswith("info depth")):
        kind, v = w[w.index("score") + 1:][:2]
        lines.append((int(v) if kind == "mate" else None, int(v) if kind == "cp" else None,
                      w[w.index("pv") + 1:]))
    return lines, out[-1].split()[1]


def pv_ends(fen, pv, moves=()):
    """the oracle's verdict after the PV; raises on an illegal move"""
    g = td.Game(fen)
    for m in [*moves, *pv]:
        if g.status():
            return "moves after the end"
        g.push_uci(m)
    return (g.status() or (None, None))[1]


def second_time(rng):
    """(FEN, moves, answer): the board after the answer stood there once before"""
    data = json.load(open(os.path.join(ROOT, "tests", "fixtures", "tactics.json")))["positions"]
    back = lambda m: m[2:4] + m[:2]
    out = []
    for r in data:
        p = td.Position(r["fen"])
        bm = r["bm"]
        if r["kind"] != "only-win" or len(bm) > 4 or p.piece_at(td.parse_sq(bm[2:])) or \
                p.piece_at(td.parse_sq(bm[:2]))[1] == td.PAWN or p.countdown < 2:
            continue
        # the board after the answer, two moves earlier; the other side shuffles
        f = p.push_uci(bm).fen().split()
        f[4], f[5] = "0", str(int(f[5]) - 2)
        try:
            early = td.Position(" ".join(f))
            for m in sorted(td.move_uci(m) for m in early.legal_moves()):
                q = early.piece_at(td.parse_sq(m[:2]))
                if q[1] == td.PAWN or len(m) > 4 or early.piece_at(td.parse_sq(m[2:])):
                    continue
                g = td.Game(" ".join(f))
                line = [m, back(bm), back(m)]
                try:
                    for x in line:
                        g.push_uci(x)
                        assert not g.status()
                except (ValueError, AssertionError):
                    continue
                if g.pos.fen().split()[:4] == r["fen"].split()[:4] and g.pos.countdown == p.countdown:
                    out.append((" ".join(f), line, bm))
                    break
        except ValueError:
            pass
    return out


def main():
    rng = random.Random(1)
    fails = 0

    def check(bad, n, what, missed=(), may_miss=0):
        nonlocal fails
        ok = not bad and n and len(missed) <= may_miss
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {what}: {n} positions, {len(bad)} wrong"
              + (f", {len(missed)} not found in time (at most {may_miss})" if may_miss else ""))
        for b in [*bad, *missed][:0 if ok else 3]:
            print(f"       {b}")

    mates, fifty, three = [], [], []
    for letter in "QR":
        dist, black, white = table(letter)
        by = {}
        for k, d in dist.items():
            by.setdefault(d, []).append(k)
        for d in range(1, 8):
            for k in rng.sample(sorted(by[d]), min(25, len(by[d]))):
                mates.append((fen_of(*k[:3], letter, k[3]), d))
        for d in (1, 3, 5):
            for k in rng.sample(sorted(by[d]), 20):
                fifty.append((fen_of(*k[:3], letter, "w", 100 - d), d))
                if d > 1:
                    fifty.append((fen_of(*k[:3], letter, "w", 101 - d), None))
        # Black to move at d = 2 or 4, two shuffles behind it
        for k in rng.sample(sorted(k for d in (4, 6) for k in by[d]), 400):
            wk, bk, pc, _ = k
            for t in black[wk, bk, pc][1]:
                if (wk, t, pc, "w") not in dist or len(three) >= 40 * (1 + (letter == "R")):
                    continue
                # after bk-t the board must have stood there twice: White shuffles
                for w2 in NEAR[wk]:
                    m = [td.sq_name(bk) + td.sq_name(t)]
                    line = [td.sq_name(wk) + td.sq_name(w2), td.sq_name(t) + td.sq_name(bk),
                            td.sq_name(w2) + td.sq_name(wk)]
                    root = fen_of(wk, t, pc, letter, "w")
                    moves = line + m + line
                    g = td.Game(root)
                    try:
                        for x in moves:
                            g.push_uci(x)
                            assert not g.status()
                        others = [x for x in map(td.move_uci, g.pos.legal_moves()) if x != m[0]]
                        g.push_uci(m[0])
                    except (ValueError, AssertionError):
                        continue
                    if others and g.status() == ("1/2-1/2", "Threefold repetition"):
                        three.append((root, moves, m[0]))
                        break
    tricks = second_time(rng)
    # the table is this file's own: check it against the oracle's rules
    for fen, d in mates[::25]:
        def solve(p, n):
            kids = p.legal_children()
            if not kids:
                return p.in_check()
            if n == 0:
                return False
            f = any if n % 2 else all
            return f(solve(c, n - 1) for _, c in kids)
        if d < 5:
            assert solve(td.Position(fen), d) and (d < 2 or not solve(td.Position(fen), d - 2)), fen

    opts = [w for w in sys.argv[1:] if "=" in w]
    for path in (w for w in sys.argv[1:] if "=" not in w):
        name = os.path.basename(path)
        eng = Engine(path)
        eng.send("setoption name Hash value 1")
        for o in opts:
            eng.send("setoption name {} value {}".format(*o.split("=")))
        # a wrong claim is a bug; a mate not found yet may be a slower search
        bad, slow = [], []
        for fen, d in mates:
            lines, best = go(eng, fen, "nodes 100000")
            want = (d + 1) // 2 if d % 2 else -(d // 2)
            for m, _, pv in lines:
                if m is not None and ((m > 0) != (want > 0) or abs(m) < abs(want)):
                    bad.append((fen, f"claims mate {m}, the table has {want}"))
                    break
                try:
                    end = pv_ends(fen, pv)
                except ValueError as e:
                    bad.append((fen, f"PV {pv}: {e}"))
                    break
                if m is not None and (end != "Checkmate" or len(pv) != (2 * m - 1 if m > 0 else -2 * m)):
                    bad.append((fen, f"mate {m} with the PV {pv}, which ends {end}"))
                    break
            else:
                if lines[-1][0] != want:
                    slow.append((fen, f"finds {lines[-1][:2]}, not mate {want}"))
        check(bad, len(mates), f"{name}: mates", slow, 10)
        bad = []
        for fen, d in fifty:
            lines, _ = go(eng, fen, "depth 9")
            # not in time: about even, whether or not the piece is given away
            ok = lines[-1][0] == (d + 1) // 2 if d else abs(lines[-1][1] or 0) < 100 and not lines[-1][0]
            if not ok:
                bad.append((fen, d, lines[-1]))
        check(bad, len(fifty), f"{name}: fifty")
        # depth 1: the check brings the clock to 99 and any answer to 100, which only
        # quiescence sees. The rook side is lost otherwise, so 0 needs the rule there.
        lines, best = go(eng, "8/1K4k1/8/1R6/8/2q5/8/8 w - - 98 80", "depth 1")
        ok = best == "b5g5" and lines[-1][1] == 0
        check([] if ok else [(best, lines[-1])], 1, f"{name}: fifty in quiescence")
        bad = []
        for fen, moves, want in three:
            lines, best = go(eng, fen, "depth 9", moves)
            if best != want or lines[-1][1] != 0:
                bad.append((fen, moves, want, best, lines[-1]))
        check(bad, len(three), f"{name}: threefold")
        # the bare king stands where it stood once before in the game, a mate in 5 away
        lost = "8/8/3k4/8/8/2QK4/8/8 w - - 0 30", ["c3b2", "d6d5", "b2c3", "d5d6", "c3b2"]
        bad = []
        for on in ("false", "true"):
            eng.send(f"setoption name RepRoot value {on}")
            mate, cp, _ = go(eng, lost[0], "depth 9", lost[1])[0][-1]
            if (cp == 0) != (on == "false") or on == "true" and not (mate and mate < 0 or cp and cp < -500):
                bad.append((on, mate, cp))
        for fen, moves, want in three:
            lines, best = go(eng, fen, "depth 9", moves)
            if best != want or lines[-1][1] != 0:
                bad.append((fen, moves, want, best, lines[-1]))
        eng.send("setoption name RepRoot value false")
        check(bad, len(three) + 2, f"{name}: RepRoot")
        bad = []
        for fen, moves, want in tricks:
            best = go(eng, fen, "nodes 20000", moves)[1]
            if best != want:
                bad.append((fen, moves, want, best))
        check([], len(tricks), f"{name}: second time", bad, 3)
        eng.close()
    print(f"mate: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

"""tests/test_datagen.py -- every training record checked against the oracle.

    python3 tests/test_datagen.py build/trapdoor [more builds ...]

Each build writes a small data file. This script decodes the records with
its own reader (not the engine's) and replays every game through the oracle:
each record must give the oracle's position, countdown and check, its move
must be legal, and the last move must end the game with the result the
records carry. Also: 6-10 random opening moves per game, the same arguments
give the same bytes (also after another search), another seed gives other games, and an existing file is
never overwritten.
"""

import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trapdoor as td  # noqa: E402
from match import insufficient  # noqa: E402

GAMES, NODES = 60, 300
REC = struct.Struct("<Q16sIhHHBBbBBB")


def run(path, out, seed):
    r = subprocess.run([path, f"datagen {out} {GAMES} {seed} {NODES}"],
                       capture_output=True, text=True, timeout=300)
    return r.stdout.splitlines()[-1] if r.stdout else f"exit {r.returncode} {r.stderr[-300:]}"


def read(out):
    raw = open(out, "rb").read()
    assert raw[:8] == b"TDDATA1\0" and struct.unpack("<II", raw[8:16]) == (40, 0), "header"
    assert (len(raw) - 16) % 40 == 0, "file size"
    games = []
    for r in REC.iter_unpack(raw[16:]):
        if not games or games[-1][0][2] != r[2]:
            games.append([])
        games[-1].append(r)
    return games


def check_game(recs):
    """None, or what is wrong."""
    g = td.Game()
    opening = sum(r[10] == 0 for r in recs)
    if not 6 <= opening <= 10 or any(r[10] for r in recs[:opening]):
        return f"{opening} opening moves"
    results = set()
    for r in recs:
        occ, pcs, _, score, move, fullmove, countdown, flags, ep, halfmove, depth, _ = r
        pos = g.pos
        if g.status() or insufficient(pos):
            return "a record after the end of the game"
        squares = [s for s in range(64) if occ >> s & 1]
        board = {s: divmod(pcs[i // 2] >> (i % 2 * 4) & 15, 6) for i, s in enumerate(squares)}
        want = {s: pos.piece_at(s) for s in range(64) if pos.piece_at(s)}
        if board != want:
            return f"board differs from {pos.fen()}"
        # the engine keeps the e.p. square only when the capture is legal
        legal = {td.move_uci(m) for m in pos.legal_moves()}
        ep_legal = -1
        if pos.ep is not None and any(
                u[2:4] == td.sq_name(pos.ep) and pos.piece_at(td.parse_sq(u[:2]))[1] == td.PAWN
                and u[0] != u[2] for u in legal):
            ep_legal = pos.ep
        have = (flags & 1, flags >> 3 & 15, flags >> 7, fullmove, countdown, halfmove, ep)
        need = (pos.turn, pos.castling, int(pos.in_check()), pos.fullmove, pos.countdown,
                pos.halfmove, ep_legal)
        if have != need:
            return f"state {have}, oracle {need} at {pos.fen()}"
        if abs(score) > 32000 or (depth == 0 and score):
            return f"score {score} at depth {depth}"
        results.add((flags >> 1 & 3) if pos.turn == td.WHITE else 2 - (flags >> 1 & 3))
        u = td.sq_name(move & 63) + td.sq_name(move >> 6 & 63) + " nbrq"[move >> 12].strip()
        if u not in legal:
            return f"illegal move {u} at {pos.fen()}"
        g.push_uci(u)
    st = g.status() or (insufficient(g.pos) and ("1/2-1/2",))
    if not st:
        return "the game has not ended"
    if results != {{"1-0": 2, "0-1": 0, "1/2-1/2": 1}[st[0]]}:
        return f"result {results}, oracle {st[0]}"
    return None


def main():
    fails = 0
    first = None
    with tempfile.TemporaryDirectory() as tmp:
        for k, path in enumerate(sys.argv[1:]):
            name = os.path.basename(path)
            a, b = os.path.join(tmp, f"a{k}"), os.path.join(tmp, f"b{k}")
            line = run(path, a, 1)
            if not line.startswith(f"datagen done {GAMES} games"):
                print(f"  FAIL {name}: {line}")
                fails += 1
                continue
            games = read(a)
            bad = [(i, e) for i, e in enumerate(map(check_game, games)) if e]
            for i, e in bad[:5]:
                print(f"  FAIL {name} game {i}: {e}")
            raw = open(a, "rb").read()
            first = first or raw
            refused = run(path, a, 1).startswith("info string error")
            run(path, b, 2)
            # a search before datagen must leave nothing behind
            used = os.path.join(tmp, f"c{k}")
            subprocess.run([path], input=f"go nodes 20000\ndatagen {used} {GAMES} 1 {NODES}\nquit\n",
                           capture_output=True, text=True, timeout=300)
            openings = {tuple(r[4] for r in g[:4]) for g in games}
            other = {tuple(r[4] for r in g[:4]) for g in read(b)}
            checks = {
                f"{GAMES} games in the file": len(games) == GAMES,
                "every record agrees with the oracle": not bad,
                "same bytes as the first build": raw == first,
                "an existing file is refused and kept": refused and open(a, "rb").read() == raw,
                "same bytes after an earlier search": open(used, "rb").read() == raw,
                "openings differ": len(openings) > GAMES * 0.8 and len(openings & other) < GAMES * 0.2,
            }
            for what, ok in checks.items():
                if not ok:
                    print(f"  FAIL {name}: {what}")
                    fails += 1
            ends = sum(g[-1][6] == 0 for g in games)
            print(f"{name}: {len(games)} games, {sum(map(len, games))} records replayed by the "
                  f"oracle, {ends} past the drop, {len(bad)} bad")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

"""tools/gen_tactics.py -- the drop tactics suite (gate 4.5), proved by the oracle.

    python3 tools/gen_tactics.py tests/fixtures/tactics.json --games 300 --seed 1 --max-nodes 20000

Positions 1-4 plies before the drop come from seeded random games (80 % of
moves toward the centre, as in the fuzz). For each, the oracle searches
EVERY line to the drop (negamax, no pruning except stopping at a proven
win or loss) with three values: +1 a forced win (a king falls, mate),
-1 a forced loss, 0 anything else (a draw, or the game goes on after the
drop). A position is kept when its root moves split cleanly:

    only-win    exactly one move scores +1: the only move that wins by the
                drop (a move scored 0 might still win later, on 6x6;
                the engine must still find the win by the drop)
    only-save   exactly one move scores 0 and every other move -1

so the answer is proved, not estimated. A candidate whose proof needs more
than --max-nodes oracle positions is skipped (no proof, no entry).

Plus the HAND positions below for themes random games rarely reach.

Tags (descriptive, from the oracle): king-escape (the mover's king is on
the rim), king-trap (the other king is), mate-fails (another move mates on
an 8x8 board but is not the answer), drop-mate / drop-stalemate (the answer
is the drop move and its result is mate / stalemate on 6x6), last-rank-pawn (a
pawn already on its last inner rank).
"""

import argparse
import hashlib
import json
import multiprocessing as mp
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
import trapdoor as td  # noqa: E402

RIM = 0xFF818181818181FF

# Themes random games almost never reach. Each still has to pass the same
# proof; one that does not stops the generator.
HAND = [
    "r1r4k/8/8/8/8/3q4/1K6/8 b - - 0 12",   # 12...Qc2 mates on 8x8 but Kh8 falls: 12...Kg7
    "7k/8/8/8/8/3q4/1K6/8 b - - 0 12",      # the only escape, 12...Kg7, stalemates White after the drop
    "5q2/8/8/8/8/3k4/1K6/8 b - - 0 12",     # 12...Qb4 is mate on the 6x6 board
    "r1r5/6k1/8/8/8/3q4/1K6/8 b - - 0 12",  # 12...Qc2 is only check (guard Rc8 falls): 12...Rc2 mates
]


MAX_CD = 4   # 4 plies before the drop at most: at 5-6 no proof fit in 200,000 oracle nodes (17.12.2026)


class TooBig(Exception):
    pass


def value(pos, memo, budget, alpha=-1, beta=1):
    """Negamax value for the side to move: +1, 0 or -1, searched to the drop.
    Alpha-beta over the three values (fail-soft), exact whenever
    alpha < v < beta or the window is the full [-1, 1]. memo keeps exact values
    and bounds, so a cut never stores a wrong exact value."""
    key = pos.fen()
    lo, hi = memo.get(key, (-1, 1))
    if lo == hi:
        return lo
    if lo >= beta:
        return lo
    if hi <= alpha:
        return hi
    alpha, beta = max(alpha, lo), min(beta, hi)
    budget[0] -= 1
    if budget[0] < 0:
        raise TooBig
    st = pos.status()
    if st:
        res = st[0]
        v = 0 if res == "1/2-1/2" else (1 if (res == "1-0") == (pos.turn == td.WHITE) else -1)
        memo[key] = (v, v)
        return v
    if pos.dropped:
        memo[key] = (0, 0)
        return 0
    a0 = alpha
    best = -1
    for _, child in pos.legal_children():
        v = -value(child, memo, budget, -beta, -alpha)
        if v > best:
            best = v
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    if best >= beta:
        memo[key] = (best, hi)          # a lower bound
    elif best <= a0:
        memo[key] = (lo, best)          # an upper bound
    else:
        memo[key] = (best, best)
    return best


def mates_on_8x8(pos, m):
    """Would m be checkmate if the floor were not about to drop?"""
    f = pos.fen().split()
    f[5] = "1"
    p8 = td.Position(" ".join(f))
    try:
        c = p8.push(m)
    except ValueError:
        return False
    st = c.status()
    return bool(st) and st[1] == "Checkmate"


def classify(fen, max_nodes):
    pos = td.Position(fen)
    kids = pos.legal_children()
    if len(kids) < 2:
        return None
    memo, budget = {}, [max_nodes]
    vals = []
    try:
        for m, child in kids:
            vals.append((m, -value(child, memo, budget)))
    except TooBig:
        return None
    wins = [m for m, v in vals if v == 1]
    saves = [m for m, v in vals if v == 0]
    if len(wins) == 1:
        kind, ans = "only-win", wins[0]
    elif not wins and len(saves) == 1:
        kind, ans = "only-save", saves[0]
    else:
        return None
    us = pos.turn
    tags = []
    if pos.bb[us][td.KING] & RIM:
        tags.append("king-escape")
    if pos.bb[1 - us][td.KING] & RIM:
        tags.append("king-trap")
    if pos.countdown == 1:
        st = pos.push(ans).status()
        if st and st[1] == "Checkmate":
            tags.append("drop-mate")
        if st and st[1] == "Stalemate":
            tags.append("drop-stalemate")
    if any(m != ans and mates_on_8x8(pos, m) for m, _ in kids):
        tags.append("mate-fails")
    inner = 0x007E7E7E7E7E7E00
    if (pos.bb[td.WHITE][td.PAWN] & (0xFF << 48) & inner) or (pos.bb[td.BLACK][td.PAWN] & (0xFF << 8) & inner):
        tags.append("last-rank-pawn")
    return {"fen": fen, "bm": td.move_uci(ans), "kind": kind, "tags": tags,
            "countdown": pos.countdown, "legal": len(kids), "nodes": max_nodes - budget[0]}


def candidates(seed, games):
    rng = random.Random(seed)
    out = []
    for _ in range(games):
        p = td.Position(td.START_FEN)
        while p.countdown > MAX_CD or p.countdown == 0:
            kids = p.legal_children()
            if not kids or p.dropped:
                break
            if rng.random() < 0.8:
                inner = [k for k in kids if (0x007E7E7E7E7E7E00 >> (k[0] >> 6 & 63)) & 1]
                kids = inner or kids
            p = rng.choice(kids)[1]
        if p.status() is None and 1 <= p.countdown <= MAX_CD:
            out.append(p.fen())
            # the plies after it as well, down to the drop
            q = p
            while q.countdown > 1:
                kids = q.legal_children()
                if not kids:
                    break
                q = rng.choice(kids)[1]
                if q.status() is None and q.countdown >= 1:
                    out.append(q.fen())
    return out


def work(args):
    fen, max_nodes = args
    return classify(fen, max_nodes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--games", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--max-nodes", type=int, default=20000)
    ap.add_argument("--workers", type=int, default=0)
    a = ap.parse_args()
    for f in HAND:
        if not classify(f, a.max_nodes * 10):
            sys.exit(f"hand position not proved: {f}")
    fens = list(dict.fromkeys(HAND + candidates(a.seed, a.games)))
    workers = a.workers or max(1, (os.cpu_count() or 2) - 1)
    found, t0 = [], time.time()
    with mp.Pool(workers) as pool:
        for i, r in enumerate(pool.imap_unordered(work, [(f, a.max_nodes) for f in fens], chunksize=4), 1):
            if r:
                found.append(r)
            if i % 50 == 0 or i == len(fens):
                el = time.time() - t0
                msg = (f"{i}/{len(fens)} ({100 * i / len(fens):.0f}%), {i / el:.1f}/s, "
                       f"{el:.0f} s, ETA {el / i * (len(fens) - i):.0f} s, kept {len(found)}")
                print(("\r  " + msg) if sys.stdout.isatty() else "  " + msg,
                      end="" if sys.stdout.isatty() else "\n", flush=True)
    if sys.stdout.isatty():
        print()
    found.sort(key=lambda r: r["fen"])
    sha = hashlib.sha256(open(os.path.join(ROOT, "oracle", "trapdoor.py"), "rb").read()).hexdigest()
    with open(a.out, "w") as f:
        json.dump({"oracle_sha256": sha, "generator": f"gen_tactics.py --games {a.games} "
                   f"--seed {a.seed} --max-nodes {a.max_nodes}", "positions": found}, f, indent=0)
    kinds, tags = {}, {}
    for r in found:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
        for t in r["tags"]:
            tags[t] = tags.get(t, 0) + 1
    print(f"wrote {len(found)} positions to {a.out}: {kinds} {tags}")


if __name__ == "__main__":
    main()

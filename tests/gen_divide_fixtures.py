"""tests/gen_divide_fixtures.py -- oracle divides for the parity suite.

    python3 tests/gen_divide_fixtures.py build/trapdoor   # ~1 min on an 18-core M5 Pro

Writes tests/fixtures/divide.json: positions around the drop with the
oracle's perft divide at depth 4 or 5. The oracle is too slow to recompute
them on every `make test`, so they are computed once and committed;
test_divide.py then compares the engine against them in a second. The file
records the oracle's SHA-256, and test_divide.py refuses a stale fixture.

Positions: 200 from seeded, centre-biased random games, sampled at fullmove
10-13 with either side to move; 50 more from games that survived the drop,
sampled at fullmove 13-30, because few random games live past it; and the
hand-written positions of the oracle's own suite. The engine is used only to size the job (which depth
the oracle can afford); every number in the fixture comes from the oracle.
"""

import hashlib
import json
import multiprocessing as mp
import os
import random
import sys
import time

from engine import ROOT, Engine
import trapdoor as td

OUT = os.path.join(ROOT, "tests", "fixtures", "divide.json")
ORACLE = os.path.join(ROOT, "oracle", "trapdoor.py")
SEED = 17122026
N_RANDOM = 200
N_DROPPED = 50
# depth 5 when the oracle has to expand at most this many interior nodes
# (perft(4) leaves of the engine); ~120 us per expansion on an M5 Pro
DEPTH5_LIMIT = 400_000

INNER_SQS = {s for s in range(64) if 1 <= s % 8 <= 6 and 1 <= s // 8 <= 6}

HAND = [
    # from oracle/test_trapdoor.py: move-11/12 positions, e.p. on the rim
    "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 11",
    "r2q1rk1/pb1nbppp/1p2pn2/2pp4/3P4/1PNBPN2/PBQ2PPP/R4RK1 b - - 0 11",
    "r3r1k1/1b1nbppp/pq2pn2/1ppp4/3P4/1PNBPN2/PBQ1KPPP/R6R w - - 0 12",
    "4k3/2p5/3p4/1PP1P3/4K3/8/8/8 b - - 0 12",
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 12",
    "8/3p4/2k5/4P3/8/8/2K5/8 b - - 0 12",
    "8/1P4k1/8/8/8/8/1K4p1/8 w - - 0 12",
    "8/p2k4/8/1P6/8/8/3K4/8 b - - 0 12",
    # the chess.com rule positions that docs/rules.md gives as FENs (rules
    # 3, 4, 13 and 14 are move sequences, checked in oracle/test_trapdoor.py)
    "8/6k1/8/8/8/8/8/K7 b - - 0 12",
    "r1r4k/8/8/8/8/3q4/1K6/8 b - - 0 12",
    "r1r5/6k1/8/8/8/3q4/1K6/8 b - - 0 12",
    "8/6k1/8/8/2q5/8/1K6/8 b - - 0 12",
    "8/8/R2k4/8/8/8/3K4/8 b - - 0 12",
    "8/3k4/2P5/8/8/8/3K4/8 b - - 0 12",
    # (the oracle suite's "8/3k4/2P5/8/8/8/3K4/8 w - - 0 12" is left out: Black
    # is in check with White to move, an illegal FEN the engine refuses)
    "8/8/2K5/8/8/2p5/5k2/8 b - - 0 12",
    "8/3k4/8/8/8/8/2KP4/8 b - - 0 12",
]

# pawns that promote in place, for the divide at IN_PLACE_DEPTH: every such pawn
# adds the moves of four pieces, which the oracle feels
IN_PLACE_DEPTH = 3
IN_PLACE = [
    "8/2P5/3k4/8/8/3K4/8/8 w - - 0 14",
    "8/3k4/8/8/8/4K3/2p5/8 w - - 0 14",
    "8/2P1P3/6k1/8/8/8/3K1p2/8 w - - 0 13",
    "8/5P2/8/8/1k4r1/8/6K1/8 w - - 0 14",
    "8/2Pp4/6k1/4P3/8/8/4K3/8 b - - 0 12",
    "8/2pk2P1/3p4/8/4P3/2N5/1p2K3/8 b - - 0 15",
    "8/6P1/2n5/3k4/8/2b5/1pK5/8 w - - 0 20",
]


def random_positions():
    rng = random.Random(SEED)
    pre, post = [], []
    while len(pre) < N_RANDOM or len(post) < N_DROPPED:
        p = td.Position(td.START_FEN)
        seen_pre, seen_post = [], []
        for _ in range(60):
            kids = p.legal_children()
            if not kids:
                break
            if 10 <= p.fullmove <= 13:
                seen_pre.append(p)
            if 13 <= p.fullmove <= 30:
                seen_post.append(p)
            inner = [kc for kc in kids if (kc[0] >> 6) & 63 in INNER_SQS]
            p = rng.choice(inner if inner and rng.random() < 0.8 else kids)[1]
        if len(pre) < N_RANDOM:
            live = [q for q in seen_pre if q.status() is None]
            if live:
                pre.append(rng.choice(live).fen())
        if len(post) < N_DROPPED:
            live = [q for q in seen_post if q.status() is None]
            if live:
                post.append(rng.choice(live).fen())
    return pre + post


def oracle_divide(job):
    fen, depth = job
    pos = td.Position(fen)
    div = {td.move_uci(m): td.perft(c, depth - 1) for m, c in pos.legal_children()}
    return fen, depth, div


def main():
    eng = Engine(sys.argv[1])
    fens = list(dict.fromkeys(HAND + random_positions()))
    jobs = []
    for fen in fens:
        eng.position(fen)
        jobs.append((fen, 5 if eng.perft(4) <= DEPTH5_LIMIT else 4))
    jobs += [(fen, IN_PLACE_DEPTH) for fen in IN_PLACE]
    fens += IN_PLACE
    eng.close()
    # largest first, so the long ones do not trail at the end
    jobs.sort(key=lambda j: -j[1])
    t0 = time.time()
    done, results = 0, []
    with mp.Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for fen, depth, div in pool.imap_unordered(oracle_divide, jobs):
            results.append({"fen": fen, "depth": depth, "divide": div,
                            "nodes": sum(div.values())})
            done += 1
            el = time.time() - t0
            eta = el / done * (len(jobs) - done)
            msg = (f"{done}/{len(jobs)} ({100 * done / len(jobs):.0f}%) "
                   f"{done / el:.2f} pos/s, {el:.0f} s elapsed, ETA {eta:.0f} s")
            if sys.stdout.isatty():
                print("\r  " + msg, end="", flush=True)
            elif done % 10 == 0 or done == len(jobs):
                print("  " + msg, flush=True)
    print()
    order = {fen: i for i, fen in enumerate(fens)}
    results.sort(key=lambda r: order[r["fen"]])
    sha = hashlib.sha256(open(ORACLE, "rb").read()).hexdigest()
    with open(OUT, "w") as f:
        json.dump({"oracle_sha256": sha, "seed": SEED, "positions": results},
                  f, indent=1, sort_keys=True)
    d5 = sum(r["depth"] == 5 for r in results)
    print(f"wrote {OUT}: {len(results)} positions ({d5} at depth 5), "
          f"{sum(r['nodes'] for r in results):,} oracle leaves")


if __name__ == "__main__":
    main()

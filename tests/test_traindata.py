"""tests/test_traindata.py -- the training positions (tools/nnuedata.c).

    python3 tests/test_traindata.py build/trapdoor build/libnnuedata.so

Needs numpy, like tools/train.py. Generates 80 self-play games, some with
scored opening positions, and packs them
three times: as they are; with other opening moves in front of the same
position, as when two openings transpose (copies, to be dropped); and with
other scores, as from a longer search (not copies). Compares with a second
implementation in this file:
  pack    which positions are kept, in order, the counts, whole games on one
          side of the training / validation split, games with the same start
          on the same side, scored opening positions used once;
  batch   king buckets, feature numbers, countdown, stack and target of
          every position, side to move first;
  eval    a net's score of a sample equals the engine's `eval` of the
          position;
  fill    the countdown rows of a net that had no data.
"""

import math
import os
import struct
import subprocess
import sys
import tempfile
import types

import numpy as np

from engine import HAND, ROOT
from test_nnue import INPUTS, KING_BUCKET, Net, evals, write

sys.path.insert(0, os.path.join(ROOT, "tools"))
import train  # noqa: E402

GAMES, NODES = 80, 1500
# The games must hold a doomed king and no copies by chance. Another search plays
# other games, so a change of defaults can need a new seed (7 until 23.12.2026).
SEED = 11
REC = struct.Struct("<Q16sIhHHBBbBBB")
REACH, FAR, K = 0.8, 0.3, 350.0


def records(path):
    raw = open(path, "rb").read()[16:]
    games = {}
    for r in REC.iter_unpack(raw):
        games.setdefault(r[2], []).append(r)
    return [games[g] for g in sorted(games)]


def board_of(occ, pieces):
    return [(s, pieces[i // 2] >> (i % 2 * 4) & 15)
            for i, s in enumerate(s for s in range(64) if occ >> s & 1)]


def fen_of(board, side, count):
    at = dict(board)
    rows = []
    for r in range(7, -1, -1):
        row = "".join("PNBRQKpnbrqk"[at[r * 8 + f]] if r * 8 + f in at else "." for f in range(8))
        for n in range(8, 0, -1):
            row = row.replace("." * n, str(n))
        rows.append(row)
    full = 13 if not count else 12 - (count - 1) // 2
    return f"{'/'.join(rows)} {'b' if side else 'w'} - - 0 {full}"


def main():
    engine, train.LIB = sys.argv[1], sys.argv[2]
    fails = 0

    def check(ok, what):
        nonlocal fails
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {what}", flush=True)

    with tempfile.TemporaryDirectory() as tmp:
        data = os.path.join(tmp, "data")
        os.mkdir(data)
        shard = os.path.join(data, "shard_00000.tdd")
        # the hand-written eval: its games have doomed kings
        subprocess.run([engine], input=f"{HAND}\ndatagen {shard} {GAMES} {SEED} {NODES} openings\n",
                       text=True, check=True, stdout=subprocess.DEVNULL, timeout=300)
        raw = open(shard, "rb").read()
        for n, change in ((1, lambda r: r[:4] + (r[4] ^ 1,) + r[5:] if not r[10] or r[11] else r),
                          (2, lambda r: r[:3] + (r[3] + 1,) + r[4:] if abs(r[3]) < 31000 and r[10]
                           else r)):
            with open(os.path.join(data, f"shard_0000{n}.tdd"), "wb") as f:
                f.write(raw[:16] + b"".join(REC.pack(*change(r)) for r in REC.iter_unpack(raw[16:])))
        pack = os.path.join(tmp, "p")
        out, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            train.cmd_pack(types.SimpleNamespace(data=[data], pack=pack))
            sets = train.open_pack(pack)[:2]
        finally:
            sys.stdout.close()
            sys.stdout = out
        counts = train.json.load(open(pack + ".json"))["counts"]

        games = records(shard) + records(os.path.join(data, "shard_00002.tdd"))
        want, skipped = [], dict.fromkeys(train.SKIPPED, 0)
        doomable, seen = 0, set()
        for g in games:
            keep = []
            for occ, pcs, _, score, move, _, cd, flags, ep, _, depth, extra in g:
                board, to, frm = board_of(occ, pcs), move >> 6 & 63, move & 63
                at = dict(board)
                if depth == 0:
                    skipped["opening"] += 1
                elif flags >> 7:
                    skipped["in check"] += 1
                elif extra & 2 if extra & 1 else (extra >> 2 or
                        to in at or move >> 12 or (to == ep and at[frm] % 6 == 0 and (to - frm) % 8)):
                    skipped["capture or promotion"] += 1
                elif abs(score) > 32000 - 10:
                    skipped["short mate"] += 1
                elif extra & 1 and (occ, pcs, cd, flags & 0x79, ep) in seen:
                    skipped["repeated opening position"] += 1
                else:
                    if extra & 1:
                        seen.add((occ, pcs, cd, flags & 0x79, ep))
                    if 0 < cd <= 3 and any(p % 6 == 5 and not (0 < s % 8 < 7 and 0 < s // 8 < 7)
                                           for s, p in board):
                        doomable += 1     # kept only if both kings can escape
                    keep.append((occ, pcs, score, cd, depth, flags & 1, flags >> 1 & 3, extra & 1))
            want.append(keep)
        got = []
        for raw in sets:
            for b in raw.reshape(-1, 32):
                occ, pcs, score, cd, depth, side, res, only, _ = struct.unpack("<Q16shBBBBBB", b.tobytes())
                got.append((occ, pcs, score, cd, depth, side, res, only))
        n_train = len(sets[0]) // 32
        # the packed lists, cut back into games
        left, sides, at = [list(got[:n_train]), list(got[n_train:])], [], [0, 0]
        missing = 0
        for keep in want:
            which = next((i for i in (0, 1) if keep and left[i][at[i]:at[i] + 1] == keep[:1]), None)
            if which is None and keep:    # its first position may be a doomed one
                which = next((i for i in (0, 1) if set(keep) & set(left[i][at[i]:at[i] + 5])), 0)
            sides.append(which or 0)
            for s in keep:
                if left[which][at[which]:at[which] + 1] == [s]:
                    at[which] += 1
                else:
                    missing += 1
        check(at == [len(left[0]), len(left[1])] and 0 < missing == counts["doomed king"] <= doomable,
              f"{len(got)} positions kept in order, {missing} with a doomed king left out "
              f"(at most {doomable})")
        check(0 < sum(sides) < GAMES, f"whole games on both sides of the split: {sum(sides)} "
                                      f"of {len(sides)} to validate")
        check(sides[:GAMES] == sides[GAMES:], "games with the same start on the same side")
        check(counts["games"] == 3 * GAMES and counts["copied games"] == GAMES,
              f"{counts['copied games']} of {counts['games']} games are copies")
        check(all(counts[k] == skipped[k] for k in ("in check", "capture or promotion", "short mate",
                                                    "opening", "repeated opening position")),
              "counts of what is left out")
        early = [g for g in got if g[7]]
        check(len(early) == len(seen) > 20 and max(g[3] for g in early) == 24 and
              skipped["repeated opening position"] > len(early),
              f"{len(early)} scored opening positions, {skipped['repeated opening position']} repeated")

        lib = train.library()
        args = types.SimpleNamespace(reach=REACH, far=FAR, k=K)
        raw = np.concatenate(sets)
        us, them, cds, stacks, targets = train.Batches(lib, raw, args).make(np.arange(len(got)))
        bad = [0] * 5
        worst = worst2 = 0.0
        # --calibrate: a width of its own for each of the 14 groups
        args.score_k = [100.0 + 50 * g for g in range(train.GROUPS)]
        own = train.Batches(lib, raw, args).make(np.arange(len(got)))[4]
        group = np.empty(len(got), dtype=np.int32)
        idx = np.arange(len(got))   # by name: a temporary array is freed before the call reads it
        lib.nd_groups(raw.ctypes.data, idx.ctypes.data, len(got), group.ctypes.data)
        for i, (occ, pcs, score, cd, depth, side, res, only) in enumerate(got):
            board = board_of(occ, pcs)
            for half, have in ((side, us[i]), (1 - side, them[i])):
                king = next(s for s, p in board if p == half * 6 + 5)
                turn = lambda s: s ^ 56 if half else s
                mirror = king % 8 > 3
                k = turn(king) ^ (7 if mirror else 0)
                bucket = KING_BUCKET[int(cd == 0), k // 8, k % 8]
                idx = sorted(bucket * 768 + ((p % 6) + (0 if p // 6 == half else 6)) * 64
                             + (turn(s) ^ (7 if mirror else 0)) for s, p in board)
                bad[0] += sorted(have) != idx + [INPUTS] * (32 - len(idx))
            n = len(board)
            bad[1] += cds[i] != cd
            bad[2] += stacks[i] != ((0 if cd > 16 else 1 if cd > 8 else 2 if cd > 4 else 3) if cd
                                    else 4 if n > 15 else 5 if n > 10 else 6 if n > 6 else 7)
            w = 1 if only else FAR if cd > depth else REACH
            worst = max(worst, abs(targets[i] - (w / (1 + math.exp(-score / K)) + (1 - w) * res / 2)))
            g = stacks[i] if cd else 4 + sum(n >= x for x in (4, 5, 6, 7, 9, 11, 13, 16, 21))
            bad[3] += group[i] != g
            worst2 = max(worst2, abs(own[i] - (w / (1 + math.exp(-score / (100 + 50 * g))) + (1 - w) * res / 2)))
        check(not any(bad), f"features, countdown and stack of {len(got)} positions {bad[:4]}")
        check(worst2 < 1e-5 and len(set(group)) > 8, f"targets with one K per group within {worst2:.1e}")
        # a set whose results follow the score with a known width gives that width back
        rng = np.random.default_rng(1)
        fake = raw.reshape(-1, 32)[rng.integers(len(got), size=400_000)].copy()
        fake[:, 30] = 0
        sc = rng.normal(0, 300, len(fake)).astype("<i2")
        fake[:, 24:26] = sc.view(np.uint8).reshape(-1, 2)
        fake = np.ascontiguousarray(fake)
        idx = np.arange(len(fake))
        lib.nd_groups(fake.ctypes.data, idx.ctypes.data, len(fake),
                      (g := np.empty(len(fake), dtype=np.int32)).ctypes.data)
        fake[:, 29] = 2 * (rng.random(len(fake)) < 1 / (1 + np.exp(-sc / (100 + 50 * g))))
        fits = train.fit_k(lib, fake.ravel(), K)
        many = np.bincount(g, minlength=train.GROUPS) >= 20_000
        off = [abs(f / (100 + 50 * i) - 1) for i, f in enumerate(fits) if many[i]]
        check(len(off) > 3 and max(off) < 0.12, f"fit_k finds {len(off)} known widths within {max(off):.0%}")
        check(worst < 1e-5, f"targets within {worst:.1e}")

        net = os.path.join(tmp, "n.nnue")
        write(net, Net(32, 5).body(), 32)
        some = list(range(0, len(got), 7))
        a = evals(engine, net, [fen_of(board_of(got[i][0], got[i][1]), got[i][5], got[i][3])
                                for i in some])
        b = list(train.engine_scores(lib, net, raw, np.array(some)))
        check(a == b, f"{len(some)} scores equal the engine's")
    # 1 in 6,000 of 600,000 samples are 100, and never more than MIN_SEEN
    for total, least, most in ((600_000, 100, 10_000), (600_000, 50, 50)):
        train.MIN_SEEN = most
        seen = {c: 300 for c in range(1, 19)} | {19: least, 20: least + 1, 21: least - 1}
        cds = np.repeat([0, *seen], [total - sum(seen.values()), *seen.values()])
        raw = np.full((total, 32), 99, dtype=np.uint8)
        raw[:, 26] = cds
        rows = np.arange(25)[:, None] * np.ones((25, 3))
        filled = train.fill_counts(rows, raw.ravel())
        check(filled == [21, 22, 23, 24] and (rows[:, 0] == [*range(21), 19, 20, 19, 20]).all(),
              f"countdown rows under {least} positions take over the row two plies later")
    print(f"traindata: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

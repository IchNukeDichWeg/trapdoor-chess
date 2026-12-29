"""tests/test_traindata.py -- the training positions (tools/nnuedata.c).

    python3 tests/test_traindata.py build/trapdoor build/libnnuedata.so build/relabel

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
  td      `pack --td`: every score against a second implementation, the rest unchanged;
  results `compare --results`: a net against itself is 0, a net with doubled centipawns too,
          and one that knows nothing about a phase is worse;
  relabel tools/relabel.c: the same file twice, `games` keeps the positions and results,
          `tree` gives positions that are packed for their score only, and the engine finds the
          same scores; tools/relabel.py goes on after a stop and refuses a mix of settings;
  fill    the countdown rows of a net that had no data.
"""

import contextlib
import glob
import io
import math
import os
import re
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
            train.cmd_pack(types.SimpleNamespace(data=[data], pack=pack, td=0))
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

        # --td: the kept positions are the same, each with the later scores of its game
        def quietly(a):
            with contextlib.redirect_stdout(io.StringIO()):
                train.cmd_pack(a)
            return [b for raw in train.open_pack(a.pack)[:2] for b in struct.iter_unpack("<Q16shBBBBBB", raw.tobytes())]

        TD = 0.6
        plain = quietly(types.SimpleNamespace(data=[data], pack=pack + "0", td=0))
        mixed = quietly(types.SimpleNamespace(data=[data], pack=pack + "td", td=TD))
        new = {}
        for g in games:
            later = ply = None
            for occ, pcs, _, score, _, full, cd, flags, _, _, depth, extra in reversed(g):
                ply, after = 2 * full + (flags & 1), ply if later is not None else None
                if after != ply + 1:
                    later = None
                if extra & 1 or not depth:
                    later, cp = None, score
                else:
                    own = 1 / (1 + math.exp(-score / 200))
                    later = own if later is None else (1 - TD) * own + TD * (1 - later)
                    cp = score if abs(score) >= 3000 else max(-3000, min(3000, -200 * math.log(1 / later - 1)))
                new.setdefault((occ, pcs, score, cd, depth, flags & 1, flags >> 1 & 3, extra & 1), []).append(cp)
        off = [min(abs(b[2] - cp) for cp in new[a[:8]]) for a, b in zip(plain, mixed)]
        moved = sum(a[2] != b[2] for a, b in zip(plain, mixed))
        check(len(plain) == len(mixed) and max(off) <= 0.51 and moved > len(plain) / 2 and
              all(a[:2] + a[3:] == b[:2] + b[3:] for a, b in zip(plain, mixed)),
              f"--td changes {moved} of {len(plain)} scores as expected, and nothing else")

        # relabel
        relabel = sys.argv[3]

        def tool(what, out, *rest, old=shard):
            subprocess.run([relabel, what, old, out, *map(str, rest)], check=True, stdout=subprocess.DEVNULL, timeout=300)
            return open(out, "rb").read()
        one = tool("games", os.path.join(tmp, "g1"), 300)
        check(one == tool("games", os.path.join(tmp, "g2"), 300), "relabel games writes the same file twice")
        # position, game, countdown, flags (side, result, castling) and e.p. square
        same = lambda r: r[:3] + r[6:9]
        old = [r for g in records(shard) for r in g if r[10] and not r[7] >> 7 and not r[11] & 1]
        old = [r for r in old if not (r[11] >> 2 or r[4] >> 12 or r[4] >> 6 & 63 in dict(board_of(*r[:2])) or
                                      (r[4] >> 6 & 63 == r[8] and dict(board_of(*r[:2]))[r[4] & 63] % 6 == 0))]
        have = [r for g in records(os.path.join(tmp, "g1")) for r in g]
        check([same(r) for r in have] == [same(r) for r in old] and
              sum(a[3] != b[3] for a, b in zip(old, have)) > len(old) / 2,
              f"relabel games: new scores for the same {len(have)} positions and results")
        # positions are missing there, so --td must not mix across the gaps
        os.mkdir(os.path.join(tmp, "rg"))
        os.replace(os.path.join(tmp, "g1"), os.path.join(tmp, "rg", "shard_00000.tdd"))
        both = [quietly(types.SimpleNamespace(data=[os.path.join(tmp, "rg")], pack=pack + f"rg{td}", td=td)) for td in (0, TD)]
        left = {}
        for g in records(os.path.join(tmp, "rg", "shard_00000.tdd")):
            for a, b in zip(g, g[1:] + [None]):
                if b is None or 2 * b[5] + (b[7] & 1) != 2 * a[5] + (a[7] & 1) + 1:
                    left.setdefault((a[0], a[1], a[3], a[6]), True)
                else:
                    left[a[0], a[1], a[3], a[6]] = False
        ends = [(a[2], b[2]) for a, b in zip(*both) if left[a[0], a[1], a[2], a[3]]]
        check(len(ends) > 300 and all(abs(a - b) <= 1 for a, b in ends),
              f"--td leaves {len(ends)} scores alone whose next position is missing")
        os.mkdir(os.path.join(tmp, "tree"))
        path = os.path.join(tmp, "tree", "shard_00000.tdd")
        one = tool("tree", path, 5, 40, 2000, 16, 300)
        check(one == tool("tree", os.path.join(tmp, "t2"), 5, 40, 2000, 16, 300) and
              one != tool("tree", os.path.join(tmp, "t3"), 6, 40, 2000, 16, 300), "relabel tree follows its seed")
        tree = records(path)
        played = {r[:2] for g in records(shard) for r in g}
        known = sum(r[:2] in played for g in tree for r in g)
        n = sum(map(len, tree))
        check(n > 500 and max(map(len, tree)) == 16 and known < n / 2 and
              all(r[11] & 1 and r[10] and r[4] for g in tree for r in g),
              f"relabel tree: {n} positions of {len(tree)} searches, {known} of them from the games")
        early = records(shard)      # their countdown is field 6
        before = tool("tree", os.path.join(tmp, "t5"), 5, 40, 2000, 16, 300, "before")
        cds = [r[6] for g in records(os.path.join(tmp, "t5")) for r in g]
        check(any(not r[6] for g in early for r in g) and any(not r[6] for g in tree for r in g) and
              before != one and len(cds) > 200 and min(cds) > 0, f"relabel tree before: {len(cds)} positions, all before the drop")
        # every label is a search from an empty table, so the engine repeats it
        some = [r for g in tree for r in g if not r[6] and r[8] < 0][::9]
        script = "".join(f"ucinewgame\nposition fen {fen_of(board_of(*r[:2]), r[7] & 1, 0).replace(' 0 13', f' {r[9]} 40')}\n"
                         "go nodes 300\n" for r in some)
        said = subprocess.run([engine], input=f"uci\nsetoption name Hash value 16\n{script}quit\n", text=True,
                              capture_output=True, timeout=300).stdout.split("bestmove")[:-1]
        cp = [re.findall(r"score (cp|mate) (-?\d+)", t)[-1] for t in said]
        good = sum(abs(r[3]) > 31000 if kind == "mate" else r[3] == int(v) for r, (kind, v) in zip(some, cp))
        check(len(said) == len(some) > 20 and good == len(some), f"{good} of {len(some)} labels equal the engine's search")
        packed = quietly(types.SimpleNamespace(data=[os.path.join(tmp, "tree")], pack=pack + "tree", td=0.7))
        c = train.json.load(open(pack + "tree.json"))["counts"]
        scores = {(r[0], r[1], r[6], r[7] & 1): set() for g in tree for r in g}
        for r in (r for g in tree for r in g):
            scores[r[0], r[1], r[6], r[7] & 1].add(r[3])
        check(not c["copied games"] and c["games"] == len(tree) and len(packed) > n / 4 and
              all(b[7] and b[2] in scores[b[0], b[1], b[3], b[5]] for b in packed),
              f"{len(packed)} of them packed, for their score only")

        # tools/relabel.py, in two parts, then with other settings, then on a damaged shard
        def driver(*rest):
            return subprocess.run([sys.executable, os.path.join(ROOT, "tools", "relabel.py"), "tree", data, os.path.join(tmp, "new"),
                                   "--program", relabel, "--workers", "2", "--every", "40", "--root-nodes", "2000",
                                   "--samples", "4", *rest], capture_output=True, text=True, timeout=300)
        ran = [driver("--nodes", "300", "--shards", "1"), driver("--nodes", "300"), driver("--nodes", "301")]
        made = sorted(f for f in os.listdir(os.path.join(tmp, "new")) if f.startswith("shard"))
        first = open(os.path.join(tmp, "new", "shard_00001.tdd"), "rb").read()
        check([r.returncode for r in ran] == [0, 0, 1] and "1 already there" in ran[1].stdout and
              made == [f"shard_0000{i}.tdd" for i in range(3)] and
              first == tool("tree", os.path.join(tmp, "t4"), 1, 40, 2000, 4, 300, old=os.path.join(data, "shard_00001.tdd")),
              "relabel.py goes on where it stopped, and refuses other settings")
        whole, stops = open(shard, "rb").read(), []
        for damaged in (whole[:16] + b"\xff" * 4000, whole[:16 + 40 * 50 + 13]):
            with open(os.path.join(data, "shard_00003.tdd"), "wb") as f:
                f.write(damaged)
            r = driver("--nodes", "300")
            stops.append(r.returncode == 1 and "shard_00003" in r.stderr and
                         not [f for f in os.listdir(os.path.join(tmp, "new")) if "00003" in f])
        check(all(stops), "relabel.py stops at a damaged shard and at a cut-off one")
        with open(os.path.join(tmp, "text"), "w") as f:
            f.write("no program")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "relabel.py"), "tree", data, os.path.join(tmp, "none"),
                            "--program", os.path.join(tmp, "text")], capture_output=True, text=True, timeout=60)
        check(r.returncode == 1 and "Traceback" not in r.stderr, "relabel.py fails when its program does not start")
        os.remove(os.path.join(data, "shard_00000.tdd"))     # another first shard, the same name
        check(driver("--nodes", "300").returncode == 1, "relabel.py refuses other data under the same name")
        r = [subprocess.run([sys.executable, os.path.join(ROOT, "tools", "relabel.py"), what, data, os.path.join(tmp, "early"),
                             "--program", relabel, "--workers", "2", "--every", "40", "--root-nodes", "2000", "--samples", "4",
                             "--nodes", "300", "--shards", "1", *more], capture_output=True, text=True, timeout=300).returncode
             for what, more in (("games", ["--before"]), ("tree", ["--before"]), ("tree", []))]
        cds = [r[6] for f in glob.glob(os.path.join(tmp, "early", "shard_*.tdd")) for g in records(f) for r in g]
        check(r == [1, 0, 1] and cds and min(cds) > 0, "relabel.py --before, for tree only and not mixed with the rest")

        # --results
        def table(*nets):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                train.by_results(lib, None, big, list(nets))
            return [float(line.split()[-3]) for line in out.getvalue().splitlines()[1:]]
        big = np.concatenate([raw] * 3)
        twice, blind = os.path.join(tmp, "x2.nnue"), os.path.join(tmp, "blind.nnue")
        check(table(None, None) == [0, 0], "compare --results: no difference from itself")
        real = train.engine_scores
        train.engine_scores = lambda l, p, r, i: real(l, None, r, i) * {None: 1, twice: 2, blind: 0}[p]
        t = table(None, twice, blind)
        train.engine_scores = real
        check(abs(t[1]) < 1 < t[2], f"compare --results: doubled scores {t[1]:+.3f}, no knowledge {t[2]:+.3f}")

        net = os.path.join(tmp, "n.nnue")
        write(net, Net(32, 5).body(), 32)
        some = list(range(0, len(got), 7))
        a = evals(engine, net, [fen_of(board_of(got[i][0], got[i][1]), got[i][5], got[i][3])
                                for i in some])
        b = list(train.engine_scores(lib, net, raw, np.array(some)))
        check(a == b, f"{len(some)} scores equal the engine's")

        # --init with a net file, also with a larger --hidden, and --phase
        again = train.write_net(train.read_net(net, 32), os.path.join(tmp, "again"))
        check(open(again, "rb").read() == open(net, "rb").read(), "a net file read by --init is written back the same")
        wide = train.write_net(train.read_net(net, 64), os.path.join(tmp, "wide"))
        check(list(train.engine_scores(lib, wide, raw, np.array(some))) == b, "the net with H 64 in place of 32 gives the same scores")
        early, late = train.of_phase(raw, "before"), train.of_phase(raw, "after")
        check(len(early) and len(late) and all(got[i][3] > 0 for i in early) and all(got[i][3] == 0 for i in late) and
              sorted([*early, *late]) == list(train.of_phase(raw, "all")) == list(range(len(got))),
              f"--phase: {len(early)} samples before the drop, {len(late)} after it")
        rng, right = np.random.default_rng(4), []
        for phase, own, rest in (("before", early, late), ("after", late, early)):
            for part in range(8):       # one at a time: each belongs to the other samples only
                w = {k: v.copy() for k, v in train.read_net(net, 32).items()}
                x = train.other_half(w, phase)[part]
                x[...] = rng.uniform(-0.2, 0.2, x.shape)
                path = train.write_net(w, os.path.join(tmp, "half"))
                same = [np.array_equal(train.engine_scores(lib, path, raw, i[:2000]), train.engine_scores(lib, net, raw, i[:2000]))
                        for i in (own, rest)]
                right.append(same == [True, False])
        check(all(right), f"other_half: {sum(right)} of {len(right)} parts matter to the other samples only")
        # join: each half scores like its own net, whichever is the wider one
        other, right = os.path.join(tmp, "o.nnue"), []
        write(other, Net(64, 6).body(), 64)
        for first, second in ((other, net), (net, other)):
            path = train.write_net(train.join(first, second), os.path.join(tmp, "join"))
            right += [np.array_equal(train.engine_scores(lib, path, raw, i), train.engine_scores(lib, like, raw, i))
                      for i, like in ((early, first), (late, second), (early, second), (late, first))]
        check(right == [True, True, False, False] * 2, "join: the net of each half gives the scores of that half")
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

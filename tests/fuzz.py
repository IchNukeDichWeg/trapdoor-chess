"""tests/fuzz.py -- seeded random games through the oracle and the engine (gate 4.2).

    python3 tests/fuzz.py build/trapdoor                     # 10,000 games
    python3 tests/fuzz.py build/trapdoor build/trapdoor-debug build/trapdoor-sanitize

With several builds, one oracle pass drives all of them side by side, so
the debug (asserts) and sanitize builds cost almost nothing extra.

Even-numbered games start from the start position and step the engine
with `push`. Odd-numbered games start from one of the FENs in
tests/fixtures/divide.json (positions around the drop, castling rights,
e.p. squares, dropped boards) and resend `position fen ROOT moves ...` at
every ply, the path a GUI or referee uses. At every ply the oracle and the
engine must agree on the legal move set, the game status (drop results,
mate, stalemate, threefold, 50-move rule), the countdown and the FEN (all
fields but e.p., which the engine keeps only when a capture is legal).

Keys are checked as equality classes over the whole run: two plies with the
same oracle rep_key must have the same engine repetition key and the other
way round; the same for tt_key and the engine's TT key. A key bug that
merges or splits positions breaks the one-to-one map.

Moves are drawn 80 % from those landing on b2-g7, as in the oracle's own
suite, so that some games survive the drop (about one in five) and play on
the 6x6 board. Games stop at a result or after MAX_PLIES.
"""

import argparse
import collections
import hashlib
import multiprocessing as mp
import os
import random
import sys
import time

from engine import ROOT, Engine
import trapdoor as td
import json

MAX_PLIES = 300
SEED = 17122026
INNER_SQS = {s for s in range(64) if 1 <= s % 8 <= 6 and 1 <= s // 8 <= 6}


def digest(key):
    return int.from_bytes(hashlib.blake2b(repr(key).encode(), digest_size=8).digest(), "big")


def fen_no_ep(fen):
    f = fen.split()
    return " ".join(f[:3] + f[4:6])


def check_engine(eng, pos, kids, want, where):
    """One engine's view of the current ply against the oracle's: an error
    string or None, plus the engine's two keys."""
    cd, res, term, rkey, ttkey, emoves, efen = eng.state()
    if sorted(kids) != emoves:
        only_o = sorted(set(kids) - set(emoves))
        only_e = sorted(set(emoves) - set(kids))
        return f"{where}: moves differ, only oracle {only_o}, only engine {only_e}", None
    if (res, term) != want:
        return f"{where}: status engine {(res, term)} oracle {want}", None
    if cd != pos.countdown:
        return f"{where}: countdown engine {cd} oracle {pos.countdown}", None
    if fen_no_ep(efen) != fen_no_ep(pos.fen()):
        return f"{where}: FEN engine {efen}", None
    return None, (rkey, ttkey)


def load_roots():
    with open(os.path.join(ROOT, "tests", "fixtures", "divide.json")) as f:
        return [r["fen"] for r in json.load(f)["positions"]]


def play_games(args):
    paths, first, count = args
    roots = load_roots()
    engs = [Engine(p) for p in paths]
    errors, rep_pairs, tt_pairs = [], set(), set()
    plies = survived = 0
    ends = collections.Counter()
    for g in range(first, first + count):
        rng = random.Random(SEED * 1_000_003 + g)
        root = td.START_FEN if g % 2 == 0 else roots[(g // 2) % len(roots)]
        game = td.Game(root)
        live = list(range(len(engs)))   # engines still in step with the oracle
        for i in live:
            engs[i].send("position startpos")
        moves = []
        for ply in range(MAX_PLIES + 1):
            pos = game.pos
            kids = {td.move_uci(m): c for m, c in pos.legal_children()}
            st = game.status()
            want = (st[0], st[1]) if st else (None, None)
            where = f"game {g} ply {ply} ({pos.fen()})"
            ok, rk, tk = [], digest(pos.rep_key()), digest(pos.tt_key())
            for i in live:
                try:
                    if g % 2:   # no isready: a rejected line shows up as state's reply
                        cmd = f"position fen {root}"
                        engs[i].send(cmd + (" moves " + " ".join(moves) if moves else ""))
                    err, keys = check_engine(engs[i], pos, kids, want, where)
                except RuntimeError as e:
                    err = f"game {g} ply {ply}: {e}; moves {' '.join(moves)}"
                if err:   # a fresh engine: no stale reply can leak into the next game
                    engs[i].close()
                    engs[i] = Engine(paths[i])
                if err:
                    errors.append(f"[{os.path.basename(paths[i])}] {err}")
                    continue
                rep_pairs.add((i, rk, keys[0]))
                tt_pairs.add((i, tk, keys[1]))
                ok.append(i)
            live = ok
            plies += 1
            if not live or st or ply == MAX_PLIES:
                break
            names = sorted(kids)
            inner = [u for u in names if td.parse_sq(u[2:4]) in INNER_SQS]
            u = rng.choice(inner if inner and rng.random() < 0.8 else names)
            game.push_uci(u)
            moves.append(u)
            if g % 2 == 0:
                for i in live:
                    engs[i].send(f"push {u}")
        survived += game.pos.dropped and game.pos.result is None
        st = game.status()
        ends[st[1] if st else f"cut at {MAX_PLIES} plies"] += 1
        if len(errors) >= 5:
            break
    for e in engs:
        e.close()
    return errors, rep_pairs, tt_pairs, plies, count, survived, ends


def one_to_one(pairs, name, paths):
    """Per engine: oracle key <-> engine key must be a bijection."""
    bad, distinct = 0, 0
    for i, path in enumerate(paths):
        fwd, back, n_bad = {}, {}, 0
        for j, o, e in pairs:
            if j == i and (fwd.setdefault(o, e) != e or back.setdefault(e, o) != o):
                n_bad += 1
        if n_bad:
            print(f"  FAIL [{os.path.basename(path)}] {name}: {n_bad} key pairs "
                  f"break the one-to-one map")
        bad += n_bad
        distinct = max(distinct, len(fwd))
    return bad, distinct


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engines", nargs="+", help="one or more builds, checked side by side")
    ap.add_argument("--games", type=int, default=10_000)
    ap.add_argument("--workers", type=int, default=0, help="0 = cores - 1")
    a = ap.parse_args()
    workers = a.workers or max(1, (os.cpu_count() or 2) - 1)
    chunk = max(1, a.games // (workers * 8))
    jobs = [(a.engines, s, min(chunk, a.games - s)) for s in range(0, a.games, chunk)]

    t0 = time.time()
    errors, rep_pairs, tt_pairs = [], set(), set()
    plies = games = survived = 0
    ends = collections.Counter()
    last = 0.0
    with mp.Pool(workers) as pool:
        for err, rp, tp, n, c, s, e in pool.imap_unordered(play_games, jobs):
            ends += e
            errors += err
            rep_pairs |= rp
            tt_pairs |= tp
            plies += n
            games += c
            survived += s
            el = time.time() - t0
            if sys.stdout.isatty():
                eta = el / games * (a.games - games)
                print(f"\r  {games}/{a.games} games ({100 * games / a.games:.0f}%), "
                      f"{plies / el:,.0f} plies/s, {el:.0f} s elapsed, ETA {eta:.0f} s",
                      end="", flush=True)
            elif el - last > 10 or games == a.games:
                last = el
                print(f"  {games}/{a.games} games, {el:.0f} s", flush=True)
    if sys.stdout.isatty():
        print()
    for e in errors[:10]:
        print("  FAIL " + e)
    print("  game ends: " + ", ".join(f"{k} {v}" for k, v in ends.most_common()))
    bad_r, n_r = one_to_one(rep_pairs, "repetition key", a.engines)
    bad_t, n_t = one_to_one(tt_pairs, "TT key", a.engines)
    fails = len(errors) + bad_r + bad_t
    names = ", ".join(os.path.basename(p) for p in a.engines)
    print(f"fuzz [{names}]: {games} games, {plies:,} plies, {survived} survived the "
          f"drop, {n_r:,} distinct repetition keys, {n_t:,} TT keys: "
          f"{'FAILED' if fails else 'all agree'} ({time.time() - t0:.1f} s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

"""tests/test_datagen.py -- every training record checked against the oracle.

    python3 tests/test_datagen.py build/trapdoor [more builds ...]

Each build writes a small data file. This script decodes the records with
its own reader (not the engine's) and replays every game through the oracle:
each record must give the oracle's position, countdown and check, its move
must be legal, and the last move must end the game with the result the
records carry. Also: 6-10 random opening moves per game, the same arguments
give the same bytes (also after another search), another seed gives other
games, and an existing file is never overwritten.

The last part runs tools/datagen.py on the first build with a random net:
the shard must have the bytes the engine writes with that net loaded, and
other bytes than without it; meta.json holds the hash; another net (also one
with the same bench), no net, a damaged net and a missing file stop the run
before it writes anything. A net file that changes during the run has no
effect, and a changed copy stops the run.
"""

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trapdoor as td  # noqa: E402
from match import insufficient  # noqa: E402
from test_nnue import Net, write  # noqa: E402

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


def driver(engine, tmp):
    """tools/datagen.py with a net; returns the number of failed checks"""
    fails = 0
    nets = [os.path.join(tmp, f"net{i}.nnue") for i in range(3)]
    for i in (0, 1):
        write(nets[i], Net(32, 7 + i).body(), 32)
    with open(nets[0], "rb") as f:
        good = f.read()
    with open(nets[2], "wb") as f:
        f.write(good[:-1])

    def swapping(name, target):
        """an engine that puts the second net at target when it ends"""
        path = os.path.join(tmp, name)
        with open(path, "w") as f:
            f.write(f'#!/bin/sh\n"{engine}" "$@"\ncp "{nets[1]}" "{target}" 2>/dev/null\nexit 0\n')
        os.chmod(path, 0o755)
        return path

    def start(name, net, games=200, engine=engine, says=""):
        out = os.path.join(tmp, name)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "datagen.py"), out,
                            "--games", str(games), "--nodes", "60", "--engine", engine,
                            "--workers", "1"] + (["--net", net] if net is not None else []),
                           capture_output=True, text=True, timeout=300)
        shards = [os.path.join(out, f"shard_0000{s}.tdd") for s in (0, 1)]
        if says:    # refused, for this reason
            return r.returncode == 1 and says in r.stderr and not os.path.exists(shards[1])
        return r.returncode, [open(s, "rb").read() if os.path.exists(s) else None for s in shards]

    def by_hand(net, shard):
        out = os.path.join(tmp, f"hand{shard}{bool(net)}")
        use = f"setoption name EvalFile value {net}\n" if net else ""
        subprocess.run([engine], input=f"{use}setoption name Hash value 16\n"
                       f"datagen {out} 200 {1000000 + shard} 60\nquit\n",
                       capture_output=True, text=True, timeout=300)
        return open(out, "rb").read()

    rc, (with_net, _) = start("with", nets[0])
    meta = json.load(open(os.path.join(tmp, "with", "meta.json")))
    copy = open(os.path.join(tmp, "with", "net.nnue"), "rb").read()
    rc_plain, (plain, _) = start("plain", None)
    old = os.path.join(tmp, "plain", "meta.json")       # as data/v1 has it
    short = {k: v for k, v in json.load(open(old)).items() if k != "net"}
    with open(old, "w") as f:
        json.dump(short, f)
    moved = shutil.copy(nets[0], os.path.join(tmp, "moved.nnue"))
    # the hash alone must tell two nets apart: give the first run's data the
    # bench of the second net
    shutil.copytree(os.path.join(tmp, "with"), os.path.join(tmp, "same"))
    start("other", nets[1])
    bench = json.load(open(os.path.join(tmp, "other", "meta.json")))["bench"]
    with open(os.path.join(tmp, "same", "meta.json"), "w") as f:
        json.dump({**meta, "bench": bench}, f)
    shutil.copytree(os.path.join(tmp, "with"), os.path.join(tmp, "cut"))
    with open(os.path.join(tmp, "cut", "meta.json"), "w") as f:
        f.write('{"format": 1,')
    changes = shutil.copy(nets[0], os.path.join(tmp, "changes.nnue"))
    refused = "use another directory"
    checks = {
        "a run with a net": rc == 0 and with_net == by_hand(nets[0], 0),
        "a run without a net": rc_plain == 0 and plain == by_hand(None, 0) != with_net,
        "hash and copy of the net": copy == good and meta["net"] == hashlib.sha256(good).hexdigest(),
        "another net is refused": start("with", nets[1], 400, says=refused),
        "another net with the same bench is refused": start("same", nets[1], 400, says=refused),
        "no net is refused": start("with", None, 400, says=refused),
        "a net is refused in data without one": start("plain", nets[0], 400, says=refused),
        "a damaged meta.json is refused": start("cut", nets[0], 400, says="is damaged"),
        "a damaged net is refused": start("bad", nets[2], says="wrong size")
            and not os.path.exists(os.path.join(tmp, "bad")),
        "a net that does not exist is refused": start("none", nets[2] + "x", says="--net:"),
        "an empty net name is refused": start("none", "", says="--net:"),
        "a net file that changes during the run has no effect":
            start("changing", changes, 400, swapping("e1", changes))
            == (0, [with_net, by_hand(nets[0], 1)]) and open(changes, "rb").read() != good,
        "a changed copy stops the run":
            start("swapped", nets[0], 400, swapping("e2", os.path.join(tmp, "swapped", "net.nnue")),
                  "changed during the run"),
        "the same net goes on, also from another place":
            start("with", moved, 400) == (0, [with_net, by_hand(nets[0], 1)]),
        "data older than --net goes on": start("plain", None, 400) == (0, [plain, by_hand(None, 1)]),
    }
    for what, ok in checks.items():
        if not ok:
            print(f"  FAIL datagen.py: {what}")
            fails += 1
    print(f"datagen.py: {len(checks)} checks of a run with a net, {fails} failed")
    return fails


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
        fails += driver(os.path.abspath(sys.argv[1]), tmp)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

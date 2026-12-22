"""tests/test_datagen.py -- every training record checked against the oracle.

    python3 tests/test_datagen.py build/trapdoor [more builds ...]

Each build writes a small data file. This script decodes the records with
its own reader (not the engine's) and replays every game through the oracle:
each record must give the oracle's position, countdown and check, its move
must be legal, and the last move must end the game with the result the
records carry. Also: 6-10 random opening moves per game, the same arguments
give the same bytes (also after another search), another seed gives other
games, and an existing file is never overwritten.

The options must not change anything else, so their games are compared with the
games of the plain file:
  decided   a game is the start of the plain game. It stops at the 6th ply in a
            row with 1,000 cp or more for one side after the drop, never
            elsewhere, and that side has won; some games go on to the end;
  openings  only opening records of some games differ. Their score and the
            capture flag equal those of `go` on the same positions;
  balanced  the games are those of the plain file in the same order, and every
            missing one starts with more than 300 cp for a side; some of those stay;
  forced    a game is the plain game up to the first only move out of check. Such a
            record has depth 1 and the score of the one before, turned round.

The last part runs tools/datagen.py on the first build with a random net:
the shard must have the bytes the engine writes with that net loaded, and
other bytes than without it; meta.json holds the hash; another net (also one
with the same bench), no net, a damaged net and a missing file stop the run
before it writes anything. A net or an engine file that changes during the run
has no effect, and a changed copy stops the run. Another binary with the same
bench is refused without --accept-engine.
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


def decided_at(recs):
    """number of records when the game is decided, or None"""
    run, last = 0, 0
    for i, r in enumerate(recs):
        score = -r[3] if r[7] & 1 else r[3]
        side = 0 if r[6] or r[10] == 0 or abs(score) < 1000 else 1 if score > 0 else -1
        run = run + 1 if side and side == last else abs(side)
        last = side
        if run == 6:
            return i + 1, 2 if (side < 0) == (r[7] & 1) else 0
    return None


def options(path, tmp, plain):
    """the checks of the two options: (what, ok)"""
    def make(name, words):
        out = os.path.join(tmp, name)
        line = subprocess.run([path, f"datagen {out} {GAMES} 1 {NODES} {words}"], timeout=300,
                              capture_output=True, text=True).stdout.splitlines()[-1]
        return read(out) if line.startswith("datagen done") else line

    strip = lambda r: r[:7] + (r[7] & ~6,) + r[8:]    # without the result
    stopped = full = bad = 0
    games = make("decided", "decided")
    for p, d in zip(plain, games):
        end = decided_at(p)
        if len(d) < len(p):
            bad += (end is None or len(d) != end[0] or d[-1][7] >> 1 & 3 != end[1] or
                    any((r[7] >> 1 & 3) != (end[1] if (r[7] ^ d[-1][7]) & 1 == 0 else 2 - end[1])
                        for r in d))
            stopped += 1
        else:
            bad += d != p
            full += end is not None and end[0] < len(p)
        bad += list(map(strip, d)) != list(map(strip, p[:len(d)]))
    yield f"decided: {stopped} games stopped, {full} not, {bad} wrong", \
        not bad and len(games) == GAMES and stopped > 2 * full > 0

    games = make("openings", "openings")
    scored = bad = noisy = searched = 0
    for p, o in zip(plain, games):
        n = sum(r[10] == 0 for r in p)
        bad += o[n:] != p[n:]
        if o[:n] == p[:n]:
            continue
        scored += 1
        bad += [r[:3] + r[4:10] for r in o[:n]] != [r[:3] + r[4:10] for r in p[:n]]
        g, script = td.Game(), ["ucinewgame"]
        moves, boards = [], []
        for r in o[:n]:
            script += [f"position startpos moves {' '.join(moves)}" if moves else "position startpos",
                       f"go nodes {NODES}"]
            boards.append(g.pos.fen())
            moves.append(td.sq_name(r[4] & 63) + td.sq_name(r[4] >> 6 & 63)
                         + " nbrq"[r[4] >> 12].strip())
            g.push_uci(moves[-1])
        out = subprocess.run([path], input="\n".join(script + [""]), capture_output=True,
                             text=True, timeout=300).stdout.splitlines()
        score, i = None, 0
        for line in out:
            if " score " in line:
                w = line.split()
                depth, score = int(w[w.index("depth") + 1]), w[w.index("score") + 1:][:2]
            elif line.startswith("bestmove"):
                r, best = o[i], line.split()[1]
                at = td.Game(boards[i]).pos
                to, frm = td.parse_sq(best[2:4]), td.parse_sq(best[:2])
                take = bool(at.piece_at(to) or len(best) == 5 or
                            (at.piece_at(frm)[1] == td.PAWN and best[0] != best[2]))
                bad += r[11] != 1 + 2 * take or r[10] != depth or (
                    score[0] == "cp" and int(score[1]) != r[3])
                noisy += take
                searched += 1
                i += 1
        bad += i != n
    yield f"openings: {scored} of {len(games)} games scored, {searched} positions, " \
          f"{noisy} with a capture, {bad} wrong", not bad and 0 < scored < GAMES / 2 and noisy > 0
    both = make("both", "openings decided")
    yield "both options together", both == [o[:len(d)] if len(d) == len(o) else
        [a[:7] + (a[7] & ~6 | b[7] & 6,) + a[8:] for a, b in zip(o, d)]
        for o, d in zip(games, read(os.path.join(tmp, "decided")))]

    same = lambda g: [r[:2] + r[3:] for r in g]       # without the number of the game
    games, k, dropped, kept, bad = make("balanced", "balanced"), 0, 0, 0, 0
    for p in plain:
        far = abs(next(r for r in p if r[10])[3]) > 300
        if k < len(games) and same(games[k]) == same(p):
            k += 1
            kept += far
        else:
            dropped += 1
            bad += not far
    yield f"balanced: {dropped} games dropped, {bad} of them wrong, {kept} lopsided ones kept", \
        not bad and dropped > kept > 0 and len(games) == GAMES

    games, bad, forced = make("forced", "forced"), 0, 0
    for p, f in zip(plain, games):
        bad += check_game(f) is not None
        g, only = td.Game(), []
        for i, r in enumerate(f):
            if i and r[10] and f[i - 1][10] and g.pos.in_check() and len(list(g.pos.legal_moves())) == 1:
                only.append(i)
                bad += r[10] != 1 or r[3] != -f[i - 1][3]
            g.push_uci(td.sq_name(r[4] & 63) + td.sq_name(r[4] >> 6 & 63) + " nbrq"[r[4] >> 12].strip())
        n = only[0] if only else len(p)
        bad += list(map(strip, f[:n])) != list(map(strip, p[:n]))
        forced += len(only)
    yield f"forced: {forced} only moves out of check, {bad} wrong", not bad and forced > 10
    yield "an unknown option is refused", str(make("other", "dcided")).startswith("info string error")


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

    def replacing(name, target):
        """an engine that puts a broken one at target after its first shard"""
        path = os.path.join(tmp, name)
        with open(path + ".broken", "w") as f:
            f.write("#!/bin/sh\nexit 3\n")
        os.chmod(path + ".broken", 0o755)
        with open(path, "w") as f:
            f.write(f'#!/bin/sh\nin=$(cat)\nprintf "%s\\n" "$in" | "{engine}" "$@"\n'
                    f'case "$in" in *"datagen "*) mv -f "{path}.broken" "{target or path}";; esac\n'
                    'exit 0\n')
        os.chmod(path, 0o755)
        return path

    def start(name, net, games=200, engine=engine, says="", words=("--same-seed",)):
        out = os.path.join(tmp, name)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "datagen.py"), out,
                            "--games", str(games), "--nodes", "60", "--engine", engine,
                            "--workers", "1", *words] + (["--net", net] if net is not None else []),
                           capture_output=True, text=True, timeout=300)
        shards = [os.path.join(out, f"shard_0000{s}.tdd") for s in (0, 1)]
        if says:    # refused, for this reason
            return r.returncode == 1 and says in r.stderr and not os.path.exists(shards[1])
        return r.returncode, [open(s, "rb").read() if os.path.exists(s) else None for s in shards]

    def by_hand(net, shard, words=""):
        out = os.path.join(tmp, f"hand{shard}{bool(net)}{words.replace(' ', '_')}")
        use = f"setoption name EvalFile value {net or '<empty>'}\n"
        subprocess.run([engine], input=f"{use}setoption name Hash value 16\n"
                       f"datagen {out} 200 {1000000 + shard} 60 {words}\nquit\n",
                       capture_output=True, text=True, timeout=300)
        return open(out, "rb").read()

    rc, (with_net, _) = start("with", nets[0])
    meta = json.load(open(os.path.join(tmp, "with", "meta.json")))
    copy = open(os.path.join(tmp, "with", "net.nnue"), "rb").read()
    rc_plain, (plain, _) = start("plain", None)
    old = os.path.join(tmp, "plain", "meta.json")       # as data/v1 has it
    short = {k: v for k, v in json.load(open(old)).items()
             if k not in ("engine", "net", "stop_decided", "score_openings", "balanced", "skip_forced")}
    with open(old, "w") as f:
        json.dump(short, f)
    shutil.copytree(os.path.join(tmp, "with"), os.path.join(tmp, "rebuilt"))
    same_bench = os.path.join(tmp, "same_bench")    # other bytes, the same engine
    with open(same_bench, "w") as f:
        f.write(f'#!/bin/sh\nexec "{engine}" "$@"\n')
    os.chmod(same_bench, 0o755)
    swapped_engine = replacing("e3", None)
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
    # an engine from before the options: it reads four words and ignores the rest
    deaf = os.path.join(tmp, "deaf")
    with open(deaf, "w") as f:
        f.write(f"#!/bin/sh\nif [ $# -gt 0 ]; then \"{engine}\" \"$@\" | sed 's/ .decided. .openings.//'\n"
                f"else sed '/^datagen/s/ decided//;/^datagen/s/ openings//' | \"{engine}\"; fi\n")
    os.chmod(deaf, 0o755)
    half = os.path.join(tmp, "half")    # the one of 20.12.2026 knows two of them
    with open(half, "w") as f:
        f.write(f"#!/bin/sh\n\"{engine}\" \"$@\" | sed 's/ .balanced. .forced.//'\n")
    os.chmod(half, 0o755)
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
        "hash and copy of the engine": meta["engine"] == hashlib.sha256(open(engine, "rb").read()).hexdigest()
            and open(os.path.join(tmp, "with", "engine"), "rb").read() == open(engine, "rb").read(),
        "another engine with the same bench is refused":
            start("rebuilt", nets[0], 400, same_bench, says=refused),
        "--accept-engine lets it go on":
            start("rebuilt", nets[0], 400, same_bench, words=["--accept-engine"])
            == (0, [with_net, by_hand(nets[0], 1)]),
        "--accept-engine still wants the same bench":
            start("same", nets[0], 400, same_bench, says=refused, words=["--accept-engine"]),
        "an engine file that changes during the run has no effect":
            start("rebuild", nets[0], 400, swapped_engine) == (0, [with_net, by_hand(nets[0], 1)])
            and "exit 3" in open(swapped_engine).read(),
        "a changed copy of the engine stops the run":
            start("rebuild2", nets[0], 400, replacing("e4", os.path.join(tmp, "rebuild2", "engine")),
                  "changed during the run"),
        "a damaged net is refused": start("bad", nets[2], says="wrong size")
            and not os.path.exists(os.path.join(tmp, "bad")),
        "the seed of a directory beside it is refused":
            start("twin", None, words=[], says="the same openings")
            and not os.path.exists(os.path.join(tmp, "twin")),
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
        "--stop-decided": start("stop", None, words=["--stop-decided", "--same-seed"])
            == (0, [by_hand(None, 0, "decided"), None]),
        "--score-openings": start("score", None, words=["--score-openings", "--same-seed"])
            == (0, [by_hand(None, 0, "openings"), None]),
        "--balanced": start("level", None, words=["--balanced", "--same-seed"])
            == (0, [by_hand(None, 0, "balanced"), None]),
        "--skip-forced": start("skip", None, words=["--skip-forced", "--same-seed"])
            == (0, [by_hand(None, 0, "forced"), None]),
        "an engine that knows only the older options is refused":
            start("by_half", None, engine=half, words=["--stop-decided", "--balanced"], says="is older than"),
        "an engine that ignores the options is refused":
            all(start("by_deaf", None, engine=deaf, words=[w], says="is older than")
                for w in ("--stop-decided", "--score-openings"))
            and start("by_deaf", None, engine=deaf) == (0, [plain, None]),
        "another option is refused": start("stop", None, 400, words=["--score-openings"], says=refused)
            and start("plain", None, 400, words=["--stop-decided"], says=refused),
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
            run(path, b, 6)     # 5 of its games end with bare kings, none of seed 1
            second = read(b)
            bad += [(f"{i} of seed 6", e) for i, e in enumerate(map(check_game, second)) if e]
            bare = sum(bin(g[-1][0]).count("1") <= 4 and g[-1][6] == 0 and (g[-1][7] >> 1 & 3) == 1
                       for g in second)
            for i, e in bad[:5]:
                print(f"  FAIL {name} game {i}: {e}")
            raw = open(a, "rb").read()
            first = first or raw
            refused = run(path, a, 1).startswith("info string error")
            # a search before datagen must leave nothing behind
            used = os.path.join(tmp, f"c{k}")
            subprocess.run([path], input=f"go nodes 20000\ndatagen {used} {GAMES} 1 {NODES}\nquit\n",
                           capture_output=True, text=True, timeout=300)
            openings = {tuple(r[4] for r in g[:4]) for g in games}
            other = {tuple(r[4] for r in g[:4]) for g in second}
            checks = {
                f"{GAMES} games in the file": len(games) == GAMES,
                "every record agrees with the oracle": not bad,
                "games that end with bare kings": bare > 0,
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
            if k == 0:
                for what, ok in options(os.path.abspath(path), tmp, games):
                    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
                    fails += not ok
        fails += driver(os.path.abspath(sys.argv[1]), tmp)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

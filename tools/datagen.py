"""tools/datagen.py -- self-play data on many cores.

    python3 tools/datagen.py data/m5 --games 150000 --nodes 5000
    python3 tools/datagen.py data/v1 --until 14:00 --nodes 20000 --seed 3
    python3 tools/datagen.py data/v2 --until 07:00 --nodes 20000 --seed 2 --net nets/NAME.nnue

Writes DIR/shard_00000.tdd, shard_00001.tdd, ... with GAMES_PER_SHARD games
each (format: src/data.h). Every shard has its own seed, made from --seed
and its number, so the data does not depend on the worker count. A shard is
written as .part and renamed when it is complete.

--until stops at that local time (tomorrow if it has passed today), with or
without --games. The run also stops when the disk has less than MIN_FREE_GB left.
Ctrl-C and both of these drop the unfinished shards and keep the rest; the
same command goes on from there. DIR/meta.json records the nodes, the seed,
the options, the hashes of the engine and the net and the bench signature (with
the net), and a run that does not match it stops, because data from two engines must
not land in one directory unnoticed. The bench alone does not tell: it sees neither
the time management nor src/datagen.c. --accept-engine lets another binary with
the same bench go on, for the same source built by another compiler.

The engine is copied to DIR/engine and --net to DIR/net.nnue, and only the copies
run: every shard starts a new engine, so a `make` or a changed net during the run
would otherwise mix two of them. The copies are checked before every shard.

A new directory must not repeat the --seed of one beside it: seed, shard and game
number alone choose the random opening moves, so both would play from the same
openings. --same-seed allows it.

--stop-decided ends most games once the winner is clear, and --score-openings
searches the random opening positions of some games (src/datagen.c). --balanced drops
three of four games in which the random opening already gave one side more than 300 cp.
--skip-forced plays an only move out of check without a search. A second run in the
same directory is refused while the first one is going.
"""

import argparse
import datetime
import fcntl
import glob
import hashlib
import itertools
import json
import os
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cores import cpu_limit  # noqa: E402

GAMES_PER_SHARD = 200
MIN_FREE_GB = 8
HASH_MB = 16     # 5,000 nodes do not fill more, and it is cleared every game


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def eval_line(engine, net):
    """the setoption for this net, or for the hand-written eval without one. Engines
    from before the option have only that eval."""
    out = subprocess.run([engine], input="uci\nquit\n", capture_output=True, text=True,
                         timeout=120).stdout
    return f"setoption name EvalFile value {net or '<empty>'}\n" if net or "name EvalFile" in out else ""


def bench(engine, net):
    script = eval_line(engine, net) + "bench\nquit\n"
    out = subprocess.run([engine], input=script, capture_output=True, text=True, timeout=120).stdout
    for line in out.splitlines():
        if line.startswith("info string error"):     # else it would play without the net
            sys.exit(line)
    return int(out.split("Nodes searched:")[1].split()[0])


def knows_options(engine, words):
    """Engines from before 20.12.2026 skip the options without a word, and
    their bench is the same. 0 games is an error that shows what they know."""
    out = subprocess.run([engine, "datagen none 0 1 1"], capture_output=True, text=True,
                         timeout=120).stdout
    return all(f"[{w}]" in out for w in words)


# option of this script, its key in meta.json, the word of the datagen command
OPTIONS = [("--stop-decided", "stop_decided", "decided"),
           ("--score-openings", "score_openings", "openings"),
           ("--balanced", "balanced", "balanced"),
           ("--skip-forced", "skip_forced", "forced")]


def words_of(a):
    return [word for _, key, word in OPTIONS if getattr(a, key)]


class Run:
    def __init__(self, a, todo, engine_hash, net_hash):
        self.a, self.todo = a, iter(todo)
        self.engine, self.engine_hash = os.path.abspath(os.path.join(a.dir, "engine")), engine_hash
        self.net, self.net_hash = os.path.join(a.dir, "net.nnue"), net_hash
        self.lock = threading.Lock()
        self.games = self.positions = 0      # of this run, for the rate
        self.stopped = None     # why the run ends before its last shard
        self.failed = False
        self.procs = set()

    def worker(self):
        while not self.stopped:
            with self.lock:
                shard = next(self.todo, None)
            if shard is None:
                return
            try:
                self.shard(shard)
            except Exception as e:      # any failure stops the whole run
                if not self.stopped:
                    self.failed, self.stopped = True, f"shard {shard}: {e}"

    def shard(self, shard):
        path = os.path.join(self.a.dir, f"shard_{shard:05d}.tdd")
        part = path + ".part"
        if os.path.exists(part):
            os.remove(part)
        for copy, sha in ((self.engine, self.engine_hash), (self.net, self.net_hash)):
            if sha and file_hash(copy) != sha:
                raise RuntimeError(f"{copy} changed during the run")
        # its own session: Ctrl-C reaches this script only, which then stops
        # the engines itself
        with self.lock:     # with the lock, so stop() cannot miss a new engine
            if self.stopped:
                return
            p = subprocess.Popen([self.engine], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, text=True, start_new_session=True)
            self.procs.add(p)
        seed = self.a.seed * 1000000 + shard
        words = "".join(f" {w}" for w in words_of(self.a))
        use = eval_line(self.engine, self.net if self.net_hash else None)
        p.stdin.write(f"{use}setoption name Hash value {HASH_MB}\n"
                      f"datagen {part} {GAMES_PER_SHARD} {seed} {self.a.nodes}{words}\nquit\n")
        p.stdin.close()
        done, last = False, 0
        for line in p.stdout:
            w = line.split()
            if line.startswith("info string error"):
                raise RuntimeError(line.strip())
            if line.startswith("datagen game"):
                with self.lock:
                    self.games += 1
                    self.positions += int(w[4]) - last
                last = int(w[4])
            done = done or line.startswith("datagen done")
        p.wait()
        with self.lock:
            self.procs.discard(p)
        if not done or p.returncode:
            raise RuntimeError(f"the engine stopped early (exit {p.returncode})")
        os.rename(part, path)

    def stop(self):
        with self.lock:
            procs = list(self.procs)
        for p in procs:
            p.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--games", type=int)
    ap.add_argument("--until", metavar="HH:MM")
    ap.add_argument("--nodes", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--same-seed", action="store_true",
                    help="allow the seed of another directory beside this one")
    ap.add_argument("--workers", type=int, default=0, help="0 = cores - 1")
    ap.add_argument("--engine", default=os.path.join(ROOT, "build", "trapdoor"))
    ap.add_argument("--accept-engine", action="store_true",
                    help="go on with another binary that has the same bench")
    ap.add_argument("--net", help="a .nnue file; without it the hand-written eval plays")
    for option, _, _ in OPTIONS:
        ap.add_argument(option, action="store_true")
    a = ap.parse_args()
    a.engine = os.path.abspath(a.engine)
    if " " in a.dir:
        sys.exit("the data directory must not contain a space")
    if not a.games and not a.until or a.games is not None and a.games < 1:
        sys.exit("give --games (at least 1), --until or both")
    end = None
    if a.until:
        now = datetime.datetime.now()
        try:
            end = datetime.datetime.combine(now, datetime.time.fromisoformat(a.until))
        except ValueError:
            sys.exit("--until is a 24-hour time such as 14:00")
        if end <= now:
            end += datetime.timedelta(days=1)
        end = end.timestamp()
    try:
        with open(a.engine, "rb") as f:
            engine = f.read()
    except OSError as e:
        sys.exit(f"--engine: {e}")
    if words_of(a) and not knows_options(a.engine, words_of(a)):
        sys.exit(f"{a.engine} is older than " + " or ".join(o for o, k, _ in OPTIONS if getattr(a, k)))
    net = None
    if a.net is not None:       # an empty name is an error too, not "no net"
        try:
            with open(a.net, "rb") as f:
                net = f.read()
        except OSError as e:
            sys.exit(f"--net: {e}")
    meta = {"format": 1, "nodes": a.nodes, "seed": a.seed, "hash_mb": HASH_MB,
            "games_per_shard": GAMES_PER_SHARD, "bench": bench(a.engine, a.net),
            **{key: getattr(a, key) for _, key, _ in OPTIONS},
            "engine": hashlib.sha256(engine).hexdigest(),
            "net": None if net is None else hashlib.sha256(net).hexdigest()}
    if file_hash(a.engine) != meta["engine"]:   # the bench belongs to another build
        sys.exit(f"{a.engine} changed while it was checked; start again")
    if not a.same_seed and not os.path.exists(os.path.join(a.dir, "meta.json")):
        here = os.path.abspath(a.dir)
        for other in sorted(glob.glob(os.path.join(glob.escape(os.path.dirname(here)), "*", "meta.json"))):
            try:
                same = json.load(open(other)).get("seed") == a.seed
            except (OSError, ValueError, AttributeError):
                continue
            if same:
                sys.exit(f"{os.path.dirname(other)} has --seed {a.seed} too, so the same openings: "
                         "use another one, or --same-seed")
    os.makedirs(a.dir, exist_ok=True)
    lock = open(os.path.join(a.dir, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"another run is writing to {a.dir}")
    mpath = os.path.join(a.dir, "meta.json")

    def put(name, data, mode=0o644):
        path = os.path.join(a.dir, name)
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.chmod(path + ".part", mode)
        os.replace(path + ".part", path)

    if os.path.exists(mpath):
        try:
            # v1 and v2 are older than some of these keys
            old = {"engine": meta["engine"], "net": None, **{key: False for _, key, _ in OPTIONS},
                   **json.load(open(mpath))}
        except ValueError:
            sys.exit(f"{mpath} is damaged")
        if a.accept_engine:
            old["engine"] = meta["engine"]
        if old != meta:
            sys.exit(f"{mpath} says {old}, this run is {meta}: use another directory")
    elif glob.glob(os.path.join(a.dir, "*.tdd")):
        sys.exit(f"{a.dir} holds data without a meta.json")
    put("meta.json", json.dumps(meta, indent=1).encode())
    put("engine", engine, 0o755)
    if net is not None:
        put("net.nnue", net)

    def there(s):
        return os.path.exists(os.path.join(a.dir, f"shard_{s:05d}.tdd"))

    workers = a.workers or max(1, cpu_limit() - 1)
    kept = len(glob.glob(os.path.join(a.dir, "shard_*.tdd"))) * GAMES_PER_SHARD
    total = None
    if a.games:
        shards = (a.games + GAMES_PER_SHARD - 1) // GAMES_PER_SHARD
        todo = [s for s in range(shards) if not there(s)]
        total = shards * GAMES_PER_SHARD
        kept = total - len(todo) * GAMES_PER_SHARD
        workers = min(workers, max(1, len(todo)))
    else:
        todo = (s for s in itertools.count() if not there(s))
    print(f"{f'{total:,} games' if total else 'no game limit'}"
          f"{f', until {a.until}' if end else ''}, {kept:,} games already there, "
          f"{workers} workers", flush=True)
    run = Run(a, todo, meta["engine"], meta["net"])
    threads = [threading.Thread(target=run.worker, daemon=True) for _ in range(workers)]
    t0 = last = time.time()
    for t in threads:
        t.start()
    tty = sys.stdout.isatty()
    try:
        while any(t.is_alive() for t in threads) and not run.stopped:
            time.sleep(0.2)
            now = time.time()
            if end and now >= end:
                run.stopped = f"stopped at {a.until}"
            elif shutil.disk_usage(a.dir).free < MIN_FREE_GB * 1e9:
                run.failed, run.stopped = True, f"stopped: under {MIN_FREE_GB} GB free on the disk"
            if run.games and now - last >= (0.5 if tty else 10):
                last, el = now, now - t0
                g = kept + run.games
                left = [el / run.games * (total - g)] if total else []
                left += [end - now] if end else []
                eta = max(0, min(left))
                # with a time limit alone the share is the share of the time
                part = g / total if total else el / (el + eta)
                msg = (f"{g:,}{f'/{total:,}' if total else ''} games ({100 * part:.0f}%), "
                       f"{run.positions:,} positions, {run.positions / el:,.0f}/s, "
                       f"{el:.0f} s, ETA {eta:.0f} s")
                print("\r  " + msg + "  " if tty else "  " + msg, end="" if tty else "\n",
                      flush=True)
    except KeyboardInterrupt:
        run.failed, run.stopped = True, "stopped by Ctrl-C; the same command continues"
    if run.stopped:
        run.stop()
    while any(t.is_alive() for t in threads):
        try:
            for t in threads:
                t.join()
        except KeyboardInterrupt:   # a second Ctrl-C must not leave engines behind
            run.stop()
    if tty:
        print()
    for part in glob.glob(os.path.join(a.dir, "*.part")):
        os.remove(part)
    have = glob.glob(os.path.join(a.dir, "shard_*.tdd"))
    records = sum((os.path.getsize(p) - 16) // 40 for p in have)
    print(f"{a.dir}: {len(have) * GAMES_PER_SHARD:,} games, {records:,} records, "
          f"{time.time() - t0:.0f} s")
    if run.failed:
        sys.exit(run.stopped)
    if run.stopped:
        print(run.stopped)


if __name__ == "__main__":
    main()

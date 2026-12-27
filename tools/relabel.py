"""tools/relabel.py -- runs tools/relabel.c on every shard of a data directory.

    make relabel
    python3 tools/relabel.py tree data/b3 data/t3
    python3 tools/relabel.py games data/v2 data/r2

tree writes positions that the search asks the net about, games the old positions with new
scores (tools/relabel.c says how). The new directory holds one shard for each old one, with
the same number, and tools/train.py packs it like any other. The labels come from the
net that is built into the engine.

A shard is written as .part and renamed when it is complete. Ctrl-C drops the unfinished
ones, and the same command goes on from there. NEW/meta.json records the settings and the
hash of the program, which is copied to NEW/relabel; a run that does not match it stops,
because labels of two engines must not land in one directory. --shards takes only the first N.
--before labels only positions before the drop.
"""

import argparse
import fcntl
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cores import cpu_limit  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("tree", "games"))
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--nodes", type=int, default=10000, help="for every label")
    ap.add_argument("--every", type=int, default=600, help="tree: search one position in N, "
                    "twice as many with a countdown of 1 to 12")
    ap.add_argument("--root-nodes", type=int, default=100000, help="tree: the size of that search")
    ap.add_argument("--samples", type=int, default=32, help="tree: positions kept from it, at most 256")
    ap.add_argument("--before", action="store_true", help="tree: only positions before the drop")
    ap.add_argument("--shards", type=int, default=0, help="only the first N shards")
    ap.add_argument("--workers", type=int, default=0, help="0 = cores - 1")
    ap.add_argument("--program", default=os.path.join(ROOT, "build", "relabel"))
    a = ap.parse_args()
    if min(a.nodes, a.every, a.root_nodes, a.samples) < 1 or a.samples > 256 or min(a.shards, a.workers) < 0:
        sys.exit("a number is out of range")
    if a.before and a.what != "tree":
        sys.exit("--before belongs to tree")
    shards = sorted(glob.glob(os.path.join(glob.escape(a.old), "shard_*.tdd")))
    if not shards:
        sys.exit(f"{a.old}: no shard_*.tdd files")
    if os.path.realpath(a.old) == os.path.realpath(a.new):
        sys.exit("the new directory must be another one")
    shards = shards[:a.shards or None]
    try:
        with open(a.program, "rb") as f:
            program = f.read()
    except OSError as e:
        sys.exit(f"{e}: run make relabel")

    # not the number of shards: a run over more of them may go on in the same directory
    # the first shard tells two directories of the same name apart
    with open(shards[0], "rb") as f:
        first = hashlib.sha256(f.read()).hexdigest()
    meta = {"what": a.what, "from": os.path.basename(os.path.normpath(a.old)), "first_shard": first, "nodes": a.nodes,
            "program": hashlib.sha256(program).hexdigest()}
    if a.what == "tree":
        meta |= {"every": a.every, "root_nodes": a.root_nodes, "samples": a.samples}
    if a.before:            # not in the files from before the option
        meta["before"] = True
    os.makedirs(a.new, exist_ok=True)
    lock = open(os.path.join(a.new, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"another run is writing to {a.new}")
    mpath, copy = os.path.join(a.new, "meta.json"), os.path.abspath(os.path.join(a.new, "relabel"))
    if os.path.exists(mpath):
        with open(mpath) as f:
            old = json.load(f)
        if old != meta:
            sys.exit(f"{mpath} says {old}, this run is {meta}: use another directory")
    elif glob.glob(os.path.join(glob.escape(a.new), "*.tdd")):
        sys.exit(f"{a.new} holds data without a meta.json")
    for path, data, mode in ((copy, program, 0o755), (mpath, json.dumps(meta, indent=1).encode(), 0o644)):
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.chmod(path + ".part", mode)
        os.replace(path + ".part", path)

    todo = [s for s in shards if not os.path.exists(os.path.join(a.new, os.path.basename(s)))]
    workers = min(a.workers or max(1, cpu_limit() - 1), max(1, len(todo)))
    print(f"{len(shards):,} shards, {len(shards) - len(todo):,} already there, {workers} workers", flush=True)
    state = {"next": 0, "done": 0, "labels": 0, "stop": None}
    guard, procs = threading.Lock(), set()

    def work():
        try:
            run_shards()
        except Exception as e:      # any failure stops the whole run
            with guard:
                state["stop"] = state["stop"] or f"{type(e).__name__}: {e}"

    def run_shards():
        while True:
            with guard:     # with the lock, so the end of the run cannot miss a new process
                if state["stop"] or state["next"] == len(todo):
                    return
                path = todo[state["next"]]
                state["next"] += 1
                out = os.path.join(a.new, os.path.basename(path))
                if os.path.exists(out + ".part"):
                    os.remove(out + ".part")
                cmd = [copy, a.what, path, out + ".part"]
                if a.what == "tree":    # the number of the shard is the seed
                    cmd += [re.search(r"shard_(\d+)", out).group(1), str(a.every), str(a.root_nodes), str(a.samples)]
                # its own session: Ctrl-C reaches this script only
                p = subprocess.Popen(cmd + [str(a.nodes)] + ["before"] * a.before, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, start_new_session=True)
                procs.add(p)
            said = p.communicate()[0].strip()
            with guard:
                procs.discard(p)
                if state["stop"]:
                    return
                if p.returncode or not said.startswith("relabel done"):
                    state["stop"] = f"{path}: {said or f'exit {p.returncode}'}"
                    return
                os.rename(out + ".part", out)
                state["done"] += 1
                state["labels"] += int(said.split()[-2])

    threads = [threading.Thread(target=work, daemon=True) for _ in range(workers)]
    t0 = last = time.time()
    for t in threads:
        t.start()
    tty = sys.stdout.isatty()

    def show():
        el, done = time.time() - t0, state["done"]
        msg = (f"  {done:,}/{len(todo):,} shards ({100 * done / len(todo):.0f} %), {state['labels']:,} labels, "
               f"{state['labels'] / el:,.0f}/s, {el / 60:.1f} min, "
               + (f"{el / done * (len(todo) - done) / 60:.1f} min left" if done else "time left not known yet"))
        print("\r\x1b[K" + msg if tty else msg, end="" if tty else "\n", flush=True)

    try:
        while any(t.is_alive() for t in threads) and not state["stop"]:
            time.sleep(0.2)
            if time.time() - last >= (0.5 if tty else 10):
                last = time.time()
                show()
    except KeyboardInterrupt:
        state["stop"] = "stopped by Ctrl-C; the same command continues"
    if state["stop"]:
        with guard:
            for p in procs:
                p.kill()
    for t in threads:
        t.join()
    if todo:
        show()
    if tty:
        print()
    for part in glob.glob(os.path.join(glob.escape(a.new), "*.part")):
        os.remove(part)
    have = glob.glob(os.path.join(glob.escape(a.new), "shard_*.tdd"))
    print(f"{a.new}: {len(have):,} shards, {sum((os.path.getsize(p) - 16) // 40 for p in have):,} positions")
    if state["stop"]:
        sys.exit(state["stop"])


if __name__ == "__main__":
    main()

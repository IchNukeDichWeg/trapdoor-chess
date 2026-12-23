"""tools/spsa.py -- tunes many engine numbers at once with games (SPSA).

    python3 tools/spsa.py build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd \\
        --param MarginPct=80,25,300,6 --param TimeHard=4,2,10,1 --pairs 20000 --state runs/spsa.json

A parameter is NAME=START,MIN,MAX,STEP: a number option of the engine, and STEP is
about the change that would show in a match (a tenth to a twentieth of the useful
range). Every pair of games moves all parameters at random by about a step, up on one
side and down on the other. The winner's values pull the parameters a little its way. After
some ten thousand pairs what helps has moved and what does not matter has wandered.

The rule is the one of Fishtest: with k pairs of N counted, c = STEP * (N / (k + 1))^0.101
and the parameter moves by R * c * (wins - losses of the pair) * direction, where
R = RATE * ((N * 1.1) / (N * 0.1 + k + 1))^0.602 / (c / STEP)^2 and RATE is --rate. Fishtest
takes 0.002 for its longer runs; 0.005 moves far enough in 20,000 pairs, and pure noise
then ends about one step from the start. Results come in as
they finish, so the workers never wait for each other.

This finds values and proves nothing. The tuned values need a match against the start
values, which --options prints as options for tools/match.py.

--state saves everything after every 50 pairs and at Ctrl-C; the same command goes on.
"""

import argparse
import json
import math
import multiprocessing as mp
import os
import random
import shutil
import signal
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import match  # noqa: E402
from cores import cpu_limit  # noqa: E402

ALPHA, GAMMA, SETTLE = 0.602, 0.101, 0.1


def parse_param(text):
    try:
        name, _, rest = text.partition("=")
        start, low, high, step = (float(x) for x in rest.split(","))
        if not name or not low <= start <= high or step <= 0:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text}: NAME=START,MIN,MAX,STEP") from None
    return {"name": name, "start": start, "min": low, "max": high, "step": step}


def gains(k, n):
    """(factor on STEP, factor on RATE) for pair k of n"""
    wide = (n / (k + 1)) ** GAMMA
    return wide, (n * (1 + SETTLE) / (n * SETTLE + k + 1)) ** ALPHA / wide ** 2


def draw(params, theta, k, n, rng):
    """the integer values of both sides for pair k, and each direction times c"""
    wide, _ = gains(k, n)
    up, down, moves = [], [], []
    for p, t in zip(params, theta):
        d = rng.choice((-1, 1)) * p["step"] * wide
        moves.append(d)
        for side, v in ((up, t + d), (down, t - d)):
            v = min(max(v, p["min"]), p["max"])
            side.append(int(math.floor(v + rng.random())))     # rounds up as often as its fraction says
    return [min(int(p["max"]), v) for p, v in zip(params, up)], \
           [min(int(p["max"]), v) for p, v in zip(params, down)], moves


def play(job):
    k, moves, args = job
    games = match.play_pair(args)
    for g in games:
        if g["termination"].startswith(("Engine failure", "Illegal move", "No node count")):
            return k, moves, None, g["termination"]
    return k, moves, sum(2 * g["score_a"] - 1 for g in games), ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("engine")
    ap.add_argument("--openings", required=True)
    ap.add_argument("--param", type=parse_param, action="append", required=True)
    ap.add_argument("--opt", action="append", default=[], help="Name=Value for both sides")
    ap.add_argument("--pairs", type=int, default=20000)
    ap.add_argument("--rate", type=float, default=0.005)
    ap.add_argument("--clock", type=match.parse_clock, default=(2.0, 0.02))
    ap.add_argument("--nodes-time", type=int, default=1000, help="0 = a real clock")
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--state", required=True)
    ap.add_argument("--options", action="store_true", help="only print the values of --state as options")
    a = ap.parse_args()
    params, n = a.param, a.pairs
    head = {"params": params, "pairs": n, "rate": a.rate, "clock": list(a.clock), "nodes_time": a.nodes_time,
            "opt": match.shown(a.opt), "engine": match.file_id(a.engine), "openings": match.file_id(a.openings)}
    head = json.loads(json.dumps(head))
    st = {"head": head, "done": 0, "theta": [p["start"] for p in params], "path": []}
    if os.path.exists(a.state):
        with open(a.state) as f:
            st = json.load(f)
        if a.options:
            print(" ".join(f"{p['name']}={round(t)}" for p, t in zip(st["head"]["params"], st["theta"])))
            return
        if diff := [k for k in head if st["head"].get(k) != head[k]]:
            sys.exit(f"spsa: {a.state} belongs to another run, different: {', '.join(diff)}")
        print(f"goes on after {st['done']:,} pairs", flush=True)
    elif a.options:
        sys.exit(f"spsa: {a.state} does not exist")
    theta = st["theta"]
    with open(a.openings) as f:
        openings = [l.strip() for l in f if l.strip()]
    workers = a.workers or max(1, cpu_limit() - 1 if a.nodes_time else cpu_limit() // 2)
    tmp = tempfile.TemporaryDirectory(prefix="trapdoor_spsa_")

    def frozen(path):
        return shutil.copy2(path, tempfile.mkdtemp(dir=tmp.name))

    engine = frozen(a.engine)
    fixed = [(k, frozen(v) if os.path.isfile(v) else v) for k, v in match.parse_opts(a.opt)]
    if a.nodes_time:
        fixed.append(("NodesTime", str(a.nodes_time)))

    def save():
        with open(a.state + ".tmp", "w") as f:
            json.dump(st, f, indent=1)
        os.replace(a.state + ".tmp", a.state)

    def jobs():
        """made when a worker asks for the next one, so it has the newest values"""
        for k in range(st["done"], n):
            rng = random.Random(a.seed * 1_000_003 + k)
            up, down, moves = draw(params, theta, k, n, rng)
            sides = [[(p["name"], str(v)) for p, v in zip(params, vals)] for vals in (up, down)]
            yield k, moves, (engine, fixed + sides[0], engine, fixed + sides[1], openings[k % len(openings)], "",
                             1000, max(60.0, a.clock[0] + 10), a.clock, a.nodes_time)

    os.makedirs(os.path.dirname(os.path.abspath(a.state)), exist_ok=True)
    print(f"spsa: {len(params)} parameters, {n:,} pairs, {workers} workers", flush=True)
    t0 = shown = time.time()
    first, tty, stopped = st["done"], sys.stdout.isatty(), False
    old = signal.signal(signal.SIGINT, signal.SIG_IGN)
    with mp.Pool(workers, signal.signal, (signal.SIGINT, signal.SIG_IGN)) as pool:
        signal.signal(signal.SIGINT, old)
        todo, running = jobs(), []
        pids = {p.pid for p in pool._pool}
        try:
            for job in todo:
                running.append(pool.apply_async(play, (job,)))
                if len(running) >= workers:
                    break
            while running:
                over = [r for r in running if r.ready()]
                if not over:
                    if {p.pid for p in pool._pool} != pids:     # its pair would never come back
                        save()
                        sys.exit("spsa: a worker was killed; the same command goes on")
                    time.sleep(0.01)
                    continue
                for r in over:
                    running.remove(r)
                    k, moves, score, why = r.get()
                    if score is None:
                        sys.exit(f"spsa: pair {k} ended with {why}; nothing was counted")
                    pull = a.rate * gains(k, n)[1] * score
                    for i, (p, d) in enumerate(zip(params, moves)):
                        theta[i] = min(max(theta[i] + pull * d, p["min"]), p["max"])
                    st["done"] += 1
                    if st["done"] % max(1, n // 100) == 0:
                        st["path"].append([st["done"], [round(t, 2) for t in theta]])
                    if st["done"] % 50 == 0:
                        save()
                    if (job := next(todo, None)) is not None:
                        running.append(pool.apply_async(play, (job,)))
                now = time.time()
                if now - shown >= (0.5 if tty else 60) or not running:
                    shown = now
                    new, el = st["done"] - first, now - t0
                    text = (f"  {st['done']:,}/{n:,} pairs ({100 * st['done'] / n:.0f}%), {2 * new / el:.1f} games/s, "
                            f"{el:.0f} s, ETA {el / max(1, new) * (n - st['done']):.0f} s, " +
                            " ".join(f"{p['name']} {t:.1f}" for p, t in zip(params, theta)))
                    print(("\r\x1b[K" + text[:os.get_terminal_size().columns - 1]) if tty else text,
                          end="" if tty else "\n", flush=True)
        except KeyboardInterrupt:
            stopped = True
        pool.terminate()
    save()
    print()
    for p, t in zip(params, theta):
        print(f"  {p['name']:18s} {p['start']:8.1f} -> {t:8.1f}   ({(t - p['start']) / p['step']:+.2f} steps)")
    if stopped:
        print("Stopped by Ctrl-C. The same command goes on from here.")
        sys.exit(130)


if __name__ == "__main__":
    main()

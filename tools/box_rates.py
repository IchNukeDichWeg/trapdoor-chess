"""tools/box_rates.py -- what this machine does per second, into build/box.json.

    python3 tools/box_rates.py [--seconds 45] [--no-train]

Measures the engine alone and on all CPUs at once, data generation, matches on the
node clock, and training. tools/box_plan.py makes hours per job out of it. Everything
is written to a temporary folder and thrown away. Run it on an idle machine; about 4
minutes.

The rates are a little low, because a run this short is partly its start and end.
"""

import argparse
import concurrent.futures
import datetime
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import speed  # noqa: E402
from cores import cpu_limit  # noqa: E402

ENGINE = os.path.join(ROOT, "build", "trapdoor")
OPENINGS = os.path.join(ROOT, "openings", "trapdoor_2-6_seed3_bal200.epd")
NET = "nets/r100rold_ce36e5e5f8f8.nnue"


def tool(name, *words):
    return [sys.executable, os.path.join(ROOT, "tools", name), *map(str, words)]


def for_a_while(cmd, seconds):
    """what cmd prints until it gets Ctrl-C after so many seconds"""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        return p.communicate(timeout=seconds)[0]
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGINT)
        return p.communicate(timeout=120)[0]


def nps(copies, nodes):
    """nodes per second of so many engines at once, all together"""
    fens = [l.strip() for l in open(os.path.join(ROOT, "tests", "fixtures", "speed_fens.txt")) if l.strip()]
    script = "setoption name Hash value 16\n" + "".join(
        f"ucinewgame\nposition fen {f}\ngo nodes {nodes}\n" for f in fens)
    with concurrent.futures.ThreadPoolExecutor(copies) as pool:
        t0 = time.time()
        done = sum(r[0] for r in pool.map(lambda _: speed.run(ENGINE, script), range(copies)))
    return done / (time.time() - t0)


def must(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        sys.exit(f"box_rates: {' '.join(cmd[1:3])} failed:\n{(p.stdout + p.stderr)[-1500:]}")
    return p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=45, help="for data and for matches, each")
    ap.add_argument("--no-train", action="store_true")
    a = ap.parse_args()
    cpus, tmp = cpu_limit(), tempfile.mkdtemp(prefix="trapdoor_rates_")
    cpu = platform.processor() or platform.machine()
    try:
        cpu = re.search(r"model name\s*: (.*)", open("/proc/cpuinfo").read())[1]
    except (OSError, TypeError):
        pass
    out = {"cpu": cpu, "cpus": cpus, "measured": f"{datetime.datetime.now():%d.%m.%Y %H:%M}"}

    def note(key, value, text):
        out[key] = round(value)
        print(f"  {text}: {value:,.0f}", flush=True)

    try:
        nps(1, 5000)        # warms up
        note("nps_1", nps(1, 100000), "nodes/s, one engine alone")
        note("nps_half", nps(max(1, cpus // 2), 100000), f"nodes/s, {max(1, cpus // 2)} engines together")
        note("nps_all", nps(cpus, 100000), f"nodes/s, {cpus} engines together")

        text = for_a_while(tool("datagen.py", os.path.join(tmp, "d"), "--games", 10 ** 7, "--nodes", 10000,
                                "--workers", cpus, "--seed", 990001, "--stop-decided", "--balanced", "--net", NET), a.seconds)
        rates = re.findall(r"games \(\d+%\), ([\d,]+) positions, ([\d,]+)/s", text)
        if not rates:
            sys.exit(f"box_rates: no rate from datagen.py:\n{text[-1500:]}")
        note("positions", int(rates[-1][1].replace(",", "")), "data, positions/s at 10,000 nodes")

        text = for_a_while(tool("match.py", ENGINE, ENGINE, "--openings", OPENINGS, "--pairs", 20000, "--workers",
                                max(1, cpus - 1), "--clock", "2+0.02", "--nodes-time", 1000), a.seconds)
        games = re.search(r"Games: +([\d,]+)", text)
        if not games:
            sys.exit(f"box_rates: no games from match.py:\n{text[-1500:]}")
        note("match_games_h", int(games[1].replace(",", "")) / a.seconds * 3600, "match games per hour, node clock 2+0.02")

        if not a.no_train and subprocess.run([sys.executable, "-c", "import torch"], capture_output=True).returncode == 0:
            must(tool("datagen.py", os.path.join(tmp, "t"), "--games", 200 * max(24, min(cpus, 96)), "--nodes", 100,
                      "--workers", cpus, "--seed", 990002))
            t0 = time.time()
            text = must(tool("train.py", "pack", os.path.join(tmp, "t"), os.path.join(tmp, "p")))
            read = int(re.search(r"^ *read +([\d,]+)", text, re.M)[1].replace(",", ""))
            note("pack", read / (time.time() - t0), "packing, records/s")
            note_train(out, note, tmp)
        else:
            print("  no PyTorch: training not measured")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    with open(os.path.join(ROOT, "build", "box.json"), "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print("written to build/box.json")


def note_train(out, note, tmp):
    cpus = out["cpus"]
    for h in (256, 512):
        # --probe: positions per second of the training loop and nothing written
        text = must(tool("train.py", "run", os.path.join(tmp, "p"), "--name", f"rate{h}", "--hidden", h, "--probe", 15,
                         "--readers", max(2, min(8, cpus // 4)), "--threads", max(1, cpus // 2)))
        m = re.search(r"probe: (\S+), ([\d,]+) positions/s", text)
        out["device"] = m[1]
        note(f"train_{h}", int(m[2].replace(",", "")), f"training on {m[1]}, positions/s with H {h}")


if __name__ == "__main__":
    main()

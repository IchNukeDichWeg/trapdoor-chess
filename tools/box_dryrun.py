"""tools/box_dryrun.py -- every job of the box plan once, in minutes, with a kill in the middle.

    python3 tools/box_dryrun.py DIR             # DIR is outside the repo
    python3 tools/box_dryrun.py DIR --cpus 2    # on a machine that is shared

Runs the real tools (data, packing, training, matches, campaign, tuning) on tiny sizes
through tools/box_queue.py. On the way the runner is killed with SIGKILL while a job
runs, then the tuning and its runner, as a reboot would do. Each time the same command
starts it again. Passes only if every job ended well and each kill cost what it should:
nothing for the first, one more start for the second. It says that the tools fit
together, and nothing about strength. Needs PyTorch.

Two small nets named smoke_* stay in nets/ and runs/; git ignores them.
"""

import argparse
import datetime
import json
import os
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import box_queue  # noqa: E402
from cores import cpu_limit  # noqa: E402

LIMIT = 25 * 60     # seconds; about 5 minutes on 4 threads


def state(path):
    try:
        with open(path) as f:
            return json.load(f)["jobs"]
    except (OSError, ValueError, KeyError):
        return {}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--cpus", type=int, default=min(8, cpu_limit()))
    a = ap.parse_args()
    folder = os.path.abspath(a.dir)
    if os.path.exists(folder) and os.listdir(folder):
        sys.exit(f"box_dryrun: {a.dir} is not empty")
    os.makedirs(folder, exist_ok=True)
    until = datetime.datetime.fromtimestamp(time.time() + 7200, box_queue.ZONE).strftime("%d.%m %H:%M")
    subprocess.run([sys.executable, "tools/box_plan.py", "--until", until, "--smoke", folder, "--cpus", str(a.cpus), "--gpu"],
                   cwd=ROOT, check=True)
    queue, path = os.path.join(folder, "box", "queue.json"), os.path.join(folder, "box", "state.json")
    with open(queue) as f:
        wanted = [j["name"] for j in json.load(f)["jobs"] if not j.get("filler")]
    run = [sys.executable, "tools/box_queue.py", "run", queue, "--until", until]
    runner = subprocess.Popen(run, cwd=ROOT)
    kills, starts, t0, bad = ["data-b1", "tune"], {}, time.time(), []
    try:
        while True:
            time.sleep(0.5)
            jobs = state(path)
            if all(jobs.get(n, {}).get("status") in box_queue.ENDED for n in wanted):
                break
            if time.time() - t0 > LIMIT:
                bad.append("it took too long")
                break
            if runner.poll() is not None:
                bad.append(f"the runner ended by itself, code {runner.returncode}")
                break
            job = jobs.get(kills[0]) if kills else None
            if job and job["status"] == "running" and time.time() - job["since"] > 2:
                name = kills.pop(0)
                starts[name] = job["starts"]
                runner.send_signal(signal.SIGKILL)
                runner.wait()
                if name == "tune":      # the keeper leads the process group of the job
                    os.killpg(job["pid"], signal.SIGKILL)
                print(f"\n== {box_queue.clock()} dry run: killed the runner{' and the job' if name == 'tune' else ''} "
                      f"while {name} ran; the same command again", flush=True)
                time.sleep(2)
                runner = subprocess.Popen(run, cwd=ROOT)
    finally:
        if runner.poll() is None:
            subprocess.run([sys.executable, "tools/box_queue.py", "stop", "--dir", os.path.dirname(queue)], cwd=ROOT, check=False)
            try:
                runner.wait(timeout=box_queue.GRACE + 60)
            except subprocess.TimeoutExpired:
                runner.kill()
                bad.append("stop did not end the runner")
    jobs = state(path)
    print("\n| Job | Ended | Starts | Seconds |\n|---|---|---|---|")
    for name, job in jobs.items():
        print(f"| {name} | {job['status']} | {job['starts']} | {job['seconds']:.0f} |")
    # data-b1 has a time limit and counts as done when it is reached
    bad += [f"{n}: {jobs.get(n, {}).get('status', 'never started')}" for n in wanted if jobs.get(n, {}).get("status") != "done"]
    if kills:
        bad.append(f"no kill during {' and '.join(kills)}")
    for name, more in (("data-b1", 0), ("tune", 1)):
        if name in starts and jobs[name]["starts"] != starts[name] + more:
            bad.append(f"{name} had {jobs[name]['starts']} starts, expected {starts[name] + more}")
    if bad:
        for n in jobs:
            log = os.path.join(folder, "box", n + ".log")
            if any(b.startswith(n + ":") for b in bad) and os.path.exists(log):
                with open(log, errors="replace") as f:
                    print(f"\n-- the end of {n}.log\n" + f.read()[-1500:])
        sys.exit("dry run FAILED: " + "; ".join(bad))
    print(f"dry run: all {len(wanted)} jobs ended well, both kills survived, {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()

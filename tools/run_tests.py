"""tools/run_tests.py -- the suites of `make test`, several at a time.

    python3 tools/run_tests.py [--jobs N] [--make "CC=clang"]

Asks `make -n test` for its commands, so the Makefile stays the only list. The
builds come first. Suites that measure time or have workers of their own run alone at
the end. Every suite's output goes to build/tests/, and that of a failed one is shown.
"""

import argparse
import concurrent.futures
import os
import re
import shlex
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cores import cpu_limit  # noqa: E402

ALONE = ("fuzz.py", "test_go", "test_clock", "test_threads", "test_match", "test_runner")   # their own workers, or a clock


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=0, help="suites at a time, 0 = half the cores")
    ap.add_argument("--make", default="", help="variables for make")
    a = ap.parse_args()
    jobs, extra = a.jobs or max(1, cpu_limit() // 2), shlex.split(a.make)
    builds = ["release", "debug", "sanitize", "race", "plain", "texel", "relabel", "nnuedata"]
    t0 = time.time()
    if subprocess.run(["make", f"-j{jobs}", *extra, *builds], cwd=ROOT, stdout=subprocess.DEVNULL).returncode:
        sys.exit("run_tests: a build failed")
    print(f"builds: {time.time() - t0:.0f} s", flush=True)
    # with the builds done -n prints the suites alone; make runs its own call of test-avx2
    # even with -n, but passes the -n on
    text = subprocess.run(["make", "-n", "--no-print-directory", *extra, "test"], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.replace("\\\n", " ")
    cmds = [l.strip() for l in text.splitlines()
            if re.match(r"(\S*python\S* |for b in )", l.strip())]
    if any("Darwin arm64" in l for l in text.splitlines()):
        cmds.append(shlex.join(["make", "--no-print-directory", *extra, "test-avx2"]))
    # it would take every core for itself
    cmds = [c.replace("tests/fuzz.py ", f"tests/fuzz.py --workers {jobs} ") for c in cmds]
    if len(cmds) < 20:
        sys.exit(f"run_tests: only {len(cmds)} suites in `make -n test`")
    logs = os.path.join(ROOT, "build", "tests")
    os.makedirs(logs, exist_ok=True)
    done, failed = 0, []

    def suite(item):
        n, cmd = item
        t = time.time()
        with open(os.path.join(logs, f"{n:02d}.log"), "w") as f:
            f.write(cmd + "\n")
            f.flush()
            rc = subprocess.run(["bash", "-c", cmd], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
        return n, cmd, rc, time.time() - t

    items = list(enumerate(cmds))
    alone = [i for i in items if any(w in i[1] for w in ALONE)]
    for group, width in (([i for i in items if i not in alone], jobs), (alone, 1)):
        with concurrent.futures.ThreadPoolExecutor(width) as pool:
            for f in concurrent.futures.as_completed([pool.submit(suite, i) for i in group]):
                n, cmd, rc, took = f.result()
                done += 1
                print(f"  {done}/{len(items)} {'ok  ' if rc == 0 else 'FAIL'} {took:5.0f} s, "
                      f"{time.time() - t0:4.0f} s in all  {cmd[:90]}", flush=True)
                if rc:
                    failed.append(n)
    for n in failed:
        print(f"\n--- {cmds[n]}")
        lines = open(os.path.join(logs, f"{n:02d}.log")).readlines()
        # the end, and before it every failed check of a long suite: on GitHub this is all there is
        print("".join([l for l in lines[:-25] if "FAIL" in l] + lines[-25:]))
    print(f"run_tests: {f'{len(failed)} FAILED' if failed else f'all {len(items)} suites pass'}, "
          f"{time.time() - t0:.0f} s")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()

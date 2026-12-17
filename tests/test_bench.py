"""tests/test_bench.py -- the bench signature (gate 4.6).

    python3 tests/test_bench.py build/trapdoor [more builds ...]

`bench` prints a node count over a fixed position set. Every build must
print the same count, and it must equal tests/bench_signature.txt. A change
that is meant to alter the count (a new bench set; from M3 on, any change to
search) updates that file in the same commit and states the new number in
the commit message. Any other change must leave it identical.

Until the search lands (M3) bench is a perft over positions on both sides of
the drop, so the release build (bulk counting) and the debug build (makes
and checks every leaf) cross-check each other here.
"""

import os
import subprocess
import sys

from engine import ROOT

SIGNATURE = os.path.join(ROOT, "tests", "bench_signature.txt")


def main():
    want = int(open(SIGNATURE).read().split()[0])
    fails = 0
    for path in sys.argv[1:]:
        out = subprocess.run([path, "bench"], capture_output=True, text=True,
                             timeout=600).stdout
        got = None
        for line in out.splitlines():
            if line.startswith("Nodes searched:"):
                got = int(line.split(":")[1])
        ok = got == want
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {os.path.basename(path)} bench: {got}"
              + ("" if ok else f" (want {want})"))
    print(f"bench: {'FAILED' if fails else 'signature ' + str(want)}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

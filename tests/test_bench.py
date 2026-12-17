"""tests/test_bench.py -- the bench signature (gate 4.6).

    python3 tests/test_bench.py build/trapdoor [more builds ...]

`bench` searches a fixed position set to a fixed depth and prints the node
count; every build must print the same count, equal to
tests/bench_signature.txt. A change meant to alter the search updates that
file in the same commit and states the new number in the commit message.
Any other change must leave it identical.

`perftbench` is the perft over positions on both sides of the drop (the M1
bench), pinned in tests/perft_signature.txt: there the release build (bulk
counting) and the debug build (makes and checks every leaf) cross-check
each other.
"""

import os
import subprocess
import sys

from engine import ROOT

SIGNATURES = (("bench", os.path.join(ROOT, "tests", "bench_signature.txt")),
              ("perftbench", os.path.join(ROOT, "tests", "perft_signature.txt")))


def main():
    fails = 0
    wants = []
    for cmd, sig in SIGNATURES:
        want = int(open(sig).read().split()[0])
        wants.append(f"{cmd} {want}")
        for path in sys.argv[1:]:
            out = subprocess.run([path, cmd], capture_output=True, text=True,
                                 timeout=600).stdout
            got = None
            for line in out.splitlines():
                if line.startswith("Nodes searched:"):
                    got = int(line.split(":")[1])
            ok = got == want
            fails += not ok
            print(f"  {'ok  ' if ok else 'FAIL'} {os.path.basename(path)} {cmd}: {got}"
                  + ("" if ok else f" (want {want})"))
    print(f"bench: {'FAILED' if fails else 'signatures ' + ', '.join(wants)}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

"""tests/test_bench.py -- the bench signature (gate 4.6).

    python3 tests/test_bench.py build/trapdoor [more builds ...]

`bench` searches a fixed position set to a fixed depth and prints the node
count; every build must print the same count, equal to
tests/bench_signature.txt with the built-in net, the engine's default, and to
tests/bench_hand_signature.txt with the hand-written eval. A change meant to alter the search updates both
files in the same commit and states the new numbers in the commit message.
Any other change must leave it identical.

`perftbench` is the perft over positions on both sides of the drop (the M1
bench), pinned in tests/perft_signature.txt: there the release build (bulk
counting) and the debug build (makes and checks every leaf) cross-check
each other.

`small` searches the 600 positions of tests/fixtures/small.fens (seeded
random, 3-8 pieces, on both sides of the drop) to depth 6 and hashes score,
nodes and best move of each. Stalemate and mate inside quiescence are common
there and decide little in the bench: a qsearch that ignores stalemate at
a beta cutoff has the same bench. Its signatures are in tests/search_signature.txt and
tests/search_hand_signature.txt and change together with the bench.
"""

import hashlib
import os
import re
import subprocess
import sys

from engine import HAND, ROOT

T = os.path.join(ROOT, "tests")
# (what, command, first input line, file); "" leaves the engine at its default
SIGNATURES = (("bench", "bench", "", os.path.join(T, "bench_signature.txt")),
              ("bench hand", "bench", HAND, os.path.join(T, "bench_hand_signature.txt")),
              ("perftbench", "perftbench", "", os.path.join(T, "perft_signature.txt")))


SMALL = os.path.join(ROOT, "tests", "fixtures", "small.fens")
SMALL_SIGS = (("small", "", os.path.join(T, "search_signature.txt")),
              ("small hand", HAND, os.path.join(T, "search_hand_signature.txt")))


def small_signature(path, first):
    fens = open(SMALL).read().split("\n")[:-1]
    script = f"{first}\nsetoption name Hash value 1\n" + "".join(
        f"ucinewgame\nposition fen {f}\ngo depth 6\n" for f in fens)   # no quit: it would stop the last search
    out = subprocess.run([path], input=script, capture_output=True, text=True, timeout=600).stdout
    h, last, n = hashlib.sha256(), "", 0
    for line in out.splitlines():
        if line.startswith("info string error"):
            return line
        if line.startswith("info depth"):
            last = re.search(r"score (.*) nps", line)[1]   # score and nodes
        elif line.startswith("bestmove"):
            h.update(f"{last} {line}\n".encode())
            last, n = "", n + 1
    return h.hexdigest()[:16] if n == len(fens) else f"{n} of {len(fens)} searches finished"


def main():
    fails = 0
    wants = []
    for what, cmd, first, sig in SIGNATURES:
        want = int(open(sig).read().split()[0])
        wants.append(f"{what} {want}")
        for path in sys.argv[1:]:
            out = subprocess.run([path], input=f"{first}\n{cmd}\n", capture_output=True,
                                 text=True, timeout=600).stdout
            got = None
            for line in out.splitlines():
                if line.startswith("Nodes searched:"):
                    got = int(line.split(":")[1])
            ok = got == want
            fails += not ok
            print(f"  {'ok  ' if ok else 'FAIL'} {os.path.basename(path)} {what}: {got}"
                  + ("" if ok else f" (want {want})"))
    for what, first, sig in SMALL_SIGS:
        want = open(sig).read().split()[0]
        wants.append(f"{what} {want}")
        for path in sys.argv[1:]:
            got = small_signature(path, first)
            fails += got != want
            print(f"  {'ok  ' if got == want else 'FAIL'} {os.path.basename(path)} {what}: {got}"
                  + ("" if got == want else f" (want {want})"))
    print(f"bench: {'FAILED' if fails else 'signatures ' + ', '.join(wants)}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
